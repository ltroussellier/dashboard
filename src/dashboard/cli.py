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


@cli.command()
@click.option("--port", default=8050, help="Port to serve on.")
def serve(port):
    """Start a local server that refreshes data on each page load."""
    import http.server

    from dashboard.config import load_config, load_custom
    from dashboard.fetch import fetch_all
    from dashboard.html_render import generate_html

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/favicon.ico":
                click.echo("Refreshing dashboard...")
                sections = load_config(CONFIG_PATH)
                custom = load_custom(CUSTOM_PATH)
                all_repos = [repo for section in sections for repo in section["repos"]]
                repo_data = asyncio.run(fetch_all(all_repos, custom))
                html = generate_html(sections, repo_data)
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode())

        def log_message(self, format, *args):
            pass  # suppress default logging

    click.echo(f"Serving dashboard on http://localhost:{port}")
    click.echo("Each page load fetches fresh data. Ctrl+C to stop.")
    server = http.server.HTTPServer(("localhost", port), Handler)
    subprocess.Popen(
        ["firefox", f"http://localhost:{port}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        click.echo("\nStopped.")
