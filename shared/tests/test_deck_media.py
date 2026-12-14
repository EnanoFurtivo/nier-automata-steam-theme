"""The Deck lane's @media queries against the windows measured on the Deck and the TV. The
window table and the checks belong to the deck branch: bigpicture/dev/deck/media_check.py."""
import importlib.util

from shared.tests.helpers import BIGPICTURE

_spec = importlib.util.spec_from_file_location(
    "deck_media_check", BIGPICTURE / "dev" / "deck" / "media_check.py")
media_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(media_check)


def load_tests(loader, tests, pattern):
    return loader.loadTestsFromModule(media_check)
