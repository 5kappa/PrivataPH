"""Architecture boundary, allowlisted bridge, offline asset, and live UI smoke tests."""

from __future__ import annotations

import ast
import ctypes
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

from privataph.application import PrivataPHService
from privataph.bridge import PrivataPHBridge
from privataph.ui import build_direct_html, detect_windows_desktop

REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_MD = REPO_ROOT / "assets" / "vendor" / "ASSETS.md"
CYTOSCAPE_JS = REPO_ROOT / "assets" / "vendor" / "cytoscape" / "cytoscape.min.js"

CORE_PACKAGES = ("catalog", "automata", "engine", "documents", "exporters", "application", "bridge", "ui")
ZERO_REGEX_PACKAGES = ("catalog", "automata", "engine", "documents", "exporters", "application", "bridge", "ui")
EXPECTED_BRIDGE_METHODS = [
    "automaton_view",
    "cancel",
    "catalog_summary",
    "close_document",
    "confirm_review",
    "docx_preview",
    "docx_preview_page",
    "export",
    "open_file",
    "operation_status",
    "review",
    "submit_text",
    "trace",
]


class _NoopDialogProvider:
    def open_txt_file(self):
        return None

    def save_txt_file(self, suggested_name: str):
        return None

    def confirm_overwrite(self, filename: str) -> bool:
        return False


