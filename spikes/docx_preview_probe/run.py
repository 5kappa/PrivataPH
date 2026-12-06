"""Synthetic-only Word highlighting feasibility probe; never accepts user documents.

Run from the repository root with .venv/Scripts/python.exe spikes/docx_preview_probe/run.py.
Review PDFs deliberately remain in ignored local-data; this is not product cleanup.
"""
from __future__ import annotations

import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import zipfile
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE.parent))

from generate_phase5_docx_fixtures import _content_types, _RELS_PACKAGE
from privataph.automata import compile_catalog
from privataph.catalog import load_catalog
from privataph.documents.docx_adapter import import_docx_file
from privataph.engine import RedactionEngine, codepoint_to_utf16_offset


def paragraph(units, case_id):
    runs = units[0].get('source_runs')
    pieces = runs or [u['text'] for u in units]
    result = '<w:p>'
    if case_id == 'H07':
        # A 1-inch text area forces the 24pt identifier to wrap at its hyphens.
        result += '<w:pPr><w:ind w:right="7920"/></w:pPr>'
    for i, piece in enumerate(pieces):
        fmt = '<w:sz w:val="48"/>' if case_id == 'H07' else ''
        if runs and i > 0:
            fmt += ('<w:b/>', '<w:i/>', '<w:u w:val="single"/>')[i - 1]
        result += f'<w:r><w:rPr>{fmt}</w:rPr>'
        if not runs and i > 0:
            result += '<w:br/>'
        result += f'<w:t xml:space="preserve">{escape(piece)}</w:t></w:r>'
    return result + '</w:p>'


def fixture(case, path):
    groups = {}
    for unit in case['logical_units']:
        para_id = unit['unit_id'].split('_l')[0]
        groups.setdefault(para_id, []).append(unit)
    if case['id'] in ('H08', 'H09'):
        rows = {}
        for para_id, units in groups.items():
            _, row, col, _ = para_id.split('_')
            rows.setdefault(row, {}).setdefault(col, []).append(units)
        width = 4680 if case['id'] == 'H08' else 9360
        ncols = len(next(iter(rows.values())))
        body = '<w:tbl><w:tblPr><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>'
        body += f'<w:gridCol w:w="{width}"/>' * ncols + '</w:tblGrid>'
        for cells in rows.values():
            body += '<w:tr>'
            for paras in cells.values():
                body += f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>'
                body += ''.join(paragraph(units, case['id']) for units in paras) + '</w:tc>'
            body += '</w:tr>'
        body += '</w:tbl><w:p/>'
    else:
        body = ''.join(paragraph(units, case['id']) for units in groups.values())
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>' + body + '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
        '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/>'
        '</w:sectPr></w:body></w:document>'
    )
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in {'[Content_Types].xml': _content_types(), '_rels/.rels': _RELS_PACKAGE,
                           'word/document.xml': document}.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 6, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data.encode('utf-8'))


