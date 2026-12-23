"""GitHub transport. Only a personal fork can receive commits. Never force-push."""
import base64
import json
import re
import subprocess

from checks import Stop
from finder import URL
from quota import CREDIT, has_credit


def api(path, data=None, *, missing=False):
    cmd = ["gh", "api", "--hostname", "github.com", path]
    if data is not None:
        cmd += ["--method", "POST", "--input", "-"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=45,
                            input=json.dumps(data) if data is not None else None)
    if result.returncode:
        if missing and data is None and "HTTP 404" in result.stderr:
            return None
        raise Stop("write_unconfirmed" if data is not None else "github_read_failed")
    return json.loads(result.stdout)


def account(login):
    actor = api("user")
    if actor.get("login") != login or actor.get("type") != "User":
        raise Stop("github_account_changed")


def unreserved(repo):
    """Keep the independent worker out of projects reserved for the volunteer board."""
    path = "repos/TONstories/repo-neighbor/contents/campaigns/"
    def read(name):
        doc = api(path + name + "?ref=main")
        return json.loads(base64.b64decode(doc["content"]))
    ledger = read("ledger.json")
    projects = {c["repo"].casefold() for c in ledger["claims"] if c["status"] in ("held", "open")}
    projects.update(c["repo"].casefold() for c in ledger.get("mobile", []))
    for week in sorted(ledger.get("elections", {}), reverse=True)[:2]:
        projects.update(r.casefold() for r in ledger["elections"][week].get("selected", []))
    if repo.casefold() in projects:
        raise Stop("volunteer_project")


def receipt(pr, issue, login, head=None):
    match = URL.fullmatch(issue)
    ref = URL.fullmatch(pr.get("html_url", ""))
    body = pr.get("body") or ""
    if (not match or match[2] != "issues" or not ref or ref[2] != "pull"
            or ref[1].casefold() != match[1].casefold() or pr["user"]["login"] != login
            or not has_credit(body) or not re.search(re.escape(issue) + r"(?![\w/])", body, re.I)
            or (head and pr["head"]["sha"] != head)):
        raise Stop("pr_identity_changed")
    return pr


def follow(login, rows):
    """Look at recorded contributions first. Never silently adopt a changed fork head."""
    waiting, revisions = [], []
    for row in rows:
        if not row.get("pr") or row.get("final"):
            continue
        found = URL.fullmatch(row["pr"])
        if not found or found[2] != "pull":
            raise Stop("invalid_record")
        path = f"repos/{found[1]}/pulls/{found[3]}"
        pr = receipt(api(path), row["issue"], login)
        state = "merged" if pr["merged_at"] else pr["state"]
        row["upstream"] = state
        if state != "open":
            row["final"] = True
            continue
        head = pr["head"]["sha"]
        row["observed_head"] = head
        waiting.append(row["pr"])
        checks = api(f"repos/{found[1]}/commits/{head}/check-runs?per_page=100")
        runs = checks["check_runs"]
        row["ci"] = ("unknown" if not runs or len(runs) < checks["total_count"] else
                     "failed" if any(c["conclusion"] in {"failure", "timed_out", "cancelled", "action_required"}
                                     for c in runs) else
                     "pending" if any(c["status"] != "completed" for c in runs) else
                     "passed" if all(c["conclusion"] == "success" for c in runs) else "unknown")
        row.pop("attention", None)
        if (head != row.get("head") or pr["head"]["ref"] != row.get("branch")
                or not row.get("test") or pr.get("draft")):
            row["attention"] = "independent_work_or_missing_record"
            continue
        reports = api(path + "/reviews?per_page=100")
        if len(reports) >= 100:
            row["attention"] = "review_history_partial"
            continue
        changes = {}
        for review in reports:
            user = review.get("user") or {}
            if (review.get("commit_id") == head and review["author_association"] in ("OWNER", "MEMBER", "COLLABORATOR")
                    and user.get("type") == "User" and user["login"] != login
                    and review["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")):
                changes[user["login"]] = review
        requests = [r for r in changes.values() if r["state"] == "CHANGES_REQUESTED"]
        if requests:
            feedback = [r.get("body") or "" for r in requests]
            comments = api(path + "/comments?per_page=100")
            if len(comments) >= 100:
                row["attention"] = "review_threads_partial"
                continue
            feedback.extend(c["body"] for c in comments if
                            c.get("pull_request_review_id") in {r["id"] for r in requests})
            if any(feedback):
                revisions.append((row, feedback))
        elif row["ci"] == "failed" and not changes:
            row["attention"] = "check_local_failure"
            revisions.append((dict(row, ci_fix=True), []))
    return waiting, revisions


