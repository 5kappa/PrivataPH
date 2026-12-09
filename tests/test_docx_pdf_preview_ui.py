"""Live WebView2 coverage of original pages, fallback, navigation and cleanup."""
import json
from pathlib import Path
import subprocess
import sys

import pytest


REPO = Path(__file__).resolve().parent.parent


def _trusted_pointer_click(window, target_expression):
    """Use browser input so native pointer-up light dismissal runs before click."""
    from System import Action

    position = window.evaluate_js(f"""(() => {{
      const rect = ({target_expression}).getBoundingClientRect();
      return {{x: rect.left + rect.width / 2, y: rect.top + rect.height / 2}};
    }})()""")
    assert position['x'] > 0 and position['y'] > 0
    for kind in ('mouseMoved', 'mousePressed', 'mouseReleased'):
        parameters = dict(position, type=kind, button='left', clickCount=1)
        tasks = []

        def dispatch():
            tasks.append(window.native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(
                'Input.dispatchMouseEvent', json.dumps(parameters)))

        window.native.Invoke(Action(dispatch))
        assert tasks[0].Wait(5000), 'Browser pointer dispatch timed out'
        tasks[0].GetAwaiter().GetResult()


def _check_finding_menu(window):
    assert window.evaluate_js("""(function () {
      var row = document.querySelector('#findings-tbody tr');
      return row.cells.length === 6 &&
        !Array.from(row.closest('table').querySelectorAll('th')).some(th => th.textContent === 'Mask') &&
        row.querySelectorAll('.finding-menu-trigger').length === 1 &&
        row.querySelector('.finding-menu-trigger').getAttribute('aria-label').includes(row.querySelector('code').textContent);
    })()""")
    window.evaluate_js("""window.menuTrigger = document.querySelector('.finding-menu-trigger');
      menuTrigger.scrollIntoView({block: 'center'});""")
    # Let native scrolling settle before opening the top-layer menu.
    import time
    time.sleep(0.1)
    window.evaluate_js("menuTrigger.addEventListener('click', event => { window.lastMenuClickTrusted = event.isTrusted; })")
    for expected_open in (True, False, True, False):
        _trusted_pointer_click(window, 'menuTrigger')
        assert window.evaluate_js("window.lastMenuClickTrusted === true")
        actual_open = window.evaluate_js("document.getElementById(menuTrigger.getAttribute('aria-controls')).matches(':popover-open')")
        assert actual_open is expected_open, (expected_open, actual_open)
        assert window.evaluate_js("menuTrigger.getAttribute('aria-expanded')") == str(expected_open).lower()
        if not expected_open:
            assert window.evaluate_js("document.activeElement === menuTrigger")
    # An actual outside click must still light-dismiss the associated popover.
    _trusted_pointer_click(window, 'menuTrigger')
    _trusted_pointer_click(window, "document.querySelector('.findings-card h2')")
    assert window.evaluate_js("document.querySelector('.finding-menu:popover-open') === null && menuTrigger.getAttribute('aria-expanded') === 'false'")
    window.evaluate_js("delete window.lastMenuClickTrusted")
    assert window.evaluate_js("""(function () {
      menuTrigger.focus();
      menuTrigger.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowDown', bubbles: true}));
      var menu = document.getElementById(menuTrigger.getAttribute('aria-controls'));
      var items = Array.from(menu.querySelectorAll('button:not(:disabled)'));
      var rect = menu.getBoundingClientRect();
      return menu.matches(':popover-open') && menuTrigger.getAttribute('aria-expanded') === 'true' &&
        document.activeElement === items[0] && rect.left >= 0 && rect.right <= innerWidth &&
        rect.top >= 0 && rect.bottom <= innerHeight &&
        items.every(item => item.getAttribute('role') === 'menuitem');
    })()""")
    assert window.evaluate_js("""(function () {
      var menu = document.querySelector('.finding-menu:popover-open');
      var items = Array.from(menu.querySelectorAll('button:not(:disabled)'));
      function key(name) { document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: name, bubbles: true})); }
      key('End'); if (document.activeElement !== items[items.length - 1]) return false;
      key('ArrowDown'); if (document.activeElement !== items[0]) return false;
      key('ArrowUp'); if (document.activeElement !== items[items.length - 1]) return false;
      key('Home'); if (document.activeElement !== items[0]) return false;
      key('Escape');
      return !menu.matches(':popover-open') && menuTrigger.getAttribute('aria-expanded') === 'false' && document.activeElement === menuTrigger;
    })()""")
    assert window.evaluate_js("""(function () {
      menuTrigger.click();
      var menu = document.querySelector('.finding-menu:popover-open');
      var jump = menu.querySelector('.jump-to-page');
      if (jump && jump.disabled) {
        var note = document.getElementById(jump.getAttribute('aria-describedby'));
        if (note.hidden || !note.textContent) return false;
      }
      menu.querySelector('.show-in-text').click();
      return !menu.matches(':popover-open') && document.activeElement.matches('mark.finding-active') &&
        document.querySelector('tr.finding-active code').textContent === document.activeElement.dataset.findingId;
    })()""")
    assert window.evaluate_js("""(function () {
      menuTrigger.click();
      var menu = document.querySelector('.finding-menu:popover-open');
      document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Tab', bubbles: true}));
      return !menu.matches(':popover-open') && document.activeElement === menuTrigger;
    })()""")
    window.evaluate_js("delete window.menuTrigger")


