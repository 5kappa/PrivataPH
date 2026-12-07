"""Narrow allowlisted bridge API for pywebview `js_api`."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, Sequence

from privataph.application import PrivataPHService, ServiceError


class DialogProvider(Protocol):
    """Abstraction over native open/save/confirmation dialogs owned by Python."""

    def open_txt_file(self) -> Path | None: ...

    def open_pdf_file(self) -> Path | None: ...

    def open_docx_file(self) -> Path | None: ...

    def open_file(self, file_filter: str = "all") -> Path | None: ...

    def save_txt_file(self, suggested_name: str) -> Path | None: ...

    def save_pdf_file(self, suggested_name: str) -> Path | None: ...

    def save_docx_file(self, suggested_name: str) -> Path | None: ...

    def confirm_overwrite(self, filename: str) -> bool: ...


class WebViewDialogProvider:
    """Native dialog provider backed by a pywebview Window."""

    def __init__(self) -> None:
        self._window: Any = None

    def bind_window(self, window: Any) -> None:
        self._window = window

    def open_txt_file(self) -> Path | None:
        return self.open_file("txt")

    def open_pdf_file(self) -> Path | None:
        return self.open_file("pdf")

    def open_docx_file(self) -> Path | None:
        return self.open_file("docx")

    def open_file(self, file_filter: str = "all") -> Path | None:
        if self._window is None:
            raise ServiceError("WINDOW_UNAVAILABLE", "Desktop window is not active.")
        import webview

        if file_filter == "docx":
            file_types = ("Word Documents (*.docx)",)
        elif file_filter == "pdf":
            file_types = ("PDF Documents (*.pdf)",)
        elif file_filter == "txt":
            # pywebview filter descriptions reject hyphens, including in UTF-8.
            file_types = ("UTF8 Text Files (*.txt)",)
        else:
            file_types = (
                "Supported Documents (*.txt;*.pdf;*.docx)",
                "Word Documents (*.docx)",
                "PDF Documents (*.pdf)",
                "UTF8 Text Files (*.txt)",
            )

        result = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=False,
            file_types=file_types,
        )
        return _first_dialog_path(result)

    def save_txt_file(self, suggested_name: str) -> Path | None:
        if self._window is None:
            raise ServiceError("WINDOW_UNAVAILABLE", "Desktop window is not active.")
        import webview

        result = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=suggested_name,
            file_types=("UTF8 Text Files (*.txt)",),
        )
        return _first_dialog_path(result)

    def save_pdf_file(self, suggested_name: str) -> Path | None:
        if self._window is None:
            raise ServiceError("WINDOW_UNAVAILABLE", "Desktop window is not active.")
        import webview

        result = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=suggested_name,
            file_types=("PDF Documents (*.pdf)",),
        )
        return _first_dialog_path(result)

    def save_docx_file(self, suggested_name: str) -> Path | None:
        if self._window is None:
            raise ServiceError("WINDOW_UNAVAILABLE", "Desktop window is not active.")
        import webview

        result = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=suggested_name,
            file_types=("Word Documents (*.docx)",),
        )
        return _first_dialog_path(result)

    def confirm_overwrite(self, filename: str) -> bool:
        if self._window is None:
            return False
        return bool(
            self._window.create_confirmation_dialog(
                "Confirm Destination Replacement",
                f"The destination file '{filename}' already exists. Replace it with the verified sanitized output?",
            )
        )


def _first_dialog_path(result: object) -> Path | None:
    if result is None:
        return None
    if isinstance(result, str):
        cleaned = result.strip()
        return Path(cleaned) if cleaned else None
    if isinstance(result, Sequence) and len(result) > 0:
        first = str(result[0]).strip()
        return Path(first) if first else None
    return None


def _ok_envelope(
    data: Any,
    *,
    generation: int | None = None,
) -> dict[str, Any]:
    return {
        "ok": True,
        "generation": generation,
        "data": data,
        "error": None,
    }


def _err_envelope(
    code: str,
    message: str,
    *,
    generation: int | None = None,
) -> dict[str, Any]:
    return {
        "ok": False,
        "generation": generation,
        "data": None,
        "error": {
            "code": code,
            "message": message,
        },
    }


class PrivataPHBridge:
    """Allowlisted pywebview js_api object exposing exactly the 11 documented operations."""

    __slots__ = ("_service", "_dialog_provider")

    def __init__(
        self,
        service: PrivataPHService,
        dialog_provider: DialogProvider,
    ) -> None:
        self._service = service
        self._dialog_provider = dialog_provider

    def catalog_summary(self) -> dict[str, Any]:
        """Return available pattern IDs, policy metadata, and privacy disclaimers."""
        try:
            return _ok_envelope(self._service.catalog_summary())
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message)
        except Exception:
            return _err_envelope("INTERNAL_ERROR", "Unable to load catalog summary.")

    def open_file(self, file_filter: str = "all") -> dict[str, Any]:
        """Open a native file dialog on Python's side and start import/analysis."""
        try:
            if not isinstance(file_filter, str) or file_filter not in ("all", "txt", "pdf", "docx"):
                return _err_envelope(
                    "INVALID_ARGUMENT",
                    "File filter must be one of: all, txt, pdf, docx.",
                )
            if file_filter == "docx" and hasattr(self._dialog_provider, "open_docx_file"):
                selected = self._dialog_provider.open_docx_file()
            elif file_filter == "pdf" and hasattr(self._dialog_provider, "open_pdf_file"):
                selected = self._dialog_provider.open_pdf_file()
            elif file_filter == "txt" and hasattr(self._dialog_provider, "open_txt_file"):
                selected = self._dialog_provider.open_txt_file()
            elif hasattr(self._dialog_provider, "open_file"):
                selected = self._dialog_provider.open_file(file_filter)
            else:
                selected = self._dialog_provider.open_txt_file()

            if selected is None:
                return _ok_envelope({"cancelled": True})
            status = self._service.open_file_path(selected)
            return _ok_envelope(status.to_dict(), generation=status.generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message)
        except Exception:
            return _err_envelope("INTERNAL_ERROR", "Unable to open the selected file.")

    def submit_text(self, text: str) -> dict[str, Any]:
        """Submit pasted plain text for local normalization, scanning, and review."""
        try:
            status = self._service.submit_text(text)
            return _ok_envelope(status.to_dict(), generation=status.generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message)
        except Exception:
            return _err_envelope("INTERNAL_ERROR", "Unable to submit pasted text.")

    def operation_status(self, generation: int) -> dict[str, Any]:
        """Return bounded status and safe errors for the given session generation."""
        gen_arg = generation if type(generation) is int else None
        try:
            status = self._service.operation_status(generation)
            return _ok_envelope(status.to_dict(), generation=status.generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message, generation=gen_arg)
        except Exception:
            return _err_envelope(
                "INTERNAL_ERROR",
                "Unable to read operation status.",
                generation=gen_arg,
            )

    def review(self, generation: int) -> dict[str, Any]:
        """Return complete admitted review content, findings, and coverage warnings."""
        gen_arg = generation if type(generation) is int else None
        try:
            data = self._service.get_review(generation)
            return _ok_envelope(data, generation=generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message, generation=gen_arg)
        except Exception:
            return _err_envelope(
                "INTERNAL_ERROR",
                "Unable to load document review.",
                generation=gen_arg,
            )

    def docx_preview(self, generation: int, start: bool = False) -> dict[str, Any]:
        try:
            return _ok_envelope(self._service.docx_preview(generation, start), generation=generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message, generation=generation if type(generation) is int else None)
        except Exception:
            return _err_envelope("PREVIEW_FAILED", "Unable to load original pages.")

    def docx_preview_page(self, generation: int, page_index: int) -> dict[str, Any]:
        try:
            return _ok_envelope(self._service.docx_preview_page(generation, page_index), generation=generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message, generation=generation if type(generation) is int else None)
        except Exception:
            return _err_envelope("PREVIEW_FAILED", "Unable to render the original page.")

    def automaton_view(self, pattern_id: str, stage: str) -> dict[str, Any]:
        """Return a bounded educational view of a catalog-generated automaton stage."""
        try:
            data = self._service.automaton_view(pattern_id, stage)
            return _ok_envelope(data)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message)
        except Exception:
            return _err_envelope("INTERNAL_ERROR", "Unable to load automaton view.")

    def trace(self, generation: int, finding_id: str | None = None) -> dict[str, Any]:
        """Return a bounded privacy-safe execution trace for a document or finding."""
        gen_arg = generation if type(generation) is int else None
        try:
            data = self._service.get_trace(generation, finding_id)
            return _ok_envelope(data, generation=generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message, generation=gen_arg)
        except Exception:
            return _err_envelope(
                "INTERNAL_ERROR",
                "Unable to load runtime trace.",
                generation=gen_arg,
            )

    def confirm_review(
        self,
        generation: int,
        acknowledged_warning_codes: Sequence[str],
    ) -> dict[str, Any]:
        """Confirm review and verify all acknowledgeable warnings are acknowledged."""
        gen_arg = generation if type(generation) is int else None
        try:
            data = self._service.confirm_review(generation, acknowledged_warning_codes)
            return _ok_envelope(data, generation=generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message, generation=gen_arg)
        except Exception:
            return _err_envelope(
                "INTERNAL_ERROR",
                "Unable to confirm review.",
                generation=gen_arg,
            )

    def export(self, generation: int, format: str = "txt") -> dict[str, Any]:
        """Select a safe destination and return accepted background-export status."""
        gen_arg = generation if type(generation) is int else None
        try:
            self._service.check_export_preconditions(generation, format)
            if format == "docx":
                destination = self._dialog_provider.save_docx_file("sanitized-document.docx")
            elif format == "pdf":
                destination = self._dialog_provider.save_pdf_file("sanitized-document.pdf")
            else:
                destination = self._dialog_provider.save_txt_file("sanitized-document.txt")
            if destination is None:
                return _ok_envelope({"cancelled": True}, generation=generation)

            is_source, exists = self._service.check_destination_path(
                generation, destination
            )
            if is_source:
                return _err_envelope(
                    "SOURCE_PATH_FORBIDDEN",
                    "Export destination cannot overwrite the selected source file.",
                    generation=gen_arg,
                )

            allow_overwrite = False
            if exists:
                confirmed = self._dialog_provider.confirm_overwrite(destination.name)
                if not confirmed:
                    return _ok_envelope({"cancelled": True}, generation=generation)
                allow_overwrite = True

            status = self._service.export_document(
                generation,
                format,
                destination,
                allow_overwrite=allow_overwrite,
            )
            return _ok_envelope(status.to_dict(), generation=generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message, generation=gen_arg)
        except Exception:
            return _err_envelope(
                "INTERNAL_ERROR",
                "Export failed safely.",
                generation=gen_arg,
            )

    def cancel(self, generation: int) -> dict[str, Any]:
        """Cancel the active operation and invalidate its generation."""
        gen_arg = generation if type(generation) is int else None
        try:
            status = self._service.cancel(generation)
            return _ok_envelope(status.to_dict(), generation=status.generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message, generation=gen_arg)
        except Exception:
            return _err_envelope(
                "INTERNAL_ERROR",
                "Unable to cancel operation.",
                generation=gen_arg,
            )

    def close_document(self, generation: int) -> dict[str, Any]:
        """Close the active document and clear session-scoped state."""
        gen_arg = generation if type(generation) is int else None
        try:
            status = self._service.close_document(generation)
            return _ok_envelope(status.to_dict(), generation=status.generation)
        except ServiceError as exc:
            return _err_envelope(exc.code, exc.safe_message, generation=gen_arg)
        except Exception:
            return _err_envelope(
                "INTERNAL_ERROR",
                "Unable to close document.",
                generation=gen_arg,
            )
