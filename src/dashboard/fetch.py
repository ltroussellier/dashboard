"""Fetch repository data from GitHub and GitLab APIs."""

import asyncio
import os
import subprocess
from urllib.parse import quote as urlquote

import httpx

CONCURRENCY = 10


def _get_gh_token() -> str | None:
    try:
        result = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


# ---------------------------------------------------------------------------
# GitHub
# ---------------------------------------------------------------------------

async def _fetch_github(
    client: httpx.AsyncClient, repo: str, sem: asyncio.Semaphore
) -> dict:
    async def get(path: str, params: dict | None = None):
        async with sem:
            try:
                resp = await client.get(
                    f"https://api.github.com/repos/{repo}{path}", params=params
                )
                if resp.status_code == 200:
                    return resp.json()
            except httpx.HTTPError:
                pass
            return None

    info, issues, pulls, runs, commits, releases = await asyncio.gather(
        get(""),
        get("/issues", {"state": "open", "per_page": "100"}),
        get("/pulls", {"state": "open", "per_page": "100"}),
        get("/actions/runs", {"per_page": "5"}),
        get("/commits", {"per_page": "5"}),
        get("/releases", {"per_page": "1"}),
    )

    actual_issues = []
    if issues:
        actual_issues = [i for i in issues if "pull_request" not in i]

    pr_reviews = {}
    if pulls:
        review_results = await asyncio.gather(
            *(get(f"/pulls/{pr['number']}/reviews") for pr in pulls)
        )
        for pr, reviews in zip(pulls, review_results):
            if reviews:
                states = [r["state"] for r in reviews]
                if "APPROVED" in states:
                    pr_reviews[pr["number"]] = "approved"
                elif "CHANGES_REQUESTED" in states:
                    pr_reviews[pr["number"]] = "changes_requested"
                elif states:
                    pr_reviews[pr["number"]] = "reviewed"
                else:
                    pr_reviews[pr["number"]] = "pending"
            else:
                pr_reviews[pr["number"]] = "pending"

    # Only show failures more recent than the latest success
    failed_runs = []
    if runs and isinstance(runs, dict):
        for run in runs.get("workflow_runs", []):
            if run.get("conclusion") == "success":
                break
            if run.get("conclusion") == "failure":
                failed_runs.append(run)

    return {
        "repo": repo,
        "url": f"https://github.com/{repo}",
        "info": info,
        "issues": actual_issues,
        "pulls": pulls or [],
        "pr_reviews": pr_reviews,
        "failed_runs": failed_runs,
        "commits": commits or [],
        "latest_release": releases[0] if releases else None,
    }


# ---------------------------------------------------------------------------
# GitLab
# ---------------------------------------------------------------------------

async def _fetch_gitlab(
    client: httpx.AsyncClient, host: str, path: str, sem: asyncio.Semaphore
) -> dict:
    base = f"https://{host}/api/v4"
    encoded = urlquote(path, safe="")

    async def get(endpoint: str, params: dict | None = None):
        async with sem:
            try:
                resp = await client.get(f"{base}{endpoint}", params=params)
                if resp.status_code == 200:
                    return resp.json()
            except httpx.HTTPError:
                pass
            return None

    info, issues, mrs, pipelines, commits, releases = await asyncio.gather(
        get(f"/projects/{encoded}"),
        get(f"/projects/{encoded}/issues", {"state": "opened", "per_page": "100"}),
        get(f"/projects/{encoded}/merge_requests", {"state": "opened", "per_page": "100"}),
        get(f"/projects/{encoded}/pipelines", {"per_page": "5"}),
        get(f"/projects/{encoded}/repository/commits", {"per_page": "5"}),
        get(f"/projects/{encoded}/releases", {"per_page": "1"}),
    )

    # Normalize issues to GitHub-like format
    normalized_issues = []
    if issues:
        for issue in issues:
            normalized_issues.append({
                "number": issue["iid"],
                "title": issue["title"],
                "html_url": issue["web_url"],
                "created_at": issue["created_at"],
                "labels": [
                    {"name": label, "color": "8b949e"}
                    for label in issue.get("labels", [])
                ],
            })

    # Normalize MRs to GitHub PR-like format
    normalized_pulls = []
    mr_reviews = {}
    if mrs:
        for mr in mrs:
            normalized_pulls.append({
                "number": mr["iid"],
                "title": mr["title"],
                "html_url": mr["web_url"],
                "created_at": mr["created_at"],
                "draft": mr.get("draft", False) or mr.get("work_in_progress", False),
            })
            # Map GitLab approval status
            if mr.get("merge_status") == "can_be_merged" and mr.get("approved"):
                mr_reviews[mr["iid"]] = "approved"
            else:
                mr_reviews[mr["iid"]] = "pending"

    # Only show failures more recent than the latest success
    failed_runs = []
    if pipelines:
        for p in pipelines:
            if p.get("status") == "success":
                break
            if p.get("status") == "failed":
                failed_runs.append({
                    "name": f"Pipeline #{p['id']}",
                    "html_url": p["web_url"],
                    "created_at": p["created_at"],
                })

    # Normalize commits
    normalized_commits = []
    if commits:
        for c in commits:
            normalized_commits.append({
                "sha": c["id"],
                "commit": {
                    "message": c["message"],
                    "author": {"name": c["author_name"]},
                    "committer": {"date": c["committed_date"]},
                },
            })

    # Normalize release
    normalized_release = None
    if releases:
        r = releases[0]
        normalized_release = {
            "tag_name": r["tag_name"],
            "published_at": r.get("released_at") or r.get("created_at"),
        }

    web_url = f"https://{host}/{path}"
    name = path.rsplit("/", 1)[-1]

    return {
        "repo": path,
        "url": web_url,
        "info": {"name": name, "web_url": web_url} if info else None,
        "issues": normalized_issues,
        "pulls": normalized_pulls,
        "pr_reviews": mr_reviews,
        "failed_runs": failed_runs,
        "commits": normalized_commits,
        "latest_release": normalized_release,
    }


