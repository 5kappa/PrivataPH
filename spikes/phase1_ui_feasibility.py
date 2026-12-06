"""Phase 1 desktop UI feasibility probe for PrivataPH on Windows 11 x64.

Verifies that a minimal direct-HTML pywebview window (gui='edgechromium',
http_server=False, private_mode=True) launches using the installed Evergreen
WebView2 runtime, renders a synthetic automaton graph/trace with bundled local
Cytoscape.js, serves exactly one narrow allowlisted Python bridge method,
and cleans up its operation-owned temporary WebView2 profile on exit.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
from typing import Any

if sys.platform == "win32":
    import winreg
else:  # pragma: no cover - non-Windows fallback
    winreg = None

REPO_ROOT = Path(__file__).resolve().parent.parent
CYTOSCAPE_JS_PATH = REPO_ROOT / "assets" / "vendor" / "cytoscape" / "cytoscape.min.js"

_WEBVIEW2_CLIENT_GUID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
_WEBVIEW2_REGISTRY_LOCATIONS: tuple[tuple[str, int, str], ...] = (
    (
        "HKLM_WOW6432Node",
        winreg.HKEY_LOCAL_MACHINE if winreg is not None else 0,
        rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{_WEBVIEW2_CLIENT_GUID}",
    ),
    (
        "HKCU",
        winreg.HKEY_CURRENT_USER if winreg is not None else 0,
        rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{_WEBVIEW2_CLIENT_GUID}",
    ),
)

_SCRIPT_CLOSE_RE = re.compile(r"</(script)", re.IGNORECASE)


def detect_evergreen_webview2() -> dict[str, str] | None:
    """Detect installed Microsoft Edge WebView2 Evergreen Runtime via Registry."""
    if winreg is None:
        return None

    for hive_label, hive, subkey in _WEBVIEW2_REGISTRY_LOCATIONS:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                version, _ = winreg.QueryValueEx(key, "pv")
                version_str = str(version).strip()
                if not version_str:
                    continue
                try:
                    name, _ = winreg.QueryValueEx(key, "name")
                    name_str = str(name).strip()
                except OSError:
                    name_str = "Microsoft Edge WebView2 Runtime"
                return {
                    "version": version_str,
                    "name": name_str,
                    "hive": hive_label,
                }
        except OSError:
            continue
    return None


def _build_synthetic_demo_payload() -> dict[str, Any]:
    """Return bounded synthetic minimized-DFA graph and runtime trace data.

    Purely synthetic data for Phase 1 UI feasibility; not produced by a formal core.
    """
    nodes = [
        {
            "id": "q0",
            "label": "q0 (Start)",
            "role": "start",
            "is_start": True,
            "is_accepting": False,
            "accepting_tags": [],
        },
        {
            "id": "q1",
            "label": "q1 (D{3})",
            "role": "internal",
            "is_start": False,
            "is_accepting": False,
            "accepting_tags": [],
        },
        {
            "id": "q2",
            "label": "q2 (D{3}-)",
            "role": "internal",
            "is_start": False,
            "is_accepting": False,
            "accepting_tags": [],
        },
        {
            "id": "q3",
            "label": "q3 (D{3}-D{3})",
            "role": "internal",
            "is_start": False,
            "is_accepting": False,
            "accepting_tags": [],
        },
        {
            "id": "q4",
            "label": "q4 (D{3}-D{3}-)",
            "role": "internal",
            "is_start": False,
            "is_accepting": False,
            "accepting_tags": [],
        },
        {
            "id": "q_acc",
            "label": "q_acc [ACCEPT]",
            "role": "accepting",
            "is_start": False,
            "is_accepting": True,
            "accepting_tags": ["SYNTHETIC_TIN_BASE"],
        },
        {
            "id": "q_dead",
            "label": "q_dead (Sink)",
            "role": "dead",
            "is_start": False,
            "is_accepting": False,
            "accepting_tags": [],
        },
    ]
    edges = [
        {"id": "e0", "source": "q0", "target": "q1", "label": "DIGIT x3"},
        {"id": "e1", "source": "q1", "target": "q2", "label": '"-"'},
        {"id": "e2", "source": "q2", "target": "q3", "label": "DIGIT x3"},
        {"id": "e3", "source": "q3", "target": "q4", "label": '"-"'},
        {"id": "e4", "source": "q4", "target": "q_acc", "label": "DIGIT x3"},
        {"id": "e5", "source": "q0", "target": "q_dead", "label": "OTHER"},
        {"id": "e6", "source": "q_acc", "target": "q_dead", "label": "DIGIT"},
    ]
    trace_events = [
        {
            "step_index": 0,
            "position": "0..2",
            "symbol_class": "DIGIT x3",
            "from_state": "q0",
            "to_state": "q1",
            "edge_id": "e0",
            "action": "HOLD",
            "accepting_tags": [],
        },
        {
            "step_index": 1,
            "position": "3",
            "symbol_class": "HYPHEN",
            "from_state": "q1",
            "to_state": "q2",
            "edge_id": "e1",
            "action": "HOLD",
            "accepting_tags": [],
        },
        {
            "step_index": 2,
            "position": "4..6",
            "symbol_class": "DIGIT x3",
            "from_state": "q2",
            "to_state": "q3",
            "edge_id": "e2",
            "action": "HOLD",
            "accepting_tags": [],
        },
        {
            "step_index": 3,
            "position": "7",
            "symbol_class": "HYPHEN",
            "from_state": "q3",
            "to_state": "q4",
            "edge_id": "e3",
            "action": "HOLD",
            "accepting_tags": [],
        },
        {
            "step_index": 4,
            "position": "8..10",
            "symbol_class": "DIGIT x3",
            "from_state": "q4",
            "to_state": "q_acc",
            "edge_id": "e4",
            "action": "REMEMBER_ACCEPT",
            "accepting_tags": ["SYNTHETIC_TIN_BASE"],
        },
        {
            "step_index": 5,
            "position": "11 (BOUNDARY)",
            "symbol_class": "NUM_BOUNDARY",
            "from_state": "q_acc",
            "to_state": "q_acc",
            "edge_id": None,
            "action": "EMIT_MASK",
            "accepting_tags": ["SYNTHETIC_TIN_BASE"],
        },
    ]
    return {
        "is_synthetic": True,
        "notice": (
            "Synthetic Phase 1 UI feasibility payload only; "
            "formal automata compiler is not implemented yet."
        ),
        "machine_id": "SYNTHETIC_DEMO_TIN_BASE_MIN_DFA",
        "pattern_id": "SYNTHETIC_TIN_BASE",
        "stage": "MINIMIZED_DFA",
        "expression": 'D{3}"-"D{3}"-"D{3}',
        "graph": {
            "nodes": nodes,
            "edges": edges,
            "state_counts": {
                "shown_count": len(nodes),
                "total_count": len(nodes),
                "truncated": False,
            },
            "edge_counts": {
                "shown_count": len(edges),
                "total_count": len(edges),
                "truncated": False,
            },
        },
        "trace": {
            "events": trace_events,
            "shown_count": len(trace_events),
            "total_count": len(trace_events),
            "truncated": False,
        },
    }


class FeasibilityBridge:
    """Narrow allowlisted Python bridge exposing exactly one public method."""

    __slots__ = ("_call_count",)

    def __init__(self) -> None:
        self._call_count = 0

    def get_synthetic_demo(self) -> dict[str, Any]:
        """Return bounded synthetic automaton graph and trace for UI verification."""
        try:
            self._call_count += 1
            return {
                "ok": True,
                "data": _build_synthetic_demo_payload(),
                "error": None,
            }
        except Exception:
            return {
                "ok": False,
                "data": None,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Unable to load synthetic demo.",
                },
            }


def build_direct_html(cytoscape_js_path: Path = CYTOSCAPE_JS_PATH) -> str:
    """Assemble self-contained direct HTML with strictly inlined local assets."""
    if not cytoscape_js_path.is_file():
        raise FileNotFoundError(
            f"Missing bundled Cytoscape.js asset at {cytoscape_js_path}"
        )

    cytoscape_js = cytoscape_js_path.read_text(encoding="utf-8")
    # Prevent literal </script inside minified JS from closing the <script> tag.
    safe_cytoscape_js = _SCRIPT_CLOSE_RE.sub(r"<\/\1", cytoscape_js)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PrivataPH — Phase 1 UI Feasibility</title>
<style>
  :root {{
    color-scheme: light;
    --bg: #f6f8fa;
    --panel: #ffffff;
    --border: #d0d7de;
    --ink: #1f2328;
    --muted: #57606a;
    --accent: #0969da;
    --accept: #1a7f37;
    --dead: #6e7781;
    --active: #bf8700;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 16px;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    background: var(--bg);
    color: var(--ink);
  }}
  header {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 12px 16px;
    margin-bottom: 12px;
  }}
  h1 {{
    margin: 0 0 4px 0;
    font-size: 18px;
  }}
  .meta-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    font-size: 13px;
    color: var(--muted);
  }}
  .meta-row code {{
    color: var(--ink);
    background: #eff1f3;
    padding: 1px 5px;
    border-radius: 4px;
  }}
  .notice {{
    margin-top: 6px;
    font-size: 12px;
    color: var(--muted);
  }}
  .workspace {{
    display: grid;
    grid-template-columns: 2fr 1fr;
    gap: 12px;
    align-items: start;
  }}
  .card {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 12px;
  }}
  #cy {{
    width: 100%;
    height: 440px;
    border: 1px solid var(--border);
    border-radius: 4px;
    background: #fcfcfd;
  }}
  .controls {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 10px;
  }}
  button {{
    font: inherit;
    font-size: 13px;
    padding: 6px 12px;
    border: 1px solid var(--border);
    border-radius: 4px;
    background: #f3f4f6;
    color: var(--ink);
    cursor: pointer;
  }}
  button:hover:not(:disabled) {{
    background: #e5e7eb;
  }}
  button:focus-visible {{
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }}
  button:disabled {{
    opacity: 0.5;
    cursor: not-allowed;
  }}
  .status-box {{
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 10px;
    background: #f9fafb;
    font-size: 13px;
    margin-bottom: 10px;
  }}
  .status-line {{
    margin: 4px 0;
  }}
  ol.trace-list {{
    margin: 0;
    padding-left: 20px;
    font-size: 12px;
  }}
  ol.trace-list li {{
    padding: 4px 6px;
    border-radius: 4px;
    margin-bottom: 3px;
  }}
  ol.trace-list li.active-step {{
    background: #fff8c5;
    border: 1px solid #d4a72c;
    font-weight: 600;
  }}
  .error-banner {{
    display: none;
    background: #ffebe9;
    border: 1px solid #cf222e;
    color: #82071e;
    padding: 10px 12px;
    border-radius: 6px;
    margin-bottom: 12px;
    font-size: 13px;
  }}
</style>
</head>
<body>
  <div id="error-banner" class="error-banner" role="alert"></div>
  <header>
    <h1>PrivataPH — Phase 1 UI Feasibility</h1>
    <div class="meta-row">
      <span>Pattern: <code id="meta-pattern">-</code></span>
      <span>Machine: <code id="meta-machine">-</code></span>
      <span>Stage: <code id="meta-stage">-</code></span>
      <span>Expression: <code id="meta-expr">-</code></span>
      <span>Counts: <code id="meta-counts">-</code></span>
    </div>
    <div id="meta-notice" class="notice">Waiting for Python bridge...</div>
  </header>

  <main class="workspace">
    <section class="card" aria-label="Synthetic Automaton Graph">
      <div id="cy"></div>
    </section>

    <aside class="card" aria-label="Trace Playback Controls">
      <div class="controls">
        <button id="btn-prev" type="button">Previous</button>
        <button id="btn-next" type="button">Next</button>
        <button id="btn-reset" type="button">Reset</button>
      </div>
      <div class="status-box">
        <div class="status-line">Step: <strong id="trace-step-label">-</strong></div>
        <div class="status-line">Transition: <code id="trace-transition">-</code></div>
        <div class="status-line">Action: <code id="trace-action">-</code></div>
        <div class="status-line">Tags: <code id="trace-tags">-</code></div>
      </div>
      <ol id="trace-list" class="trace-list"></ol>
    </aside>
  </main>

<script>
{safe_cytoscape_js}
</script>
<script>
(function () {{
  "use strict";

  var cyInstance = null;
  var demoData = null;
  var currentStep = 0;

  window.__PRIVATAPH_STATE__ = {{
    ready: false,
    error: null,
    cytoscapeVersion: typeof window.cytoscape === "function" ? window.cytoscape.version : null,
    apiKeys: [],
    nodeCount: 0,
    edgeCount: 0,
    bbox: {{ w: 0, h: 0 }},
    traceIndex: 0,
    traceTotal: 0,
    externalAssetCount: 0,
    storageStatus: "unchecked"
  }};

  function setText(id, value) {{
    var el = document.getElementById(id);
    if (el) {{
      el.textContent = String(value);
    }}
  }}

  function showError(msg) {{
    var banner = document.getElementById("error-banner");
    if (banner) {{
      banner.textContent = String(msg);
      banner.style.display = "block";
    }}
    window.__PRIVATAPH_STATE__.error = String(msg);
  }}

  function inspectStorageStatus() {{
    try {{
      var len = window.localStorage.length;
      return len === 0 ? "empty" : "non_empty:" + String(len);
    }} catch (err) {{
      return "opaque_origin_blocked";
    }}
  }}

  function countExternalAssets() {{
    var nodes = document.querySelectorAll("script[src], link[href]");
    return nodes.length;
  }}

  function renderTraceStep(index) {{
    if (!demoData || !demoData.trace || !demoData.trace.events.length) {{
      return;
    }}
    var events = demoData.trace.events;
    var clamped = Math.max(0, Math.min(index, events.length - 1));
    currentStep = clamped;
    var ev = events[clamped];

    setText("trace-step-label", String(clamped + 1) + " / " + String(events.length) + " (pos " + ev.position + ")");
    setText("trace-transition", ev.from_state + " -> " + ev.to_state + " [" + ev.symbol_class + "]");
    setText("trace-action", ev.action);
    setText("trace-tags", ev.accepting_tags.length ? ev.accepting_tags.join(", ") : "(none)");

    if (cyInstance) {{
      cyInstance.elements().removeClass("active-node active-edge");
      cyInstance.getElementById(ev.to_state).addClass("active-node");
      if (ev.edge_id) {{
        cyInstance.getElementById(ev.edge_id).addClass("active-edge");
      }}
    }}

    var listItems = document.querySelectorAll("#trace-list li");
    for (var i = 0; i < listItems.length; i += 1) {{
      var item = listItems[i];
      var prefix = i === clamped ? "[ACTIVE] " : "";
      var baseText = item.getAttribute("data-label") || "";
      item.textContent = prefix + baseText;
      if (i === clamped) {{
        item.classList.add("active-step");
      }} else {{
        item.classList.remove("active-step");
      }}
    }}

    document.getElementById("btn-prev").disabled = clamped === 0;
    document.getElementById("btn-next").disabled = clamped >= events.length - 1;
    window.__PRIVATAPH_STATE__.traceIndex = clamped;
  }}

  function renderDemo(data) {{
    demoData = data;
    setText("meta-pattern", data.pattern_id);
    setText("meta-machine", data.machine_id);
    setText("meta-stage", data.stage);
    setText("meta-expr", data.expression);
    setText(
      "meta-counts",
      "states " + String(data.graph.state_counts.shown_count) + "/" + String(data.graph.state_counts.total_count) +
      ", edges " + String(data.graph.edge_counts.shown_count) + "/" + String(data.graph.edge_counts.total_count) +
      ", trace " + String(data.trace.shown_count) + "/" + String(data.trace.total_count) +
      " (truncated=" + String(Boolean(data.trace.truncated)) + ")"
    );
    setText("meta-notice", data.notice);

    var traceList = document.getElementById("trace-list");
    while (traceList.firstChild) {{
      traceList.removeChild(traceList.firstChild);
    }}
    for (var i = 0; i < data.trace.events.length; i += 1) {{
      var ev = data.trace.events[i];
      var li = document.createElement("li");
      var summary = "#" + String(ev.step_index) + " " + ev.from_state + " -> " + ev.to_state + " (" + ev.action + ")";
      li.setAttribute("data-label", summary);
      li.textContent = summary;
      traceList.appendChild(li);
    }}

    var elements = [];
    for (var n = 0; n < data.graph.nodes.length; n += 1) {{
      var node = data.graph.nodes[n];
      elements.push({{
        data: {{
          id: node.id,
          label: node.label,
          role: node.role
        }}
      }});
    }}
    for (var e = 0; e < data.graph.edges.length; e += 1) {{
      var edge = data.graph.edges[e];
      elements.push({{
        data: {{
          id: edge.id,
          source: edge.source,
          target: edge.target,
          label: edge.label
        }}
      }});
    }}

    cyInstance = window.cytoscape({{
      container: document.getElementById("cy"),
      elements: elements,
      userPanningEnabled: true,
      userZoomingEnabled: true,
      autoungrabify: true,
      style: [
        {{
          selector: "node",
          style: {{
            "background-color": "#ffffff",
            "border-color": "#0969da",
            "border-width": 2,
            "label": "data(label)",
            "color": "#1f2328",
            "font-size": 11,
            "text-valign": "bottom",
            "text-margin-y": 6,
            "width": 32,
            "height": 32
          }}
        }},
        {{
          selector: 'node[role = "start"]',
          style: {{
            "border-color": "#0969da",
            "border-width": 3,
            "shape": "round-rectangle"
          }}
        }},
        {{
          selector: 'node[role = "accepting"]',
          style: {{
            "border-color": "#1a7f37",
            "border-style": "double",
            "border-width": 4,
            "background-color": "#dafbe1"
          }}
        }},
        {{
          selector: 'node[role = "dead"]',
          style: {{
            "border-color": "#6e7781",
            "border-style": "dashed",
            "background-color": "#f6f8fa"
          }}
        }},
        {{
          selector: "edge",
          style: {{
            "width": 2,
            "line-color": "#8c959f",
            "target-arrow-color": "#8c959f",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            "label": "data(label)",
            "font-size": 10,
            "text-rotation": "autorotate",
            "text-background-color": "#ffffff",
            "text-background-opacity": 0.9,
            "text-background-padding": "2px"
          }}
        }},
        {{
          selector: "node.active-node",
          style: {{
            "background-color": "#fff8c5",
            "border-color": "#bf8700",
            "border-width": 4
          }}
        }},
        {{
          selector: "edge.active-edge",
          style: {{
            "line-color": "#bf8700",
            "target-arrow-color": "#bf8700",
            "width": 3.5
          }}
        }}
      ],
      layout: {{
        name: "breadthfirst",
        directed: true,
        padding: 24,
        spacingFactor: 1.15
      }}
    }});

    cyInstance.ready(function () {{
      var bb = cyInstance.elements().boundingBox();
      window.__PRIVATAPH_STATE__.nodeCount = cyInstance.nodes().length;
      window.__PRIVATAPH_STATE__.edgeCount = cyInstance.edges().length;
      window.__PRIVATAPH_STATE__.bbox = {{ w: Math.round(bb.w), h: Math.round(bb.h) }};
      window.__PRIVATAPH_STATE__.traceTotal = data.trace.events.length;
      window.__PRIVATAPH_STATE__.externalAssetCount = countExternalAssets();
      window.__PRIVATAPH_STATE__.storageStatus = inspectStorageStatus();
      renderTraceStep(0);
      window.__PRIVATAPH_STATE__.ready = true;
    }});
  }}

  window.__privataphClearState = function () {{
    demoData = null;
    currentStep = 0;
    if (cyInstance) {{
      cyInstance.destroy();
      cyInstance = null;
    }}
    setText("meta-pattern", "-");
    setText("meta-machine", "-");
    setText("meta-stage", "-");
    setText("meta-expr", "-");
    setText("meta-counts", "-");
    setText("meta-notice", "Cleared.");
    setText("trace-step-label", "-");
    setText("trace-transition", "-");
    setText("trace-action", "-");
    setText("trace-tags", "-");
    var traceList = document.getElementById("trace-list");
    while (traceList && traceList.firstChild) {{
      traceList.removeChild(traceList.firstChild);
    }}
    return true;
  }};

  window.__privataphNextStep = function () {{
    renderTraceStep(currentStep + 1);
    return window.__PRIVATAPH_STATE__.traceIndex;
  }};

  window.__privataphPrevStep = function () {{
    renderTraceStep(currentStep - 1);
    return window.__PRIVATAPH_STATE__.traceIndex;
  }};

  window.__privataphResetStep = function () {{
    renderTraceStep(0);
    return window.__PRIVATAPH_STATE__.traceIndex;
  }};

  document.getElementById("btn-prev").addEventListener("click", function () {{
    renderTraceStep(currentStep - 1);
  }});
  document.getElementById("btn-next").addEventListener("click", function () {{
    renderTraceStep(currentStep + 1);
  }});
  document.getElementById("btn-reset").addEventListener("click", function () {{
    renderTraceStep(0);
  }});

  window.addEventListener("pagehide", function () {{
    if (window.__privataphClearState) {{
      window.__privataphClearState();
    }}
  }});
  window.addEventListener("beforeunload", function () {{
    if (window.__privataphClearState) {{
      window.__privataphClearState();
    }}
  }});

  window.addEventListener("pywebviewready", function () {{
    try {{
      var api = window.pywebview && window.pywebview.api ? window.pywebview.api : null;
      window.__PRIVATAPH_STATE__.apiKeys = api ? Object.keys(api).sort() : [];
      if (!api || typeof api.get_synthetic_demo !== "function") {{
        showError("Bridge method get_synthetic_demo is unavailable.");
        return;
      }}
      api.get_synthetic_demo().then(function (resp) {{
        if (!resp || !resp.ok || !resp.data) {{
          var msg = resp && resp.error && resp.error.message ? resp.error.message : "Bridge call failed.";
          showError(msg);
          return;
        }}
        renderDemo(resp.data);
      }}).catch(function () {{
        showError("Failed to invoke Python bridge.");
      }});
    }} catch (err) {{
      showError("Unexpected UI initialization error.");
    }}
  }});
}})();
</script>
</body>
</html>
"""


