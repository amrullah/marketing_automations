"""Moved to design/compiler.py; re-exported so existing imports keep working."""

from ..design.compiler import (
    CompileInput,
    FontFaceFile,
    ResolvedFont,
    compile_document,
    curated,
)

__all__ = [
    "CompileInput",
    "FontFaceFile",
    "ResolvedFont",
    "compile_document",
    "curated",
]
