"""GitHub Repository Dashboard Generator.

Reads repo list from config.yaml, fetches data from GitHub API,
and generates a static HTML dashboard grouped by section.
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml

from config import load_config
from fetch import fetch_all
from html_render import generate_html

CONFIG_PATH = Path(__file__).parent / "config.yaml"
OUTPUT_PATH = Path(__file__).parent / "dashboard.html"


async def main():
    sections = load_config(CONFIG_PATH)
    all_repos = [repo for section in sections for repo in section["repos"]]
    print(f"Tracking {len(all_repos)} repositories in {len(sections)} sections")

    repo_data = await fetch_all(all_repos)

    html = generate_html(sections, repo_data)
    OUTPUT_PATH.write_text(html)
    print(f"Dashboard written to {OUTPUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
