"""Compile a plain-language protocol into a design, and verify it before it starts."""

from .cli import main
from .compiler import Finding, Plan, Unclear, compile_protocol, describe, how_many
from .diagram import hasse_svg
from .language import Protocol, Treatment, Unit, read
from .structure import allocate, sources, strata

__all__ = [
    "Finding",
    "Plan",
    "Protocol",
    "Treatment",
    "Unclear",
    "Unit",
    "allocate",
    "compile_protocol",
    "describe",
    "hasse_svg",
    "how_many",
    "main",
    "read",
    "sources",
    "strata",
]
__version__ = "0.1.0"