# ---------------------------------------------------------------------------
# Custom: releases_by_project
# ---------------------------------------------------------------------------

async def _fetch_all_releases_github(
    client: httpx.AsyncClient, repo: str, sem: asyncio.Semaphore
) -> list[dict]:
    """Fetch all releases (paginated) for a GitHub repo."""
    all_releases = []
    page = 1
    while True:
        async with sem:
            try:
                resp = await client.get(
                    f"https://api.github.com/repos/{repo}/releases",
                    params={"per_page": "100", "page": str(page)},
                )
                if resp.status_code != 200:
                    break
                batch = resp.json()
                if not batch:
                    break
                all_releases.extend(batch)
                page += 1
            except httpx.HTTPError:
                break
    return all_releases


def _group_releases_by_project(releases: list[dict]) -> dict[str, dict]:
    """Group releases by project prefix (part before first '.').

    Returns {project_name: latest_release} sorted by project name,
    skipping dev-latest tags.
    """
    latest = {}
    for r in releases:
        tag = r["tag_name"]
        if "dev-latest" in tag:
            continue
        dot = tag.find(".")
        if dot == -1:
            continue
        project = tag[:dot]
        version = tag[dot + 1 :]
        if project not in latest:
            latest[project] = {
                "tag_name": tag,
                "version": version,
                "project": project,
                "published_at": r.get("published_at") or r.get("created_at"),
                "html_url": r["html_url"],
            }
    return dict(sorted(latest.items()))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def fetch_all(
    repos: list[dict], custom: dict[str, dict] | None = None
) -> dict[str, dict]:
    """Fetch data for all repos. Returns {repo_key: data}."""
    custom = custom or {}
    gh_token = _get_gh_token()
    gl_token = os.environ.get("GITLAB_TOKEN")

    if gh_token:
        print("GitHub: authenticated via gh CLI")
    else:
        print("Warning: no GitHub token. Rate limits will be very low (60/h).")

    if gl_token:
        print("GitLab: authenticated via GITLAB_TOKEN")

    gh_headers = {"Accept": "application/vnd.github.v3+json"}
    if gh_token:
        gh_headers["Authorization"] = f"token {gh_token}"

    gl_headers = {}
    if gl_token:
        gl_headers["PRIVATE-TOKEN"] = gl_token

    sem = asyncio.Semaphore(CONCURRENCY)

    async with (
        httpx.AsyncClient(headers=gh_headers, timeout=30.0) as gh_client,
        httpx.AsyncClient(headers=gl_headers, timeout=30.0) as gl_client,
    ):
        tasks = []
        keys = []
        for repo in repos:
            keys.append(repo["key"])
            if repo["source"] == "gitlab":
                tasks.append(_fetch_gitlab(gl_client, repo["host"], repo["path"], sem))
            else:
                tasks.append(_fetch_github(gh_client, repo["path"], sem))

        results = await asyncio.gather(*tasks)
        data = {key: result for key, result in zip(keys, results)}

        # Custom fetches
        for key, opts in custom.items():
            if key not in data:
                continue
            if opts.get("releases_by_project"):
                releases = await _fetch_all_releases_github(gh_client, key, sem)
                data[key]["releases_by_project"] = _group_releases_by_project(releases)

    return data
