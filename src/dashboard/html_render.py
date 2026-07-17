"""Generate the static HTML dashboard."""

from datetime import datetime, timezone


def _time_ago(iso_str: str) -> str:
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


def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _render_widget(data: dict) -> str:
    repo = data["repo"]
    info = data["info"]

    url = data.get("url", f"https://github.com/{repo}")

    if not info:
        return (
            f'<div class="widget error">'
            f'<h2><a href="{_esc(url)}">{_esc(repo)}</a></h2>'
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
            age = _time_ago(issue["created_at"])
            labels = " ".join(
                f'<span class="label" style="background:#{l["color"]}">{_esc(l["name"])}</span>'
                for l in issue.get("labels", [])
            )
            title = _esc(issue["title"][:70])
            items.append(
                f'<li><a href="{issue["html_url"]}">#{issue["number"]}</a> '
                f'{title} <span class="age">{age}</span> {labels}</li>'
            )
        more = (
            f'<span class="more">+{len(issues) - 5} more</span>'
            if len(issues) > 5
            else ""
        )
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
            age = _time_ago(pr["created_at"])
            review = pr_reviews.get(pr["number"], "pending")
            icon, cls = review_icons.get(review, ("⏳", "pending"))
            title = _esc(pr["title"][:70])
            draft_badge = '<span class="draft-badge">draft</span> ' if pr.get("draft") else ""
            items.append(
                f'<li><a href="{pr["html_url"]}">#{pr["number"]}</a> '
                f'{draft_badge}'
                f'{title} <span class="age">{age}</span> '
                f'<span class="review-badge {cls}">{icon} {review}</span></li>'
            )
        more = (
            f'<span class="more">+{len(pulls) - 5} more</span>'
            if len(pulls) > 5
            else ""
        )
        prs_html = f'<ul>{"".join(items)}</ul>{more}'
    else:
        prs_html = '<p class="none">No open PRs</p>'

    # CI/CD
    if failed_runs:
        items = []
        for run in failed_runs[:3]:
            name = _esc(run["name"][:40])
            items.append(
                f'<li class="failed"><a href="{run["html_url"]}">{name}</a> '
                f'<span class="age">{_time_ago(run["created_at"])}</span></li>'
            )
        ci_html = f'<ul>{"".join(items)}</ul>'
    else:
        ci_html = '<p class="none ok">CI OK</p>'

    # Commits
    if commits:
        items = []
        for c in commits[:3]:
            msg = _esc(c["commit"]["message"].split("\n")[0][:55])
            age = _time_ago(c["commit"]["committer"]["date"])
            author = _esc(c["commit"]["author"]["name"])
            items.append(
                f'<li><code>{c["sha"][:7]}</code> {msg} '
                f'<span class="age">{age}</span> <span class="author">{author}</span></li>'
            )
        commits_html = f'<ul>{"".join(items)}</ul>'
    else:
        commits_html = '<p class="none">No commits</p>'

    # Release
    releases_by_project = data.get("releases_by_project")
    if releases_by_project:
        items = []
        for project, rel in releases_by_project.items():
            tag = _esc(rel["version"])
            age = _time_ago(rel["published_at"])
            items.append(
                f'<li><a href="{rel["html_url"]}">{_esc(project)}</a> '
                f'<span class="release-tag">{tag}</span> '
                f'<span class="age">{age}</span></li>'
            )
        release_html = f'<ul>{"".join(items)}</ul>'
    elif release:
        tag = _esc(release["tag_name"])
        release_html = (
            f'<span class="release-tag">{tag}</span> '
            f'<span class="age">{_time_ago(release["published_at"])}</span>'
        )
    else:
        release_html = '<span class="none">No releases</span>'

    # Widget border color
    ready_prs = [pr for pr in pulls if not pr.get("draft")]
    status = "has-failures" if failed_runs else ("has-prs" if ready_prs else "")
    parts = repo.rsplit("/", 1)
    org = parts[0] if len(parts) > 1 else ""
    name = parts[-1]

    return f"""<div class="widget {status}">
    <h2><a href="{_esc(url)}">{_esc(name)}</a>
        <span class="org">{_esc(org)}</span></h2>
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
        <h3>{"Releases" if releases_by_project else "Release"}</h3>
        {release_html}
    </div>
</div>"""


def generate_html(sections: list[dict], repo_data: dict[str, dict], nav_html: str = "") -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    total = sum(len(s["repos"]) for s in sections)

    section_htmls = []
    for section in sections:
        widgets = []
        for repo in section["repos"]:
            key = repo["key"] if isinstance(repo, dict) else repo
            data = repo_data.get(key)
            if data:
                widgets.append(_render_widget(data))
            else:
                widgets.append(
                    f'<div class="widget error">'
                    f'<h2>{_esc(key)}</h2>'
                    f'<p class="error-msg">No data</p></div>'
                )

        section_htmls.append(
            f'<section>'
            f'<h2 class="section-title">{_esc(section["name"])}</h2>'
            f'<div class="grid">{"".join(widgets)}</div>'
            f'</section>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>WCRP Repository Dashboard</title>
<base target="_blank">
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
       background: #0d1117; color: #c9d1d9; padding: 20px; }}
/* Navigation */
.nav {{ display: flex; gap: 8px; margin-bottom: 24px; padding: 8px; background: #161b22;
        border-radius: 8px; border: 1px solid #30363d; }}
.nav a {{ color: #8b949e; text-decoration: none; padding: 8px 16px; border-radius: 6px;
          font-size: 0.9em; font-weight: 500; }}
.nav a:hover {{ color: #c9d1d9; background: #21262d; }}
.nav a.active {{ color: #58a6ff; background: #21262d; }}
header {{ text-align: center; margin-bottom: 30px; }}
header h1 {{ color: #58a6ff; font-size: 1.8em; }}
header .meta {{ color: #8b949e; font-size: 0.9em; margin-top: 5px; }}
section {{ margin-bottom: 32px; }}
.section-title {{ color: #e6edf3; font-size: 1.3em; margin-bottom: 14px;
                  padding-bottom: 6px; border-bottom: 2px solid #30363d; }}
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
.draft-badge {{ font-size: 0.7em; padding: 1px 5px; border-radius: 3px;
               background: #30363d; color: #8b949e; font-weight: 500; }}
.release-tag {{ background: #238636; color: #fff; padding: 2px 8px; border-radius: 4px; font-size: 0.85em; }}
code {{ background: #21262d; padding: 1px 4px; border-radius: 3px; font-size: 0.9em; }}
</style>
</head>
<body>
{nav_html}
<header>
    <h1>WCRP Repository Dashboard</h1>
    <p class="meta">Generated: {now} &mdash; {total} repositories</p>
</header>
{"".join(section_htmls)}
</body>
</html>"""
