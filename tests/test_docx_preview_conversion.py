"""Bounded preview supervision plus opt-in real desktop Word checks."""
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace
import zipfile

from lxml import etree
import pdfplumber
import pytest

from privataph.automata import compile_catalog
from privataph.catalog import load_catalog
from privataph.documents.docx_adapter import import_docx_bytes
from privataph.documents.models import DocumentWarning, WarningSeverity
from privataph.engine import RedactionEngine
from privataph.previews import docx_preview as preview


SOURCE = Path(__file__).parent / "fixtures/phase5_docx/ordinary_split_runs_and_tables.docx"
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


@pytest.fixture(scope="module")
def engine():
    return RedactionEngine(compile_catalog(load_catalog()))


@pytest.fixture
def analyzed(engine):
    data = SOURCE.read_bytes()
    doc = import_docx_bytes(data)
    return data, doc, engine.analyze_document(doc).findings


def fake_helper(monkeypatch, tmp_path, findings, *, stall=False, cleanup_ok=True, no_owner=False):
    monkeypatch.setattr(preview.tempfile, "tempdir", str(tmp_path))
    calls = []

    class Process:
        returncode = None if stall else 0

        def __init__(self, command, **kwargs):
            self.root = Path(command[command.index("-Root") + 1])
            calls.append(self)
            if not no_owner:
                (self.root / "owner.json").write_text('{"pid":123,"start_filetime":456}')
            (self.root / "preview.pdf").write_bytes(b"%PDF-1.4\nSYNTHETIC ORIGINAL CONTENT\n%%EOF")
            (self.root / "result.json").write_text(json.dumps({
                "ok": True, "mapped_ids": [f.finding_id for f in findings], "unmapped_ids": [],
                "pages": 1, "settings_restored": True,
            }))

        def poll(self):
            return self.returncode

        def wait(self, timeout):
            if self.returncode is None:
                time.sleep(0.002)
                raise subprocess.TimeoutExpired("synthetic helper", timeout)
            return self.returncode

        def kill(self):
            self.returncode = -1

    def cleanup(command, **kwargs):
        assert "-CleanupOnly" in command
        root = Path(command[command.index("-Root") + 1])
        (root / "cleanup.json").write_text(json.dumps({"ok": cleanup_ok}))
        return SimpleNamespace(returncode=0 if cleanup_ok else 1)

    monkeypatch.setattr(preview.subprocess, "Popen", Process)
    monkeypatch.setattr(preview.subprocess, "run", cleanup)
    return calls


def test_returns_memory_pdf_after_removing_operation_files(analyzed, monkeypatch, tmp_path):
    data, doc, findings = analyzed
    calls = fake_helper(monkeypatch, tmp_path, findings)
    result = preview.convert_docx_preview(data, doc, findings)
    assert result.mapped_ids == tuple(f.finding_id for f in findings)
    assert result.unmapped_ids == () and result.page_count == 1
    assert b"SYNTHETIC ORIGINAL CONTENT" in result.pdf_bytes
    assert "SYNTHETIC ORIGINAL CONTENT" not in repr(result)
    assert not calls[0].root.exists()


@pytest.mark.parametrize("failure", ["timeout", "cancel", "cleanup", "no_owner", "size"])
def test_safe_failures_always_clear_owned_files(analyzed, monkeypatch, tmp_path, failure):
    data, doc, findings = analyzed
    calls = fake_helper(monkeypatch, tmp_path, findings, stall=failure in ("timeout", "cancel", "no_owner"),
                        cleanup_ok=failure != "cleanup", no_owner=failure == "no_owner")
    checked = []

    def cancelled():
        checked.append(True)
        return len(checked) > 1

    kwargs = {"timeout_seconds": 0.01}
    if failure == "cancel":
        kwargs["cancel_check"] = cancelled
    if failure == "size":
        kwargs["max_pdf_bytes"] = 5
    expected = {"timeout": "PREVIEW_TIMEOUT", "cancel": "PREVIEW_CANCELLED", "cleanup": "PREVIEW_CLEANUP_FAILED",
                "no_owner": "PREVIEW_CLEANUP_FAILED", "size": "PREVIEW_UNSUPPORTED"}[failure]
    with pytest.raises(preview.PreviewError) as error:
        preview.convert_docx_preview(data, doc, findings, **kwargs)
    assert error.value.code == expected
    assert "TIN" not in str(error.value) and str(tmp_path) not in str(error.value)
    assert not calls[0].root.exists()


