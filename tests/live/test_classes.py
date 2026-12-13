"""Every Steam class the theme styles still exists in the CSS Steam has loaded."""
import json
import tempfile

from tests.helpers import TRANSLATIONS, require_translations
from tests.live.base import LiveTestCase

import build  # noqa: E402  (dev/ is on sys.path via tests.helpers)
from dev.tools import names, steam  # noqa: E402

# Only Steam's own stylesheets count: they are <link> elements. Everything injected as
# <style> (CSS Loader themes carry class="css-loader-style" and already hold the translated
# hashes; Decky plugins such as SteamGridDB add their own) is skipped, otherwise the theme
# would "prove" its own classes exist.
SELECTORS_JS = """(() => {
  const out = [];
  const walk = rules => { for (const r of rules) {
    if (r.selectorText) out.push(r.selectorText);
    if (r.cssRules) walk(r.cssRules);
  } };
  for (const ss of document.styleSheets) {
    if (!ss.ownerNode || ss.ownerNode.tagName !== 'LINK') continue;
    try { walk(ss.cssRules); } catch (e) {}
  }
  return out.join('\\n');
})()"""

# Names whose hash is in no Steam stylesheet yet (deferred CSS). test_screens re-checks
# them against the DOM after its walk (test_zz_deferred_classes) and fails if still absent.
# PENDING_SCANNED says the scan really ran: test_screens run alone skips that check instead
# of passing on an empty set.
PENDING_DOM = set()
PENDING_SCANNED = []


def used_names():
    with tempfile.TemporaryDirectory() as tmp:
        return sorted(build.build(build.SRC, tmp, str(TRANSLATIONS)).used)


def missing_from(text, friendly_names, hashes_for=names.hashes_for):
    """Names none of whose hashes appears in `text`."""
    return [n for n in friendly_names
            if not any(h in text for h in hashes_for(n))]


def steam_css(titles=(steam.BP, steam.QAM, steam.MAINMENU)):
    return "\n".join(steam.page(t).eval(SELECTORS_JS) for t in titles)


def present_in_dom(page, friendly_names):
    """Names that match at least one element in `page` right now."""
    sels = {n: names.selector("." + n) for n in friendly_names}
    return page.eval(f"""(() => {{
      const sels = {json.dumps(sels)};
      return Object.keys(sels).filter(n => document.querySelector(sels[n]));
    }})()""")


class ClassesTest(LiveTestCase):
    def test_every_used_class_exists_in_steam_css(self):
        require_translations(self)
        wanted = used_names()
        self.assertGreater(len(wanted), 50)
        missing = missing_from(steam_css(), wanted)
        # deferred stylesheets: try the live DOM now, and let test_screens retry after its walk
        if missing:
            found = set()
            for t in (steam.BP, steam.QAM, steam.MAINMENU):
                found.update(present_in_dom(steam.page(t), missing))
            missing = [n for n in missing if n not in found]
        PENDING_DOM.clear()
        PENDING_DOM.update(missing)
        PENDING_SCANNED.append(True)

    def test_scan_ignores_injected_style_sheets_and_flags_bogus_names(self):
        bp = steam.page(steam.BP)
        marker = "_nierFakeInjectedHash9x"
        bp.eval("""(() => { const s = document.createElement('style');
          s.id = 'nier-test-fake'; s.className = 'css-loader-style';
          s.textContent = '.%s { color: red }'; document.head.appendChild(s); })()""" % marker)
        try:
            css = steam_css((steam.BP,))
        finally:
            bp.eval("document.getElementById('nier-test-fake')?.remove()")
        self.assertNotIn(marker, css)
        self.assertGreater(len(css), 100000)
        fake = {"bogus": ["_zzNoSuchHash0000"], "stale": ["_zzOnlyPreviousHash11"]}
        self.assertEqual(missing_from(css, list(fake), fake.get), ["bogus", "stale"])
        real = next(iter(used_names()))
        self.assertEqual(missing_from(css, [real]), [])