def _check_export_controls(window, wait):
    # Exercise the visible action without opening native dialogs or creating files.
    window.evaluate_js("""window.savedExport = window.pywebview.api.export;
      window.exportCalls = [];
      window.pywebview.api.export = function (generation, format) {
        exportCalls.push(format);
        return Promise.resolve(format === 'pdf' ?
          {ok: false, error: {message: 'Synthetic PDF export failure.'}} :
          {ok: true, data: {cancelled: true}});
      };""")
    try:
        assert window.evaluate_js("document.getElementById('review-gate-hint').textContent === 'Review confirmed.'")
        for fmt in ('pdf', 'docx', 'txt'):
            window.evaluate_js(f"document.querySelector('input[name=export-format][value={fmt}]').click(); document.getElementById('btn-export').click()")
            wait("!document.getElementById('btn-export').disabled")
            if fmt == 'pdf':
                assert window.evaluate_js("!document.getElementById('export-error').hidden && document.getElementById('export-error').textContent === 'Synthetic PDF export failure.'")
            else:
                assert window.evaluate_js("document.getElementById('export-error').hidden && document.getElementById('export-status').textContent.includes('cancelled')")
        assert window.evaluate_js("window.exportCalls") == ['pdf', 'docx', 'txt']
        assert window.evaluate_js("document.getElementById('chk-review-confirmed').checked && document.getElementById('export-gate-hint').textContent === 'Ready to export.'")
    finally:
        window.evaluate_js("window.pywebview.api.export = window.savedExport; delete window.savedExport; delete window.exportCalls")


