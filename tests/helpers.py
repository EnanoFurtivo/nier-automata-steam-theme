"""Shared paths and skips for the offline tests."""
import sys
from pathlib import Path

THEME = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"

sys.path.insert(0, str(THEME / "dev"))

from build import DEFAULT_TRANSLATIONS  # noqa: E402

TRANSLATIONS = Path(DEFAULT_TRANSLATIONS)


def require_translations(testcase):
    if not TRANSLATIONS.is_file():
        testcase.skipTest("css_translations.json de CSS Loader no está instalado")
