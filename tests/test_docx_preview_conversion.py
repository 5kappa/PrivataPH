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


def fake_helper(monkeypatch, tmp_path, findings, *, stall=False, cleanup_ok=True, no_owner=False, finding_pages=None):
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
                "finding_pages": ({f.finding_id: 0 for f in findings} if finding_pages is None else finding_pages),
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
    assert result.finding_pages == tuple((f.finding_id, 0) for f in findings)
    assert b"SYNTHETIC ORIGINAL CONTENT" in result.pdf_bytes
    assert "SYNTHETIC ORIGINAL CONTENT" not in repr(result)
    assert not calls[0].root.exists()


@pytest.mark.parametrize("pages", [[], {"unknown": 0}, {"f0": True}, {"f0": -1}, {"f0": 1}, {"f0": "0"}])
def test_invalid_page_targets_rejected_and_cleaned(analyzed, monkeypatch, tmp_path, pages):
    data, doc, findings = analyzed
    calls = fake_helper(monkeypatch, tmp_path, findings, finding_pages=pages)
    with pytest.raises(preview.PreviewError) as error:
        preview.convert_docx_preview(data, doc, findings)
    assert error.value.code == "PREVIEW_CONVERSION_FAILED"
    assert not calls[0].root.exists()


def test_missing_page_targets_preserve_highlights(analyzed, monkeypatch, tmp_path):
    data, doc, findings = analyzed
    fake_helper(monkeypatch, tmp_path, findings, finding_pages={})
    result = preview.convert_docx_preview(data, doc, findings)
    assert result.mapped_ids == tuple(f.finding_id for f in findings)
    assert result.finding_pages == ()


@pytest.mark.parametrize("failure", ["timeout", "cancel", "cleanup", "no_owner", "size"])
def test_safe_failures_always_clear_owned_files(analyzed, monkeypatch, tmp_path, failure):
    data, doc, findings = analyzed
    calls = fake_helper(monkeypatch, tmp_path, findings, stall=failure in ("timeout", "cancel", "no_owner"),
                        cleanup_ok=failure != "cleanup", no_owner=failure == "no_owner")
    checked = []

    def cancelled():
        checked.append(True)
        return len(checked) > 2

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
    assert result.unmapped_ids == ()
    assert result.mapped_ids == tuple(f.finding_id for f in findings)
    pages, text = highlighted_text(result.pdf_bytes)
    assert pages == result.page_count == 1
    assert dict(result.finding_pages) == {fid: 0 for fid in result.mapped_ids}
    expected = ["000-111-222", "000011112222", "000011112222", "00-111111111-2",
                "0000-1111-2222", "0011111112", "000011112222", "000011112222", "09001112222"]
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
def test_real_word_page_targets_follow_physical_pdf_pages(engine, tmp_path, monkeypatch):
    data = two_paragraphs("TIN: 000-111-222", "Ref: \U0001f4c4000-111-222")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        body = etree.fromstring(archive.read("word/document.xml"))
    properties = etree.Element(f'{{{NS["w"]}}}pPr')
    etree.SubElement(properties, f'{{{NS["w"]}}}pageBreakBefore')
    body[0][1].insert(0, properties)
    section = etree.SubElement(body[0], f'{{{NS["w"]}}}sectPr')
    numbering = etree.SubElement(section, f'{{{NS["w"]}}}pgNumType')
    numbering.set(f'{{{NS["w"]}}}start', "7")
    data = package_document(body)
    doc = import_docx_bytes(data)
    findings = engine.analyze_document(doc).findings
    assert len(findings) == 2
    monkeypatch.setattr(preview.tempfile, "tempdir", str(tmp_path))
    result = preview.convert_docx_preview(data, doc, findings)
    assert result.page_count == 2
    assert dict(result.finding_pages) == {findings[0].finding_id: 0, findings[1].finding_id: 1}
    with pdfplumber.open(io.BytesIO(result.pdf_bytes)) as pdf:
        assert all("000-111-222" in page.extract_text() for page in pdf.pages)
    assert not list(tmp_path.iterdir())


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


