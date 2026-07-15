"""Fetch repository data from the GitHub API."""

import asyncio
import subprocess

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


async def _fetch_repo(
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

    # /issues includes PRs, filter them out
    actual_issues = []
    if issues:
        actual_issues = [i for i in issues if "pull_request" not in i]

    # Review status per open PR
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

    failed_runs = []
    if runs and isinstance(runs, dict):
        for run in runs.get("workflow_runs", []):
            if run.get("conclusion") == "failure":
                failed_runs.append(run)

    return {
        "repo": repo,
        "info": info,
        "issues": actual_issues,
        "pulls": pulls or [],
        "pr_reviews": pr_reviews,
        "failed_runs": failed_runs,
        "commits": commits or [],
        "latest_release": releases[0] if releases else None,
    }


async def fetch_all(repos: list[str]) -> dict[str, dict]:
    """Fetch data for all repos. Returns {repo_slug: data}."""
    token = _get_gh_token()
    if token:
        print("Authenticated via gh CLI")
    else:
        print("Warning: no GitHub token. Rate limits will be very low (60/h).")
        print("  Run 'gh auth login' for better results.")

    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    sem = asyncio.Semaphore(CONCURRENCY)
    async with httpx.AsyncClient(headers=headers, timeout=30.0) as client:
        results = await asyncio.gather(
            *(_fetch_repo(client, repo, sem) for repo in repos)
        )

    return {r["repo"]: r for r in results}
