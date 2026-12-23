from copy import deepcopy
from datetime import timedelta
from unittest import TestCase
from unittest.mock import patch

from test_campaign import APPROVAL, ISSUE, META, NOW, PR, REPO, run
import finder
import participation as p
import pilot


def commit(*actors):
    return {"url": PR.split("/pull/")[0] + "/commit/" + "a"*40, "authors": {"nodes": list(actors)}}


CODEX = {"name": "Codex GPT-6.2 Astra", "email": "noreply@openai.com"}
CLAUDE = {"name": "Claude Opus 5.5", "email": "noreply@anthropic.com"}


class Signals(TestCase):
    def test_no_match_by_name_or_prose_or_fake_address(self):
        for actor in ({"name": "Claude"}, dict(CODEX, email="someone@example.org"),
                      dict(CLAUDE, name="Developer"), {"login": "codex"}, {"name": "Claude Code helper"}):
            self.assertIsNone(p.identity(actor))
        meta = dict(nameWithOwner=REPO, description="Co-authored-by: Claude Code", agentPRs={"nodes": [
            {"url": PR, "body": "generated with Codex", "author": {"login": "alice"}}]})
        self.assertEqual(p.evidence(meta), ([], False))

    def test_history_coauthor_and_pending_pr_with_truncation(self):
        historic = {"nodes": [commit({}, CODEX)], "pageInfo": {"hasNextPage": True}}
        pr = {"url": PR, "merged": False, "commits": {"nodes": [{"commit": commit(CLAUDE)}]}}
        data = dict(nameWithOwner=REPO, defaultBranchRef={"target": {"history": historic}},
                    agentPRs={"nodes": [pr]})
        proofs, limited = p.evidence(data)
        self.assertTrue(limited)
        self.assertEqual([(r["agent"], r["role"], r["accepted"]) for r in proofs],
                         [("Codex", "co-author", True), ("Claude Code", "author", False)])
        self.assertNotIn("@", str(proofs))
        self.assertEqual(p.rank(proofs), 4)
        same = dict(score=5, url=ISSUE)
        self.assertLess(p.priority(dict(same, participation=proofs)),
                        p.priority(dict(same, participation=proofs[1:], score=1000)))

    def test_merge_overrides_earlier_unmerged_and_deduplicates(self):
        pr = {"url": PR, "merged": False, "author": {"login": "claude[bot]"}}
        data = dict(nameWithOwner=REPO, agentPRs={"nodes": [pr, dict(pr, merged=True)]})
        self.assertEqual(p.evidence(data)[0], [dict(agent="Claude Code", url=PR, role="pr-author", accepted=True)])
        self.assertEqual(p.identity({"name": "Codex", "email": "codex@users.noreply.github.com"}), "Codex")

    def test_contributor_must_be_a_real_bot_and_approval_required(self):
        bot = {"login": "chatgpt-codex-connector[bot]", "type": "Bot", "contributions": 1}
        with patch("finder.recent_approval", return_value=APPROVAL) as approval, \
                patch("finder.contributor_page") as page:
            meta = dict(META, participation=[])
            for invalid in ([], [dict(bot, type="User")], [dict(bot, contributions=0)]):
                page.return_value = invalid
                self.assertIsNone(finder.project_approval(REPO, meta, NOW))
            page.return_value = [bot]
            self.assertEqual(finder.project_approval(REPO, meta, NOW), APPROVAL)
            self.assertEqual(meta["participation"][0]["role"], "contributor")
            approval.return_value = None
            self.assertIsNone(finder.project_approval(REPO, meta, NOW))
            self.assertIsNone(finder.project_approval(REPO, dict(meta, stargazerCount=99), NOW))

    def test_claim_state_frozen_and_recovers_without_duplicate(self):
        ledger = {"claims": [dict(status="held", bridge="7")], "receipts": {}}
        original = deepcopy(ledger)
        with patch("run.desk_command", side_effect=OSError()) as bridge, patch("run.refresh_claims") as refresh:
            self.assertFalse(run.sync_claims(ledger, "fixture", NOW))
            refresh.assert_not_called()
            bridge.assert_called_once_with("fixture", op="release", id="0")
            self.assertTrue(ledger["desk_unavailable"])
            self.assertEqual(ledger["claims"], original["claims"])
            self.assertFalse(run.sync_claims(ledger, None, NOW))
            bridge.side_effect = None
            bridge.return_value = True
            self.assertTrue(run.sync_claims(ledger, "fixture", NOW))
            refresh.assert_called_once()
            self.assertEqual(ledger, original)


class Pilot(TestCase):
    def setUp(self):
        self.rows = [dict(repo=repo, reviewer="maintainer", scope="one test",
                          quote="Happy to try the pilot.", evidence=f"https://github.com/{repo}/issues/7#issuecomment-10")
                     for repo in (REPO, "second/repo")]
        self.entry = dict(id="s1", pilot_repo=REPO, volunteer="sender", issue=ISSUE,
                          started_at=NOW.isoformat(), outcome="submitted", pr=PR)
        self.pulls = [dict(url=PR, author="sender", state="merged", merged_at=NOW.isoformat())]

    def comment(self, url):
        return dict(html_url=url, created_at=(NOW-timedelta(days=1)).isoformat(),
                    user=dict(login="maintainer", type="User"), author_association="OWNER",
                    body="Yes. Happy to try the pilot.")

    def test_only_explicit_sessions_during_two_project_pilot(self):
        out = pilot.coordinated(self.rows, [self.entry, {"id": "independent"}], self.pulls, self.comment, NOW)
        self.assertTrue(out["ready"])
        self.assertFalse(out["reached"])
        self.assertEqual(out["totals"], {"started": 1, "finished": 1, "merged": 1, "submitted": 1})
        self.assertEqual(pilot.coordinated(self.rows[:1], [], [], self.comment, NOW)["needed"], 1)
        self.assertEqual(pilot.milestones(self.pulls * 2)["merges_needed"], 5)

    def test_reject_missing_or_mismatched_partners_and_backdated_sessions(self):
        for partners, entries in (
            (self.rows[:1], [self.entry]), (self.rows[:1] * 2, []), (self.rows, [self.entry] * 11),
            ([dict(self.rows[0], reviewer="another")], []), ([dict(self.rows[0], quote="Not in the comment")], []),
            (self.rows, [dict(self.entry, volunteer="other")]), (self.rows, [dict(self.entry, pilot_repo="second/repo")]),
            (self.rows, [dict(self.entry, started_at=(NOW-timedelta(days=2)).isoformat())]),
        ):
            with self.assertRaises(ValueError):
                pilot.coordinated(partners, entries, self.pulls, self.comment, NOW)
