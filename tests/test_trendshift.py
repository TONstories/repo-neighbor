from unittest import TestCase
from unittest.mock import Mock, patch

from test_campaign import APPROVAL, META, NOW, REPO
import balance
import finder
import participation
import trendshift


class Trendshift(TestCase):
    def test_lists_are_exact_public_profile_links(self):
        page = trendshift.Page()
        page.feed('<a href="/repositories/123">Fixture/Kit<span>new</span></a>'
                  '<a href="https://fake.example/repositories/1">fake/repo</a>'
                  '<a href="/repositories/77">bad link</a>')
        self.assertEqual(page.links, {REPO: "https://trendshift.io/repositories/123"})
        with patch("trendshift.read", side_effect=[page, None, page, None]) as fetch:
            trendshift.listings.cache_clear()
            self.addCleanup(trendshift.listings.cache_clear)
            self.assertEqual(trendshift.lookup(REPO.upper())["source"], "https://trendshift.io/")
            self.assertIsNone(trendshift.lookup("someone/kit"))
            self.assertEqual(fetch.call_count, 4)

    def test_profile_verification_needs_canonical_title_and_link(self):
        url = "https://trendshift.io/repositories/99"
        badge = f"[badge]({url})"
        doc = trendshift.Page()
        doc.feed(f'<link rel="canonical" href="{url}"><title>Fixture/Kit | Trendshift</title>'
                 '<a href="https://github.com/fixture/kit">Source</a>')
        with patch("trendshift.listings", return_value={}), patch("trendshift.read", return_value=doc):
            self.assertEqual(trendshift.lookup(REPO, badge)["url"], url)
            self.assertIsNone(trendshift.lookup("other/project", badge))
            doc.canonical = url + "1"
            self.assertIsNone(trendshift.lookup(REPO, badge))
            self.assertIsNone(trendshift.lookup(REPO, "[badge](https://other.example/repositories/99)"))

    def test_missing_trendshift_never_blocks_or_grants_eligibility(self):
        with patch("finder.recent_approval", return_value=APPROVAL), patch("finder.contributor_page", return_value=[]), \
                patch("trendshift.lookup", return_value=None) as lookup:
            self.assertIsNone(finder.project_approval(REPO, dict(META, participation=[], trend_readme=""), NOW))
            self.assertIsNone(finder.project_approval(REPO, dict(META, stargazerCount=99, trend_readme=""), NOW))
            lookup.assert_not_called()
            self.assertEqual(finder.project_approval(REPO, dict(META, trend_readme=""), NOW), APPROVAL)
            lookup.assert_called_once()

    def test_tie_break_in_finder_and_board_preserves_ballot(self):
        plain = dict(score=100, url="a", repo="a", track="general", tasks=[{"score": 100}],
                     participation=META["participation"], participation_rank=3)
        listed = dict(plain, repo="b", url="b", trendshift={"url": "https://trendshift.io/repositories/1"}, score=10)
        self.assertLess(participation.priority(listed), participation.priority(plain))
        self.assertEqual(balance.allocate([plain, listed], [], 1, [])[0]["repo"], "b")
        self.assertEqual(balance.allocate_minutes([plain, listed], [], 1, {})[0][0]["repo"], "b")
        self.assertEqual(balance.allocate_minutes([plain, listed], ["a"], 1, {})[0][0]["repo"], "a")

    def test_seed_sample_checks_name_population_and_invitations(self):
        repo = dict(nameWithOwner=REPO, stargazerCount=100, isPrivate=False, isFork=False, isArchived=False,
                    a={"totalCount": 1}, b={"totalCount": 1})
        with patch("trendshift.listings", return_value={REPO: {}}):
            for data, accepted in [(repo, [REPO]), (dict(repo, isPrivate=True), []), (dict(repo, stargazerCount=5), []),
                                   (dict(repo, nameWithOwner="other/kit"), []), (dict(repo, b={"totalCount": 0}), [])]:
                self.assertEqual(trendshift.seeds(Mock(return_value={"r0": data})), accepted)
