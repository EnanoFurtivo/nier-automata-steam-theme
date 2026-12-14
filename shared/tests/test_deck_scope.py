"""The Deck lane's CSS (bigpicture/dev/src/deck/**) applies by viewport, never by device: every
rule sits inside an @media block, so a docked Deck on a TV gets the TV look. Which query is up
to the deck branch (it measures the Deck's real viewport); any @media counts."""
import unittest

from shared.tests.helpers import BIGPICTURE

DECK_SRC = BIGPICTURE / "dev" / "src" / "deck"
# blocks that only group other rules: what they hold still needs an @media around it
TRANSPARENT = ("@supports", "@container", "@layer", "@scope")


def _strip_comments(css):
    """The CSS without comments; strings are kept as they are (a /* inside one is text)."""
    out, i, quote = [], 0, None
    while i < len(css):
        ch = css[i]
        if quote:
            out.append(ch)
            if ch == "\\" and i + 1 < len(css):
                out.append(css[i + 1])
                i += 1
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            out.append(ch)
        elif css.startswith("/*", i):
            end = css.find("*/", i + 2)
            end = len(css) if end < 0 else end + 2
            out.append("\n" * css.count("\n", i, end))  # keep line numbers
            i = end
            continue
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def unscoped(css):
    """Rules (style rules, @font-face, @keyframes, statements such as @import...) that have no
    @media block around them, as (line, text) pairs."""
    css = _strip_comments(css)
    found, stack, buf, quote = [], [], "", None
    line = 1

    def scoped():
        return any(p.startswith("@media") for p in stack)

    def opaque():  # inside @keyframes, @font-face...: their inner blocks are not rules
        return any(p.startswith("@") and not p.startswith(("@media",) + TRANSPARENT)
                   for p in stack)

    for ch in css:
        if quote:
            buf += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            buf += ch
            continue
        if ch == "\n":
            line += 1
        if ch == "{":
            prelude = " ".join(buf.split())
            is_container = prelude.startswith(("@media",) + TRANSPARENT)
            if not is_container and not opaque() and not scoped():
                found.append((line, prelude))
            stack.append(prelude)
            buf = ""
        elif ch == "}":
            if stack:
                stack.pop()
            buf = ""
        elif ch == ";":
            text = " ".join(buf.split())
            if text and not stack:
                found.append((line, text))  # a statement at the top level (@import, @layer a;...)
            buf = ""
        else:
            buf += ch
    if buf.strip():
        found.append((line, " ".join(buf.split())))
    return found


class UnscopedTest(unittest.TestCase):
    """The checker itself, on made-up CSS."""

    def test_cases(self):
        ok = (
            "",
            "/* only a header { .a { color: red } } */\n",
            "@media (max-width: 1280px) { .a { color: red } }",
            "@media (a) { @media (b) { .a { color: red } } .b { color: red } }",
            "@supports (display: grid) { @media (a) { .a { color: red } } }",
            "@media (a) { @keyframes k { from { opacity: 0 } to { opacity: 1 } } }",
            "@media (a) { @font-face { font-family: x; src: url(x.woff2) } }",
            '@media (a) { .a::before { content: "} .b {" } }',
            "@media (a) { .a { color: red; &:hover { color: blue } } }",
        )
        for css in ok:
            self.assertEqual(unscoped(css), [], css)
        bad = {
            ".a { color: red }": [".a"],
            "@media (a) { .a { color: red } }\n.b { color: red }": [".b"],
            "@supports (display: grid) { .a { color: red } }": [".a"],
            "@keyframes k { from { opacity: 0 } }": ["@keyframes k"],
            "@font-face { font-family: x }": ["@font-face"],
            '@import url("x.css");': ['@import url("x.css")'],
            ".a { @media (b) { color: red } }": [".a"],
            "@media (a) { .a { color: red } } stray": ["stray"],
        }
        for css, texts in bad.items():
            self.assertEqual([t for _, t in unscoped(css)], texts, css)
        self.assertEqual(unscoped("\n\n.a { }")[0][0], 3)
        self.assertEqual(unscoped("/* one\n two */\n.a { }")[0][0], 3)


class DeckScopeTest(unittest.TestCase):
    def test_every_deck_rule_is_inside_media(self):
        files = sorted(DECK_SRC.rglob("*.css"))
        self.assertTrue(files, f"no CSS under {DECK_SRC.relative_to(BIGPICTURE.parent)}")
        problems = [f"{f.relative_to(BIGPICTURE.parent)}:{line}: {text[:80]}"
                    for f in files for line, text in unscoped(f.read_text(encoding="utf-8"))]
        self.assertEqual(problems, [], "Deck rules must sit inside an @media block (by "
                                       "viewport, never by device)")


if __name__ == "__main__":
    unittest.main()
