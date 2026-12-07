"""Validate native dialog filters with the actual bundled pywebview parser."""
import pytest
from webview.util import parse_file_type

from privataph.bridge.api import WebViewDialogProvider


@pytest.mark.parametrize("method,args", [
    ("open_txt_file", ()),
    ("open_file", ("all",)),
    ("open_pdf_file", ()),
    ("open_docx_file", ()),
    ("save_txt_file", ("redacted.txt",)),
    ("save_pdf_file", ("redacted.pdf",)),
    ("save_docx_file", ("redacted.docx",)),
])
def test_native_filters_parse_before_opening_dialog(tmp_path, method, args):
    selected = tmp_path / "synthetic.txt"
    calls = []

    class Window:
        def create_file_dialog(self, dialog_type, **kwargs):
            calls.append(kwargs)
            for file_type in kwargs["file_types"]:
                parse_file_type(file_type)
            return (str(selected),)

    provider = WebViewDialogProvider()
    provider.bind_window(Window())
    assert getattr(provider, method)(*args) == selected
    assert len(calls) == 1


def test_cancelled_txt_dialog_returns_no_path():
    class Window:
        def create_file_dialog(self, dialog_type, **kwargs):
            for file_type in kwargs["file_types"]:
                parse_file_type(file_type)
            return None

    provider = WebViewDialogProvider()
    provider.bind_window(Window())
    assert provider.open_txt_file() is None
