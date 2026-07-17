"""Shared navigation bar for multi-dashboard."""


def nav_html(dashboards: list[dict], active_id: str, mode: str = "static") -> str:
    """Generate nav bar HTML from dashboard config.

    mode: "static" uses filenames, "serve" uses URL paths.
    """
    links = []
    for db in dashboards:
        if db["type"] == "external":
            links.append(
                f'<a href="{db["url"]}" target="_blank">{db["label"]} &#x2197;</a>'
            )
        else:
            if mode == "serve":
                href = f"/{db['id']}" if db["id"] != dashboards[0]["id"] else "/"
            else:
                href = f"{db['id']}.html"
            cls = ' class="active"' if db["id"] == active_id else ""
            links.append(f'<a href="{href}"{cls} target="_self">{db["label"]}</a>')
    return f'<nav class="nav">{"".join(links)}</nav>'
