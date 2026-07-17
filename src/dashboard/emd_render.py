"""Render the EMD Pipeline dashboard as static HTML."""

from datetime import datetime


def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


STATUS_COLORS = {
    "approved": "#3fb950",
    "changes_requested": "#f85149",
    "changes_made": "#d29922",
    "under_review": "#58a6ff",
    "open": "#8b949e",
    "not_started": "#30363d",
    "existing": "#3fb950",
}

STATUS_LABELS = {
    "approved": "Approved",
    "changes_requested": "Changes Requested",
    "changes_made": "Changes Made",
    "under_review": "Under Review",
    "open": "Open",
    "not_started": "Not Started",
    "existing": "In Repo",
}


def _find_issue(issues: list[dict], step_type: str, term_id: str | None = None) -> dict | None:
    """Find an issue matching a step type and optionally a term ID."""
    for issue in issues:
        if issue["step_type"] == step_type:
            if term_id and issue.get("term_id") == term_id:
                return issue
            if not term_id:
                return issue
    return None


def _find_issues_by_type(issues: list[dict], step_type: str) -> list[dict]:
    return [i for i in issues if i["step_type"] == step_type]


def _status_dot(status: str) -> str:
    color = STATUS_COLORS.get(status, "#30363d")
    label = STATUS_LABELS.get(status, status)
    return f'<span class="status-dot" style="background:{color}" title="{label}"></span>'


def _render_node(node_id: str, label: str, status: str, issue: dict | None = None, extra: str = "") -> str:
    color = STATUS_COLORS.get(status, "#30363d")
    status_label = STATUS_LABELS.get(status, status)
    border = f"border-left: 3px solid {color};"

    link = ""
    if issue:
        link = f' <a href="{issue["html_url"]}" class="issue-link">#{issue["number"]}</a>'

    return f"""<div class="pipeline-node" style="{border}">
        <div class="node-header">
            <span class="node-id">{_esc(node_id)}</span>{link}
            <span class="node-status" style="color:{color}">{status_label}</span>
        </div>
        <div class="node-label">{_esc(label)}</div>
        {extra}
    </div>"""


def _render_step_group(title: str, nodes_html: list[str], step_num: str) -> str:
    if not nodes_html:
        nodes_html = ['<div class="pipeline-node empty"><em>None defined yet</em></div>']
    return f"""<div class="step-group">
        <div class="step-header">
            <span class="step-num">{step_num}</span>
            <span class="step-title">{_esc(title)}</span>
        </div>
        <div class="step-nodes">
            {"".join(nodes_html)}
        </div>
    </div>"""


