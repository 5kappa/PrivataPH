"""Offline direct-HTML pywebview host and Evergreen WebView2 lifecycle manager.

Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
from typing import Any

from privataph.application import PrivataPHService
from privataph.bridge import PrivataPHBridge, WebViewDialogProvider

if sys.platform == "win32":
    import winreg
else:  # pragma: no cover - non-Windows fallback
    winreg = None

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CYTOSCAPE_JS_PATH = REPO_ROOT / "assets" / "vendor" / "cytoscape" / "cytoscape.min.js"
UI_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
UI_FONTS_DIR = REPO_ROOT / "assets" / "vendor" / "atkinson"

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


def detect_evergreen_webview2() -> dict[str, str] | None:
    """Detect installed Microsoft Edge WebView2 Evergreen Runtime via Windows Registry."""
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


def _escape_closing_script_tags(script_text: str) -> str:
    """Escape `</script` case-insensitively without using `re`."""
    lower = script_text.lower()
    needle = "</script"
    parts: list[str] = []
    start = 0
    while True:
        idx = lower.find(needle, start)
        if idx == -1:
            parts.append(script_text[start:])
            break
        parts.append(script_text[start:idx])
        parts.append("<\\/" + script_text[idx + 2 : idx + len(needle)])
        start = idx + len(needle)
    return "".join(parts)


def _escape_closing_style_tags(css_text: str) -> str:
    """Escape `</style` case-insensitively without using `re`."""
    lower = css_text.lower()
    needle = "</style"
    parts: list[str] = []
    start = 0
    while True:
        idx = lower.find(needle, start)
        if idx == -1:
            parts.append(css_text[start:])
            break
        parts.append(css_text[start:idx])
        parts.append("<\\/" + css_text[idx + 2 : idx + len(needle)])
        start = idx + len(needle)
    return "".join(parts)


def build_direct_html(
    *,
    cytoscape_js_path: Path = CYTOSCAPE_JS_PATH,
    assets_dir: Path = UI_ASSETS_DIR,
) -> str:
    """Assemble direct HTML from bundled assets without external runtime resource requests."""
    if not cytoscape_js_path.is_file():
        raise FileNotFoundError(
            f"Missing bundled Cytoscape.js asset at {cytoscape_js_path}"
        )

    index_html = (assets_dir / "index.html").read_text(encoding="utf-8")
    font_faces = []
    for family, filename, weight in (
        ("Atkinson Hyperlegible", "AtkinsonHyperlegible-Regular.ttf", "400"),
        ("Atkinson Hyperlegible Next", "AtkinsonHyperlegibleNext-Variable.ttf", "700"),
    ):
        encoded_font = base64.b64encode((UI_FONTS_DIR / filename).read_bytes()).decode("ascii")
        font_faces.append(
            f'@font-face {{ font-family: "{family}"; font-style: normal; '
            f'font-weight: {weight}; font-display: swap; '
            f'src: url("data:font/ttf;base64,{encoded_font}") format("truetype"); }}'
        )
    styles_css = _escape_closing_style_tags(
        (assets_dir / "styles.css").read_text(encoding="utf-8").replace(
            "/*__PRIVATAPH_FONT_FACES__*/", "\n".join(font_faces)
        )
    )
    cytoscape_js = _escape_closing_script_tags(
        cytoscape_js_path.read_text(encoding="utf-8")
    )
    app_js = _escape_closing_script_tags(
        (assets_dir / "app.js").read_text(encoding="utf-8")
    )

    html = index_html.replace("/*__PRIVATAPH_STYLES__*/", styles_css)
    html = html.replace("/*__PRIVATAPH_CYTOSCAPE_JS__*/", cytoscape_js)
    html = html.replace("/*__PRIVATAPH_APP_JS__*/", app_js)
    return html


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


def _emit_status(message: str) -> None:
    """Write a brief, privacy-safe status line to stderr with immediate flush."""
    try:
        sys.stderr.write(f"[PrivataPH] {message}\n")
        sys.stderr.flush()
    except OSError:
        pass


def _read_user_object_name(handle: int | None) -> str | None:
    """Return the Win32 window station or desktop name for `handle`, or None."""
    if not handle:
        return None
    u32 = ctypes.windll.user32
    buf = ctypes.create_unicode_buffer(256)
    needed = wintypes.DWORD()
    ok = u32.GetUserObjectInformationW(
        handle, 2, buf, ctypes.sizeof(buf), ctypes.byref(needed)  # UOI_NAME = 2
    )
    return str(buf.value) if ok else None


def detect_windows_desktop() -> dict[str, Any]:
    """Read-only inspection of Windows session, window station, and desktop."""
    if sys.platform != "win32":
        return {
            "platform": sys.platform,
            "session_id": None,
            "active_console_session_id": None,
            "window_station": None,
            "thread_desktop": None,
            "input_desktop": None,
            "is_active_input_desktop": True,
        }

    k32 = ctypes.windll.kernel32
    u32 = ctypes.windll.user32
    session_id = wintypes.DWORD()
    k32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session_id))
    active_console_sid = int(k32.WTSGetActiveConsoleSessionId())

    winsta = _read_user_object_name(u32.GetProcessWindowStation())
    thread_desktop = _read_user_object_name(u32.GetThreadDesktop(k32.GetCurrentThreadId()))
    input_desk_handle = u32.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
    try:
        input_desktop = _read_user_object_name(input_desk_handle)
    finally:
        if input_desk_handle:
            u32.CloseDesktop(input_desk_handle)

    same_session = int(session_id.value) == active_console_sid
    on_winsta0 = winsta == "WinSta0"
    desktop_matches = input_desktop is None or thread_desktop == input_desktop
    return {
        "platform": sys.platform,
        "session_id": int(session_id.value),
        "active_console_session_id": active_console_sid,
        "window_station": winsta,
        "thread_desktop": thread_desktop,
        "input_desktop": input_desktop,
        "is_active_input_desktop": bool(same_session and on_winsta0 and desktop_matches),
    }


def _allow_set_foreground_window() -> None:
    """Permit the spawned WinForms UI thread to take foreground focus on Windows."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
    except Exception:
        pass