def table_document(layout):
    body = etree.fromstring(f'<w:document xmlns:w="{NS["w"]}"><w:body/></w:document>')
    table = None
    for index in range(2):
        if index == 0 or layout != "single":
            if index and layout == "separated":
                paragraph = etree.SubElement(body[0], f'{{{NS["w"]}}}p')
                run = etree.SubElement(paragraph, f'{{{NS["w"]}}}r')
                etree.SubElement(run, f'{{{NS["w"]}}}t').text = "Synthetic table separator"
            table = etree.SubElement(body[0], f'{{{NS["w"]}}}tbl')
        row = etree.SubElement(table, f'{{{NS["w"]}}}tr')
        for text in ("TIN", "000-111-222"):
            cell = etree.SubElement(row, f'{{{NS["w"]}}}tc')
            paragraph = etree.SubElement(cell, f'{{{NS["w"]}}}p')
            run = etree.SubElement(paragraph, f'{{{NS["w"]}}}r')
            etree.SubElement(run, f'{{{NS["w"]}}}t').text = text
    return package_document(body)


def test_table_bookmarks_preserve_source_structure_and_existing_markers(analyzed):
    data, _, findings = analyzed
    with zipfile.ZipFile(io.BytesIO(data)) as original:
        root = etree.fromstring(original.read("word/document.xml"))
    paragraph = root.find("./w:body/w:tbl/w:tr/w:tc/w:p", NS)
    paragraph.insert(0, etree.Element(f'{{{NS["w"]}}}bookmarkStart',
                                   {f'{{{NS["w"]}}}id': "0", f'{{{NS["w"]}}}name': "PrivataPH_preview_1"}))
    paragraph.append(etree.Element(f'{{{NS["w"]}}}bookmarkEnd', {f'{{{NS["w"]}}}id': "0"}))
    data = package_document(root)
    marked, names = preview._bookmark_table_paragraphs(data, findings, [[2] * 5, [3]])
    assert names and "PrivataPH_preview_1" not in names.values()
    with zipfile.ZipFile(io.BytesIO(data)) as original, zipfile.ZipFile(io.BytesIO(marked)) as converted:
        assert original.namelist() == converted.namelist()
        for name in original.namelist():
            if name != "word/document.xml":
                assert original.read(name) == converted.read(name)
        marked_root = etree.fromstring(converted.read("word/document.xml"))
    starts = marked_root.findall(".//w:bookmarkStart", NS)
    assert len({node.get(f'{{{NS["w"]}}}id') for node in starts}) == len(starts)
    added_ids = {node.get(f'{{{NS["w"]}}}id') for node in starts
                 if node.get(f'{{{NS["w"]}}}name') in names.values()}
    for node in marked_root.findall(".//w:bookmarkStart", NS) + marked_root.findall(".//w:bookmarkEnd", NS):
        if node.get(f'{{{NS["w"]}}}id') in added_ids:
            node.getparent().remove(node)
    assert etree.tostring(marked_root, method="c14n") == etree.tostring(root, method="c14n")
    assert import_docx_bytes(marked).units == import_docx_bytes(data).units


def test_table_bookmarks_reject_changed_source_shape(engine):
    data = table_document("single")
    findings = engine.analyze_document(import_docx_bytes(data)).findings
    with pytest.raises(preview.PreviewError) as error:
        preview._bookmark_table_paragraphs(data, findings, [[2]])
    assert error.value.code == "PREVIEW_UNSUPPORTED"


@word
@pytest.mark.parametrize("layout", ["single", "separated", "adjacent"])
def test_real_word_table_layout_keeps_every_finding_mapped(engine, tmp_path, monkeypatch, layout):
    data = table_document(layout)
    doc = import_docx_bytes(data)
    findings = engine.analyze_document(doc).findings
    assert len(findings) == 2
    assert all(doc_unit.text == "000-111-222" for doc_unit in doc.units
               if doc_unit.unit_id in {f.unit_id for f in findings})

    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(preview.tempfile, "tempdir", str(work))
    result = preview.convert_docx_preview(data, doc, findings)
    pages, text = highlighted_text(result.pdf_bytes)
    assert not list(work.iterdir())
    assert result.mapped_ids == tuple(f.finding_id for f in findings)
    assert result.unmapped_ids == ()
    assert dict(result.finding_pages) == {f.finding_id: 0 for f in findings}
    assert pages == 1 and "".join(text.split()) == "000-111-222000-111-222"


