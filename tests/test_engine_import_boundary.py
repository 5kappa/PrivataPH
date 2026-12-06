"""Exercise the core in a fresh process with document/UI libraries unavailable."""

from pathlib import Path
import subprocess
import sys
import textwrap


def test_engine_recognition_does_not_import_document_parsers() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    script = textwrap.dedent("""
        import importlib.abc
        import sys

        sys.path.insert(0, sys.argv[1])
        blocked = {'pdfplumber', 'pdfminer', 'pypdf', 'docx2python', 'lxml', 'reportlab', 'webview'}
        attempted = []

        class BlockDocumentLibraries(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if fullname.split('.')[0] in blocked:
                    attempted.append(fullname)
                    raise ModuleNotFoundError('Document/UI library unavailable: ' + fullname)

        sys.meta_path.insert(0, BlockDocumentLibraries())
        from privataph.engine import RedactionEngine
        from privataph.documents import NormalizedDocument, import_paste_text
        from privataph.automata import compile_catalog
        from privataph.catalog import load_catalog

        engine = RedactionEngine(compile_catalog(load_catalog()))
        doc = import_paste_text('TIN: 000-111-222\\nAmbiguous: 000011112222\\nMobile: 09001112222')
        assert isinstance(doc, NormalizedDocument)
        result = engine.analyze_document(doc)
        assert len(result.findings) == 3
        assert result.findings[0].classification == 'BIR_TIN'
        assert result.findings[1].classification == 'OVERLAPPING_FORMATS'
        assert len(result.findings[1].possible_pattern_ids) > 1
        assert [u.redacted_text for u in result.sanitized.units] == [
            'TIN: [REDACTED]', 'Ambiguous: [REDACTED]', 'Mobile: [REDACTED]'
        ]
        assert engine.count_actionable_hits('TIN: [REDACTED]') == 0
        assert not attempted, attempted
        assert not any(name.split('.')[0] in blocked for name in sys.modules)
        assert 'privataph.documents.pdf_adapter' not in sys.modules
        assert 'privataph.documents.docx_adapter' not in sys.modules
        print('Core recognition succeeded without document/UI imports')
    """)
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(repo_root)],
        cwd=repo_root,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Core recognition succeeded" in result.stdout
