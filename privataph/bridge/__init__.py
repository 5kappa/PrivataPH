"""Allowlisted in-process desktop bridge exposing only documented operations."""

from privataph.bridge.api import DialogProvider, PrivataPHBridge, WebViewDialogProvider

__all__ = [
    "DialogProvider",
    "PrivataPHBridge",
    "WebViewDialogProvider",
]
