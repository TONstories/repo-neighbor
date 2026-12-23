import base64
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch

from test_campaign import ISSUE, META, NOW, PR, REPO
from checks import Stop, path_ok, verify
from quota import CREDIT
import forge
import neighbor
import workbench

BASE, HEAD = "a" * 40, "b" * 40
BRANCH = "repo-neighbor/issue-7"
LOGIN = "tester"
FORK = "tester/kit"
CFG = dict(login=LOGIN, account_digest=hashlib.sha256(b"personal").hexdigest(), publish=True)
EVIDENCE = dict(base=BASE, default="main", updated="now", participation=META["participation"])
TASK = dict(title="Fix wrong sum", kind="code", body="Correct add.py", url=ISSUE, guidance="Scope")
SOURCES = {"add.py": b"def add(a,b):return a-b\n"}
PROPOSAL = dict(summary="Fix integer addition", edits=[{"path": "add.py", "old": "a-b", "new": "a+b"}],
                test_path="test_add.py", test_source="import unittest,add\nclass T(unittest.TestCase):\n"
                " def test_sum(self):self.assertEqual(add.add(1,1),2)\n")


def reading(seconds=43200, spent=94, **override):
    now = int(NOW.timestamp())
    data = dict(accountId="personal", ordinaryUsageAllowed=True,
                rateLimits=dict(primary=dict(windowDurationMins=300, usedPercent=2, resetsAt=now+100),
                                secondary=dict(windowDurationMins=10080, usedPercent=spent, resetsAt=now+seconds)))
    return {**data, **override}


def pull():
    return dict(html_url=PR, state="open", user={"login": LOGIN}, body=ISSUE + "\n\n" + CREDIT,
                base={"ref": "main"}, head=dict(sha=HEAD, ref=BRANCH, repo={"full_name": FORK}), merged_at=None)


