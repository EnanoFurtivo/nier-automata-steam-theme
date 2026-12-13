"""Every Steam class the theme styles still exists in the CSS Steam has loaded."""
import json
import tempfile

from tests.helpers import TRANSLATIONS, require_translations
from tests.live.base import LiveTestCase

import build  # noqa: E402  (dev/ is on sys.path via tests.helpers)
from dev.tools import names, steam  # noqa: E402

SELECTORS_JS = """(() => {
  const out = [];
  const walk = rules => { for (const r of rules) {
    if (r.selectorText) out.push(r.selectorText);
    if (r.cssRules) walk(r.cssRules);
  } };
  for (const ss of document.styleSheets) { try { walk(ss.cssRules); } catch (e) {} }
  return out.join('\\n');
})()"""


def used_names():
    with tempfile.TemporaryDirectory() as tmp:
        return sorted(build.build(build.SRC, tmp, str(TRANSLATIONS)).used)


def missing_from(text, friendly_names):
    """Names none of whose hashes appears in `text`."""
    return [n for n in friendly_names
            if not any(h in text for h in names.hashes_for(n))]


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
        css = "\n".join(steam.page(t).eval(SELECTORS_JS)
                        for t in (steam.BP, steam.QAM, steam.MAINMENU))
        missing = missing_from(css, wanted)
        # deferred stylesheets: fall back to presence in the live DOM
        if missing:
            found = set()
            for t in (steam.BP, steam.QAM, steam.MAINMENU):
                found.update(present_in_dom(steam.page(t), missing))
            missing = [n for n in missing if n not in found]
        self.assertEqual(missing, [], f"clases sin hash vigente en Steam: {missing}")
