"""Utilidades comunes para que los tests no alteren el entorno de GitHub Actions."""

import os
from contextlib import contextmanager
from unittest import mock


@contextmanager
def without_step_summary():
    """Quita GITHUB_STEP_SUMMARY solo durante la llamada y restaura el entorno después."""
    with mock.patch.dict(os.environ):
        os.environ.pop("GITHUB_STEP_SUMMARY", None)
        yield
