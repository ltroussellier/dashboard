"""Dashboard CLI."""

import asyncio
import subprocess
from pathlib import Path

import click

ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_PATH = ROOT / "config.yaml"


def _build_dashboard(db: dict, dashboards: list[dict], mode: str = "static") -> str:
    """Build HTML for a single dashboard based on its type."""
    from dashboard.nav import nav_html

    nav = nav_html(dashboards, db["id"], mode)

    if db["type"] == "repos":
        return _build_repos(db, nav)
    elif db["type"] == "emd_pipeline":
        return _build_emd(db, nav)
    elif db["type"] == "todo":
        return _build_todo(nav)
    else:
        raise ValueError(f"Unknown dashboard type: {db['type']}")


def _build_repos(db: dict, nav: str) -> str:
    from dashboard.fetch import fetch_all
    from dashboard.html_render import generate_html

    sections = db.get("sections", [])
    custom = db.get("custom", {})
    all_repos = [repo for section in sections for repo in section["repos"]]
    click.echo(f"  [{db['label']}] {len(all_repos)} repositories")

    repo_data = asyncio.run(fetch_all(all_repos, custom))
    return generate_html(sections, repo_data, nav)


def _build_todo(nav: str) -> str:
    from dashboard.todo_render import render_todo_html

    return render_todo_html(nav)


def _build_emd(db: dict, nav: str) -> str:
    from dashboard.emd_fetch import fetch_emd_data, load_emd_config
    from dashboard.emd_render import render_emd_html

    config_file = db.get("config_file", "emd_pipeline.yaml")
    config_path = ROOT / config_file
    if not config_path.exists():
        click.echo(f"  [{db['label']}] config file not found: {config_file}")
        return f"<html><body><p>Missing config: {config_file}</p></body></html>"

    config = load_emd_config(config_path)
    click.echo(f"  [{db['label']}] tracking {len(config.get('models', []))} models")

    emd_data = asyncio.run(fetch_emd_data(config))
    return render_emd_html(emd_data, nav)


def _output_path(db: dict) -> Path:
    return ROOT / f"{db['id']}.html"


@click.group()
def cli():
    """Repository Dashboard."""


@cli.command()
def refresh():
    """Fetch data and regenerate all dashboards."""
    from dashboard.config import load_config

    dashboards = load_config(CONFIG_PATH)
    renderable = [db for db in dashboards if db["type"] != "external"]

    for db in renderable:
        html = _build_dashboard(db, dashboards)
        out = _output_path(db)
        out.write_text(html)
        click.echo(f"    -> {out}")


@cli.command()
def display():
    """Open the first dashboard in Firefox."""
    from dashboard.config import load_config

    dashboards = load_config(CONFIG_PATH)
    renderable = [db for db in dashboards if db["type"] != "external"]
    if not renderable:
        click.echo("No dashboards configured.")
        raise SystemExit(1)

    out = _output_path(renderable[0])
    if not out.exists():
        click.echo(f"No {out.name} found. Run 'dashboard refresh' first.")
        raise SystemExit(1)

    click.echo(f"Opening {out}")
    subprocess.Popen(
        ["firefox", str(out)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


@cli.command()
@click.option("--port", default=8050, help="Port to serve on.")
def serve(port):
    """Start a local server that refreshes data on each page load."""
    import http.server

    from dashboard.config import load_config

    dashboards = load_config(CONFIG_PATH)
    renderable = [db for db in dashboards if db["type"] != "external"]

    # Build route map: URL path -> dashboard
    routes = {}
    for i, db in enumerate(renderable):
        path = "/" if i == 0 else f"/{db['id']}"
        routes[path] = db

    import json

    todo_file = ROOT / "todo_data.json"

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/favicon.ico":
                self.send_response(404)
                self.end_headers()
                return

            if self.path == "/api/todo":
                data = "[]"
                if todo_file.exists():
                    data = todo_file.read_text()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(data.encode())
                return

            # Match route (strip query string)
            path = self.path.split("?")[0].rstrip("/") or "/"
            db = routes.get(path)
            if not db:
                db = renderable[0]  # fallback to first

            click.echo(f"Refreshing [{db['label']}]...")
            html = _build_dashboard(db, dashboards, mode="serve")

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode())

        def do_POST(self):
            if self.path == "/api/todo":
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                todo_file.write_text(body.decode())
                self.send_response(204)
                self.end_headers()
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, format, *args):
            pass

    route_list = ", ".join(f"{path} ({db['label']})" for path, db in routes.items())
    click.echo(f"Serving on http://localhost:{port}")
    click.echo(f"Routes: {route_list}")
    click.echo("Each page load fetches fresh data. Ctrl+C to stop.")

    server = http.server.HTTPServer(("localhost", port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        click.echo("\nStopped.")
