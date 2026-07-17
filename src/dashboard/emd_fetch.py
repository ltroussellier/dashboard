"""Fetch EMD pipeline data from GitHub API."""

import asyncio
import subprocess
from pathlib import Path

import httpx
import yaml

CONCURRENCY = 10


def _get_gh_token() -> str | None:
    try:
        result = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def load_emd_config(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


async def fetch_emd_data(config: dict) -> dict:
    """Fetch all EMD pipeline data: issues + existing terms on src-data."""
    repo = config["repo"]
    author = config["author"]
    data_branch = config.get("data_branch", "src-data")

    token = _get_gh_token()
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    sem = asyncio.Semaphore(CONCURRENCY)

    async def get(client, url, params=None):
        async with sem:
            try:
                resp = await client.get(url, params=params)
                if resp.status_code == 200:
                    return resp.json()
            except httpx.HTTPError:
                pass
            return None

    async with httpx.AsyncClient(headers=headers, timeout=30.0) as client:
        # Fetch all emd-submission issues by the author (open + closed)
        all_issues = []
        for state in ("open", "closed"):
            page = 1
            while True:
                data = await get(
                    client,
                    f"https://api.github.com/repos/{repo}/issues",
                    {
                        "creator": author,
                        "labels": "emd-submission",
                        "state": state,
                        "per_page": "100",
                        "page": str(page),
                    },
                )
                if not data:
                    break
                all_issues.extend(data)
                if len(data) < 100:
                    break
                page += 1

        # Fetch existing terms from src-data branch directories
        term_dirs = [
            "horizontal_grid_cell",
            "horizontal_computational_grid",
            "horizontal_subgrid",
            "vertical_computational_grid",
            "model_component",
            "model_family",
            "component_config",
            "model",
        ]
        existing_terms = {}
        term_results = await asyncio.gather(
            *(
                get(
                    client,
                    f"https://api.github.com/repos/{repo}/contents/{d}",
                    {"ref": data_branch},
                )
                for d in term_dirs
            )
        )
        for dirname, contents in zip(term_dirs, term_results):
            if contents:
                existing_terms[dirname] = [
                    f["name"].replace(".json", "")
                    for f in contents
                    if f["name"].endswith(".json") and not f["name"].startswith("_")
                ]
            else:
                existing_terms[dirname] = []

    # Classify issues by step type and status
    classified_issues = []
    step_labels = {
        "horizontal_grid_cell",
        "horizontal_computational_grid",
        "vertical_computational_grid",
        "model_component",
        "link_existing_component",
        "component_config",
        "model_family",
        "model",
    }

    for issue in all_issues:
        if "pull_request" in issue:
            continue
        labels = {l["name"] for l in issue.get("labels", [])}
        step_type = labels & step_labels
        if not step_type:
            continue

        # Determine status from labels
        if "approved" in labels:
            status = "approved"
        elif "changes-requested" in labels:
            status = "changes_requested"
        elif "changes-made" in labels:
            status = "changes_made"
        elif "Review" in labels or "needs-review" in labels:
            status = "under_review"
        else:
            status = "open"

        # Extract term ID from title (e.g., "| g186 | New Horizontal_grid_cell ...")
        title = issue["title"]
        term_id = None
        if "|" in title:
            parts = [p.strip() for p in title.split("|")]
            for p in parts:
                if p and not p.startswith("New") and not p.startswith("tempgrid"):
                    term_id = p
                    break

        classified_issues.append({
            "number": issue["number"],
            "title": title,
            "html_url": issue["html_url"],
            "state": issue["state"],
            "created_at": issue["created_at"],
            "step_type": sorted(step_type)[0],  # primary step type
            "status": status,
            "term_id": term_id,
            "labels": labels,
        })

    return {
        "issues": classified_issues,
        "existing_terms": existing_terms,
        "config": config,
    }