def _bring_window_to_front(window: Any) -> dict[str, Any]:
    """Activate and foreground the WinForms window without leaving TopMost enabled."""
    if sys.platform != "win32":
        return {
            "activated": False,
            "visible": True,
            "iconic": False,
            "cloaked": 0,
            "topmost_after_focus": False,
            "show_in_taskbar": True,
        }

    native = getattr(window, "native", None)
    if native is None:
        return {
            "activated": False,
            "visible": False,
            "iconic": False,
            "cloaked": -1,
            "topmost_after_focus": False,
            "show_in_taskbar": False,
        }

    try:
        from System import Action
        from System.Windows.Forms import FormWindowState

        def _activate() -> None:
            native.ShowInTaskbar = True
            if native.WindowState == FormWindowState.Minimized:
                native.WindowState = FormWindowState.Normal
            native.TopMost = True
            try:
                native.Show()
                native.BringToFront()
                native.Activate()
            finally:
                native.TopMost = False

        if native.InvokeRequired:
            native.Invoke(Action(_activate))
        else:
            _activate()

        u32 = ctypes.windll.user32
        hwnd = native.Handle.ToInt64()
        try:
            u32.ShowWindow(hwnd, 5)  # SW_SHOW
            u32.BringWindowToTop(hwnd)
            u32.SetForegroundWindow(hwnd)
        except Exception:
            pass

        cloaked = ctypes.c_int(0)
        try:
            ctypes.windll.dwmapi.DwmGetWindowAttribute(
                hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)  # DWMWA_CLOAKED
            )
        except Exception:
            cloaked = ctypes.c_int(-1)

        return {
            "activated": True,
            "visible": bool(u32.IsWindowVisible(hwnd)),
            "iconic": bool(u32.IsIconic(hwnd)),
            "cloaked": int(cloaked.value),
            "topmost_after_focus": bool(native.TopMost),
            "show_in_taskbar": bool(native.ShowInTaskbar),
        }
    except Exception as exc:
        return {
            "activated": False,
            "error": type(exc).__name__,
            "visible": False,
            "iconic": False,
            "cloaked": -1,
            "topmost_after_focus": False,
            "show_in_taskbar": False,
        }


