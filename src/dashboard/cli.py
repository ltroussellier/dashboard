"""Dashboard CLI."""

import asyncio
import subprocess
import webbrowser
from pathlib import Path

import click

ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_PATH = ROOT / "config.yaml"
CUSTOM_PATH = ROOT / "custom.yaml"
OUTPUT_PATH = ROOT / "dashboard.html"


@click.group()
def cli():
    """WCRP Repository Dashboard."""


@cli.command()
def refresh():
    """Fetch data from GitHub and regenerate the dashboard."""
    from dashboard.config import load_config, load_custom
    from dashboard.fetch import fetch_all
    from dashboard.html_render import generate_html

    sections = load_config(CONFIG_PATH)
    custom = load_custom(CUSTOM_PATH)
    all_repos = [repo for section in sections for repo in section["repos"]]
    click.echo(f"Tracking {len(all_repos)} repositories in {len(sections)} sections")
    gl_count = sum(1 for r in all_repos if r["source"] == "gitlab")
    if gl_count:
        click.echo(f"  ({gl_count} GitLab, {len(all_repos) - gl_count} GitHub)")

    repo_data = asyncio.run(fetch_all(all_repos, custom))

    html = generate_html(sections, repo_data)
    OUTPUT_PATH.write_text(html)
    click.echo(f"Dashboard written to {OUTPUT_PATH}")


@cli.command()
def display():
    """Open the dashboard in Firefox."""
    if not OUTPUT_PATH.exists():
        click.echo("No dashboard.html found. Run 'dashboard refresh' first.")
        raise SystemExit(1)
    click.echo(f"Opening {OUTPUT_PATH}")
    subprocess.Popen(["firefox", str(OUTPUT_PATH)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
