"""Run fixed module checks on a fresh, credential-free macOS sandbox copy."""
import io
import os
from pathlib import Path, PurePosixPath
import re
import resource
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import urllib.request
from zipfile import ZipFile

from local_model import LocalOnly

SOURCE = re.compile(r"[\w./-]+\.(py|js|mjs|cjs|ts|mts|go)", re.ASCII)
TEST = re.compile(r"(?:^|/)(?:tests?|__tests__|test_[^/]+)(?:/|$)|(?:[._](?:test|spec))\.")
FORBIDDEN = re.compile(r"(^|/)(?:[.]|vendor/|third.party/|dist/|build/|node_modules/|generated/|"
                       r"setup[.]py$|conftest[.]py$|.*(?:secret|credential|password|private.key))", re.I)


class Stop(Exception):
    """A short reason suitable for the public-data-free work log."""


def path_ok(path):
    return (isinstance(path, str) and len(path) < 200 and re.fullmatch(r"[a-zA-Z0-9_./-]+", path)
            and not path.startswith(("/", "-")) and not any(p.startswith("-") or p in ("", ".", "..")
            for p in path.split("/")) and not FORBIDDEN.search(path))


def snapshot(repo, oid):
    if not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*/[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", repo) or not re.fullmatch("[0-9a-f]{40}", oid):
        raise Stop("invalid_source")
    limit = 24_000_000
    url = f"https://codeload.github.com/{repo}/zip/{oid}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalOnly())
    with opener.open(url, timeout=40) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise Stop("archive_too_large")
    files = {}
    seen = set()
    with ZipFile(io.BytesIO(data)) as source:
        if len(source.filelist) > 15000 or sum(f.file_size for f in source.filelist) > 90_000_000:
            raise Stop("tree_too_large")
        for entry in source.filelist:
            root, _, path = entry.filename.partition("/")
            if not root.endswith("-" + oid):
                raise Stop("archive_revision_mismatch")
            if entry.is_dir():
                continue
            if re.match(r"(?i)^(?:\.github/|docs/)?pull_request_template(?:\.md$|/)", path):
                raise Stop("project_template_requires_review")
            if not path_ok(path):
                continue
            if (entry.external_attr >> 16) & 0o170000 == 0o120000 or path.casefold() in seen:
                raise Stop("unsupported_tree")
            seen.add(path.casefold())
            if SOURCE.fullmatch(path) and entry.file_size > 1_000_000:
                raise Stop("incomplete_source_tree")
            if entry.file_size <= 1_000_000:
                files[path] = source.read(entry)
    return files


def plan(test, files, *, focused=False):
    if not path_ok(test) or not TEST.search(test) or not SOURCE.fullmatch(test):
        raise Stop("expected_test_file")
    path = PurePosixPath(test)
    if path.suffix == ".py" and path.name.startswith("test_"):
        return [sys.executable, "-I", "-B", "-c",
                "import os,sys,unittest; sys.path.insert(0,os.getcwd()); "
                "suite=unittest.defaultTestLoader.discover(sys.argv[1],pattern=sys.argv[2]); "
                "result=unittest.TextTestRunner().run(suite); "
                "sys.exit(0 if result.wasSuccessful() and result.testsRun>len(result.skipped) else 1)",
                str(path.parent), path.name if focused else "test*.py"]
    if path.suffix == ".go" and path.name.endswith("_test.go") and "go.mod" in files:
        return ["go", "test", "-v", "-count=1", "-vet=off", "./" + str(path.parent)]
    if path.suffix in {".js", ".mjs", ".cjs", ".ts", ".mts"} and re.search(r"[.](test|spec)[.]", test):
        tests = sorted({test} | {p for p in files if PurePosixPath(p).parent == path.parent
                                 and re.search(r"[.](test|spec)[.][cm]?[jt]s$", p)})
        return ["node", "--test", "--test-reporter=tap", "--test-isolation=none", *([test] if focused else tests)]
    raise Stop("unsupported_module")


def limits():
    resource.setrlimit(resource.RLIMIT_CPU, (50, 55))
    resource.setrlimit(resource.RLIMIT_FSIZE, (64_000_000, 64_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def isolated(files, argv, timeout=90):
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        raise Stop("isolation_unavailable")
    tool = shutil.which(argv[0], path="/opt/homebrew/bin:/usr/local/bin:/usr/bin")
    if not tool:
        raise Stop("tool_unavailable")
    binary = Path(tool).resolve()
    if argv[0] == sys.executable:
        app = Path(sys.prefix, "Resources/Python.app/Contents/MacOS/Python")
        if app.exists():
            binary = app.resolve()
    if not str(binary).startswith(("/usr/bin/", "/opt/homebrew/Cellar/", "/usr/local/Cellar/",
                                   "/Library/Frameworks/Python.framework/")):
        raise Stop("untrusted_runtime")
    with TemporaryDirectory() as folder:
        base = Path(folder).resolve()
        work = base / "src"
        tmp = base / "tmp"
        tmp.mkdir()
        work.mkdir()
        for name, content in files.items():
            if not path_ok(name):
                raise Stop("unsafe_path")
            dst = work / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(content)
        env = dict(PATH="/usr/bin:/bin", HOME=str(tmp), TMPDIR=str(tmp), LANG="en_US.UTF-8", OPENSSL_CONF="/dev/null",
                   GOPROXY="off", GOSUMDB="off", GOTOOLCHAIN="local", GOENV="off", CGO_ENABLED="0",
                   GOCACHE=str(tmp / "cache"), GOMAXPROCS="2", GOWORK="off")
        profile = """
(version 1)
(deny default)
(allow sysctl-read)
(allow file-map-executable (subpath "/usr/lib") (subpath "/System") (subpath "/opt/homebrew/Cellar")
 (subpath "/usr/local/Cellar") (subpath "/Library/Frameworks/Python.framework") (subpath (param "TMP")))
(allow file-read-metadata)
(allow file-read* (literal "/") (subpath "/usr/lib") (subpath "/usr/share") (subpath "/System")
 (subpath "/opt/homebrew/Cellar") (subpath "/opt/homebrew/opt") (subpath "/usr/local/Cellar")
 (subpath "/private/var/db/dyld") (subpath "/AppleInternal") (subpath "/System/Volumes/Preboot/Cryptexes")
 (subpath "/Library/Frameworks/Python.framework") (subpath "/private/var/db/timezone")
 (literal "/dev/random") (literal "/dev/urandom") (literal "/dev/null")
 (subpath (param "ROOT")))
(allow file-write* (literal "/dev/null") (subpath (param "TMP")))
(allow process-exec (literal (param "BIN")))
"""
        if argv[0] == "go":
            profile += '(allow process-fork)(allow process-exec (subpath (param "GO")) (subpath (param "TMP")))'
        cmd = ["/usr/bin/sandbox-exec", "-D", "ROOT=" + str(base), "-D", "TMP=" + str(tmp),
               "-D", "BIN=" + str(binary), "-D", "GO=" + str(binary.parents[1] / "pkg/tool"),
               "-p", profile, str(binary), *argv[1:]]
        with (base / "result").open("w+b") as output:
            proc = subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.STDOUT, preexec_fn=limits,
                                    start_new_session=True)
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                raise Stop("check_timeout") from exc
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
            if output.tell() > 64000:
                raise Stop("check_output_limit")
            output.seek(0)
            return code, output.read(64_000).decode("utf-8", "replace")


def verify(files, edits, test, log, *, update=False):
    """A new regression must actually fail before the fix and run green afterwards."""
    cmd = plan(test, files)
    extension = PurePosixPath(test).suffix
    prior = test in files
    if prior and not update:
        raise Stop("test_already_exists")
    prod = set(edits) - {test}
    if any(p not in files or TEST.search(p) or not path_ok(p) or not SOURCE.fullmatch(p)
           or PurePosixPath(p).suffix != extension for p in prod):
        raise Stop("unexpected_edit")
    if test not in edits or not re.search(rb"\b(?:assert\w*|(?:t|b)[.](?:Error|Fatal)\w*)\b", edits[test]):
        raise Stop("missing_assertion")
    if len(edits) > 3 or not edits or any(len(b) > 60_000 or not b.strip() for b in edits.values()):
        raise Stop("patch_scope")

    focused = plan(test, files, focused=True)
    if extension == ".go":
        names = re.findall(rb"(?m)^func (Test[A-Z0-9_]\w*)\(", edits[test])
        if not names:
            raise Stop("no_go_test")
        focused[2:2] = ["-run", "^(" + "|".join(n.decode() for n in names) + ")$"]
    elif cmd[0] == "node" and not re.search(rb"\b(test|it)\s*\(", edits[test]):
        raise Stop("no_node_test")

    def check(which, tree, command, needs_failure=False):
        code, text = isolated(tree, command)
        log.append(dict(step=which, argv=command, exit=code))
        if needs_failure:
            failed = (re.search(r"FAIL: test_|AssertionError|ERR_ASSERTION|--- FAIL: Test", text)
                      and not re.search(r"SyntaxError|ModuleNotFoundError|ImportError|build failed", text))
            if code != 1 or not failed:
                raise Stop("regression_not_reproduced")
        elif (code or re.search(r"Ran 0 tests|\[no test files\]|(?:ℹ|#) pass 0\b", text)
              or (cmd[0] == "node" and not re.search(r"(?:ℹ|#) pass [1-9]", text))
              or (cmd[0] == "go" and "--- PASS: Test" not in text)
              or (extension == ".py" and not re.search(r"Ran [1-9]\d* tests?\b", text))):
            raise Stop(which + "_failed")
        return text

    if prod and not update:
        check("regression", {**files, test: edits[test]}, focused, True)
    check("focused", {**files, **edits}, focused)
    if cmd == focused:
        return
    check("patched", {**files, **edits}, cmd)