def _sample_rendered_frame_colors(bitmap: Any) -> set[int]:
    """Sample rendered pixels without retaining the image or its content."""
    width, height = int(bitmap.Width), int(bitmap.Height)
    colors: set[int] = set()
    # Sparse 16x16 grids can miss thin text on flat UI surfaces. Bound reads to 128x128.
    step_x = max(1, (width + 127) // 128)
    step_y = max(1, (height + 127) // 128)
    for y in range(0, height, step_y):
        for x in range(0, width, step_x):
            colors.add(int(bitmap.GetPixel(x, y).ToArgb()))
    return colors


def _capture_rendered_frame_stats(window: Any) -> dict[str, Any]:
    """Capture a WebView2 PNG preview during --self-test to confirm non-blank rendering."""
    if sys.platform != "win32":
        return {"ok": True, "skipped": True}

    native = getattr(window, "native", None)
    if native is None:
        return {"ok": False, "error": "native window unavailable"}

    try:
        from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat
        from System import Action
        from System.Drawing import Bitmap
        from System.IO import MemoryStream
        from System.Threading.Tasks import Task

        done = threading.Event()
        result: dict[str, Any] = {"ok": False}

        def _capture() -> None:
            ms = MemoryStream()
            task = native.webview.CoreWebView2.CapturePreviewAsync(
                CoreWebView2CapturePreviewImageFormat.Png, ms
            )

            def _on_complete(_t: Any) -> None:
                try:
                    raw = bytes(ms.ToArray())
                    ms.Position = 0
                    bmp = Bitmap(ms)
                    try:
                        w = int(bmp.Width)
                        h = int(bmp.Height)
                        colors = _sample_rendered_frame_colors(bmp)
                        result.update(
                            {
                                "ok": len(raw) > 5000 and len(colors) >= 5,
                                "width": w,
                                "height": h,
                                "png_bytes": len(raw),
                                "unique_sampled_colors": len(colors),
                            }
                        )
                    finally:
                        bmp.Dispose()
                except Exception as exc:
                    result["error"] = type(exc).__name__
                finally:
                    ms.Dispose()
                    done.set()

            task.ContinueWith(Action[Task](_on_complete))

        native.Invoke(Action(_capture))
        if not done.wait(10.0):
            return {"ok": False, "error": "CapturePreviewAsync timed out"}
        return result
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__}


def launch_app(*, self_test: bool = False) -> tuple[int, dict[str, Any]]:
    """Launch the offline PrivataPH desktop window over Evergreen WebView2."""
    desktop_info = detect_windows_desktop()
    _emit_status(
        f"Desktop: {desktop_info.get('window_station')}\\{desktop_info.get('thread_desktop')} "
        f"(session {desktop_info.get('session_id')}, active console {desktop_info.get('active_console_session_id')})."
    )
    if not desktop_info.get("is_active_input_desktop", True):
        _emit_status(
            f"WARNING: This terminal runs on an isolated/hidden desktop "
            f"({desktop_info.get('window_station')}\\{desktop_info.get('thread_desktop')}) "
            f"instead of the active display ({desktop_info.get('window_station')}\\{desktop_info.get('input_desktop')}). "
            "Windows opened from this shell will not appear on your monitor. "
            "Launch '.\\.venv\\Scripts\\python.exe -m privataph' from a standard Windows PowerShell or Windows Terminal window."
        )

    _emit_status("Checking Microsoft Edge WebView2 Evergreen Runtime...")
    webview2_info = detect_evergreen_webview2()
    if webview2_info is None:
        _emit_status("WebView2 Evergreen Runtime not found.")
        report = {
            "ok": False,
            "error": (
                "Microsoft Edge WebView2 Evergreen Runtime is not installed. "
                "PrivataPH requires Evergreen WebView2 and does not fall back to older renderers."
            ),
            "webview2": None,
            "desktop": desktop_info,
        }
        return 1, report

    import webview

    _emit_status(
        f"WebView2 {webview2_info['version']} ready. Compiling pattern catalog and automata..."
    )
    service = PrivataPHService()
    dialog_provider = WebViewDialogProvider()
    bridge = PrivataPHBridge(service, dialog_provider)
    html = build_direct_html()
    profile_dir = create_temp_profile_dir()

    report: dict[str, Any] = {
        "ok": False,
        "webview2": webview2_info,
        "desktop": desktop_info,
        "pywebview_version": importlib.metadata.version("pywebview"),
        "profile_dir": str(profile_dir),
    }

    _emit_status(
        f"Catalog v{service.catalog.catalog_version} compiled ({len(service.catalog.patterns)} patterns). Starting offline desktop window..."
    )
    window = webview.create_window(
        "PrivataPH — Local Philippine Identifier Redaction",
        html=html,
        js_api=bridge,
        width=1120,
        height=740,
        min_size=(880, 600),
        hidden=False,
        focus=True,
        minimized=False,
    )
    dialog_provider.bind_window(window)

    shown_event = threading.Event()
    shown_info: dict[str, Any] = {}
    loaded_focus_done = threading.Event()
    shutdown_started = threading.Event()

    def _on_shown() -> None:
        info = _bring_window_to_front(window)
        shown_info.update(info)
        shown_event.set()
        _emit_status("Desktop window is open. Close the window or press Ctrl+C to exit.")

    def _on_loaded() -> None:
        if not loaded_focus_done.is_set():
            loaded_focus_done.set()
            info = _bring_window_to_front(window)
            if info.get("activated"):
                shown_info.update(info)

    def _on_closing() -> None:
        # Do not call evaluate_js synchronously inside WinForms FormClosing;
        # JS pagehide/beforeunload clears DOM state while Python shuts down service.
        if not shutdown_started.is_set():
            shutdown_started.set()
            service.shutdown()

    window.events.shown += _on_shown
    window.events.loaded += _on_loaded
    window.events.closing += _on_closing

    def _self_test_worker() -> None:
        try:
            shown_ok = shown_event.wait(10.0)
            deadline = time.monotonic() + 20.0
            state: dict[str, Any] | None = None
            while time.monotonic() < deadline:
                state = window.evaluate_js("window.__PRIVATAPH_STATE__")
                if isinstance(state, dict) and (state.get("ready") or state.get("error")):
                    break
                time.sleep(0.1)

            if not isinstance(state, dict) or not state.get("ready"):
                raise RuntimeError(f"UI did not become ready: {state!r}")

            rendered_frame = _capture_rendered_frame_stats(window)
            http_server_is_none = getattr(webview.http, "global_server", None) is None
            profile_populated = profile_dir.exists() and any(profile_dir.iterdir())

            synthetic_sample = (
                "TIN: 000-111-222\n"
                "Ambiguous: \U0001f4c4000011112222\n"
                "Mobile: 09001112222\n"
            )
            submit_started = window.evaluate_js(
                f"window.__privataphSubmitForTest({json.dumps(synthetic_sample)})"
            )
            if not submit_started:
                raise RuntimeError("Failed to start synthetic submission in UI.")

            review_deadline = time.monotonic() + 15.0
            review_state: dict[str, Any] | None = None
            while time.monotonic() < review_deadline:
                review_state = window.evaluate_js("window.__PRIVATAPH_STATE__")
                if (
                    isinstance(review_state, dict)
                    and review_state.get("reviewLoaded")
                    and review_state.get("findingCount", 0) == 3
                ):
                    break
                time.sleep(0.1)

            if not isinstance(review_state, dict) or not review_state.get("reviewLoaded"):
                raise RuntimeError(f"Review did not complete in time: {review_state!r}")

            # Verify highlight span on non-BMP line and inspect trace playback
            highlight_check = window.evaluate_js("window.__privataphInspectHighlightForTest(1)")
            trace_started = window.evaluate_js("window.__privataphInspectTraceForTest('f1')")
            if not trace_started:
                raise RuntimeError("Failed to trigger trace inspection.")
            trace_deadline = time.monotonic() + 10.0
            trace_state: dict[str, Any] | None = None
            while time.monotonic() < trace_deadline:
                trace_state = window.evaluate_js("window.__PRIVATAPH_STATE__")
                if (
                    isinstance(trace_state, dict)
                    and trace_state.get("traceReady")
                    and trace_state.get("traceFindingId") == "f1"
                ):
                    break
                time.sleep(0.05)
            if not isinstance(trace_state, dict) or not trace_state.get("traceReady"):
                raise RuntimeError(f"Trace did not load in time: {trace_state!r}")

            step_next = window.evaluate_js("window.__privataphNextTraceStep()")
            step_reset = window.evaluate_js("window.__privataphResetTraceStep()")
            # Exercise the real export buttons and status polling without a native save dialog.
            with tempfile.TemporaryDirectory(prefix="privataph-export-self-test-") as output_dir:
                output_path = Path(output_dir) / "sanitized.txt"
                save_txt_file = dialog_provider.save_txt_file
                dialog_provider.save_txt_file = lambda _name: output_path
                try:
                    window.evaluate_js(
                        "document.getElementById('chk-review-confirmed').checked = true;"
                        "document.getElementById('chk-review-confirmed').dispatchEvent(new Event('change'));"
                        "document.getElementById('btn-confirm-review').click();"
                    )
                    deadline = time.monotonic() + 10.0
                    while time.monotonic() < deadline:
                        if window.evaluate_js("!document.getElementById('btn-export').disabled"):
                            break
                        time.sleep(0.05)
                    else:
                        raise RuntimeError("Review confirmation did not enable export.")
                    window.evaluate_js("document.getElementById('btn-export').click()")
                    deadline = time.monotonic() + 10.0
                    while time.monotonic() < deadline:
                        if window.evaluate_js("!document.getElementById('export-receipt-box').hidden"):
                            break
                        time.sleep(0.05)
                    else:
                        raise RuntimeError("Background export receipt did not appear in UI.")
                    receipt_text = window.evaluate_js(
                        "document.getElementById('export-receipt-box').textContent"
                    )
                    export_ui_verified = (
                        "VERIFIED (TXT)" in receipt_text
                        and output_path.read_text(encoding="utf-8").count("[REDACTED]") == 3
                        and service.engine.count_actionable_hits(output_path.read_text(encoding="utf-8")) == 0
                        and not list(Path(output_dir).glob(".privataph-tmp-*"))
                    )
                finally:
                    service.wait_for_idle()
                    dialog_provider.save_txt_file = save_txt_file
            closed_ok = window.evaluate_js("window.__privataphCloseForTest()")
            dom_after_close = window.evaluate_js("window.__privataphInspectDomWipeForTest()")
            dom_wiped_after_close = False
            if isinstance(dom_after_close, dict) and dom_after_close.get("pasteValue") == "":
                combined_dom = " ".join(
                    str(dom_after_close.get(k, ""))
                    for k in ("highlightedText", "sanitizedText", "findingsText")
                )
                dom_wiped_after_close = (
                    "000-111-222" not in combined_dom
                    and "000011112222" not in combined_dom
                    and "09001112222" not in combined_dom
                )

            final_state = window.evaluate_js("window.__PRIVATAPH_STATE__")
            bbox = state.get("bbox") or {}
            bbox_positive = (
                isinstance(bbox, dict)
                and bbox.get("w", 0) > 0
                and bbox.get("h", 0) > 0
            )
            expected_api_keys = sorted(
                name for name in dir(bridge) if not name.startswith("_")
            )

            checks = {
                "http_server_is_none": http_server_is_none,
                "window_shown": shown_ok,
                "window_visible": shown_info.get("visible"),
                "window_iconic": shown_info.get("iconic"),
                "window_cloaked": shown_info.get("cloaked"),
                "topmost_after_focus": shown_info.get("topmost_after_focus"),
                "show_in_taskbar": shown_info.get("show_in_taskbar"),
                "rendered_frame": rendered_frame,
                "api_keys": state.get("apiKeys"),
                "cytoscape_version": state.get("cytoscapeVersion"),
                "initial_node_count": state.get("nodeCount"),
                "initial_edge_count": state.get("edgeCount"),
                "bbox_positive": bbox_positive,
                "external_asset_count": state.get("externalAssetCount"),
                "storage_status": state.get("storageStatus"),
                "profile_populated_during_run": profile_populated,
                "finding_count": review_state.get("findingCount"),
                "highlight_check": highlight_check,
                "trace_finding_id": trace_state.get("traceFindingId"),
                "trace_total": trace_state.get("traceTotal"),
                "trace_step_next": step_next,
                "trace_step_reset": step_reset,
                "export_ui_verified": export_ui_verified,
                "closed_ok": closed_ok,
                "dom_wiped_after_close": dom_wiped_after_close,
                "final_review_loaded": final_state.get("reviewLoaded") if isinstance(final_state, dict) else None,
            }
            all_passed = (
                http_server_is_none
                and shown_ok
                and shown_info.get("visible") is True
                and shown_info.get("iconic") is False
                and shown_info.get("cloaked") == 0
                and shown_info.get("topmost_after_focus") is False
                and shown_info.get("show_in_taskbar") is True
                and isinstance(rendered_frame, dict)
                and rendered_frame.get("ok") is True
                and state.get("apiKeys") == expected_api_keys
                and state.get("cytoscapeVersion") == "3.35.0"
                and (state.get("nodeCount") or 0) > 0
                and (state.get("edgeCount") or 0) > 0
                and bbox_positive
                and state.get("externalAssetCount") == 0
                and state.get("storageStatus") == "opaque_origin_blocked"
                and profile_populated
                and review_state.get("findingCount") == 3
                and isinstance(highlight_check, dict)
                and highlight_check.get("markedText") == "000011112222"
                and trace_state.get("traceFindingId") == "f1"
                and (trace_state.get("traceTotal") or 0) > 1
                and step_next == 1
                and step_reset == 0
                and export_ui_verified
                and closed_ok is True
                and dom_wiped_after_close is True
                and isinstance(final_state, dict)
                and final_state.get("reviewLoaded") is False
            )
            report["checks"] = checks
            report["ok"] = bool(all_passed)
        except Exception as exc:
            report["error"] = f"{type(exc).__name__}: {exc}"
            report["ok"] = False
        finally:
            try:
                window.destroy()
            except Exception:
                pass

    try:
        _allow_set_foreground_window()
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
        if not shutdown_started.is_set():
            shutdown_started.set()
            service.shutdown()
        cleanup_info = cleanup_profile_dir(profile_dir)
        report["cleanup"] = cleanup_info
        _emit_status(
            "Desktop window closed; temporary browser profile cleaned up."
            if not cleanup_info["profile_dir_exists_after_exit"]
            else "Desktop window closed; temporary profile cleanup deferred."
        )

    if not self_test:
        report["ok"] = not cleanup_info["profile_dir_exists_after_exit"]
    else:
        report["ok"] = bool(report.get("ok")) and not cleanup_info[
            "profile_dir_exists_after_exit"
        ]

    return (0 if report["ok"] else 1), report
