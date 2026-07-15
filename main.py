"""GitHub Repository Dashboard Generator.

Discovers GitHub repos from sibling directories and generates a static HTML
dashboard showing issues, PRs, CI status, commits, and releases for each.
"""

import asyncio
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import httpx

CONCURRENCY = 10


def get_gh_token() -> str | None:
    try:
        result = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def discover_repos() -> list[str]:
    sibling_dir = Path(__file__).resolve().parent.parent
    repos = []
    for d in sorted(sibling_dir.iterdir()):
        if not d.is_dir() or not (d / ".git").exists():
            continue
        try:
            result = subprocess.run(
                ["git", "-C", str(d), "remote", "get-url", "origin"],
                capture_output=True,
                text=True,
                check=True,
            )
            url = result.stdout.strip()
            match = re.search(r"github\.com[:/](.+?)(?:\.git)?$", url)
            if match:
                repos.append(match.group(1))
        except subprocess.CalledProcessError:
            continue
    return list(dict.fromkeys(repos))


async def fetch_repo_data(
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


def time_ago(iso_str: str) -> str:
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    diff = now - dt
    days = diff.days
    if days > 365:
        return f"{days // 365}y ago"
    if days > 30:
        return f"{days // 30}mo ago"
    if days > 0:
        return f"{days}d ago"
    hours = diff.seconds // 3600
    if hours > 0:
        return f"{hours}h ago"
    return f"{diff.seconds // 60}m ago"


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def render_widget(data: dict) -> str:
    repo = data["repo"]
    info = data["info"]

    if not info:
        return (
            f'<div class="widget error">'
            f'<h2><a href="https://github.com/{esc(repo)}">{esc(repo)}</a></h2>'
            f'<p class="error-msg">Failed to fetch data</p></div>'
        )

    issues = data["issues"]
    pulls = data["pulls"]
    pr_reviews = data["pr_reviews"]
    failed_runs = data["failed_runs"]
    commits = data["commits"]
    release = data["latest_release"]

    # Issues
    if issues:
        items = []
        for issue in issues[:5]:
            age = time_ago(issue["created_at"])
            labels = " ".join(
                f'<span class="label" style="background:#{l["color"]}">{esc(l["name"])}</span>'
                for l in issue.get("labels", [])
            )
            title = esc(issue["title"][:70])
            items.append(
                f'<li><a href="{issue["html_url"]}">#{issue["number"]}</a> '
                f"{title} <span class=\"age\">{age}</span> {labels}</li>"
            )
        more = f'<span class="more">+{len(issues) - 5} more</span>' if len(issues) > 5 else ""
        issues_html = f'<ul>{"".join(items)}</ul>{more}'
    else:
        issues_html = '<p class="none">No open issues</p>'

    # Pull Requests
    if pulls:
        items = []
        review_icons = {
            "approved": ("✓", "approved"),
            "changes_requested": ("✗", "changes_requested"),
            "reviewed": ("💬", "reviewed"),
            "pending": ("⏳", "pending"),
        }
        for pr in pulls[:5]:
            age = time_ago(pr["created_at"])
            review = pr_reviews.get(pr["number"], "pending")
            icon, cls = review_icons.get(review, ("⏳", "pending"))
            title = esc(pr["title"][:70])
            items.append(
                f'<li><a href="{pr["html_url"]}">#{pr["number"]}</a> '
                f'{title} <span class="age">{age}</span> '
                f'<span class="review-badge {cls}">{icon} {review}</span></li>'
            )
        more = f'<span class="more">+{len(pulls) - 5} more</span>' if len(pulls) > 5 else ""
        prs_html = f'<ul>{"".join(items)}</ul>{more}'
    else:
        prs_html = '<p class="none">No open PRs</p>'

    # CI/CD
    if failed_runs:
        items = []
        for run in failed_runs[:3]:
            name = esc(run["name"][:40])
            items.append(
                f'<li class="failed"><a href="{run["html_url"]}">{name}</a> '
                f'<span class="age">{time_ago(run["created_at"])}</span></li>'
            )
        ci_html = f'<ul>{"".join(items)}</ul>'
    else:
        ci_html = '<p class="none ok">CI OK</p>'

    # Commits
    if commits:
        items = []
        for c in commits[:3]:
            msg = esc(c["commit"]["message"].split("\n")[0][:55])
            age = time_ago(c["commit"]["committer"]["date"])
            author = esc(c["commit"]["author"]["name"])
            items.append(
                f'<li><code>{c["sha"][:7]}</code> {msg} '
                f'<span class="age">{age}</span> <span class="author">{author}</span></li>'
            )
        commits_html = f'<ul>{"".join(items)}</ul>'
    else:
        commits_html = '<p class="none">No commits</p>'

    # Release
    if release:
        tag = esc(release["tag_name"])
        release_html = (
            f'<span class="release-tag">{tag}</span> '
            f'<span class="age">{time_ago(release["published_at"])}</span>'
        )
    else:
        release_html = '<span class="none">No releases</span>'

    # Widget border color
    status = "has-failures" if failed_runs else ("has-prs" if pulls else "")
    org, name = repo.split("/", 1)

    return f"""<div class="widget {status}">
    <h2><a href="https://github.com/{esc(repo)}">{esc(name)}</a>
        <span class="org">{esc(org)}</span></h2>
    <div class="section">
        <h3>Issues <span class="count">{len(issues)}</span></h3>
        {issues_html}
    </div>
    <div class="section">
        <h3>Pull Requests <span class="count">{len(pulls)}</span></h3>
        {prs_html}
    </div>
    <div class="section">
        <h3>CI/CD</h3>
        {ci_html}
    </div>
    <div class="section">
        <h3>Latest Commits</h3>
        {commits_html}
    </div>
    <div class="section">
        <h3>Release</h3>
        {release_html}
    </div>
</div>"""


def generate_html(repo_data_list: list[dict]) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    widgets = [
        render_widget(d)
        for d in sorted(repo_data_list, key=lambda d: d["repo"].lower())
    ]

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>WCRP Repository Dashboard</title>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
       background: #0d1117; color: #c9d1d9; padding: 20px; }}
header {{ text-align: center; margin-bottom: 30px; }}
header h1 {{ color: #58a6ff; font-size: 1.8em; }}
header .meta {{ color: #8b949e; font-size: 0.9em; margin-top: 5px; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(440px, 1fr)); gap: 16px; }}
.widget {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 16px; }}
.widget.has-failures {{ border-left: 3px solid #f85149; }}
.widget.has-prs {{ border-left: 3px solid #d29922; }}
.widget.error {{ border-left: 3px solid #f85149; opacity: 0.6; }}
.widget h2 {{ font-size: 1.1em; margin-bottom: 12px; display: flex; align-items: center; gap: 8px; }}
.widget h2 a {{ color: #58a6ff; text-decoration: none; }}
.widget h2 a:hover {{ text-decoration: underline; }}
.widget h2 .org {{ color: #8b949e; font-size: 0.75em; font-weight: normal; }}
.section {{ margin-bottom: 10px; }}
.section h3 {{ font-size: 0.85em; color: #8b949e; margin-bottom: 4px;
              border-bottom: 1px solid #21262d; padding-bottom: 3px; }}
.section h3 .count {{ background: #30363d; color: #c9d1d9; border-radius: 10px;
                     padding: 1px 7px; font-size: 0.85em; }}
.section ul {{ list-style: none; }}
.section li {{ font-size: 0.8em; padding: 2px 0; line-height: 1.5; }}
.section li a {{ color: #58a6ff; text-decoration: none; }}
.section li a:hover {{ text-decoration: underline; }}
.section li.failed a {{ color: #f85149; }}
.age {{ color: #8b949e; font-size: 0.85em; }}
.author {{ color: #8b949e; font-size: 0.85em; }}
.none {{ font-size: 0.8em; color: #484f58; font-style: italic; }}
.none.ok {{ color: #3fb950; font-style: normal; }}
.more {{ color: #8b949e; font-size: 0.8em; }}
.error-msg {{ color: #f85149; }}
.label {{ font-size: 0.7em; padding: 1px 5px; border-radius: 3px; color: #fff; font-weight: 500; }}
.review-badge {{ font-size: 0.75em; padding: 1px 5px; border-radius: 3px; }}
.review-badge.approved {{ color: #3fb950; }}
.review-badge.changes_requested {{ color: #f85149; }}
.review-badge.reviewed {{ color: #d29922; }}
.review-badge.pending {{ color: #8b949e; }}
.release-tag {{ background: #238636; color: #fff; padding: 2px 8px; border-radius: 4px; font-size: 0.85em; }}
code {{ background: #21262d; padding: 1px 4px; border-radius: 3px; font-size: 0.9em; }}
</style>
</head>
<body>
<header>
    <h1>WCRP Repository Dashboard</h1>
    <p class="meta">Generated: {now} &mdash; {len(repo_data_list)} repositories</p>
</header>
<div class="grid">
{"".join(widgets)}
</div>
</body>
</html>"""


async def main():
    repos = discover_repos()
    print(f"Discovered {len(repos)} GitHub repositories")

    token = get_gh_token()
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
            *(fetch_repo_data(client, repo, sem) for repo in repos)
        )

    html = generate_html(list(results))
    out = Path(__file__).parent / "dashboard.html"
    out.write_text(html)
    print(f"Dashboard written to {out}")


if __name__ == "__main__":
    asyncio.run(main())
