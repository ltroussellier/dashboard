"""Load dashboard configuration from YAML."""

from pathlib import Path

import yaml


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
    """Load sections with repos from config.yaml.

    Returns a list of dicts with parsed repo entries:
    [{"name": "Software", "repos": [{"source": "github", "path": "owner/repo", "key": "..."}, ...]}, ...]
    """
    data = yaml.safe_load(path.read_text())
    sections = []
    for section in data["sections"]:
        sections.append({
            "name": section["name"],
            "repos": [parse_repo_entry(entry) for entry in section["repos"]],
        })
    return sections


def load_custom(path: Path) -> dict[str, dict]:
    """Load per-repo custom display config from custom.yaml.

    Returns {repo_key: {option: value, ...}}.
    """
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text())
    return data or {}
