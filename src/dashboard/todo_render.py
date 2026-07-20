"""Render the TODO List dashboard – a fully client-side widget board."""


def render_todo_html(nav: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>TODO List</title>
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
header {{ text-align: center; margin-bottom: 30px; }}
header h1 {{ color: #58a6ff; font-size: 1.8em; }}
header .meta {{ color: #8b949e; font-size: 0.9em; margin-top: 5px; }}
/* Grid */
.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 16px;
         margin-top: 20px; }}
/* Widget */
.widget {{ background: #161b22; border: 1px solid #30363d; border-left: 3px solid #30363d;
           border-radius: 8px; padding: 16px; position: relative; transition: border-color 0.2s; }}
.widget.priority-low {{ border-left-color: #3fb950; }}
.widget.priority-medium {{ border-left-color: #d29922; }}
.widget.priority-high {{ border-left-color: #f85149; }}
.priority-handle {{ position: absolute; left: 0; top: 0; bottom: 0; width: 12px; cursor: pointer;
                    border-radius: 8px 0 0 8px; }}
.priority-handle:hover {{ background: rgba(255,255,255,0.05); }}
.widget[draggable="true"] {{ cursor: grab; }}
.widget[draggable="true"]:active {{ cursor: grabbing; }}
.widget.dragging {{ opacity: 0.3; }}
.widget.drag-over {{ border-top: 2px solid #58a6ff; margin-top: -2px; }}
.widget .done-btn {{ position: absolute; top: 10px; right: 10px; background: none; border: 1px solid #30363d;
                     color: #8b949e; border-radius: 6px; padding: 4px 10px; cursor: pointer;
                     font-size: 0.8em; transition: all 0.2s; }}
.widget .done-btn:hover {{ background: #238636; color: #fff; border-color: #238636; }}
/* Field */
.field {{ margin-bottom: 2px; line-height: 1.5; }}
.field-label {{ font-size: 0.85em; color: #8b949e; font-weight: 500; display: inline; }}
.field-value {{ font-size: 0.8em; color: #c9d1d9; display: inline; cursor: text;
               padding: 1px 4px; border-radius: 3px; border: 1px solid transparent;
               outline: none; white-space: pre-wrap; word-break: break-word;
               transition: all 0.15s; }}
.field-value.editing {{ background: #0d1117; border-color: #58a6ff; display: block;
                        margin-top: 2px; padding: 4px 6px; }}
.field-value:not(.editing):hover {{ color: #58a6ff; }}
.field-value.empty:not(.editing) {{ color: #484f58; font-style: italic; font-size: 0.8em; }}
.field-value a {{ color: #58a6ff; text-decoration: none; }}
.field-value a:hover {{ text-decoration: underline; }}
.field-value b {{ color: #e6edf3; }}
/* Add button */
.add-btn {{ background: #21262d; border: 2px dashed #30363d; border-radius: 8px; padding: 40px 16px;
            color: #8b949e; font-size: 1.2em; cursor: pointer; text-align: center;
            transition: all 0.2s; display: flex; align-items: center; justify-content: center; gap: 8px; }}
.add-btn:hover {{ border-color: #58a6ff; color: #58a6ff; background: #161b22; }}
/* Undo hint */
.hint {{ text-align: center; color: #484f58; font-size: 0.8em; margin-top: 24px; }}
kbd {{ background: #21262d; border: 1px solid #30363d; border-radius: 3px; padding: 1px 5px;
       font-size: 0.9em; font-family: inherit; }}
</style>
</head>
<body>
{nav}
<header>
    <h1>TODO List</h1>
    <p class="meta" id="count"></p>
</header>
<div class="grid" id="grid"></div>
<p class="hint"><kbd>Ctrl+Z</kbd> undo &middot; <kbd>Ctrl+R</kbd> redo</p>

<script>
const STORAGE_KEY = "dashboard_todo_items";
const FIELDS = [
    {{ key: "from",  label: "From?",  placeholder: "Origin of the task" }},
    {{ key: "why",   label: "Why?",   placeholder: "Rationale" }},
    {{ key: "what",  label: "What?",  placeholder: "The task to do" }},
    {{ key: "who",   label: "Who?",   placeholder: "People to contact" }},
];

const PRIORITIES = [null, "low", "medium", "high"];

/* ---- State ---- */
let items = [];
let undoStack = [];
let redoStack = [];
let dragFromIdx = null;

async function load() {{
    try {{
        const resp = await fetch("/api/todo");
        if (resp.ok) {{ items = await resp.json(); return; }}
    }} catch {{}}
    // fallback to localStorage (static mode)
    try {{ items = JSON.parse(localStorage.getItem(STORAGE_KEY)) || []; }}
    catch {{ items = []; }}
}}

function save() {{
    const data = JSON.stringify(items);
    localStorage.setItem(STORAGE_KEY, data);
    fetch("/api/todo", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: data,
    }}).catch(() => {{}});
}}

function linkify(html) {{
    // only linkify text outside of existing HTML tags
    return html.replace(/(https?:\\\\/\\\\/[^\\\\s<]+)/g, '<a href="$1" target="_blank">$1</a>');
}}

function sanitize(html) {{
    // strip everything except <b> and </b>
    return html.replace(/<\\\\/?(?!b>)[^>]+>/gi, "").trim();
}}

function snapshot() {{
    undoStack.push(JSON.stringify(items));
    redoStack = [];
}}

/* ---- Render ---- */
function render() {{
    const grid = document.getElementById("grid");
    grid.innerHTML = "";

    items.forEach((item, idx) => {{
        const w = document.createElement("div");
        w.className = "widget" + (item.priority ? " priority-" + item.priority : "");
        w.draggable = true;
        w.dataset.idx = idx;

        w.addEventListener("dragstart", (e) => {{
            dragFromIdx = idx;
            w.classList.add("dragging");
            e.dataTransfer.effectAllowed = "move";
        }});
        w.addEventListener("dragend", () => {{
            w.classList.remove("dragging");
            dragFromIdx = null;
            document.querySelectorAll(".drag-over").forEach(el => el.classList.remove("drag-over"));
        }});
        w.addEventListener("dragover", (e) => {{
            e.preventDefault();
            e.dataTransfer.dropEffect = "move";
            if (dragFromIdx !== null && dragFromIdx !== idx) {{
                document.querySelectorAll(".drag-over").forEach(el => el.classList.remove("drag-over"));
                w.classList.add("drag-over");
            }}
        }});
        w.addEventListener("dragleave", () => {{ w.classList.remove("drag-over"); }});
        w.addEventListener("drop", (e) => {{
            e.preventDefault();
            w.classList.remove("drag-over");
            if (dragFromIdx !== null && dragFromIdx !== idx) {{
                moveItem(dragFromIdx, idx);
            }}
            dragFromIdx = null;
        }});

        const handle = document.createElement("div");
        handle.className = "priority-handle";
        handle.title = "Click to cycle priority";
        handle.onclick = () => cyclePriority(idx);
        w.appendChild(handle);

        const doneBtn = document.createElement("button");
        doneBtn.className = "done-btn";
        doneBtn.textContent = "Done";
        doneBtn.onclick = () => removeItem(idx);
        w.appendChild(doneBtn);

        FIELDS.forEach(f => {{
            const field = document.createElement("div");
            field.className = "field";

            const lbl = document.createElement("span");
            lbl.className = "field-label";
            lbl.textContent = f.label + " ";

            const val = document.createElement("span");
            val.className = "field-value";
            val.contentEditable = false;
            const text = item[f.key] || "";
            if (text) {{
                val.innerHTML = linkify(text);
            }} else {{
                val.textContent = f.placeholder;
                val.classList.add("empty");
            }}

            function startEdit() {{
                if (val.classList.contains("editing")) return;
                snapshot();
                val.classList.add("editing");
                val.classList.remove("empty");
                val.contentEditable = true;
                // keep HTML so bold is preserved during editing
                val.innerHTML = item[f.key] || "";
                val.focus();
                // place cursor at end
                const range = document.createRange();
                range.selectNodeContents(val);
                range.collapse(false);
                const sel = window.getSelection();
                sel.removeAllRanges();
                sel.addRange(range);
            }}

            val.addEventListener("dblclick", (e) => {{
                e.preventDefault();
                startEdit();
            }});
            // also allow clicking empty/placeholder fields directly
            val.addEventListener("click", (e) => {{
                if (val.classList.contains("empty")) startEdit();
            }});

            val.addEventListener("blur", () => {{
                val.classList.remove("editing");
                val.contentEditable = false;
                const newVal = sanitize(val.innerHTML);
                if (items[idx][f.key] !== newVal) {{
                    items[idx][f.key] = newVal;
                    save();
                }} else {{
                    undoStack.pop();
                }}
                // restore display with linkified text
                if (newVal) {{
                    val.innerHTML = linkify(newVal);
                }} else {{
                    val.textContent = f.placeholder;
                    val.classList.add("empty");
                }}
            }});

            val.addEventListener("keydown", (e) => {{
                if (e.ctrlKey && e.key === "b") {{
                    e.preventDefault();
                    document.execCommand("bold");
                    return;
                }}
                if (e.key === "Enter" && !e.shiftKey) {{
                    e.preventDefault();
                    val.blur();
                }}
                if (e.key === "Tab") {{
                    e.preventDefault();
                    val.blur();
                    const allFields = w.querySelectorAll(".field-value");
                    const arr = Array.from(allFields);
                    const cur = arr.indexOf(val);
                    const next = e.shiftKey ? cur - 1 : cur + 1;
                    if (next >= 0 && next < arr.length) {{
                        arr[next].dispatchEvent(new MouseEvent("dblclick"));
                    }}
                }}
            }});

            field.appendChild(lbl);
            field.appendChild(val);
            w.appendChild(field);
        }});

        grid.appendChild(w);
    }});

    // Add button (always last)
    const addBtn = document.createElement("div");
    addBtn.className = "add-btn";
    addBtn.innerHTML = "+ Add task";
    addBtn.onclick = addItem;
    grid.appendChild(addBtn);

    updateCount();
}}

function updateCount() {{
    document.getElementById("count").textContent = items.length
        ? items.length + " task" + (items.length > 1 ? "s" : "")
        : "No tasks yet";
}}

/* ---- Actions ---- */
function addItem() {{
    snapshot();
    items.push({{ from: "", why: "", what: "", who: "" }});
    save();
    render();
    // Activate editing on the first field of the new widget
    const widgets = document.querySelectorAll(".widget");
    const last = widgets[widgets.length - 1];
    if (last) {{
        const firstField = last.querySelector(".field-value");
        if (firstField) firstField.dispatchEvent(new MouseEvent("dblclick"));
    }}
}}

function moveItem(fromIdx, toIdx) {{
    snapshot();
    const [moved] = items.splice(fromIdx, 1);
    items.splice(toIdx, 0, moved);
    save();
    render();
}}

function cyclePriority(idx) {{
    snapshot();
    const cur = items[idx].priority || null;
    const next = PRIORITIES[(PRIORITIES.indexOf(cur) + 1) % PRIORITIES.length];
    items[idx].priority = next;
    save();
    render();
}}

function removeItem(idx) {{
    snapshot();
    items.splice(idx, 1);
    save();
    render();
}}

function undo() {{
    if (!undoStack.length) return;
    redoStack.push(JSON.stringify(items));
    items = JSON.parse(undoStack.pop());
    save();
    render();
}}

function redo() {{
    if (!redoStack.length) return;
    undoStack.push(JSON.stringify(items));
    items = JSON.parse(redoStack.pop());
    save();
    render();
}}

/* ---- Keyboard shortcuts ---- */
document.addEventListener("keydown", (e) => {{
    if (e.ctrlKey && e.key === "z") {{
        e.preventDefault();
        undo();
    }}
    if (e.ctrlKey && e.key === "r") {{
        e.preventDefault();
        redo();
    }}
}});

/* ---- Init ---- */
load().then(render);
</script>
</body>
</html>"""
