"""Bounded public evidence. Match structured authors or app metadata, never prose."""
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
CONNECTOR = "ChatGPT Codex Connector"
ACTIVITY = re.compile(r"https://github\.com/([A-Za-z0-9_-][\w.-]*/[A-Za-z0-9_-][\w.-]*)/"
                      r"(issues|pull)/([1-9][0-9]*)(?:#issuecomment-([1-9][0-9]*))?", re.ASCII)
RULE = "Requires 100 GitHub stars, a verified PR approval in the last 72 hours and Codex or Claude Code authorship or participation."


def app_proof(repo, event):
    """The badge 'with ChatGPT Codex Connector' belongs to a human author's event."""
    app = event.get("performed_via_github_app") or {}
    user = event.get("user") or {}
    url = event.get("html_url") or ""
    match = ACTIVITY.fullmatch(url)
    if (not match or match[1].casefold() != repo.casefold() or user.get("type") != "User"
            or not user.get("login") or app.get("id") != 1144995 or app.get("slug") != "chatgpt-codex-connector"
            or ((app.get("owner") or {}).get("login") or "").casefold() != "openai"):
        return None
    pr = match[2] == "pull" and not match[4]
    association = event.get("author_association")
    if not pr and association not in {"OWNER", "MEMBER", "COLLABORATOR", "CONTRIBUTOR"}:
        return None
    accepted = bool(pr and (event.get("pull_request") or {}).get("merged_at"))
    return dict(agent="Codex", app=CONNECTOR, role="comment" if match[4] else "pr-author" if pr else "issue-author",
                actor=user["login"], association=association, url=url, accepted=accepted)


def include_activity(repo, proofs, events):
    best = {r["agent"]: r for r in proofs}
    for event in events:
        proof = app_proof(repo, event)
        if proof and ("Codex" not in best or (proof["accepted"] and not best["Codex"]["accepted"])):
            best["Codex"] = proof
    return list(best.values())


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


def preference(item):
    return -rank(item.get("participation", ())), -int(bool(item.get("trendshift")))


def priority(item):
    return (*preference(item), -item["score"], item["url"])


def describe(proofs):
    return " · ".join(f"{p.get('app', p['agent'])} ({p['role']}, {'accepted' if p['accepted'] else 'participant'}) {p['url']}"
                      for p in proofs)