def prepare(root):
    cases = json.loads((HERE / 'expectations.json').read_text(encoding='utf-8'))['cases']
    engine = RedactionEngine(compile_catalog(load_catalog()))
    for case in cases:
        source = root / f"{case['id']}.docx"
        fixture(case, source)
        doc = import_docx_file(source, generation=1)
        assert [(u.unit_id, u.text) for u in doc.units if u.text] == [
            (u['unit_id'], u['text']) for u in case['logical_units']]
        assert not doc.warnings, (case['id'], [w.code for w in doc.warnings])
        result = engine.analyze_document(doc)
        assert [(f.unit_id, f.start, f.end) for f in result.findings] == [
            (f['unit_id'], *f['cp_span']) for f in case['expected_findings']], case['id']
        unit_by_id = {u.unit_id: u for u in doc.units}
        case['actual_findings'] = []
        for f in result.findings:
            unit = unit_by_id[f.unit_id]
            case['actual_findings'].append({
                'unit_id': f.unit_id, 'container': unit.anchors[0].container_id,
                'unit_text': unit.text, 'text': unit.text[f.start:f.end],
                'start': codepoint_to_utf16_offset(unit.text, f.start),
                'end': codepoint_to_utf16_offset(unit.text, f.end),
                'accepting_tag_count': len(f.accepting_tags),
            })
        if case['id'] == 'H05':
            assert len(result.findings[0].accepting_tags) > 1
        case['source_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    (root / 'inputs.json').write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding='utf-8')
    return cases


def process_command(command):
    ps = str(Path(os.environ['SYSTEMROOT']) / 'System32/WindowsPowerShell/v1.0/powershell.exe')
    return subprocess.check_output([ps, '-NoProfile', '-Command', command], text=True,
                                   creationflags=subprocess.CREATE_NO_WINDOW).strip()


def owned_word(owner, kill=False):
    pid = int(owner['pid'])
    # Only the recorded PID AND start time can be ended. Never stop by process name.
    return process_command(
        f"$p=Get-Process -Id {pid} -ErrorAction SilentlyContinue; "
        f"if ($p -and $p.ProcessName -eq 'WINWORD' -and "
        f"$p.StartTime.ToUniversalTime().ToString('o') -eq '{owner['startTime']}') {{ "
        + ("Stop-Process -Id $p.Id -Force; 'TERMINATED_OWNED'" if kill else "'ALIVE_OWNED'")
        + " } else { 'NOT_ALIVE_OR_NOT_OWNED' }")


def verify_pdfs(root, cases):
    import pdfplumber
    import pypdfium2 as pdfium
    from PIL import Image, ImageOps, ImageDraw

    tiles = []
    rows = []
    for case in cases:
        cid = case['id']
        paths = [root / f'{cid}-{kind}.pdf' for kind in ('baseline', 'highlighted')]
        with pdfplumber.open(paths[0]) as baseline, pdfplumber.open(paths[1]) as highlighted:
            assert len(baseline.pages) == len(highlighted.pages), cid
            max_delta = 0
            for a, b in zip(baseline.pages, highlighted.pages, strict=True):
                assert (a.width, a.height) == (b.width, b.height), cid
                assert len(a.chars) == len(b.chars), cid
                for c, d in zip(a.chars, b.chars, strict=True):
                    assert (c['text'], c['fontname'], c['size']) == (d['text'], d['fontname'], d['size']), cid
                    # Highlighting splits PDF text runs; measured x rounding was <0.06pt.
                    delta = max(abs(c[k] - d[k]) for k in ('x0', 'x1', 'top', 'bottom'))
                    max_delta = max(max_delta, delta)
                    assert delta <= 0.1, f'{cid}: glyph shift exceeds 0.1pt'
                    assert abs(c['top'] - d['top']) < 0.001, f'{cid}: line position changed'
            rects = [r for p in highlighted.pages for r in p.rects
                     if r['fill'] and r.get('non_stroking_color') == (1, 1, 0)]
            assert bool(rects) == bool(case['expected_exact_highlights']), cid
            marked_text = ''
            for page in highlighted.pages:
                yellow = [r for r in page.rects if r['fill'] and r.get('non_stroking_color') == (1, 1, 0)]
                for char in page.chars:
                    if any(r['x0'] <= (char['x0'] + char['x1']) / 2 <= r['x1'] and
                           r['top'] <= (char['top'] + char['bottom']) / 2 <= r['bottom'] for r in yellow):
                        marked_text += char['text']
                for rect in yellow:
                    covered = [c for c in page.chars if rect['x0'] <= (c['x0'] + c['x1']) / 2 <= rect['x1']
                               and rect['top'] <= (c['top'] + c['bottom']) / 2 <= rect['bottom']]
                    assert covered, f'{cid}: highlight paints empty area'
                    assert abs(rect['x0'] - min(c['x0'] for c in covered)) < 1, cid
                    assert abs(rect['x1'] - max(c['x1'] for c in covered)) < 1, cid
            excluded = {f['unit_id'] for f in case['expected_unmapped']}
            assert marked_text == ''.join(f['text'] for f in case['expected_findings']
                                          if f['unit_id'] not in excluded), f'{cid}: PDF highlight covers wrong text'
            if cid == 'H07':
                digits = [c for c in baseline.pages[0].chars if c['text'].isdigit()]
                assert len({round(c['top'], 1) for c in digits}) >= 2, 'H07 must wrap'
                assert len({round(r['top'], 1) for r in rects}) >= 2, 'H07 must paint multiple lines'
            rows.append({'id': cid, 'pdf_text_fonts_line_positions_unchanged': True,
                         'max_glyph_coordinate_delta_points': round(max_delta, 6),
                         'painted_text_and_bounds_verified': True,
                         'pages': len(baseline.pages), 'yellow_rectangles': len(rects)})
        pdf = pdfium.PdfDocument(paths[1])
        for i in range(len(pdf)):
            page = pdf[i]
            bitmap = page.render(scale=1)
            img = bitmap.to_pil().copy()
            # All fixture content is in the upper page; full-page files remain available.
            img.save(root / f'{cid}-page{i+1}.png')
            tile = ImageOps.pad(img.crop((45, 45, 570, 340)), (525, 295), color='white')
            ImageDraw.Draw(tile).text((5, 5), cid, fill='black')
            tiles.append(tile)
            bitmap.close()
            page.close()
        pdf.close()
    sheet = Image.new('RGB', (525 * 3, 295 * 4), '#cccccc')
    assert len(tiles) == 12
    for i, tile in enumerate(tiles):
        sheet.paste(tile, ((i % 3) * 525, (i // 3) * 295))
    sheet.save(root / 'highlight-contact-sheet.png')
    return rows


def main():
    output = REPO / 'local-data/docx-gate2-20261206'
    output.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='run-', dir=output))
    print(f'Synthetic experiment: {root}', flush=True)
    cases = prepare(root)
    if '--prepare-only' in sys.argv:
        print('12 fixture/detector checks passed; Word not started.', flush=True)
        return
    ps = str(Path(os.environ['SYSTEMROOT']) / 'System32/WindowsPowerShell/v1.0/powershell.exe')
    started = time.monotonic()
    proc = subprocess.Popen([ps, '-NoProfile', '-STA', '-File', str(HERE / 'highlight.ps1'),
                             '-Root', str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        stdout, stderr = proc.communicate()
    evidence = {'windows': platform.platform(), 'python': platform.python_version(),
                'library_versions': {name: version(name) for name in ('pdfplumber', 'pypdfium2', 'docx2python', 'lxml')},
                'probe_hashes': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in (HERE / 'run.py', HERE / 'highlight.ps1', HERE / 'expectations.json')},
                'helper_exit': proc.returncode, 'timed_out': timed_out,
                'elapsed_seconds': round(time.monotonic() - started, 3),
                'offline_proven': False, 'gate1_cleanup_accepted': False,
                'source_hashes_unchanged': all(hashlib.sha256((root / f"{c['id']}.docx").read_bytes()).hexdigest()
                                               == c['source_sha256'] for c in cases)}
    owner_path = root / 'owner.json'
    if owner_path.exists():
        owner = json.loads(owner_path.read_text(encoding='utf-8-sig'))
        evidence['word'] = owner
        evidence['word_after_exit'] = owned_word(owner)
        if evidence['word_after_exit'] == 'ALIVE_OWNED':
            evidence['forced_cleanup'] = owned_word(owner, kill=True)
    # Probe uses synthetic files exclusively; omit potential COM document text from diagnostics.
    evidence['helper_error_present'] = bool(stderr)
    (root / 'evidence.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')
    if proc.returncode or timed_out:
        print(json.dumps(evidence), flush=True)
        raise RuntimeError(f'Synthetic probe failed; inspect {root}. No gate has passed.')
    try:
        evidence['pdf_checks'] = verify_pdfs(root, cases)
    except Exception as error:
        evidence['pdf_verification_error_type'] = type(error).__name__
        (root / 'evidence.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')
        raise
    evidence['automated_checks_passed'] = True
    evidence['visual_review'] = 'Pending; automated success does not mark acceptance complete.'
    (root / 'evidence.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')
    print(json.dumps(evidence), flush=True)
    print('Review PDFs deliberately retained. Visual review still required.', flush=True)


if __name__ == '__main__':
    main()