def _render_model(model: dict, issues: list[dict], existing_terms: dict) -> str:
    source_id = model["source_id"]
    model_status = model.get("status", "planned")

    if model_status == "planned" and not model.get("dynamic_components"):
        return f"""<div class="model-card planned">
            <h3>{_esc(source_id)} <span class="model-status planned">Planned</span></h3>
            <p class="note">{_esc(model.get("note", "No information yet"))}</p>
        </div>"""

    grids = model.get("grids", {})
    h_grids = grids.get("horizontal", {})
    v_grids = grids.get("vertical", {})
    dynamic = model.get("dynamic_components", [])
    prescribed = model.get("prescribed_components", [])

    # === Step 1: Grid Cells ===
    grid_cell_nodes = []
    all_subgrids = []
    for hgrid_id, hgrid in h_grids.items():
        for sg in hgrid.get("subgrids", []):
            all_subgrids.append((hgrid_id, sg))
            cvt = sg.get("cell_variable_type", "?")
            grid_type = sg.get("grid_type", "?")
            existing_gc = sg.get("existing_grid_cell")

            if existing_gc:
                # Check if it exists in repo
                if existing_gc in existing_terms.get("horizontal_grid_cell", []):
                    status = "existing"
                    issue = _find_issue(issues, "horizontal_grid_cell", existing_gc)
                else:
                    issue = _find_issue(issues, "horizontal_grid_cell", existing_gc)
                    status = issue["status"] if issue else "not_started"
                label = f"{grid_type} ({cvt})"
                node_id = existing_gc
            else:
                # No existing grid cell known yet — check issues
                label = f"{grid_type} ({cvt})"
                res_x = sg.get("x_resolution", "")
                res_y = sg.get("y_resolution", "")
                if res_x and res_y:
                    label += f" {res_x}x{res_y}°"
                n_cells = sg.get("n_cells", "")
                if n_cells:
                    label += f" {n_cells} cells"
                # Try to find matching issue
                issue = None
                status = "not_started"
                node_id = f"{hgrid_id}/{cvt}"

            grid_cell_nodes.append(_render_node(node_id, label, status, issue))

    step1 = _render_step_group("Horizontal Grid Cells", grid_cell_nodes, "1")

    # === Step 2a: Horizontal Computational Grids ===
    hgrid_nodes = []
    hcomp_issues = _find_issues_by_type(issues, "horizontal_computational_grid")
    for hgrid_id, hgrid in h_grids.items():
        arrangement = hgrid.get("arrangement", "?")
        subgrid_count = len(hgrid.get("subgrids", []))
        label = f"{arrangement} ({subgrid_count} subgrids)"

        # Check existing
        existing_hgrids = existing_terms.get("horizontal_computational_grid", [])
        # Issues for h_grids reference grid cells in title
        issue = None
        for hi in hcomp_issues:
            # Match by grid cell references in title
            for sg in hgrid.get("subgrids", []):
                gc = sg.get("existing_grid_cell", "")
                if gc and gc in hi.get("title", ""):
                    issue = hi
                    break
            if issue:
                break

        if issue:
            status = issue["status"]
        else:
            status = "not_started"

        hgrid_nodes.append(_render_node(hgrid_id, label, status, issue))

    step2a = _render_step_group("Horizontal Computational Grids", hgrid_nodes, "2a")

    # === Step 2b: Vertical Computational Grids ===
    vgrid_nodes = []
    vcomp_issues = _find_issues_by_type(issues, "vertical_computational_grid")
    existing_vgrids = existing_terms.get("vertical_computational_grid", [])
    for vgrid_id, vgrid in v_grids.items():
        coord = vgrid.get("coordinate", "?")
        n_levels = vgrid.get("n_levels", "?")
        note = vgrid.get("note", "")
        label = f"{coord} ({n_levels} levels)"
        if note:
            label += f" — {note}"

        issue = None
        for vi in vcomp_issues:
            if coord in vi.get("title", ""):
                issue = vi
                break

        status = issue["status"] if issue else "not_started"
        vgrid_nodes.append(_render_node(vgrid_id, label, status, issue))

    step2b = _render_step_group("Vertical Computational Grids", vgrid_nodes, "2b")

    # === Step 3: Model Components + Component Configs ===
    comp_nodes = []
    existing_components = existing_terms.get("model_component", [])
    existing_configs = existing_terms.get("component_config", [])
    comp_issues = _find_issues_by_type(issues, "model_component")
    link_issues = _find_issues_by_type(issues, "link_existing_component") + _find_issues_by_type(issues, "component_config")

    for comp in dynamic:
        comp_type = comp["component"]
        comp_name = comp.get("name", comp_type)
        comp_family = comp.get("family", "")
        h_grid = comp.get("h_grid", "?")
        v_grid = comp.get("v_grid", "?")
        embedded = comp.get("embedded_in", "")

        # Check if model_component exists
        # Component names are slugified in the repo
        comp_slug = comp_name.lower().replace(" ", "-")
        comp_exists = any(comp_slug in t.lower() or comp_family.lower() in t.lower() for t in existing_components) if comp_family else False

        # Check if component_config exists
        config_pattern = f"{comp_type}_"
        config_exists = any(config_pattern in t for t in existing_configs)

        # Find relevant issues
        comp_issue = None
        for ci in comp_issues:
            if comp_name.lower() in ci.get("title", "").lower() or comp_family.lower() in ci.get("title", "").lower():
                comp_issue = ci
                break

        config_issue = None
        for li in link_issues:
            if comp_type in li.get("title", "").lower():
                config_issue = li
                break

        # Determine overall status
        if config_exists:
            status = "existing"
        elif config_issue:
            status = config_issue["status"]
        elif comp_exists or comp_issue:
            status = "under_review"  # component exists but not linked yet
        else:
            status = "not_started"

        embed_note = f' <span class="embed">(embedded in {embedded})</span>' if embedded else ""
        label = f"{comp_type}: {comp_name}"
        extra = f'<div class="node-detail">Grid: {_esc(h_grid)} + {_esc(v_grid)}{embed_note}</div>'

        comp_nodes.append(_render_node(
            f"{comp_type}",
            label,
            status,
            config_issue or comp_issue,
            extra,
        ))

    # Prescribed components (just info, no action needed)
    for pc in prescribed:
        comp_nodes.append(f"""<div class="pipeline-node prescribed">
            <div class="node-header">
                <span class="node-id">{_esc(pc)}</span>
                <span class="node-status" style="color:#484f58">Prescribed</span>
            </div>
        </div>""")

    step3 = _render_step_group("Model Components + Config", comp_nodes, "3")

    # === Step 4: Model ===
    existing_models = existing_terms.get("model", [])
    model_slug = source_id.lower()
    model_issues = _find_issues_by_type(issues, "model")
    model_issue = None
    for mi in model_issues:
        if source_id.lower() in mi.get("title", "").lower():
            model_issue = mi
            break

    if model_slug in [m.lower() for m in existing_models]:
        model_reg_status = "existing"
    elif model_issue:
        model_reg_status = model_issue["status"]
    else:
        model_reg_status = "not_started"

    step4 = _render_step_group(
        "Model Registration",
        [_render_node(source_id, f"{source_id} (family: {model.get('family', '?')})", model_reg_status, model_issue)],
        "4",
    )

    # Model status badge
    status_class = model_status
    status_text = {"in_progress": "In Progress", "planned": "Planned", "done": "Done"}.get(model_status, model_status)

    note_html = ""
    if model.get("note"):
        note_html = f'<p class="note">{_esc(model["note"])}</p>'

    return f"""<div class="model-card {status_class}">
    <h3>{_esc(source_id)} <span class="model-status {status_class}">{status_text}</span></h3>
    {note_html}
    <div class="pipeline">
        {step1}
        <div class="connector">&#x25BC;</div>
        <div class="parallel-steps">
            {step2a}
            {step2b}
        </div>
        <div class="connector">&#x25BC;</div>
        {step3}
        <div class="connector">&#x25BC;</div>
        {step4}
    </div>
</div>"""


