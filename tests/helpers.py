"""Shared paths and skips for the offline tests."""
import sys
from pathlib import Path

THEME = Path(__file__).resolve().parent.parent
TRANSLATIONS = THEME.parent / "css_translations.json"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

sys.path.insert(0, str(THEME / "dev"))


def require_translations(testcase):
    if not TRANSLATIONS.is_file():
        testcase.skipTest("css_translations.json de CSS Loader no está instalado")