def test_pre_cancelled_preview_does_not_start_word(analyzed, monkeypatch):
    data, doc, findings = analyzed
    monkeypatch.setattr(preview.subprocess, "Popen", lambda *a, **k: pytest.fail("Word must not start"))
    with pytest.raises(preview.PreviewError) as error:
        preview.convert_docx_preview(data, doc, findings, cancel_check=lambda: True)
    assert error.value.code == "PREVIEW_CANCELLED"


def test_blocking_coverage_does_not_start_word(analyzed, monkeypatch):
    data, doc, findings = analyzed
    warning = DocumentWarning("SYNTHETIC_UNSUPPORTED", WarningSeverity.BLOCKING, "Synthetic unsupported structure")
    doc = replace(doc, warnings=(warning,))
    monkeypatch.setattr(preview.subprocess, "Popen", lambda *a, **k: pytest.fail("Word must not start"))
    with pytest.raises(preview.PreviewError) as error:
        preview.convert_docx_preview(data, doc, findings)
    assert error.value.code == "PREVIEW_UNSUPPORTED"


def test_missing_launcher_is_a_safe_local_failure(analyzed, monkeypatch, tmp_path):
    data, doc, findings = analyzed
    monkeypatch.setattr(preview.tempfile, "tempdir", str(tmp_path))

    def unavailable(*args, **kwargs):
        raise FileNotFoundError("synthetic private path")

    monkeypatch.setattr(preview.subprocess, "Popen", unavailable)
    with pytest.raises(preview.PreviewError) as error:
        preview.convert_docx_preview(data, doc, findings)
    assert error.value.code == "WORD_UNAVAILABLE"
    assert not list(tmp_path.iterdir()) and "private path" not in str(error.value)


def highlighted_text(data):
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        result = ""
        for page in pdf.pages:
            yellow = [r for r in page.rects if r["fill"] and r.get("non_stroking_color") == (1, 1, 0)]
            for c in page.chars:
                if any(r["x0"] <= (c["x0"] + c["x1"]) / 2 <= r["x1"] and
                       r["top"] <= (c["top"] + c["bottom"]) / 2 <= r["bottom"] for r in yellow):
                    result += c["text"]
        return len(pdf.pages), result


word = pytest.mark.skipif(os.environ.get("PRIVATAPH_WORD_PREVIEW_TESTS") != "1",
                         reason="Opt-in test requires desktop Word and script execution.")


@word
def test_real_word_maps_split_runs_unicode_and_repeated_table_values(analyzed, tmp_path, monkeypatch):
    data, doc, findings = analyzed
    monkeypatch.setattr(preview.tempfile, "tempdir", str(tmp_path))
    result = preview.convert_docx_preview(data, doc, findings)
    assert findings[7].unit_id == "t1_r0_c2_p0"
    # A changed table collection invalidates all table indices, not just one.
    assert set(result.unmapped_ids) in (set(), {f.finding_id for f in findings[2:8]})
    assert result.mapped_ids == tuple(f.finding_id for f in findings if f.finding_id not in result.unmapped_ids)
    pages, text = highlighted_text(result.pdf_bytes)
    assert pages == result.page_count == 1
    expected = ["000-111-222", "000011112222", "000011112222", "00-111111111-2",
                "0000-1111-2222", "0011111112", "000011112222", "000011112222", "09001112222"]
    if result.unmapped_ids:
        expected = expected[:2] + expected[8:]
    # PDF layout may introduce spaces even though the exact Word range excludes them.
    assert "".join(text.split()) == "".join(expected)
    assert not list(tmp_path.iterdir())