def fork_info(repo, login):
    name = login + "/" + repo.split("/")[1]
    info = api("repos/" + name, missing=True)
    if info is None:
        account(login)
        api("repos/" + repo + "/forks", {"default_branch_only": True})
        info = api("repos/" + name)
    if (info["owner"]["login"] != login or info["full_name"] != name or not info["fork"] or info["private"]
            or info["parent"]["full_name"].casefold() != repo.casefold() or not info["permissions"]["push"]):
        raise Stop("fork_identity_mismatch")
    return name


def publish(row, login, edits, guard, save):
    """Write intent before transport. A lost reply blocks another submission for this issue."""
    match = URL.fullmatch(row["issue"])
    if not match or match[2] != "issues":
        raise Stop("invalid_issue")
    repo, number = match[1], match[3]
    branch = row["branch"]
    if branch != f"repo-neighbor/issue-{number}" or repo.split("/")[0].lower() == login.lower():
        raise Stop("unexpected_destination")
    update = bool(row.get("pr"))
    expected = row["head"] if update else row["base"]
    title = ("Address review" if update else "Add regression coverage" if len(edits) == 1
             else "Fix regression and add coverage") + f" for #{number}"
    steps = ", ".join(f"{check['step']} (exit {check['exit']})" for check in row["checks"])
    body = (f"Fixes {row['issue']}\n\n{row['summary']}\n\n"
            f"Checks on the affected module around " + chr(96) + row['test'] + chr(96)
            + f" - {steps}. Upstream CI is still required.\n\n{CREDIT}")
    if not has_credit(body):
        raise Stop("missing_credit")

    def writing(stage):
        guard()
        account(login)
        row["pending"] = stage
        save()

    writing("fork")
    fork = fork_info(repo, login)
    base = f"repos/{fork}"
    ref = base + "/git/ref/heads/" + branch
    remote = api(ref, missing=True)
    if update:
        found = URL.fullmatch(row["pr"])
        if not found or found[1].lower() != repo.lower() or found[2] != "pull":
            raise Stop("unexpected_pr")
        endpoint = f"repos/{repo}/pulls/{found[3]}"
        prior = receipt(api(endpoint), row["issue"], login, expected)
        if (prior["state"] != "open" or prior["head"]["repo"]["full_name"] != fork
                or prior["head"]["ref"] != branch or prior["base"]["ref"] != row["default"]):
            raise Stop("pr_target_changed")
    else:
        if remote or api(f"repos/{repo}/pulls?state=all&head={login}:{branch}"):
            raise Stop("branch_or_pr_exists")
        writing("branch")
        api(base + "/git/refs", {"ref": "refs/heads/" + branch, "sha": expected})
        remote = api(ref)
    if not remote or remote["object"]["sha"] != expected or remote["ref"] != "refs/heads/" + branch:
        raise Stop("fork_branch_changed")
    additions = [{"path": p, "contents": base64.b64encode(b).decode()} for p, b in sorted(edits.items())]
    mutation = """mutation($input:CreateCommitOnBranchInput!) {
        createCommitOnBranch(input:$input){commit{oid}}}"""
    payload = {"branch": {"repositoryNameWithOwner": fork, "branchName": branch},
               "expectedHeadOid": expected, "message": {"headline": title}, "fileChanges": {"additions": additions}}
    writing("commit")
    response = api("graphql", {"query": mutation, "variables": {"input": payload}})
    head = response["data"]["createCommitOnBranch"]["commit"]["oid"]
    if not re.fullmatch(r"[a-f0-9]{40}", head) or api(ref)["object"]["sha"] != head:
        raise Stop("commit_unconfirmed")
    row["head"] = head
    save()
    if not update:
        writing("pr")
        result = api(f"repos/{repo}/pulls", {"title": title, "body": body, "head": login + ":" + branch,
                                           "base": row["default"]})
        endpoint = f"repos/{repo}/pulls/{int(result['number'])}"
    current = receipt(api(endpoint), row["issue"], login, head)
    if (current["base"]["ref"] != row["default"] or current["head"]["ref"] != branch
            or current["head"]["repo"]["full_name"] != fork or (not update and current["body"] != body)):
        raise Stop("publication_readback_mismatch")
    row.update(pr=current["html_url"], pending=None, upstream=current["state"])
