"""Shared paths and skips for the offline tests (run from the repo root)."""
import functools
import importlib.util
import sys
from pathlib import Path

SHARED = Path(__file__).resolve().parents[1]
REPO = SHARED.parent
BIGPICTURE = REPO / "bigpicture"
DESKTOP = REPO / "desktop"
THEMES = {"bigpicture": BIGPICTURE, "desktop": DESKTOP}
THEME = BIGPICTURE  # the Big Picture theme folder, which most tests check
FIXTURES = Path(__file__).resolve().parent / "fixtures"

# the build engine and the store tools (build, package, store_branch) import as top-level modules
sys.path.insert(0, str(SHARED / "dev"))

from build import DEFAULT_TRANSLATIONS  # noqa: E402

TRANSLATIONS = Path(DEFAULT_TRANSLATIONS)


def require_translations(testcase):
    if not TRANSLATIONS.is_file():
        testcase.skipTest("css_translations.json de CSS Loader no está instalado")


@functools.lru_cache(maxsize=None)
def theme_build(theme):
    """A theme's build wrapper (bigpicture/dev/build.py, desktop/dev/build.py) as a module."""
    path = THEMES[theme] / "dev" / "build.py"
    spec = importlib.util.spec_from_file_location(f"{theme}_build", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