@word
def test_real_word_table_mismatch_does_not_steal_identical_cell(engine, tmp_path, monkeypatch):
    data = table_document("adjacent")
    doc = import_docx_bytes(data)
    findings = engine.analyze_document(doc).findings
    with zipfile.ZipFile(io.BytesIO(data)) as original:
        root = etree.fromstring(original.read("word/document.xml"))
    root.findall("./w:body/w:tbl/w:tr/w:tc/w:p/w:r/w:t", NS)[1].text = "000-111-223"
    monkeypatch.setattr(preview.tempfile, "tempdir", str(tmp_path))
    result = preview.convert_docx_preview(package_document(root), doc, findings)
    assert result.unmapped_ids == (findings[0].finding_id,)
    assert result.mapped_ids == (findings[1].finding_id,)
    assert dict(result.finding_pages) == {findings[1].finding_id: 0}
    assert "".join(highlighted_text(result.pdf_bytes)[1].split()) == "000-111-222"
    assert not list(tmp_path.iterdir())


@word
def test_real_word_table_bookmarks_target_later_page(engine, tmp_path, monkeypatch):
    data = table_document("separated")
    with zipfile.ZipFile(io.BytesIO(data)) as original:
        root = etree.fromstring(original.read("word/document.xml"))
    separator = root.find("./w:body/w:p", NS)
    properties = etree.Element(f'{{{NS["w"]}}}pPr')
    etree.SubElement(properties, f'{{{NS["w"]}}}pageBreakBefore')
    separator.insert(0, properties)
    data = package_document(root)
    doc = import_docx_bytes(data)
    findings = engine.analyze_document(doc).findings
    assert len(findings) == 2
    monkeypatch.setattr(preview.tempfile, "tempdir", str(tmp_path))
    result = preview.convert_docx_preview(data, doc, findings)
    assert result.page_count == 2 and result.unmapped_ids == ()
    assert dict(result.finding_pages) == {findings[0].finding_id: 0, findings[1].finding_id: 1}
    assert "".join(highlighted_text(result.pdf_bytes)[1].split()) == "000-111-222000-111-222"
    assert not list(tmp_path.iterdir())


@word
def test_real_word_table_bookmark_preserves_hard_break_and_unicode_offsets(engine, tmp_path, monkeypatch):
    data = table_document("single")
    with zipfile.ZipFile(io.BytesIO(data)) as original:
        root = etree.fromstring(original.read("word/document.xml"))
    table = root.find("./w:body/w:tbl", NS)
    table.remove(table.findall("w:tr", NS)[1])
    cell = table.findall("./w:tr/w:tc", NS)[1]
    cell.insert(0, etree.Element(f'{{{NS["w"]}}}p'))
    paragraph = cell.findall("w:p", NS)[1]
    run = paragraph.find("w:r", NS)
    run.find("w:t", NS).text = "Ref: \U0001f4c4000011112222"
    etree.SubElement(run, f'{{{NS["w"]}}}br')
    etree.SubElement(run, f'{{{NS["w"]}}}t').text = "Again: \U0001f4c4000011112222"
    data = package_document(root)
    doc = import_docx_bytes(data)
    findings = engine.analyze_document(doc).findings
    assert [f.unit_id for f in findings] == ["t0_r0_c1_p1_l0", "t0_r0_c1_p1_l1"]
    monkeypatch.setattr(preview.tempfile, "tempdir", str(tmp_path))
    result = preview.convert_docx_preview(data, doc, findings)
    assert result.unmapped_ids == ()
    assert dict(result.finding_pages) == {f.finding_id: 0 for f in findings}
    assert "".join(highlighted_text(result.pdf_bytes)[1].split()) == "000011112222000011112222"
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
