"""Measure staged Git blobs and enforce size budgets."""

from .git import RepositoryError, read_snapshots
from .report import Budgets, analyze

__all__ = ["Budgets", "RepositoryError", "analyze", "read_snapshots"]
__version__ = "1.0.0"
