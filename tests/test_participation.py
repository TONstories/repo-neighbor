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
    def event(self, **overrides):
        return {**dict(html_url=ISSUE + "#issuecomment-77", author_association="OWNER",
                       user=dict(login="person", type="User"), body="with ChatGPT Codex Connector",
                       performed_via_github_app=dict(id=1144995, name="ChatGPT Codex Connector",
                                                     slug="chatgpt-codex-connector", owner={"login": "openai"})),
                **overrides}

    def test_human_with_connector_badge_is_participation_not_merge(self):
        proof = p.app_proof(REPO, self.event())
        self.assertEqual((proof["agent"], proof["role"], proof["actor"], proof["accepted"]),
                         ("Codex", "comment", "person", False))
        self.assertIn("ChatGPT Codex Connector", p.describe([proof]))
        self.assertEqual(p.app_proof(REPO, self.event(html_url=ISSUE))["role"], "issue-author")
        self.assertEqual(p.app_proof(REPO, self.event(html_url=PR+"#issuecomment-55"))["role"], "comment")
        self.assertIsNotNone(p.app_proof(REPO, self.event(author_association="CONTRIBUTOR")))

    def test_ignore_text_lookalike_app_and_unaffiliated_comments(self):
        app = self.event()["performed_via_github_app"]
        for event in (self.event(performed_via_github_app=None), self.event(author_association="NONE"),
                      self.event(html_url=ISSUE.replace(REPO, "another/kit")),
                      self.event(performed_via_github_app=dict(app, id=9)),
                      self.event(performed_via_github_app=dict(app, owner={"login": "another"})),
                      self.event(performed_via_github_app=dict(app, slug="other"))):
            self.assertIsNone(p.app_proof(REPO, event))

    def test_connector_merge_promoted_without_counting_codex_twice(self):
        pr = self.event(html_url=PR, pull_request={"merged_at": NOW.isoformat()})
        proofs = p.include_activity(REPO, [p.app_proof(REPO, self.event())], [pr, self.event()])
        self.assertEqual(len(proofs), 1)
        self.assertTrue(proofs[0]["accepted"])
        self.assertEqual(proofs[0]["url"], PR)

    def test_project_accepts_comment_alone_only_with_both_other_gates(self):
        finder.app_activity.cache_clear()
        self.addCleanup(finder.app_activity.cache_clear)
        meta = dict(META, participation=[], check_app=True, agent_sample_limited=False)
        with patch("finder.rest_page", side_effect=[[], [self.event()]]) as rest, \
                patch("finder.recent_approval", return_value=None) as approval:
            self.assertIsNone(finder.project_approval(REPO, meta, NOW))
            approval.return_value = APPROVAL
            self.assertIsNone(finder.project_approval(REPO, dict(meta, stargazerCount=99), NOW))
            rest.assert_not_called()
            self.assertEqual(finder.project_approval(REPO, meta, NOW), APPROVAL)
            self.assertEqual(meta["participation"][0]["role"], "comment")
            self.assertEqual(rest.call_count, 2)

    def test_direct_badge_lookup_binds_public_repo_and_comment_to_url(self):
        import json
        event = self.event()
        with patch("finder.subprocess.check_output", side_effect=['{"visibility":"public"}', json.dumps(event)]):
            self.assertIsNone(finder.verify_activity(PR + "#issuecomment-77"))
        with patch("finder.subprocess.check_output", return_value='{"visibility":"private"}') as call:
            with self.assertRaises(ValueError):
                finder.verify_activity(event["html_url"])
            call.assert_called_once()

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