class Worker(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        neighbor.write(self.root/"ledger.json", {"jobs": []})

    def ledger(self):
        return json.loads((self.root / "ledger.json").read_text())

    def test_exact_boundary_and_account(self):
        for data, state in ((reading(), "ready"), (reading(43201), "early"), (reading(spent=95), "reserve"),
                            (reading(accountId="other"), "account_changed"), (reading(0), "unavailable"),
                            (reading(ordinaryUsageAllowed=False), "unavailable")):
            self.assertEqual(neighbor.activation(CFG, data, NOW.timestamp())[0], state)

    def test_auto_attempt_one_per_reset_even_when_no_work(self):
        with patch("neighbor.time.time", return_value=NOW.timestamp()), \
                patch("reset_window.limits", return_value=reading()), patch("forge.account"), \
                patch("neighbor.choose", side_effect=Stop("no_eligible_issue")) as choose:
            with self.assertRaisesRegex(Stop, "no_eligible_issue"):
                neighbor.run(self.root, CFG, "auto")
            with self.assertRaisesRegex(Stop, "already_attempted"):
                neighbor.run(self.root, CFG, "auto")
            choose.assert_called_once()

    def test_window_change_interrupts_work(self):
        with patch("neighbor.time.time", return_value=NOW.timestamp()), \
                patch("reset_window.limits", side_effect=[reading(), reading(seconds=750)]):
            s = neighbor.Session(self.root, CFG, True)
            with self.assertRaisesRegex(Stop, "window_changed"):
                s.guard()

    def test_no_shell_or_quota_on_manual_and_pause_lock(self):
        with patch("reset_window.limits") as meter, patch("forge.account"), patch("forge.follow", return_value=([], [])), \
                patch("neighbor.validate", return_value=(TASK, EVIDENCE)), patch("forge.publish") as send:
            self.assertEqual(neighbor.run(self.root, CFG, "preview", ISSUE)["issue"], ISSUE)
            (self.root/"PAUSE").touch()
            with self.assertRaisesRegex(Stop, "paused"):
                neighbor.run(self.root, CFG, "run", ISSUE)
            meter.assert_not_called()
            send.assert_not_called()
        with neighbor.locked(self.root), self.assertRaisesRegex(Stop, "already_running"), neighbor.locked(self.root):
            self.fail()

    def test_private_adapter_and_usage(self):
        path = self.root / "provider.py"
        path.write_text("fixture")
        path.chmod(0o600)
        s = neighbor.Session(self.root, dict(CFG, provider_sha256=hashlib.sha256(path.read_bytes()).hexdigest()), False)
        receipt = dict(source="local", tokens=100, paid=False, weekly=False)
        with patch("workbench.scan"), patch("neighbor.subprocess.run") as proc:
            for change in [dict(source="subscription"), dict(weekly=True), dict(paid=True), dict(tokens=0), dict(tokens=True)]:
                proc.return_value = Mock(returncode=0, stdout=json.dumps(dict(usage={**receipt, **change}, answer={})))
                with self.assertRaisesRegex(Stop, "unverified_usage"):
                    s.model("safe", {})
            path.chmod(0o644)
            with self.assertRaisesRegex(Stop, "unsafe_private_path"):
                s.model("safe", {})
            path.chmod(0o600)
            path.write_text("tampered")
            with self.assertRaisesRegex(Stop, "adapter_changed"):
                s.model("safe", {})

    def test_open_review_and_unknown_transport_block_discovery(self):
        with patch("finder.discover") as search, patch("forge.follow") as follow:
            follow.return_value = ([PR], [])
            with self.assertRaisesRegex(Stop, "awaiting_review"):
                neighbor.choose(LOGIN, {"jobs": []}, ISSUE)
            with self.assertRaisesRegex(Stop, "reconcile_before_writes"):
                neighbor.choose(LOGIN, {"jobs": [dict(pending="pr")]}, ISSUE)
            follow.return_value = ([PR], [({"issue": ISSUE}, ["Cover negative values"])])
            self.assertEqual(neighbor.choose(LOGIN, {"jobs": []})[0], ISSUE)
            search.assert_not_called()

    def test_independent_worker_excludes_shared_board(self):
        data = {"claims": [], "elections": {"2026-W48": {"selected": [REPO]}}}
        with patch("forge.api", return_value={"content": base64.b64encode(json.dumps(data).encode()).decode()}):
            with self.assertRaisesRegex(Stop, "volunteer_project"):
                forge.unreserved(REPO.upper())

    def test_only_maintainers_can_request_tests(self):
        issue = {"comments": {"nodes": [{"authorAssociation": "NONE", "body": "please add tests"}]}}
        self.assertFalse(neighbor.maintainer_requested_tests(issue))
        issue["comments"]["nodes"][0]["authorAssociation"] = "MEMBER"
        self.assertTrue(neighbor.maintainer_requested_tests(issue))
        self.assertTrue(neighbor.maintainer_requested_tests({"authorAssociation": "OWNER"}))

    def test_ci_failures_need_local_evidence_before_retry(self):
        row = dict(pr=PR, issue=ISSUE, head=HEAD, branch=BRANCH, test="test_kit.py")
        runs = {"total_count": 1, "check_runs": [dict(status="completed", conclusion="failure")]}
        with patch("forge.api", side_effect=[pull(), runs, []]):
            waiting, revisions = forge.follow(LOGIN, [row])
            self.assertEqual(waiting, [PR])
            self.assertTrue(revisions[0][0]["ci_fix"])
        with patch("checks.isolated", return_value=(0, "Ran 4 tests")):
            with self.assertRaisesRegex(Stop, "ci_not_reproduced"):
                neighbor.reproduced_failure(SOURCES, row["test"])
        with patch("checks.isolated", return_value=(1, "AssertionError")):
            self.assertIn("AssertionError", neighbor.reproduced_failure(SOURCES, row["test"]))

    def test_rejects_unsafe_edit_and_false_green(self):
        for invalid in ("../test_x.py", "/tmp/test_a.py", ".github/workflows/test_x.py", "b/.env", "test/--help"):
            self.assertFalse(path_ok(invalid))
        ctx = {"add.py": SOURCES["add.py"].decode()}
        for data in [dict(skip=True), dict(PROPOSAL, edits=[]), dict(PROPOSAL, test_path=".github/test_add.py"),
                     dict(PROPOSAL, test_source="import subprocess"), dict(PROPOSAL, summary="@anyone read this")]:
            with self.assertRaises(Stop):
                workbench.patch(data, ctx)
        edits, test, _ = workbench.patch(PROPOSAL, ctx)
        with patch("checks.isolated", return_value=(0, "Ran 1 test")):
            with self.assertRaisesRegex(Stop, "regression_not_reproduced"):
                verify(SOURCES, edits, test, [])
        with patch("checks.isolated", return_value=(0, "Ran 0 tests")):
            with self.assertRaisesRegex(Stop, "focused_failed"):
                verify(SOURCES, {test: edits[test]}, test, [])
        with self.assertRaises(Stop):
            workbench.scan("authorization: bearer example")

    def test_checked_patch_and_publication_readback(self):
        ref = None
        posted = []
        pr = pull()

        def transport(path, data=None, **kwargs):
            nonlocal ref
            if path == "user":
                return dict(login=LOGIN, type="User")
            if path == "repos/" + FORK:
                return dict(owner=dict(login=LOGIN), full_name=FORK, fork=True, private=False,
                            parent=dict(full_name=REPO), permissions=dict(push=True))
            if "/git/ref/" in path:
                return ref
            if "pulls?state" in path:
                return []
            if data:
                posted.append(path)
            if path.endswith("/git/refs"):
                ref = {"object": {"sha": data["sha"]}, "ref": data["ref"]}
                return {}
            if path == "graphql":
                self.assertEqual(data["variables"]["input"]["expectedHeadOid"], BASE)
                self.assertEqual(data["variables"]["input"]["branch"]["repositoryNameWithOwner"], FORK)
                ref["object"]["sha"] = HEAD
                return {"data": {"createCommitOnBranch": {"commit": {"oid": HEAD}}}}
            if path.endswith("/pulls"):
                pr["body"] = data["body"]
                return {"number": 8}
            if path.endswith("/pulls/8"):
                return pr
            self.fail(path)

        with ExitStack() as stack:
            stack.enter_context(patch("forge.api", side_effect=transport))
            stack.enter_context(patch("neighbor.validate", return_value=(TASK, EVIDENCE)))
            stack.enter_context(patch("checks.snapshot", return_value=SOURCES))
            stack.enter_context(patch("workbench.scan"))
            stack.enter_context(patch("checks.isolated", side_effect=[(1, "AssertionError"), (0, "Ran 1 test"), (0, "Ran 1 test")]))
            stack.enter_context(patch("neighbor.Session.model", side_effect=[PROPOSAL, {"approved": True}]))
            meter = stack.enter_context(patch("reset_window.limits"))
            result = neighbor.run(self.root, CFG, "run", ISSUE)
            meter.assert_not_called()
        self.assertEqual(result, {"status": "published", "pr": PR, "head": HEAD})
        self.assertIn(CREDIT, pr["body"])
        self.assertEqual(posted, ["repos/tester/kit/git/refs", "graphql", "repos/fixture/kit/pulls"])
        self.assertIsNone(self.ledger()["jobs"][0]["pending"])

    def test_write_timeout_persists_intent(self):
        row = dict(issue=ISSUE, branch=BRANCH, checks=[], summary="Test coverage", test="test_a.py", **EVIDENCE)
        with patch("forge.account"), patch("forge.fork_info", side_effect=Stop("write_unconfirmed")):
            with self.assertRaisesRegex(Stop, "write_unconfirmed"):
                forge.publish(row, LOGIN, {}, lambda: None, lambda: neighbor.write(self.root/"ledger.json", {"jobs": [row]}))
        self.assertEqual(self.ledger()["jobs"][0]["pending"], "fork")

    def test_follow_only_current_maintainer_opinion(self):
        row = dict(pr=PR, issue=ISSUE, head=HEAD, branch=BRANCH, test="test_kit.py")
        review = dict(user=dict(login="maint", type="User"), author_association="OWNER",
                      commit_id=HEAD, id=3, body="Edge case", state="CHANGES_REQUESTED")
        runs = {"total_count": 1, "check_runs": [dict(status="completed", conclusion="failure")]}
        with patch("forge.api", side_effect=[pull(), runs, [review], []]):
            self.assertEqual(forge.follow(LOGIN, [row]), ([PR], [(row, ["Edge case"])]))
        self.assertEqual(row["ci"], "failed")
        with patch("forge.api", side_effect=[pull(), runs, [review, dict(review, state="APPROVED")]]):
            self.assertEqual(forge.follow(LOGIN, [row]), ([PR], []))
        with patch("forge.api", return_value=dict(pull(), state="closed", merged_at="now")):
            self.assertEqual(forge.follow(LOGIN, [row]), ([], []))
            self.assertTrue(row["final"])

    def test_model_ranking_cannot_invent_or_bypass_proofs(self):
        items = [dict(title="Fix addition failure", participation=META["participation"]),
                 dict(title="Cover negative values", participation=META["participation"])]
        session = Mock(reset=None, config={"public_batch": True})
        ledger = {}

        def model(text, audit):
            audit.setdefault("usage", []).append({"source": "local"})
            return {} if not text.startswith("PUBLIC-BATCH") else {"1": "negative values", "3": "invented"}
        session.model.side_effect = model
        self.assertEqual(neighbor.prioritize(items, session, ledger), items[::-1])
        self.assertEqual(ledger["triage"]["verified"], ["1"])
        session.reset = 42
        session.model.reset_mock()
        self.assertEqual(neighbor.prioritize(items, session, ledger), items)
        session.model.assert_called_once()

    def test_manual_pair_checks_both_and_keeps_second_local(self):
        prior = dict(local_declined=True, issue=ISSUE.replace("/7", "/6"), folder="prior", **EVIDENCE)
        row = dict(issue=ISSUE, folder="new", **EVIDENCE)
        ledger = dict(jobs=[prior, row])
        for job in (prior, row):
            (self.root/job["folder"]).mkdir(mode=0o700)
        session = Mock(root=self.root, login=LOGIN)
        session.provider.return_value = ["adapter"]

        def model(text, job):
            self.assertTrue(text.startswith("PUBLIC-BATCH\n"))
            payload = json.loads(text.split("\n", 1)[1])
            self.assertEqual(len(payload["tasks"]), 2)
            job["usage"] = [dict(source="promo", receipt="fixture")]
            return {"0": PROPOSAL, "1": PROPOSAL}
        session.model.side_effect = model
        with patch("neighbor.validate", return_value=(dict(TASK, url=prior["issue"]), EVIDENCE)), \
                patch("checks.snapshot", return_value=SOURCES), patch("workbench.scan"), \
                patch("neighbor.check_proposal", return_value={"add.py": b"changed"}) as verify_pair, \
                patch("neighbor.subprocess.run") as settle:
            neighbor.paired_proposals(session, ledger, row, TASK, SOURCES, self.root/"new", lambda: None)
            self.assertEqual(verify_pair.call_count, 2)
            self.assertTrue(prior["ready_draft"])
            self.assertEqual(settle.call_args.args[0][-1], "used")
            self.assertTrue((self.root/"prior"/"proposal.json").is_file())
            self.assertNotIn("pr", prior)

    def test_single_decline_never_goes_to_cloud(self):
        row = dict(issue=ISSUE, **EVIDENCE)
        session = Mock()
        with self.assertRaisesRegex(Stop, "local_declined"):
            neighbor.paired_proposals(session, {"jobs": [row]}, row, TASK, SOURCES, self.root, lambda: None)
        session.model.assert_not_called()