def test_zero_regex_imports_and_sanitized_exporter_boundary() -> None:
    """Confirm zero re/regex imports and inward module isolation across privataph."""
    for pkg in ZERO_REGEX_PACKAGES:
        pkg_dir = REPO_ROOT / "privataph" / pkg
        for py_file in sorted(pkg_dir.glob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        assert top not in ("re", "regex"), (
                            f"{py_file} imports forbidden regex module {alias.name!r}"
                        )
                elif isinstance(node, ast.ImportFrom) and node.module is not None:
                    top = node.module.split(".")[0]
                    assert top not in ("re", "regex"), (
                        f"{py_file} imports from forbidden regex module {node.module!r}"
                    )

    # Exporter boundary: must never import NormalizedDocument or text_adapter/pdf_adapter/docx/ui/bridge modules
    exporter_files = sorted((REPO_ROOT / "privataph" / "exporters").glob("*.py"))
    for py_file in exporter_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(
                        (
                            "privataph.ui",
                            "privataph.bridge",
                            "privataph.documents.text_adapter",
                            "privataph.documents.pdf_adapter",
                            "privataph.documents.docx_adapter",
                        )
                    )
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                assert not node.module.startswith(
                    (
                        "privataph.ui",
                        "privataph.bridge",
                        "privataph.documents.text_adapter",
                        "privataph.documents.pdf_adapter",
                        "privataph.documents.docx_adapter",
                    )
                )
                if node.module.startswith("privataph.documents"):
                    imported_names = {alias.name for alias in node.names}
                    assert "NormalizedDocument" not in imported_names


def test_bridge_exposes_exact_allowlisted_methods() -> None:
    service = PrivataPHService()
    try:
        bridge = PrivataPHBridge(service, _NoopDialogProvider())
        public_attrs = sorted(name for name in dir(bridge) if not name.startswith("_"))
        assert public_attrs == EXPECTED_BRIDGE_METHODS

        summary = bridge.catalog_summary()
        assert summary["ok"] is True
        assert len(summary["data"]["patterns"]) == 6
    finally:
        service.shutdown()


def test_direct_html_is_100_percent_offline_and_vendor_licenses_recorded() -> None:
    html = build_direct_html()
    lower = html.lower()
    assert not re.search(r"<script[^>]+src\s*=", lower)
    assert not re.search(r"<link[^>]+href\s*=", lower)
    assert not re.search(r"<img[^>]+src\s*=", lower)

    # The explicit repository navigation link is allowed; runtime resources stay offline.
    cytoscape_js = CYTOSCAPE_JS.read_text(encoding="utf-8")
    wrapper_only = html.replace(cytoscape_js, "").lower()
    wrapper_only = re.sub(
        r'<a\b[^>]* href="https://github\.com/5kappa/privataph"[^>]*>',
        "<a>", wrapper_only,
    )
    assert "http://" not in wrapper_only
    assert "https://" not in wrapper_only
    font_urls = re.findall(r"url\(([^)]+)\)", wrapper_only)
    assert len(font_urls) == 1
    assert all(value.startswith('"data:font/woff2;base64,') for value in font_urls)

    assets_doc = ASSETS_MD.read_text(encoding="utf-8")
    assert "Cytoscape.js" in assets_doc
    assert "3.35.0" in assets_doc
    assert "MIT" in assets_doc


def test_live_app_self_test_end_to_end_and_profile_cleanup() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "privataph", "--self-test"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    report = json.loads(proc.stdout)
    assert report["ok"] is True
    assert report["pywebview_version"] == "6.2.1"
    assert report["webview2"]["version"]
    assert report["desktop"]["window_station"] == "WinSta0"

    checks = report["checks"]
    assert checks["http_server_is_none"] is True
    assert checks["window_shown"] is True
    assert checks["window_visible"] is True
    assert checks["window_iconic"] is False
    assert checks["window_cloaked"] == 0
    assert checks["topmost_after_focus"] is False
    assert checks["show_in_taskbar"] is True
    assert checks["rendered_frame"]["ok"] is True
    assert checks["rendered_frame"]["png_bytes"] > 5000
    assert checks["rendered_frame"]["unique_sampled_colors"] >= 5
    assert checks["api_keys"] == EXPECTED_BRIDGE_METHODS
    assert checks["cytoscape_version"] == "3.35.0"
    assert checks["initial_node_count"] > 0
    assert checks["initial_edge_count"] > 0
    assert checks["bbox_positive"] is True
    assert checks["external_asset_count"] == 0
    assert checks["storage_status"] == "opaque_origin_blocked"
    assert checks["profile_populated_during_run"] is True
    assert checks["finding_count"] == 3
    assert checks["highlight_check"]["markedText"] == "000011112222"
    assert checks["trace_finding_id"] == "f1"
    assert checks["trace_total"] > 1
    assert checks["trace_step_next"] == 1
    assert checks["trace_step_reset"] == 0
    assert checks["export_ui_verified"] is True
    assert checks["closed_ok"] is True
    assert checks["dom_wiped_after_close"] is True
    assert checks["final_review_loaded"] is False

    cleanup = report["cleanup"]
    assert cleanup["profile_dir_exists_after_exit"] is False
    assert not Path(report["profile_dir"]).exists()


def _descendant_pids(root_pid: int) -> set[int]:
    """Return `root_pid` plus all descendant PIDs via Win32 Toolhelp32 snapshot."""
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    k32 = ctypes.windll.kernel32
    snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    parent_map: dict[int, list[int]] = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if k32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                parent_map.setdefault(entry.th32ParentProcessID, []).append(
                    entry.th32ProcessID
                )
                if not k32.Process32NextW(snap, ctypes.byref(entry)):
                    break
    finally:
        k32.CloseHandle(snap)

    pids = {root_pid}
    stack = [root_pid]
    while stack:
        cur = stack.pop()
        for child in parent_map.get(cur, ()):
            if child not in pids:
                pids.add(child)
                stack.append(child)
    return pids


def test_interactive_launch_opens_visible_window_and_closes_cleanly() -> None:
    """Verify `python -m privataph` opens a visible WinForms window and cleans up on WM_CLOSE."""
    if sys.platform != "win32":
        return

    proc = subprocess.Popen(
        [sys.executable, "-m", "privataph"],
        cwd=str(REPO_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stderr_lines: list[str] = []
    window_open_ev = threading.Event()

    def _read_stderr() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            stderr_lines.append(line)
            if "Desktop window is open." in line:
                window_open_ev.set()

    reader = threading.Thread(target=_read_stderr, daemon=True)
    reader.start()

    try:
        assert window_open_ev.wait(20.0), (
            f"Interactive window did not report open in time. stderr={''.join(stderr_lines)}"
        )

        pids = _descendant_pids(proc.pid)
        u32 = ctypes.windll.user32

        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        matched_windows: list[tuple[int, int, int, int, int]] = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def _enum_cb(hwnd: int, _lparam: int) -> bool:
            pid = ctypes.c_ulong()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                buf = ctypes.create_unicode_buffer(256)
                u32.GetWindowTextW(hwnd, buf, 256)
                if "PrivataPH" in buf.value:
                    rect = RECT()
                    u32.GetWindowRect(hwnd, ctypes.byref(rect))
                    matched_windows.append(
                        (
                            hwnd,
                            int(u32.IsWindowVisible(hwnd)),
                            int(u32.IsIconic(hwnd)),
                            rect.right - rect.left,
                            rect.bottom - rect.top,
                        )
                    )
            return True

        u32.EnumWindows(WNDENUMPROC(_enum_cb), 0)
        assert matched_windows, (
            f"No visible PrivataPH WinForms window found for PIDs {sorted(pids)}."
        )
        hwnd, is_visible, is_iconic, width, height = matched_windows[0]
        assert is_visible == 1
        assert is_iconic == 0
        assert width >= 880
        assert height >= 600
        cloaked = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
        )
        assert cloaked.value == 0

        # Allow WebView2 initialization to settle briefly, then close via normal WM_CLOSE.
        time.sleep(1.0)
        u32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        proc.wait(timeout=20.0)
        reader.join(timeout=5.0)
        stdout_out = proc.stdout.read() if proc.stdout is not None else ""
        assert proc.returncode == 0, (
            f"returncode={proc.returncode}, stdout={stdout_out}, stderr={''.join(stderr_lines)}"
        )

        joined_err = "".join(stderr_lines)
        desktop_info = detect_windows_desktop()
        assert "Desktop: WinSta0\\" in joined_err
        if not desktop_info["is_active_input_desktop"]:
            assert "isolated/hidden desktop" in joined_err
        assert "Checking Microsoft Edge WebView2 Evergreen Runtime" in joined_err
        assert "Compiling pattern catalog and automata" in joined_err
        assert "Desktop window is open." in joined_err
        assert "temporary browser profile cleaned up." in joined_err
        assert "privataph-wv2-" not in joined_err
    finally:
        if proc.poll() is None:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                check=False,
            )


def test_detect_windows_desktop_reports_session_and_desktop_fields() -> None:
    info = detect_windows_desktop()
    if sys.platform == "win32":
        assert isinstance(info["session_id"], int)
        assert isinstance(info["active_console_session_id"], int)
        assert info["window_station"] == "WinSta0"
        assert isinstance(info["thread_desktop"], str) and info["thread_desktop"]
        assert isinstance(info["is_active_input_desktop"], bool)


def test_interactive_sigint_teardown_cleans_up_profile() -> None:
    """Verify Ctrl+C (SIGINT) in interactive mode exits 0 and removes temp profile."""
    if sys.platform != "win32":
        return

    script = (
        "import json, signal, threading, time\n"
        "from privataph.ui.app import launch_app\n"
        "def _trig():\n"
        "    time.sleep(2.5)\n"
        "    signal.raise_signal(signal.SIGINT)\n"
        "threading.Thread(target=_trig, daemon=True).start()\n"
        "code, rep = launch_app(self_test=False)\n"
        "print(json.dumps({'code': code, 'cleanup': rep.get('cleanup')}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["code"] == 0
    assert payload["cleanup"]["profile_dir_exists_after_exit"] is False
    assert "temporary browser profile cleaned up." in proc.stderr