def _check_text_navigation(window, service, wait):
    # Repeated values in one unit and a distant unit must remain distinct targets.
    sample = "Ref: \U0001f4c4000011112222 and 000011112222\n" + "Synthetic filler\n" * 160 + "Ref: 000011112222"
    window.evaluate_js(f"window.__privataphSubmitForTest({json.dumps(sample)})")
    wait("window.__PRIVATAPH_STATE__.reviewLoaded && window.__PRIVATAPH_STATE__.findingCount === 3")
    generation = service._generation
    before = service.get_review(generation)
    _check_finding_menu(window)
    window.evaluate_js("document.getElementById('btn-close-doc').click()")
    wait("!window.__PRIVATAPH_STATE__.reviewLoaded")
    window.evaluate_js(f"window.__privataphSubmitForTest({json.dumps(sample)})")
    wait("window.__PRIVATAPH_STATE__.reviewLoaded && window.__PRIVATAPH_STATE__.findingCount === 3")
    generation = service._generation
    before = service.get_review(generation)
    units = {unit['unit_id']: unit['text'] for unit in before['units']}
    assert window.evaluate_js("Array.from(document.querySelectorAll('.finding-matched-text')).map(node => node.textContent)") == [
        units[finding['unit_id']][finding['start']:finding['end']] for finding in before['findings']]
    window.evaluate_js("window.oldFindingButton = document.querySelectorAll('.show-in-text')[1]")
    assert window.evaluate_js("document.getElementById('active-finding-status').textContent") == ""
    assert window.evaluate_js("document.querySelectorAll('.jump-to-page').length === 0")
    for index in (1, 2, 0):
        window.evaluate_js(f"document.querySelectorAll('.show-in-text')[{index}].click()")
        assert window.evaluate_js(f"""(function () {{
          var marks = document.querySelectorAll('#highlighted-preview mark');
          var mark = marks[{index}];
          var preview = document.getElementById('highlighted-preview');
          var rect = mark.getBoundingClientRect(), box = preview.getBoundingClientRect();
          return document.activeElement === mark && mark.textContent === '000011112222' &&
            document.querySelectorAll('mark.finding-active').length === 1 &&
            document.querySelectorAll('tr.finding-active').length === 1 &&
            document.querySelector('tr.finding-active code').textContent === mark.dataset.findingId &&
            !document.querySelector('tr.finding-active .finding-active-label').hidden &&
            rect.top >= box.top && rect.bottom <= box.bottom && rect.top >= 0 && rect.bottom <= innerHeight &&
            getComputedStyle(mark).outlineStyle === 'solid' &&
            document.getElementById('btn-export').disabled &&
            !document.getElementById('chk-review-confirmed').checked;
        }})()""")
    assert service.get_review(generation) == before
    assert window.evaluate_js("document.querySelectorAll('.preview-line')[0].textContent.includes('📄000011112222 and 000011112222')")
    window.evaluate_js("document.getElementById('chk-review-confirmed').click(); document.getElementById('btn-confirm-review').click()")
    wait("!document.getElementById('btn-export').disabled")
    confirmed = service.get_review(generation)
    _check_export_controls(window, wait)
    window.evaluate_js("document.querySelectorAll('.show-in-text')[2].click()")
    assert service.get_review(generation) == confirmed
    assert window.evaluate_js("!document.getElementById('btn-export').disabled && document.getElementById('chk-review-confirmed').checked")
    window.evaluate_js("window.__privataphSubmitForTest('Mobile: 09001112222')")
    wait(f"window.__PRIVATAPH_STATE__.reviewLoaded && window.__PRIVATAPH_STATE__.generation > {generation}")
    assert window.evaluate_js("document.getElementById('export-error').hidden && document.getElementById('export-status').textContent === '' && document.getElementById('btn-export').disabled")
    window.evaluate_js("window.oldFindingButton.click(); delete window.oldFindingButton")
    assert window.evaluate_js("document.querySelectorAll('.finding-active').length === 0 && document.getElementById('active-finding-status').textContent === ''")
    window.evaluate_js("document.querySelector('.show-in-text').click(); document.getElementById('btn-close-doc').click()")
    wait("!window.__PRIVATAPH_STATE__.reviewLoaded")
    assert window.evaluate_js("document.querySelectorAll('.finding-active').length === 0 && document.getElementById('active-finding-status').textContent === ''")


