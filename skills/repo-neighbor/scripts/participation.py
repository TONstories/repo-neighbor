"""Bounded public evidence. Names, PR prose, reviews and issue comments are not authorship."""
import re

# GitHub resolves Co-authored-by trailers into Commit.authors. Do not log raw addresses.
AUTHORS = "url authors(first:10){nodes{name email user{login}} pageInfo{hasNextPage}}"
HISTORY = """
defaultBranchRef{name target{... on Commit{oid history(first:60){
    nodes{AUTHORS} pageInfo{hasNextPage}}}}}
agentPRs:pullRequests(first:24,states:[OPEN,MERGED],orderBy:{field:UPDATED_AT,direction:DESC}){
    nodes{url merged author{login} commits(last:3){nodes{commit{AUTHORS}} pageInfo{hasPreviousPage}}}
    pageInfo{hasNextPage}}
""".replace("AUTHORS", AUTHORS)
BOTS = {
    "chatgpt-codex-connector[bot]": "Codex", "openai-codex[bot]": "Codex",
    "claude[bot]": "Claude Code", "claude-code[bot]": "Claude Code",
}
RULE = "Requires 100 GitHub stars, a verified PR approval in the last 72 hours and Codex or Claude Code authorship or participation."


def identity(actor):
    login = ((actor.get("user") or {}).get("login") or actor.get("login") or "").casefold()
    if login in BOTS:
        return BOTS[login]
    name = " ".join((actor.get("name") or "").lower().split())
    email = (actor.get("email") or "").lower()
    if (email in {"codex@openai.com", "noreply@openai.com", "codex@users.noreply.github.com"}
            and re.fullmatch(r"(?:openai )?codex(?: gpt[- .\w]+)?", name)):
        return "Codex"
    if (email in {"noreply@anthropic.com", "claude@anthropic.com"}
            and re.fullmatch(r"claude(?: code)?(?: (?:opus|sonnet|haiku)[- .\w]*)?", name)):
        return "Claude Code"


def evidence(data, contributors=()):
    best = {}
    limited = False
    base = "https://github.com/" + data["nameWithOwner"]

    def accept(who, role, url, landed):
        if not who or not url or not url.casefold().startswith(base.casefold() + "/"):
            return
        if who not in best or (landed and not best[who]["accepted"]):
            best[who] = dict(agent=who, role=role, url=url, accepted=landed)

    def commits(page, landed):
        nonlocal limited
        limited |= any((page.get("pageInfo") or {}).values())
        for row in page.get("nodes") or []:
            commit = row.get("commit", row)
            authors = commit.get("authors") or {}
            limited |= bool(authors.get("pageInfo", {}).get("hasNextPage"))
            for index, actor in enumerate(authors.get("nodes") or []):
                accept(identity(actor), "co-author" if index else "author", commit.get("url"), landed)

    head = (data.get("defaultBranchRef") or {}).get("target") or {}
    commits(head.get("history") or {}, True)
    pulls = data.get("agentPRs") or {}
    limited |= bool(pulls.get("pageInfo", {}).get("hasNextPage"))
    for pr in pulls.get("nodes") or []:
        merged = pr.get("merged") is True
        accept(identity(pr.get("author") or {}), "pr-author", pr.get("url"), merged)
        commits(pr.get("commits") or {}, merged)
    for user in contributors:
        if user.get("type") == "Bot" and user.get("contributions", 0) > 0:
            accept(identity(user), "contributor", base + "/graphs/contributors", False)
    return list(best.values()), limited


def rank(proofs):
    return (2 if any(p["accepted"] for p in proofs) else 0) + len({p["agent"] for p in proofs})


def priority(item):
    return (-rank(item.get("participation", ())), -item["score"], item["url"])


def describe(proofs):
    return " · ".join(f"{p['agent']} ({p['role']}, {'accepted' if p['accepted'] else 'participant'}) {p['url']}"
                      for p in proofs)