def _render_summary(issues: list[dict], existing_terms: dict) -> str:
    """Render a summary bar with counts."""
    total_issues = len(issues)
    approved = sum(1 for i in issues if i["status"] == "approved")
    under_review = sum(1 for i in issues if i["status"] in ("under_review", "changes_made"))
    changes_req = sum(1 for i in issues if i["status"] == "changes_requested")
    total_terms = sum(len(v) for v in existing_terms.values())

    return f"""<div class="summary-bar">
    <div class="summary-item">
        <span class="summary-num">{total_issues}</span>
        <span class="summary-label">Issues Created</span>
    </div>
    <div class="summary-item">
        <span class="summary-num" style="color:#3fb950">{approved}</span>
        <span class="summary-label">Approved</span>
    </div>
    <div class="summary-item">
        <span class="summary-num" style="color:#58a6ff">{under_review}</span>
        <span class="summary-label">Under Review</span>
    </div>
    <div class="summary-item">
        <span class="summary-num" style="color:#f85149">{changes_req}</span>
        <span class="summary-label">Changes Requested</span>
    </div>
    <div class="summary-item">
        <span class="summary-num" style="color:#8b949e">{total_terms}</span>
        <span class="summary-label">Terms in Repo</span>
    </div>
</div>"""


def render_emd_html(emd_data: dict, nav_html: str = "") -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    config = emd_data["config"]
    issues = emd_data["issues"]
    existing_terms = emd_data["existing_terms"]
    models = config.get("models", [])

    summary = _render_summary(issues, existing_terms)
    models_html = "\n".join(_render_model(m, issues, existing_terms) for m in models)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<base target="_blank">
<title>EMD Pipeline Dashboard</title>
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