def _run_viewer_check(source):
    import io
    import os
    import threading
    import time
    import traceback

    import webview
    from reportlab.pdfgen import canvas

    from privataph.application import PrivataPHService
    from privataph.application import service as service_module
    from privataph.bridge import PrivataPHBridge
    from privataph.previews.docx_preview import DocxPreview, PreviewError
    from privataph.ui.app import build_direct_html, cleanup_profile_dir, create_temp_profile_dir

    is_pdf = source.suffix == ".pdf"
    open_button = "btn-open-pdf" if is_pdf else "btn-open-docx"
    failure_message = "Original PDF pages are unavailable" if is_pdf else "Word is unavailable"
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(612, 792))
    for page in (1, 2):
        pdf.drawString(72, 720, f"Synthetic original page {page}")
        pdf.showPage()
    pdf.save()
    calls = []
    conversion_started, conversion_release = threading.Event(), threading.Event()
    page_started, page_release = threading.Event(), threading.Event()
    cleanup_started, cleanup_release = threading.Event(), threading.Event()
    render_page = service_module.render_docx_page

    def convert(snapshot, document, findings, **kwargs):
        calls.append(True)
        if len(calls) > 1:
            raise PreviewError("WORD_UNAVAILABLE", "Desktop Word is unavailable.")
        conversion_started.set()
        assert conversion_release.wait(45)
        assert snapshot == source.read_bytes()
        return DocxPreview(buffer.getvalue(), 2, (findings[0].finding_id,), tuple(f.finding_id for f in findings[1:]),
                           finding_pages=((findings[0].finding_id, 1),))

    service_module.convert_docx_preview = convert
    if is_pdf:
        prepare = service_module.prepare_pdf_preview

        def prepare_pdf(snapshot, findings, **kwargs):
            calls.append(True)
            if len(calls) > 1:
                raise PreviewError("PREVIEW_FAILED", failure_message)
            conversion_started.set()
            assert conversion_release.wait(45)
            assert snapshot == source.read_bytes()
            return prepare(snapshot, findings, **kwargs)

        def no_word(*args, **kwargs):
            raise AssertionError("PDF original pages must not call Word conversion")

        service_module.prepare_pdf_preview = prepare_pdf
        service_module.convert_docx_preview = no_word

    def render(*args):
        page_started.set()
        assert page_release.wait(10)
        return render_page(*args)

    service_module.render_docx_page = render

    class Dialogs:
        def open_docx_file(self):
            return source

        def open_pdf_file(self):
            return source

    service = PrivataPHService()
    profile = create_temp_profile_dir()
    window = webview.create_window("PrivataPH — DOCX pages check", html=build_direct_html(),
                                   js_api=PrivataPHBridge(service, Dialogs()), width=1120, height=740,
                                   min_size=(880, 600))
    result = {"ok": False}

    def wait(expression):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if window.evaluate_js(expression):
                return
            time.sleep(0.05)
        raise AssertionError(f"Viewer condition timed out: {expression}")

    def check():
        try:
            wait("window.__PRIVATAPH_STATE__.ready")
            window.evaluate_js(f"document.getElementById('{open_button}').click()")
            assert conversion_started.wait(5)
            wait("document.getElementById('btn-docx-pages').disabled && !document.getElementById('docx-preview-spinner').hidden")
            assert window.evaluate_js("!document.getElementById('btn-docx-text').disabled && document.getElementById('btn-docx-pages').getAttribute('aria-busy') === 'true'")
            assert window.evaluate_js("Array.from(document.querySelectorAll('.jump-to-page')).every(b => b.disabled && document.getElementById(b.getAttribute('aria-describedby')).textContent === 'Pages loading')")
            # Do not click Original pages: loading must start and persist automatically,
            # including when the user chooses Extracted text while conversion runs.
            before_navigation = service.get_review(service._generation)
            summary = before_navigation["summary"]
            if is_pdf:
                expected_meta = (f"{summary.get('page_count', 0)} page(s), {summary['unit_count']} unit(s), "
                                 f"{summary.get('soft_join_count', 0)} visual wrap(s)")
            else:
                expected_meta = (f"{summary['unit_count']} unit(s), {summary.get('table_cell_count', 0)} table cell(s), "
                                 f"{summary.get('relationship_count', 0)} adjacent-label link(s)")
            assert window.evaluate_js("document.getElementById('review-source-meta').textContent") == expected_meta
            window.evaluate_js("document.querySelector('.show-in-text').click()")
            assert window.evaluate_js("document.activeElement === document.querySelector('mark.finding-active') && !document.getElementById('highlighted-preview').hidden")
            assert service.get_review(service._generation) == before_navigation
            assert window.evaluate_js("document.getElementById('btn-docx-pages').disabled && !document.getElementById('docx-preview-spinner').hidden")
            assert len(calls) == 1
            if os.environ.get("PRIVATAPH_PREVIEW_UI_REVIEW") == "1":
                window.evaluate_js("document.getElementById('docx-preview-tools').scrollIntoView({block:'start'})")
                print(json.dumps({"review_state": "loading"}), flush=True)
                time.sleep(25)
            conversion_release.set()
            assert page_started.wait(5)
            assert window.evaluate_js("document.getElementById('btn-docx-pages').disabled && !document.getElementById('docx-preview-spinner').hidden")
            page_release.set()
            wait("!document.getElementById('btn-docx-pages').disabled && document.getElementById('docx-preview-spinner').hidden")
            assert window.evaluate_js("document.getElementById('docx-page-image').naturalWidth > 0 && !document.getElementById('highlighted-preview').hidden")
            assert window.evaluate_js("document.activeElement === document.querySelector('mark.finding-active')")
            window.evaluate_js("window.oldJumpButton = document.querySelector('.jump-to-page')")
            if not is_pdf:
                assert window.evaluate_js("!document.querySelector('.jump-to-page').disabled && document.querySelectorAll('.jump-to-page')[1].disabled && document.getElementById('jump-page-reason-f1').textContent === 'Page not mapped'")
            window.evaluate_js("document.getElementById('btn-docx-pages').click()")
            assert window.evaluate_js("!document.getElementById('docx-page-view').hidden && document.getElementById('docx-preview-spinner').hidden")
            assert window.evaluate_js("document.getElementById('docx-page-count').textContent") == "Page 1 of 2"
            status = window.evaluate_js("document.getElementById('docx-preview-status').textContent")
            if is_pdf:
                assert "8 findings highlighted" in status
                assert "coverage warnings still apply" in status
                assert "Word" not in status
            else:
                assert "8 could not be mapped" in status
            assert window.evaluate_js("document.getElementById('btn-docx-prev').disabled && !document.getElementById('btn-docx-next').disabled")
            assert window.evaluate_js("document.getElementById('btn-export').disabled")
            for width, height in ((1120, 740), (880, 600)):
                window.resize(width, height)
                time.sleep(0.15)
                assert window.evaluate_js("document.getElementById('docx-page-image').clientWidth <= document.getElementById('docx-page-view').clientWidth")
                assert window.evaluate_js("document.documentElement.scrollWidth <= window.innerWidth + 1")
                _check_finding_menu(window)
                assert window.evaluate_js("""(() => {
                  const panel = document.getElementById('panel-review');
                  const previews = panel.querySelector('.review-grid');
                  const first = previews.querySelector('.card');
                  const confirmation = panel.querySelector('.review-step');
                  const selector = panel.querySelector('.export-format-options .segmented-options');
                  const action = document.getElementById('btn-export');
                  return getComputedStyle(panel).rowGap === '24px'
                    && getComputedStyle(previews).gap === '16px'
                    && Math.abs(confirmation.getBoundingClientRect().left - first.getBoundingClientRect().left - 25) < 1
                    && Math.abs(selector.getBoundingClientRect().bottom - action.getBoundingClientRect().bottom) < 1
                    && document.getElementById('panel-automata').hidden;
                })()""")
                if width > 960:
                    assert window.evaluate_js("""(() => {
                      const cards = document.querySelectorAll('.review-grid > .card');
                      const leftRect = cards[0].getBoundingClientRect();
                      const rightRect = cards[1].getBoundingClientRect();
                      const padBottom = parseFloat(getComputedStyle(cards[1]).paddingBottom);
                      const sanitized = document.getElementById('sanitized-preview');
                      const sanitizedRect = sanitized.getBoundingClientRect();
                      return Math.abs(leftRect.bottom - rightRect.bottom) <= 2
                        && Math.abs(sanitizedRect.bottom - (rightRect.bottom - padBottom)) <= 2
                        && sanitized.clientHeight > 300;
                    })()""")
                else:
                    assert window.evaluate_js("""(() => {
                      const rect = document.getElementById('sanitized-preview').getBoundingClientRect();
                      return rect.height >= 150 && rect.height <= 302;
                    })()""")
                if os.environ.get("PRIVATAPH_PREVIEW_UI_REVIEW") == "1":
                    window.evaluate_js("document.getElementById('docx-preview-tools').scrollIntoView({block:'start'})")
                    print(json.dumps({"review_size": [width, height]}), flush=True)
                    time.sleep(15)
            jump_index = 7 if is_pdf else 0
            page_started.clear()
            page_release.clear()
            before_jump = service.get_review(service._generation)
            window.evaluate_js(f"document.querySelectorAll('.jump-to-page')[{jump_index}].click()")
            assert page_started.wait(5)
            assert window.evaluate_js("document.activeElement === document.getElementById('docx-page-view') && Array.from(document.querySelectorAll('.jump-to-page')).every(b => b.disabled)")
            # Text selection while an image is pending must keep its view and focus.
            window.evaluate_js("document.querySelectorAll('.show-in-text')[2].click()")
            page_release.set()
            wait("document.getElementById('docx-page-count').textContent === 'Page 2 of 2'")
            assert window.evaluate_js("!document.getElementById('highlighted-preview').hidden && document.activeElement === document.querySelectorAll('#highlighted-preview mark')[2]")
            # Jumping to the already loaded page requires no second render.
            window.evaluate_js(f"document.querySelectorAll('.jump-to-page')[{jump_index}].click()")
            assert window.evaluate_js(f"!document.getElementById('docx-page-view').hidden && document.activeElement === document.getElementById('docx-page-view') && document.querySelector('tr.finding-active code').textContent === 'f{jump_index}'")
            assert service.get_review(service._generation) == before_jump
            assert window.evaluate_js("document.getElementById('btn-docx-next').disabled && !document.getElementById('btn-docx-prev').disabled")
            window.evaluate_js("document.querySelectorAll('.show-in-text')[2].click()")
            assert window.evaluate_js("document.activeElement === document.querySelectorAll('#highlighted-preview mark')[2]")
            assert window.evaluate_js("!document.getElementById('highlighted-preview').hidden && document.getElementById('docx-page-view').hidden")
            assert window.evaluate_js("document.querySelectorAll('#highlighted-preview mark').length") == (8 if is_pdf else 9)
            window.evaluate_js("document.getElementById('btn-docx-pages').click()")
            assert window.evaluate_js("!document.getElementById('docx-page-view').hidden")
            assert len(calls) == 1
            window.evaluate_js("document.getElementById('chk-review-confirmed').click(); document.getElementById('btn-confirm-review').click()")
            wait("!document.getElementById('btn-export').disabled")
            window.evaluate_js("document.getElementById('btn-docx-prev').click()")
            wait("document.getElementById('docx-page-count').textContent === 'Page 1 of 2'")
            page_started.clear()
            page_release.clear()
            window.evaluate_js(f"document.querySelectorAll('.jump-to-page')[{jump_index}].click()")
            assert page_started.wait(5)
            window.evaluate_js("document.getElementById('btn-close-doc').click()")
            wait("!window.__PRIVATAPH_STATE__.reviewLoaded")
            page_release.set()
            service.wait_for_idle()
            assert window.evaluate_js("document.getElementById('active-finding-status').textContent === ''")
            assert window.evaluate_js("!document.getElementById('docx-page-image').hasAttribute('src') && document.getElementById('docx-preview-tools').hidden")
            assert service._docx_preview is None
            window.evaluate_js(f"document.getElementById('{open_button}').click()")
            wait(f"document.getElementById('docx-preview-status').textContent.includes('{failure_message}')")
            assert window.evaluate_js("!document.getElementById('btn-docx-pages').disabled && document.getElementById('docx-preview-spinner').hidden")
            assert window.evaluate_js("Array.from(document.querySelectorAll('.jump-to-page')).every(b => b.disabled && document.getElementById(b.getAttribute('aria-describedby')).textContent === 'Pages unavailable')")
            window.evaluate_js("document.querySelector('.show-in-text').click(); window.oldJumpButton.click(); delete window.oldJumpButton")
            assert window.evaluate_js("!document.getElementById('highlighted-preview').hidden && document.activeElement === document.querySelector('mark.finding-active')")
            assert window.evaluate_js("!document.getElementById('highlighted-preview').hidden && document.getElementById('docx-page-view').hidden")
            window.evaluate_js("window.__privataphSubmitForTest('Synthetic plain input')")
            wait("window.__PRIVATAPH_STATE__.reviewLoaded && document.getElementById('docx-preview-tools').hidden")
            assert window.evaluate_js("!document.getElementById('docx-page-image').hasAttribute('src')")
            assert service._docx_preview is None
            _check_text_navigation(window, service, wait)
            if not is_pdf:
                def fail_cleanup(*args, cancel_check, **kwargs):
                    cleanup_started.set()
                    assert cleanup_release.wait(10)
                    assert cancel_check()
                    raise PreviewError("PREVIEW_CLEANUP_FAILED", "Synthetic preview cleanup could not be confirmed.")

                service_module.convert_docx_preview = fail_cleanup
                window.evaluate_js("document.getElementById('btn-open-docx').click()")
                assert cleanup_started.wait(5)
                preview_gen = service._generation
                window.evaluate_js("window.__privataphSubmitForTest('Synthetic replacement after cleanup failure')")
                wait(f"window.__PRIVATAPH_STATE__.generation > {preview_gen}")
                cleanup_release.set()
                wait("!document.getElementById('preview-cleanup-error-banner').hidden")
                wait("window.__PRIVATAPH_STATE__.reviewLoaded && document.getElementById('highlighted-preview').textContent.includes('Synthetic replacement after cleanup failure')")
                assert window.evaluate_js("document.getElementById('preview-cleanup-error-banner').textContent") == "Synthetic preview cleanup could not be confirmed."
                assert service._docx_preview is None
                assert window.evaluate_js("!document.getElementById('docx-page-image').hasAttribute('src')")
                window.evaluate_js("document.getElementById('btn-close-doc').click()")
                wait("!window.__PRIVATAPH_STATE__.reviewLoaded")
                assert window.evaluate_js("!document.getElementById('preview-cleanup-error-banner').hidden")
            result["ok"] = True
        except Exception:
            result["error"] = traceback.format_exc()
        finally:
            conversion_release.set()
            page_release.set()
            cleanup_release.set()
            service.shutdown()
            window.destroy()

    try:
        webview.start(check, gui="edgechromium", http_server=False, private_mode=True, storage_path=str(profile))
    finally:
        service.shutdown()
        result["profile_cleaned"] = not cleanup_profile_dir(profile)["profile_dir_exists_after_exit"]
    print(json.dumps(result), flush=True)


@pytest.mark.parametrize("fixture", [
    "phase5_docx/ordinary_split_runs_and_tables.docx",
    "phase4_pdf/ordinary_identifiers.pdf",
])
def test_live_docx_pages_navigation_fallback_and_clear(fixture):
    source = REPO / "tests/fixtures" / fixture
    script = "import runpy,sys;from pathlib import Path;runpy.run_path('tests/test_docx_pdf_preview_ui.py')['_run_viewer_check'](Path(sys.argv[1]))"
    proc = subprocess.run([sys.executable, "-c", script, str(source)], cwd=REPO,
                          capture_output=True, text=True, timeout=90)
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"
    result = json.loads(proc.stdout.strip().splitlines()[-1])
    assert result == {"ok": True, "profile_cleaned": True}, result
