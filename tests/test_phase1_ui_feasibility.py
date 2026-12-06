"""Phase 1 desktop UI feasibility tests (Evergreen WebView2 + pywebview + Cytoscape.js)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
SPIKE_SCRIPT = REPO_ROOT / "spikes" / "phase1_ui_feasibility.py"
CYTOSCAPE_JS = REPO_ROOT / "assets" / "vendor" / "cytoscape" / "cytoscape.min.js"
CYTOSCAPE_LICENSE = REPO_ROOT / "assets" / "vendor" / "cytoscape" / "LICENSE"

sys.path.insert(0, str(REPO_ROOT / "spikes"))
import phase1_ui_feasibility as p1  # noqa: E402


def test_vendored_cytoscape_assets_present() -> None:
    assert CYTOSCAPE_JS.is_file()
    assert CYTOSCAPE_JS.stat().st_size > 100_000
    assert CYTOSCAPE_LICENSE.is_file()
    assert "MIT" in CYTOSCAPE_LICENSE.read_text(encoding="utf-8")


def test_bridge_exposes_only_one_allowlisted_method() -> None:
    bridge = p1.FeasibilityBridge()
    public_attrs = [name for name in dir(bridge) if not name.startswith("_")]
    assert public_attrs == ["get_synthetic_demo"]

    resp = bridge.get_synthetic_demo()
    assert resp["ok"] is True
    assert resp["error"] is None
    data = resp["data"]
    assert data["is_synthetic"] is True
    assert data["graph"]["state_counts"]["truncated"] is False
    assert data["trace"]["shown_count"] == data["trace"]["total_count"]
    assert len(data["graph"]["nodes"]) > 0
    assert len(data["graph"]["edges"]) > 0


def test_direct_html_has_no_external_links_or_embedded_demo_data() -> None:
    html = p1.build_direct_html(CYTOSCAPE_JS)
    lower = html.lower()
    assert not re.search(r"<script[^>]+src\s*=", lower)
    assert not re.search(r"<link[^>]+href\s*=", lower)
    assert not re.search(r"<img[^>]+src\s*=", lower)

    # Strip the inlined vendored cytoscape.min.js (which carries MIT license URLs
    # inside JS comments) and confirm our HTML/CSS/JS wrapper has zero URLs.
    cytoscape_js = CYTOSCAPE_JS.read_text(encoding="utf-8")
    safe_cytoscape_js = p1._SCRIPT_CLOSE_RE.sub(r"<\/\1", cytoscape_js)
    wrapper_only = html.replace(safe_cytoscape_js, "").lower()
    assert "url(" not in wrapper_only
    assert "http://" not in wrapper_only
    assert "https://" not in wrapper_only
    assert "SYNTHETIC_DEMO_TIN_BASE_MIN_DFA" not in html


def test_evergreen_webview2_detected_on_windows() -> None:
    info = p1.detect_evergreen_webview2()
    assert info is not None
    assert info["version"]


def test_live_pywebview_self_test_and_profile_cleanup() -> None:
    proc = subprocess.run(
        [sys.executable, str(SPIKE_SCRIPT), "--self-test"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    report = json.loads(proc.stdout)
    assert report["ok"] is True
    assert report["pywebview_version"] == "6.2.1"
    assert report["webview2"]["version"]

    checks = report["checks"]
    assert checks["http_server_is_none"] is True
    assert checks["api_keys"] == ["get_synthetic_demo"]
    assert checks["cytoscape_version"] == "3.35.0"
    assert checks["node_count"] == 7
    assert checks["edge_count"] == 7
    assert checks["bbox_positive"] is True
    assert checks["trace_step_verified"] is True
    assert checks["external_asset_count"] == 0
    assert checks["profile_populated_during_run"] is True
    assert checks["dom_cleared_on_exit"] is True

    cleanup = report["cleanup"]
    assert cleanup["profile_dir_exists_after_exit"] is False
    assert not Path(report["profile_dir"]).exists()
