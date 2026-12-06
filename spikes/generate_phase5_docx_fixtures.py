"""Deterministic generator for Phase 5 synthetic DOCX test fixtures.

All fixtures contain 100% synthetic placeholder names and numbers (zero real PII).
"""

from __future__ import annotations

import io
from pathlib import Path
import zipfile

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "tests" / "fixtures" / "phase5_docx"

_RELS_PACKAGE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>
"""


def _content_types(overrides: list[tuple[str, str]] | None = None, defaults: list[tuple[str, str]] | None = None) -> str:
    default_lines = [
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '  <Default Extension="xml" ContentType="application/xml"/>',
    ]
    for ext, ctype in defaults or []:
        default_lines.append(f'  <Default Extension="{ext}" ContentType="{ctype}"/>')

    override_lines = [
        '  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>',
    ]
    for part_name, ctype in overrides or []:
        override_lines.append(f'  <Override PartName="{part_name}" ContentType="{ctype}"/>')

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        + "\n".join(default_lines + override_lines)
        + "\n</Types>\n"
    )


def _wrap_document(body_inner: str, *, include_xmlns_r: bool = True) -> str:
    ns_r = '\n            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"' if include_xmlns_r else ""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        f"{ns_r}>\n"
        "  <w:body>\n"
        f"{body_inner}\n"
        "    <w:sectPr/>\n"
        "  </w:body>\n"
        "</w:document>\n"
    )


def _write_ordinary_split_runs_and_tables(dest: Path) -> None:
    body = """    <w:p>
      <w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">TIN: </w:t></w:r>
      <w:r><w:t>000</w:t></w:r>
      <w:r><w:rPr><w:color w:val="224488"/></w:rPr><w:t>-</w:t></w:r>
      <w:r><w:rPr><w:i/></w:rPr><w:t>111-222</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t>Applicant: José Niño</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t xml:space="preserve">Ref: 📄</w:t></w:r>
      <w:r><w:rPr><w:b/></w:rPr><w:t>0000</w:t></w:r>
      <w:r><w:t>1111</w:t></w:r>
      <w:r><w:rPr><w:u w:val="single"/></w:rPr><w:t>2222</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t>12345</w:t><w:br/><w:t>67890</w:t></w:r>
    </w:p>
    <w:tbl>
      <w:tr>
        <w:tc><w:p><w:r><w:t>TIN</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>0000</w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>11112222</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>PhilHealth PIN</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>00-111111111-2</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>Pag-IBIG MID</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>0000-1111-2222</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>SSS Number</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>0011111112</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>Notes</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>000011112222</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
    <w:tbl>
      <w:tr>
        <w:tc><w:p><w:r><w:t>TIN</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Unrelated middle cell</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>000011112222</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
    <w:p>
      <w:r><w:t xml:space="preserve">XML note: &lt;tag&gt; &amp; &quot;quotes&quot; &apos;apos&apos; | Mobile: </w:t></w:r>
      <w:r><w:t>09001112222</w:t></w:r>
    </w:p>"""
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types())
        zf.writestr("_rels/.rels", _RELS_PACKAGE)
        zf.writestr("word/document.xml", _wrap_document(body))


def _write_corrupt_malformed(dest: Path) -> None:
    dest.write_bytes(b"NOT A VALID DOCX ARCHIVE 000-111-222")


def _write_encrypted_ole2(dest: Path) -> None:
    ole2_header = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + (b"\x00" * 24)
    marker = "EncryptedPackage".encode("utf-16-le")
    dest.write_bytes(ole2_header + marker + (b"\x00" * 64))


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (64, 32), color=(210, 225, 240))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _write_image_only_docx(dest: Path) -> None:
    body = """    <w:p>
      <w:r>
        <w:drawing>
          <wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">
            <a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"/>
          </wp:inline>
        </w:drawing>
      </w:r>
    </w:p>"""
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types(defaults=[("png", "image/png")]))
        zf.writestr("_rels/.rels", _RELS_PACKAGE)
        zf.writestr("word/document.xml", _wrap_document(body))
        zf.writestr("word/media/image1.png", _make_png_bytes())


def _write_text_with_embedded_image(dest: Path) -> None:
    body = """    <w:p>
      <w:r><w:t>TIN: 000-111-222</w:t></w:r>
    </w:p>
    <w:p>
      <w:r>
        <w:drawing>
          <wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">
            <a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"/>
          </wp:inline>
        </w:drawing>
      </w:r>
    </w:p>"""
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types(defaults=[("png", "image/png")]))
        zf.writestr("_rels/.rels", _RELS_PACKAGE)
        zf.writestr("word/document.xml", _wrap_document(body))
        zf.writestr("word/media/logo.png", _make_png_bytes())


def _write_tracked_changes_docx(dest: Path) -> None:
    body = """    <w:p>
      <w:r><w:t xml:space="preserve">Applicant TIN: </w:t></w:r>
      <w:del w:id="1" w:author="SyntheticEditor"><w:r><w:delText>000-111-222</w:delText></w:r></w:del>
      <w:ins w:id="2" w:author="SyntheticEditor"><w:r><w:t>333-444-555</w:t></w:r></w:ins>
    </w:p>"""
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types())
        zf.writestr("_rels/.rels", _RELS_PACKAGE)
        zf.writestr("word/document.xml", _wrap_document(body))


def _write_textbox_drawing_docx(dest: Path) -> None:
    body = """    <w:p>
      <w:r><w:t>SYNTHETIC BODY TEXT</w:t></w:r>
    </w:p>
    <w:p>
      <w:r>
        <w:drawing>
          <w:txbxContent>
            <w:p><w:r><w:t>BOX TIN: 000-111-222</w:t></w:r></w:p>
          </w:txbxContent>
        </w:drawing>
      </w:r>
    </w:p>"""
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types())
        zf.writestr("_rels/.rels", _RELS_PACKAGE)
        zf.writestr("word/document.xml", _wrap_document(body))


def _write_header_footer_comments_docx(dest: Path) -> None:
    doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
  <Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/endnotes" Target="endnotes.xml"/>
</Relationships>
"""
    header_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:p><w:r><w:t>SYNTHETIC HEADER TIN: 000-111-222</w:t></w:r></w:p>