header {{ text-align: center; margin-bottom: 24px; }}
header h1 {{ color: #58a6ff; font-size: 1.8em; }}
header .meta {{ color: #8b949e; font-size: 0.9em; margin-top: 5px; }}

/* Summary bar */
.summary-bar {{ display: flex; gap: 16px; justify-content: center; margin-bottom: 28px;
                padding: 16px; background: #161b22; border-radius: 8px; border: 1px solid #30363d; }}
.summary-item {{ text-align: center; }}
.summary-num {{ font-size: 1.5em; font-weight: 700; display: block; }}
.summary-label {{ font-size: 0.75em; color: #8b949e; }}

/* Model cards */
.model-card {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px;
               padding: 20px; margin-bottom: 24px; }}
.model-card h3 {{ font-size: 1.2em; margin-bottom: 12px; color: #e6edf3; }}
.model-status {{ font-size: 0.7em; padding: 2px 8px; border-radius: 4px; font-weight: 500;
                 vertical-align: middle; }}
.model-status.in_progress {{ background: #1f6feb33; color: #58a6ff; }}
.model-status.planned {{ background: #30363d; color: #8b949e; }}
.model-status.done {{ background: #23863633; color: #3fb950; }}
.note {{ color: #8b949e; font-size: 0.85em; margin-bottom: 12px; font-style: italic; }}

/* Pipeline */
.pipeline {{ margin-top: 12px; }}
.connector {{ text-align: center; color: #30363d; font-size: 1.2em; margin: 6px 0; }}
.parallel-steps {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}

/* Step groups */
.step-group {{ background: #0d1117; border: 1px solid #21262d; border-radius: 6px;
               padding: 12px; margin-bottom: 4px; }}
.step-header {{ display: flex; align-items: center; gap: 8px; margin-bottom: 8px;
                border-bottom: 1px solid #21262d; padding-bottom: 6px; }}
.step-num {{ background: #30363d; color: #c9d1d9; border-radius: 50%; width: 24px; height: 24px;
             display: flex; align-items: center; justify-content: center; font-size: 0.75em;
             font-weight: 700; flex-shrink: 0; }}
.step-title {{ font-size: 0.85em; color: #8b949e; font-weight: 600; }}
.step-nodes {{ display: flex; flex-direction: column; gap: 6px; }}

/* Nodes */
.pipeline-node {{ background: #161b22; border: 1px solid #30363d; border-radius: 4px;
                  padding: 8px 10px; font-size: 0.8em; }}
.pipeline-node.empty {{ color: #484f58; text-align: center; border-style: dashed; }}
.pipeline-node.prescribed {{ opacity: 0.5; }}
.node-header {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; }}
.node-id {{ font-weight: 700; color: #e6edf3; font-family: monospace; font-size: 0.95em; }}
.node-status {{ font-size: 0.8em; font-weight: 500; }}
.node-label {{ color: #8b949e; font-size: 0.85em; margin-top: 2px; }}
.node-detail {{ color: #484f58; font-size: 0.8em; margin-top: 2px; }}
.issue-link {{ color: #58a6ff; text-decoration: none; font-size: 0.85em; }}
.issue-link:hover {{ text-decoration: underline; }}
.embed {{ color: #d29922; }}
.status-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; }}

/* Legend */
.legend {{ display: flex; gap: 16px; justify-content: center; margin-bottom: 20px;
           flex-wrap: wrap; }}
.legend-item {{ display: flex; align-items: center; gap: 4px; font-size: 0.75em; color: #8b949e; }}
.legend-color {{ width: 12px; height: 12px; border-radius: 2px; }}
</style>
</head>
<body>
{nav_html}
<header>
    <h1>EMD Pipeline Dashboard</h1>
    <p class="meta">Generated: {now} &mdash; Tracking {len(models)} models on
        <a href="https://github.com/{_esc(config['repo'])}" style="color:#58a6ff">{_esc(config['repo'])}</a></p>
</header>

<div class="legend">
    <div class="legend-item"><div class="legend-color" style="background:#3fb950"></div> Approved / In Repo</div>
    <div class="legend-item"><div class="legend-color" style="background:#58a6ff"></div> Under Review</div>
    <div class="legend-item"><div class="legend-color" style="background:#d29922"></div> Changes Made</div>
    <div class="legend-item"><div class="legend-color" style="background:#f85149"></div> Changes Requested</div>
    <div class="legend-item"><div class="legend-color" style="background:#30363d"></div> Not Started</div>
    <div class="legend-item"><div class="legend-color" style="background:#484f58"></div> Prescribed</div>
</div>

{summary}
{models_html}
</body>
</html>"""