def two_paragraphs(first, second):
    body = etree.fromstring(f'<w:document xmlns:w="{NS["w"]}"><w:body/></w:document>')
    for text in (first, second):
        p = etree.SubElement(body[0], f'{{{NS["w"]}}}p')
        r = etree.SubElement(p, f'{{{NS["w"]}}}r')
        etree.SubElement(r, f'{{{NS["w"]}}}t').text = text
    return package_document(body)


def package_document(body):
    buffer = io.BytesIO()
    with zipfile.ZipFile(SOURCE) as original, zipfile.ZipFile(buffer, "w") as output:
        for item in original.infolist():
            output.writestr(item, etree.tostring(body) if item.filename == "word/document.xml" else original.read(item.filename))
    return buffer.getvalue()


@word
def test_real_word_mismatch_does_not_steal_an_identical_occurrence(engine, tmp_path, monkeypatch):
    original = two_paragraphs("TIN: 000-111-222", "TIN: 000-111-222")
    doc = import_docx_bytes(original)
    findings = engine.analyze_document(doc).findings
    mutated = two_paragraphs("TIN: 000-111-223", "TIN: 000-111-222")
    monkeypatch.setattr(preview.tempfile, "tempdir", str(tmp_path))
    result = preview.convert_docx_preview(mutated, doc, findings)
    assert result.unmapped_ids == (findings[0].finding_id,)
    assert result.mapped_ids == (findings[1].finding_id,)
    assert highlighted_text(result.pdf_bytes)[1] == "000-111-222"
    assert not list(tmp_path.iterdir())


@word
def test_real_word_maps_repeated_values_in_an_ordinary_table(engine, tmp_path, monkeypatch):
    body = etree.fromstring(f'<w:document xmlns:w="{NS["w"]}"><w:body><w:tbl/></w:body></w:document>')
    table = body[0][0]
    for _ in range(2):
        row = etree.SubElement(table, f'{{{NS["w"]}}}tr')
        for text in ("TIN", "000-111-222"):
            cell = etree.SubElement(row, f'{{{NS["w"]}}}tc')
            paragraph = etree.SubElement(cell, f'{{{NS["w"]}}}p')
            run = etree.SubElement(paragraph, f'{{{NS["w"]}}}r')
            etree.SubElement(run, f'{{{NS["w"]}}}t').text = text
    data = package_document(body)
    doc = import_docx_bytes(data)
    findings = engine.analyze_document(doc).findings
    assert len(findings) == 2
    monkeypatch.setattr(preview.tempfile, "tempdir", str(tmp_path))
    result = preview.convert_docx_preview(data, doc, findings)
    assert result.mapped_ids == tuple(f.finding_id for f in findings) and not result.unmapped_ids
    assert "".join(highlighted_text(result.pdf_bytes)[1].split()) == "000-111-222000-111-222"
    assert not list(tmp_path.iterdir())


@word
def test_real_word_timeout_ends_owned_instance_and_removes_locked_files(analyzed, tmp_path, monkeypatch):
    data, doc, findings = analyzed
    helper = tmp_path / "stall.ps1"
    script = preview._HELPER.read_text(encoding="utf-8")
    anchor = "$doc.ActiveWindow.View.Type=3"
    assert anchor in script
    helper.write_text(script.replace(anchor, anchor + "\n    Start-Sleep -Seconds 90", 1), encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(preview, "_HELPER", helper)
    monkeypatch.setattr(preview.tempfile, "tempdir", str(work))
    with pytest.raises(preview.PreviewError) as error:
        preview.convert_docx_preview(data, doc, findings, timeout_seconds=10)
    assert error.value.code == "PREVIEW_TIMEOUT"
    assert not list(work.iterdir())
