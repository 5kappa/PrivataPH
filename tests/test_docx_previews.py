"""Exercise structured DOCX previews in the actual offline WebView2 UI."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback
import zipfile

from lxml import etree


REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_preview_check(source: Path) -> None:
    import webview

    from privataph.application import PrivataPHService
    from privataph.bridge import PrivataPHBridge
    from privataph.ui.app import build_direct_html, cleanup_profile_dir, create_temp_profile_dir

    class Dialogs:
        def open_docx_file(self):
            return source

    service = PrivataPHService()
    bridge = PrivataPHBridge(service, Dialogs())
    profile = create_temp_profile_dir()
    window = webview.create_window(
        "PrivataPH — DOCX preview check", html=build_direct_html(), js_api=bridge,
        width=1120, height=740, min_size=(880, 600),
    )
    result = {"ok": False}

    def wait_for(expression):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if window.evaluate_js(expression):
                return
            time.sleep(0.05)
        raise AssertionError(f"UI condition timed out: {expression}")

    def check():
        try:
            wait_for("window.__PRIVATAPH_STATE__.ready")
            window.evaluate_js("document.getElementById('btn-open-docx').click()")
            wait_for("window.__PRIVATAPH_STATE__.reviewLoaded")
            gen = window.evaluate_js("window.__PRIVATAPH_STATE__.generation")
            review = service.get_review(gen)
            assert review["summary"]["finding_count"] == 9
            assert review["review_confirmed"] is False
            for width, height in ((1120, 740), (880, 600)):
                window.resize(width, height)
                # WebView2 outerWidth need not match the native window size (DPI/chrome).
                time.sleep(0.15)
                checks = window.evaluate_js("""(() => {
                    const original = document.getElementById('highlighted-preview');
                    const redacted = document.getElementById('sanitized-preview');
                    const shape = root => Array.from(root.querySelectorAll('table'), table =>
                        Array.from(table.rows, row => row.cells.length));
                    return {
                        originalShape: shape(original), redactedShape: shape(redacted),
                        originalIds: Array.from(original.querySelectorAll('[data-unit-id]'), n => n.dataset.unitId),
                        redactedUnits: Array.from(redacted.querySelectorAll('[data-unit-id]'), n => n.textContent),
                        marks: Array.from(original.querySelectorAll('mark'), n => n.textContent),
                        emojiMark: original.querySelector('[data-unit-id="p2"] mark').textContent,
                        hardBreakLines: original.querySelector('p:has([data-unit-id="p3_l0"])').children.length,
                        cellParagraphs: original.querySelector('td').children.length,
                        emptyCell: original.querySelector('table tr:nth-child(2) td:last-child').textContent,
                        injectedTags: original.querySelectorAll('tag, script, img').length,
                        escapedText: original.textContent.includes('<tag> & "quotes"'),
                        noteVisible: !document.getElementById('docx-preview-note').hidden,
                        overflows: [original, redacted].some(n => n.scrollWidth > n.clientWidth + 1),
                        exportDisabled: document.getElementById('btn-export-docx').disabled
                    };
                })()""")
                assert checks["originalShape"] == [[2, 3, 2, 2, 2], [3]]
                assert checks["redactedShape"] == checks["originalShape"]
                assert checks["originalIds"] == [u["unit_id"] for u in review["units"]]
                assert checks["redactedUnits"] == [u["redacted_text"] for u in review["units"]]
                assert len(checks["marks"]) == 9
                assert checks["emojiMark"] == "000011112222"
                assert checks["hardBreakLines"] == 2
                assert checks["cellParagraphs"] == 2
                assert checks["emptyCell"] == ""
                assert checks["injectedTags"] == 0 and checks["escapedText"]
                assert checks["noteVisible"] and not checks["overflows"]
                assert checks["exportDisabled"]

            # Switching formats must remove the table DOM and restore plain-text rendering.
            window.evaluate_js("window.__privataphSubmitForTest('Plain 📄 text')")
            wait_for("window.__PRIVATAPH_STATE__.reviewLoaded && !document.getElementById('highlighted-preview').classList.contains('docx-preview')")
            assert window.evaluate_js("document.getElementById('sanitized-preview').textContent") == "Plain 📄 text"
            assert window.evaluate_js("document.querySelectorAll('.docx-table').length") == 0
            assert window.evaluate_js("document.getElementById('docx-preview-note').hidden") is True

            window.evaluate_js("document.getElementById('btn-open-docx').click()")
            wait_for("window.__PRIVATAPH_STATE__.reviewLoaded && document.getElementById('highlighted-preview').classList.contains('docx-preview')")
            window.evaluate_js("document.getElementById('btn-close-doc').click()")
            wait_for("!window.__PRIVATAPH_STATE__.reviewLoaded")
            assert window.evaluate_js("document.querySelectorAll('.docx-table, .docx-preview, [data-unit-id]').length") == 0
            result["ok"] = True
        except Exception:
            result["error"] = traceback.format_exc()
        finally:
            service.shutdown()
            window.destroy()

    try:
        webview.start(check, gui="edgechromium", http_server=False, private_mode=True, storage_path=str(profile))
    finally:
        service.shutdown()
        result["cleaned"] = not cleanup_profile_dir(profile)["profile_dir_exists_after_exit"]
    print(json.dumps(result))


def test_docx_preview_structure_highlights_switching_and_cleanup(tmp_path):
    fixture = REPO_ROOT / "tests/fixtures/phase5_docx/ordinary_split_runs_and_tables.docx"
    source = tmp_path / "synthetic.docx"
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(fixture) as archive, zipfile.ZipFile(source, "w") as output:
        for item in archive.infolist():
            data = archive.read(item.filename)
            if item.filename == "word/document.xml":
                root = etree.fromstring(data)
                first_cell = root.find(".//w:tbl/w:tr/w:tc", ns)
                extra = etree.fromstring(f'<w:p xmlns:w="{ns["w"]}"><w:r><w:t>Second paragraph</w:t></w:r></w:p>')
                first_cell.append(extra)
                second_row = root.findall(".//w:tbl", ns)[0].findall("w:tr", ns)[1]
                second_row.append(etree.fromstring(f'<w:tc xmlns:w="{ns["w"]}"><w:p/></w:tc>'))
                data = etree.tostring(root, xml_declaration=True, encoding="UTF-8")
            output.writestr(item, data)
    source_hash = hashlib.sha256(source.read_bytes()).digest()
    script = (
        "import runpy, sys; from pathlib import Path; "
        "runpy.run_path('tests/test_docx_previews.py')['_run_preview_check'](Path(sys.argv[1]))"
    )
    proc = subprocess.run([sys.executable, "-c", script, str(source)], cwd=REPO_ROOT,
                          capture_output=True, text=True, timeout=90)
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"
    result = json.loads(proc.stdout.strip().splitlines()[-1])
    assert result == {"ok": True, "cleaned": True}, result
    assert hashlib.sha256(source.read_bytes()).digest() == source_hash
