"""Optional exact-name matches on public Trendshift pages. No API token or sign-in."""
from functools import lru_cache
from html.parser import HTMLParser
from http.client import HTTPException
import re
import subprocess
from urllib.request import HTTPRedirectHandler, Request, build_opener

SITE = "https://trendshift.io"
LISTS = ("/", "/weekly", "/monthly", "/yearly")
SLUG = r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}"
PROFILE = re.compile(r"/repositories/[1-9][0-9]{0,11}")


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.link = self.canonical = self.title = ""
        self.in_title = False
        self.links = {}
        self.github = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        href = attrs.get("href") or ""
        if tag == "a":
            self.link = href[len(SITE):] if href.startswith(SITE + "/") else href
            if href.startswith("https://github.com/"):
                self.github.add(href[len("https://github.com/"):].rstrip("/").casefold())
        elif tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = href
        elif tag == "title":
            self.in_title = True

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if PROFILE.fullmatch(self.link) and re.fullmatch(SLUG, data.strip()):
            self.links[data.strip().casefold()] = SITE + self.link

    def handle_endtag(self, tag):
        if tag == "a":
            self.link = ""
        if tag == "title":
            self.in_title = False


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


@lru_cache(maxsize=64)
def read(path):
    if path not in LISTS and not PROFILE.fullmatch(path):
        raise ValueError("Unsupported Trendshift path")
    request = Request(SITE + path, headers={"User-Agent": "RepoNeighbor/1.0 (+https://github.com/TONstories/repo-neighbor)"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=8) as response:
            if response.status != 200 or response.headers.get_content_type() != "text/html":
                return None
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            return None
        doc = Page()
        doc.feed(raw.decode("utf-8"))
        doc.close()
        return doc
    except (OSError, HTTPException, ValueError):
        return None


@lru_cache(maxsize=1)
def listings():
    matches = {}
    for path in LISTS:
        page = read(path)
        if page:
            for repo, url in page.links.items():
                matches.setdefault(repo, {"url": url, "source": SITE + path})
    return matches


def lookup(repo, readme=""):
    name = repo.casefold()
    if name in listings():
        return listings()[name]
    # README badges are hints only. Require the same GitHub repository on the linked page.
    link = re.search(r"https://trendshift[.]io(/repositories/[1-9][0-9]{0,11})(?=[\s\"')?#>]|$)", readme)
    if link:
        page = read(link[1])
        if (page and page.canonical == link[0] and name in page.github
                and page.title.casefold().startswith(name + " ")):
            return {"url": link[0], "source": link[0]}
    return None


def seeds(graph):
    """Find additional projects with invitations. All selection rules still apply."""
    repos = list(listings())
    hits = []
    for offset in range(0, min(100, len(repos)), 20):
        fields = []
        for i, slug in enumerate(repos[offset:offset+20]):
            if not re.fullmatch(SLUG, slug):
                continue
            owner, name = slug.split("/")
            fields.append(f'r{i}:repository(owner:"{owner}",name:"{name}")' +
                          '{nameWithOwner stargazerCount isPrivate isArchived isFork '
                          'a:issues(first:1,states:OPEN,labels:["good first issue"]){totalCount} '
                          'b:issues(first:1,states:OPEN,labels:["help wanted"]){totalCount}}')
        if not fields:
            continue
        try:
            data = graph("{" + " ".join(fields) + "}")
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
            break
        for repo in data.values():
            if (not repo or any(repo[k] for k in ("isPrivate", "isArchived", "isFork"))
                    or repo["nameWithOwner"].casefold() not in repos or repo["stargazerCount"] < 100):
                continue
            count = repo["a"]["totalCount"] + repo["b"]["totalCount"]
            if count >= 2:
                hits.append((count, repo["nameWithOwner"]))
    return [name for _, name in sorted(hits, reverse=True)[:4]]
