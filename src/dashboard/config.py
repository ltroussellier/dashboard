"""Load dashboard configuration from YAML."""

from pathlib import Path

import yaml


def load_config(path: Path) -> list[dict]:
    """Load sections with repos from config.yaml.

    Returns a list of dicts: [{"name": "Software", "repos": ["owner/repo", ...]}, ...]
    """
    data = yaml.safe_load(path.read_text())
    return data["sections"]
