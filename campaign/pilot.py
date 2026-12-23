"""Keep invited sessions and independent contributions in separate denominators."""
from collections import Counter
import json
import re
import subprocess

from community import BASE, SLUG, parse

COMMENT = re.compile(r"https://github\.com/([^/]+/[^/]+)/(?:issues|pull)/[1-9]\d*#issuecomment-([1-9]\d*)")
DEADLINE = "2027-05-26"


def read_comment(link):
    match = COMMENT.fullmatch(link)
    if not match or not SLUG.fullmatch(match[1]):
        raise ValueError("Expected a public project comment")
    row = json.loads(subprocess.check_output([
        "gh", "api", "--hostname", "github.com", f"repos/{match[1]}/issues/comments/{match[2]}"
    ], timeout=30))
    return {k: row[k] for k in ("html_url", "created_at", "body", "author_association", "user")}


def consent(entry, lookup, as_of):
    """The coordinator records explicit agreement and scope. Recheck the cited words and identity."""
    link = entry["evidence"]
    match = COMMENT.fullmatch(link)
    repo = entry["repo"].casefold()
    if (not match or not SLUG.fullmatch(repo) or match[1].casefold() != repo
            or repo == BASE.split("github.com/")[1].casefold() or not entry["scope"].strip()
            or not entry["reviewer"].strip() or len(entry["quote"].strip()) < 16):
        raise ValueError("Missing pilot scope, contact or public evidence")
    comment = lookup(link)
    when = parse(comment["created_at"])
    if (comment["html_url"] != link or comment["user"]["type"] != "User"
            or comment["user"]["login"].casefold() != entry["reviewer"].casefold()
            or comment["author_association"] not in {"OWNER", "MEMBER", "COLLABORATOR"}
            or when.tzinfo is None or (as_of and when > as_of)
            or entry["quote"] not in comment["body"]):
        raise ValueError("Pilot evidence does not match a maintainer's comment")
    return when


def coordinated(entries, sessions, pulls, lookup, as_of):
    enrolled = {}
    for entry in entries:
        repo = entry["repo"].casefold()
        if repo in enrolled:
            raise ValueError("Repeated pilot project")
        enrolled[repo] = consent(entry, lookup, as_of)
    if len(enrolled) > 2:
        raise ValueError("Start a separate pilot for a new cohort")
    ready = len(enrolled) == 2
    joined = [s for s in sessions if s.get("pilot_repo")]
    if len(joined) > 10 or (joined and not ready):
        raise ValueError("Pilot needs two partners and at most ten sessions before review")
    verified = {p["url"].casefold(): p for p in pulls}
    stats = {repo: Counter() for repo in enrolled}
    for s in joined:
        repo = s["pilot_repo"].casefold()
        if (repo not in enrolled or parse(s["started_at"]) < max(enrolled.values())
                or not re.fullmatch(r"[a-zA-Z0-9][\w-]{0,38}", s.get("volunteer", ""))
                or (s.get("issue") and not s["issue"].casefold().startswith(f"https://github.com/{repo}/issues/"))):
            raise ValueError("Session does not match the agreed pilot")
        row = stats[repo]
        row["started"] += 1
        if s.get("outcome"):
            row["finished"] += 1
        if s.get("pr"):
            pr = verified[s["pr"].casefold()]
            if pr["author"].casefold() != s["volunteer"].casefold():
                raise ValueError("Volunteer and PR author differ")
            row["submitted"] += 1
            row["merged"] += int(pr["state"] == "merged")
    goals = {"finished": 10, "submitted": 3, "merged": 1}
    counts = {key: sum(c[key] for c in stats.values()) for key in ("started", *goals)}
    return dict(ready=ready, partners=len(enrolled), needed=2-len(enrolled), projects=stats,
                totals=counts, goals=goals, review_due=counts["finished"] == 10,
                reached=ready and all(c["finished"] for c in stats.values())
                and all(counts[k] >= v for k, v in goals.items()))


def milestones(pulls):
    merged = {pr["url"].casefold(): pr for pr in pulls if pr["state"] == "merged" and
              not pr["url"].casefold().startswith(BASE.casefold() + "/")
              and parse(pr["merged_at"]).date().isoformat() <= DEADLINE}
    repos = {url.rsplit("/pull/", 1)[0] for url in merged}
    return dict(through=DEADLINE, merges=len(merged), projects=len(repos),
                merges_needed=max(0, 6-len(merged)), projects_needed=max(0, 3-len(repos)),
                reached=len(merged) >= 6 and len(repos) >= 3)
