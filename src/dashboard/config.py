"""Load dashboard configuration from YAML."""

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv


def parse_repo_entry(entry: str) -> dict:
    """Parse a repo entry into a structured dict.

    Formats:
      - "owner/repo"                        -> GitHub (default)
      - "gitlab:host:group/subgroup/repo"   -> GitLab
    """
    if entry.startswith("gitlab:"):
        _, rest = entry.split(":", 1)
        host, path = rest.split(":", 1)
        return {"source": "gitlab", "host": host, "path": path, "key": entry}
    return {"source": "github", "path": entry, "key": entry}


def load_config(path: Path) -> list[dict]:
    """Load the full dashboard config.

    Returns list of dashboard dicts, each with at least 'id', 'label', 'type'.
    Repos dashboards also get parsed 'sections' and 'custom'.
    """
    load_dotenv(path.parent / ".env")

    data = yaml.safe_load(path.read_text())
    dashboards = data.get("dashboards", [])

    for db in dashboards:
        # Resolve env: references in URLs
        url = db.get("url", "")
        if url.startswith("env:"):
            db["url"] = os.environ.get(url[4:], "")

        if db["type"] == "repos":
            # Parse repo entries in sections
            for section in db.get("sections", []):
                section["repos"] = [parse_repo_entry(r) for r in section.get("repos", [])]

    return dashboards
