"""Static source analysis entry points."""

from .parser import SourceAnalysisError, analyze, analyze_path

__all__ = ["SourceAnalysisError", "analyze", "analyze_path"]