</w:hdr>
"""
    footer_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:p><w:r><w:t>SYNTHETIC FOOTER PAGE 1</w:t></w:r></w:p>
</w:ftr>
"""
    comments_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="1" w:author="SyntheticReviewer">
    <w:p><w:r><w:t>SYNTHETIC COMMENT NOTE</w:t></w:r></w:p>
  </w:comment>
</w:comments>
"""
    endnotes_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:endnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:endnote w:id="1">
    <w:p><w:r><w:t>SYNTHETIC ENDNOTE TEXT</w:t></w:r></w:p>
  </w:endnote>
</w:endnotes>
"""
    body = """    <w:p><w:r><w:t>Main body paragraph with TIN: 000-111-222</w:t></w:r></w:p>"""
    overrides = [
        ("/word/header1.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"),
        ("/word/footer1.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"),
        ("/word/comments.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"),
        ("/word/endnotes.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.endnotes+xml"),
    ]
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types(overrides=overrides))
        zf.writestr("_rels/.rels", _RELS_PACKAGE)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/document.xml", _wrap_document(body))
        zf.writestr("word/header1.xml", header_xml)
        zf.writestr("word/footer1.xml", footer_xml)
        zf.writestr("word/comments.xml", comments_xml)
        zf.writestr("word/endnotes.xml", endnotes_xml)


def _write_macro_embedded_docx(dest: Path) -> None:
    body = """    <w:p><w:r><w:t>SYNTHETIC MACRO DOC</w:t></w:r></w:p>"""
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types())
        zf.writestr("_rels/.rels", _RELS_PACKAGE)
        zf.writestr("word/document.xml", _wrap_document(body))
        zf.writestr("word/vbaProject.bin", b"SYNTHETIC-VBA-STUB")


def generate_all(out_dir: Path = OUT_DIR) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_ordinary_split_runs_and_tables(out_dir / "ordinary_split_runs_and_tables.docx")
    _write_corrupt_malformed(out_dir / "corrupt_malformed.docx")
    _write_encrypted_ole2(out_dir / "encrypted_ole2.docx")
    _write_image_only_docx(out_dir / "image_only.docx")
    _write_text_with_embedded_image(out_dir / "text_with_embedded_image.docx")
    _write_tracked_changes_docx(out_dir / "tracked_changes.docx")
    _write_textbox_drawing_docx(out_dir / "textbox_drawing.docx")
    _write_header_footer_comments_docx(out_dir / "header_footer_comments.docx")
    _write_macro_embedded_docx(out_dir / "macro_embedded.docx")


if __name__ == "__main__":
    generate_all()
    print(f"Generated Phase 5 DOCX fixtures in {OUT_DIR}")