def create_temp_profile_dir() -> Path:
    """Create a randomly named, operation-owned temporary WebView2 profile directory."""
    return Path(tempfile.mkdtemp(prefix="privataph-wv2-"))


def cleanup_profile_dir(profile_dir: Path, timeout_s: float = 5.0) -> dict[str, Any]:
    """Ensure the temporary WebView2 profile directory is removed after exit."""
    if not profile_dir.exists():
        return {
            "cleaned_by_pywebview": True,
            "cleaned_by_fallback": False,
            "profile_dir_exists_after_exit": False,
        }

    deadline = time.monotonic() + timeout_s
    last_error: str | None = None
    while time.monotonic() < deadline:
        try:
            shutil.rmtree(profile_dir)
            break
        except OSError as exc:
            last_error = type(exc).__name__
            time.sleep(0.1)

    still_exists = profile_dir.exists()
    return {
        "cleaned_by_pywebview": False,
        "cleaned_by_fallback": not still_exists,
        "profile_dir_exists_after_exit": still_exists,
        "cleanup_error": last_error if still_exists else None,
    }


def run_feasibility_window(*, self_test: bool = False) -> tuple[int, dict[str, Any]]:
    """Launch the minimal Evergreen WebView2 pywebview window and verify cleanup."""
    webview2_info = detect_evergreen_webview2()
    if webview2_info is None:
        report = {
            "ok": False,
            "error": (
                "Microsoft Edge WebView2 Evergreen Runtime is not installed. "
                "PrivataPH requires Evergreen WebView2 and does not fall back to older renderers."
            ),
            "webview2": None,
        }
        return 1, report

    import webview

    html = build_direct_html(CYTOSCAPE_JS_PATH)
    bridge = FeasibilityBridge()
    profile_dir = create_temp_profile_dir()
    test_result: dict[str, Any] = {
        "ok": False,
        "webview2": webview2_info,
        "pywebview_version": importlib.metadata.version("pywebview"),
        "profile_dir": str(profile_dir),
    }

    window = webview.create_window(
        "PrivataPH — Phase 1 UI Feasibility (Synthetic)",
        html=html,
        js_api=bridge,
        width=1024,
        height=720,
    )

    def _on_closing() -> None:
        # Never call evaluate_js synchronously inside WinForms FormClosing,
        # because evaluate_js waits on the same UI thread message loop.
        # JS pagehide/beforeunload clears DOM state, and Python clears references
        # and deletes the temporary WebView2 profile after exit.
        bridge._call_count = 0

    window.events.closing += _on_closing

    def _self_test_worker() -> None:
        try:
            deadline = time.monotonic() + 15.0
            state: dict[str, Any] | None = None
            while time.monotonic() < deadline:
                state = window.evaluate_js("window.__PRIVATAPH_STATE__")
                if isinstance(state, dict) and (state.get("ready") or state.get("error")):
                    break
                time.sleep(0.1)

            if not isinstance(state, dict) or not state.get("ready"):
                raise RuntimeError(f"UI did not become ready: {state!r}")

            http_server_is_none = getattr(webview.http, "global_server", None) is None
            profile_populated = profile_dir.exists() and any(profile_dir.iterdir())

            step_after_next = window.evaluate_js("window.__privataphNextStep()")
            step_after_reset = window.evaluate_js("window.__privataphResetStep()")
            cleared = window.evaluate_js("window.__privataphClearState()")

            bbox = state.get("bbox") or {}
            bbox_positive = (
                isinstance(bbox, dict)
                and (bbox.get("w", 0) > 0)
                and (bbox.get("h", 0) > 0)
            )
            trace_step_verified = step_after_next == 1 and step_after_reset == 0

            checks = {
                "http_server_is_none": http_server_is_none,
                "api_keys": state.get("apiKeys"),
                "cytoscape_version": state.get("cytoscapeVersion"),
                "node_count": state.get("nodeCount"),
                "edge_count": state.get("edgeCount"),
                "bbox": bbox,
                "bbox_positive": bbox_positive,
                "trace_total": state.get("traceTotal"),
                "trace_step_verified": trace_step_verified,
                "external_asset_count": state.get("externalAssetCount"),
                "storage_status": state.get("storageStatus"),
                "profile_populated_during_run": profile_populated,
                "dom_cleared_on_exit": bool(cleared),
                "bridge_call_count": bridge._call_count,
            }
            all_passed = (
                http_server_is_none
                and state.get("apiKeys") == ["get_synthetic_demo"]
                and state.get("cytoscapeVersion") == "3.35.0"
                and (state.get("nodeCount") or 0) > 0
                and (state.get("edgeCount") or 0) > 0
                and bbox_positive
                and trace_step_verified
                and state.get("externalAssetCount") == 0
                and profile_populated
                and bool(cleared)
                and bridge._call_count == 1
            )
            test_result["checks"] = checks
            test_result["ok"] = bool(all_passed)
        except Exception as exc:
            test_result["error"] = f"{type(exc).__name__}: {exc}"
            test_result["ok"] = False
        finally:
            try:
                window.destroy()
            except Exception:
                pass

    try:
        start_func = _self_test_worker if self_test else None
        webview.start(
            func=start_func,
            gui="edgechromium",
            http_server=False,
            private_mode=True,
            storage_path=str(profile_dir),
            debug=False,
        )
    finally:
        cleanup_info = cleanup_profile_dir(profile_dir)
        test_result["cleanup"] = cleanup_info

    if not self_test:
        test_result["ok"] = not cleanup_info["profile_dir_exists_after_exit"]
        test_result["bridge_call_count"] = bridge._call_count

    ok = bool(test_result.get("ok")) and not cleanup_info["profile_dir_exists_after_exit"]
    test_result["ok"] = ok
    return (0 if ok else 1), test_result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="PrivataPH Phase 1 direct-HTML pywebview feasibility check."
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run automated live WebView2 verification and exit.",
    )
    args = parser.parse_args(argv)
    exit_code, report = run_feasibility_window(self_test=args.self_test)
    print(json.dumps(report, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
