"""Offline tests of dev/tools/beta_map.py on tiny steamui/ fixtures (no Steam needed)."""
import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from collections import Counter

from shared.dev.tools import beta_map as bm

TRANSLATIONS = {
    "abc_Item": ["_abc_Item", "mainmenu_Item", "_2w9TpQwxU7vcwaAbf3KGv_"],
    "abc_Label": ["_abc_Label", "mainmenu_Label", "_3x8ZK1MiNB1Uvo7Aa6qEBs"],
    "abc_Gone": ["_abc_Gone", "mainmenu_Gone", "_1Gone0000000000000000a"],
    "def_Card": ["_def_Card", "gamecard_Card", "_1CardAAAAAAAAAAAAAAAAA"],
    "def_Title": ["_def_Title", "gamecard_Title", "_2TitleBBBBBBBBBBBBBBBBB"],
}

# The build the translations know: webpack export objects with string values.
STABLE = {
    "library.js": '(()=>{var m={1:(e=>{e.exports={"duration-app-launch":"800ms",'
                  'Item:"_2w9TpQwxU7vcwaAbf3KGv_",Label:"_3x8ZK1MiNB1Uvo7Aa6qEBs",'
                  'Gone:"_1Gone0000000000000000a"}}),2:(e=>{e.exports={'
                  'Card:"_1CardAAAAAAAAAAAAAAAAA",Title:"_2TitleBBBBBBBBBBBBBBBBB"}})}})();',
    "css/library.css": "._2w9TpQwxU7vcwaAbf3KGv_{display:flex;transition-property:transform;"
                       "transition-duration:.3s}"
                       "._2w9TpQwxU7vcwaAbf3KGv_ ._3x8ZK1MiNB1Uvo7Aa6qEBs{color:#fff;top:0;left:0}"
                       "._2w9TpQwxU7vcwaAbf3KGv_.gpfocus{background:red}"
                       "._1Gone0000000000000000a{opacity:.5}"
                       "._1CardAAAAAAAAAAAAAAAAA{padding:4px;margin:0}"
                       "._1CardAAAAAAAAAAAAAAAAA ._2TitleBBBBBBBBBBBBBBBBB{font-size:12px}",
    # a Vite chunk left over from another build: not part of this one
    "chunk~old.js": 'import{a as e}from"./chunk~x.js";var q={Item:`zzzzzzzzzzz-`};',
    "css/chunk~old.css": ".zzzzzzzzzzz-{display:flex}",
}

# The new build: Vite chunks reached from library.js, class strings bound to
# variables, the second module's export object dropped and its stylesheet copied
# twice (only the copy the JS mentions is live), Gone removed, rules re-minified.
BETA = {
    "library.js": 'const __vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=['
                  '"./chunk~a.js?contenthash=1","./css/chunk~a.css?contenthash=2"])))=>i;'
                  'import{t as e}from"./chunk~a.js?contenthash=1";',
    "chunk~a.js": "var a=`c1eoWoB8Zpw-`,b=`_84ElDKWnk64-`,o={Item:a,Label:b};"
                  "function C(){return j(`div`,{className:`CardLive000-`,"
                  "children:j(`span`,{className:`TitleLive00-`})})}export{o as t};",
    "css/chunk~a.css": ".c1eoWoB8Zpw-{transition:transform .3s;display:flex}"
                       ".c1eoWoB8Zpw- ._84ElDKWnk64-{inset:0;color:#fff}"
                       ".c1eoWoB8Zpw-.gpfocus{background:red}"
                       ".CardDead000-{margin:0;padding:4px}"
                       ".CardDead000- .TitleDead00-{font-size:12px}"
                       ".CardLive000-{margin:0;padding:4px}"
                       ".CardLive000- .TitleLive00-{font-size:12px}",
    # webpack leftover of the old build: must not be read
    "old.js": '(()=>{e.exports={Item:"_2w9TpQwxU7vcwaAbf3KGv_"}})();',
    "css/old.css": "._2w9TpQwxU7vcwaAbf3KGv_{display:flex}",
}


# A second pair: the stable build still uses the PREVIOUS hash of the menu lists
# (module 11, the Steam-button menu; the latest hash names module 22), and a news
# row whose HoversEnabled class Rolldown inlined where the JS uses it, its only
# rule rewritten with custom properties (no CSS rule to align).
MENU_ROW_TRANSLATIONS = {
    "mm_Item": ["_mm_Item", "mainmenu_Item", "_2ItemOld0000000000000b", "_1ItemNew0000000000000d"],
    "mm_ItemLabel": ["_mm_ItemLabel", "mainmenu_ItemLabel", "_3LabelOld000000000000c",
                     "_2LabelNew000000000000e"],
    "mm_Menu": ["_mm_Menu", "mainmenu_Menu", "_1MenuOld0000000000000a"],
    "row_Container": ["_row_Container", "newsrow_Container", "_1RowContainer00000000f"],
    "row_HoversEnabled": ["_row_HoversEnabled", "newsrow_HoversEnabled", "_278jFDApipeB4kFsi44_F5"],
    "row_Image": ["_row_Image", "newsrow_Image", "_1RowImage000000000000g"],
    "row_Title": ["_row_Title", "newsrow_Title", "_1RowTitle000000000000h"],
}

MENU_ROW_STABLE = {
    "library.js": '(()=>{var m={11:(e=>{e.exports={Menu:"_1MenuOld0000000000000a",'
                  'Item:"_2ItemOld0000000000000b",ItemLabel:"_3LabelOld000000000000c"}}),'
                  '22:(e=>{e.exports={Item:"_1ItemNew0000000000000d",'
                  'ItemLabel:"_2LabelNew000000000000e"}}),'
                  '33:(e=>{e.exports={Container:"_1RowContainer00000000f",'
                  'HoversEnabled:"_278jFDApipeB4kFsi44_F5",Image:"_1RowImage000000000000g",'
                  'Title:"_1RowTitle000000000000h"}}),'
                  '44:((e,t,n)=>{var Ta=n(33),Ia=n.n(Ta);function R(e){const $a=e.drag;'
                  'return(0,s.jsx)("div",{className:(0,g.A)(Ia().Container,!$a&&Ia().HoversEnabled),'
                  'children:[(0,s.jsx)("div",{className:Ia().Image}),'
                  '(0,s.jsx)("div",{className:Ia().Title})]})}})}})();',
    "css/library.css": "._1MenuOld0000000000000a{width:240px;height:100%}"
                       "._1MenuOld0000000000000a ._2ItemOld0000000000000b{height:48px;display:flex}"
                       "._2ItemOld0000000000000b ._3LabelOld000000000000c{font-size:18px;margin-left:16px}"
                       "._1ItemNew0000000000000d{padding:4px;border-radius:6px}"
                       "._1ItemNew0000000000000d ._2LabelNew000000000000e{font-size:14px}"
                       "._1ItemNew0000000000000d:hover{background:red}"
                       "._1RowContainer00000000f{display:flex;position:relative}"
                       "._1RowContainer00000000f._278jFDApipeB4kFsi44_F5:hover ._1RowImage000000000000g"
                       "{transform:scale(.98);filter:blur(3px)}"
                       "._1RowImage000000000000g{width:100%;transform:none}"
                       "._1RowTitle000000000000h{font-size:12px;color:#fff}",
}

MENU_ROW_BETA = {
    "library.js": 'import"./css/chunk~b.css";import{t as e}from"./chunk~b.js";',
    "chunk~b.js": "var mm=`betaMenu001-`,io=`betaItemOld-`,lo=`betaLabOld0-`,inw=`betaItemNew-`,"
                  "lnw=`betaLabNew0-`,hZi=`mWdRow00001-`,img=`imgRow00001-`,ttl=`ttlRow00001-`;"
                  "function M(){return j(`div`,{className:mm,children:j(`div`,{className:U(io,inw),"
                  "children:[j(`span`,{className:lo}),j(`span`,{className:lnw})]})})}"
                  "function R(e){let oe=e.drag;return j(`div`,{className:U(hZi,!oe&&`kf0Hover0001-`),"
                  "children:[j(`div`,{className:img}),j(`div`,{className:ttl})]})}export{M as m,R as t};",
    "css/chunk~b.css": ".betaMenu001-{height:100%;width:240px}"
                       ".betaMenu001- .betaItemOld-{display:flex;height:48px}"
                       ".betaItemOld- .betaLabOld0-{margin-left:16px;font-size:18px}"
                       ".betaItemNew-{border-radius:6px;padding:4px}"
                       ".betaItemNew- .betaLabNew0-{font-size:14px}"
                       ".betaItemNew-:hover{background:red}"
                       ".mWdRow00001-{position:relative;display:flex}"
                       ".mWdRow00001-.kf0Hover0001-:hover{--row-image-transform:scale(.98);"
                       "--row-image-filter:blur(3px)}"
                       ".imgRow00001-{width:100%;transform:var(--row-image-transform)}"
                       ".ttlRow00001-{color:#fff;font-size:12px}",
}


def write_tree(root, files):
    for rel, text in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)


class MatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            stable, beta = os.path.join(tmp, "stable"), os.path.join(tmp, "beta")
            write_tree(stable, STABLE)
            write_tree(beta, BETA)
            cls.live = bm.live_files(beta)
            cls.result = bm.match(bm.Build(stable), bm.Build(beta), TRANSLATIONS)

    def test_vite_build_is_what_library_js_imports(self):
        self.assertEqual(self.live, {"library.js", "chunk~a.js", "css/chunk~a.css"})

    def test_keys_and_css_agree(self):
        report = self.result.report
        self.assertEqual(report["_2w9TpQwxU7vcwaAbf3KGv_"],
                         {"beta": "c1eoWoB8Zpw-", "via": "keys+css"})
        self.assertEqual(report["_3x8ZK1MiNB1Uvo7Aa6qEBs"],
                         {"beta": "_84ElDKWnk64-", "via": "keys+css"})

    def test_css_alone_picks_the_copy_the_js_uses(self):
        mapping = self.result.mapping
        self.assertEqual(mapping["_1CardAAAAAAAAAAAAAAAAA"], "CardLive000-")
        self.assertEqual(mapping["_2TitleBBBBBBBBBBBBBBBBB"], "TitleLive00-")
        self.assertEqual(self.result.report["_1CardAAAAAAAAAAAAAAAAA"]["via"], "css")

    def test_removed_class_is_reported_not_guessed(self):
        self.assertEqual(self.result.report["_1Gone0000000000000000a"],
                         {"beta": None, "why": "key gone"})

    def test_extend_appends_only_matched_lists(self):
        out = bm.extend(TRANSLATIONS, self.result.mapping)
        self.assertEqual(out["abc_Item"][-2:], ["_2w9TpQwxU7vcwaAbf3KGv_", "c1eoWoB8Zpw-"])
        self.assertEqual(out["abc_Gone"], TRANSLATIONS["abc_Gone"])


class PreviousAndUsageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            stable, beta = os.path.join(tmp, "stable"), os.path.join(tmp, "beta")
            write_tree(stable, MENU_ROW_STABLE)
            write_tree(beta, MENU_ROW_BETA)
            cls.result = bm.match(bm.Build(stable), bm.Build(beta), MENU_ROW_TRANSLATIONS)

    def test_previous_hash_the_stable_build_uses_is_mapped(self):
        report = self.result.report
        self.assertEqual(report["_2ItemOld0000000000000b"],
                         {"beta": "betaItemOld-", "via": "css", "previous": True})
        self.assertEqual(report["_3LabelOld000000000000c"]["beta"], "betaLabOld0-")
        self.assertEqual(report["_1ItemNew0000000000000d"], {"beta": "betaItemNew-", "via": "css"})
        self.assertEqual(self.result.stats["previous mapped"], 2)

    def test_previous_hashes_go_to_the_hash_map_not_the_translations(self):
        self.assertEqual(self.result.mapping["_2ItemOld0000000000000b"], "betaItemOld-")
        out = bm.extend(MENU_ROW_TRANSLATIONS, self.result.mapping)
        self.assertEqual(out["mm_Item"], MENU_ROW_TRANSLATIONS["mm_Item"] + ["betaItemNew-"])

    def test_inlined_class_is_mapped_from_its_js_site_and_compound_selector(self):
        self.assertEqual(self.result.report["_278jFDApipeB4kFsi44_F5"],
                         {"beta": "kf0Hover0001-", "via": "js+compound", "was": "no rule"})
        self.assertEqual(self.result.stats["current mapped via"]["js+compound"], 1)


class UsageTests(unittest.TestCase):
    def test_webpack_reads_resolve_the_closest_import(self):
        js = "var a=r(1),b=r.n(a);f(b().K,a.Q);function g(){var a=r(2);return a.K+a.Z}"
        modules = {"1": {"K": "hashK1", "Q": "hashQ1"}, "2": {"K": "hashK2"}}
        reads = bm.webpack_reads(js, modules, lambda h: h.startswith("hash"))
        self.assertEqual([h for _, _, h in reads], ["hashK1", "hashQ1", "hashK2"])

    def test_esm_reads_inline_strings_and_bound_names(self):
        js = ("var a=`h1-`,b=\"h2-\",c=`x`;f(a,`h3-`,c,\"h2-\");d.a;export{a as q};"
              "var e=`h4-`,e=`h5-`;g(e)")
        reads = bm.esm_reads(js, lambda h: h.startswith("h"))
        self.assertEqual([h for _, _, h in reads], ["h1-", "h3-", "h2-"])

    @staticmethod
    def shapes(js, pattern):
        reads = [(m.start(), m.end(), m.group(1)) for m in re.finditer(pattern, js)]
        return {(h, side, other): shape for h, side, shape, other in bm.site_relations(js, reads)}

    def test_one_site_has_one_shape_in_webpack_and_rolldown_output(self):
        stable = self.shapes('return(0,s.jsx)("div",{className:(0,g.A)(Ia().A,!$a&&Ia().B),'
                             'children:x})', r"Ia\(\)\.(\w+)")
        beta = self.shapes("return j(`div`,{className:U(hZi,!oe&&`kf0-`),children:x})",
                           r"(hZi|`kf0-`)")
        self.assertEqual(stable["A", ">", "B"], beta["hZi", ">", "`kf0-`"])

    def test_context_tells_swapped_branches_apart(self):
        # the minifier may invert a condition and swap the branches
        stable = self.shapes("x=c!=1?Ia().A:Ia().B;", r"Ia\(\)\.(\w+)")
        beta = self.shapes("x=c==1?b:a;", r"\b(a|b)\b(?!=)")
        self.assertNotEqual(stable["A", ">", "B"], beta["b", ">", "a"])

    def test_compound_index_needs_the_other_classes_known(self):
        idx = bm.compound_index({".a.b:hover", ".a.c", ".gpfocus.a"},
                                lambda n: n != "gpfocus", {"a": "A"}.get)
        self.assertEqual(idx, {".A.?:hover": {"b"}, ".A.?": {"c"}})

    def test_usage_takes_one_named_class_never_a_guess(self):
        tie = {"beta": None, "why": "tie", "candidates": [["t1", 2, True], ["t2", 2, True]]}
        self.assertEqual(bm.usage_entry(tie, {"js": Counter({"t2": 3})}),
                         {"beta": "t2", "via": "js", "was": "tie"})
        outside = bm.usage_entry(tie, {"js": Counter({"t3": 1})})  # not one of the tied
        self.assertEqual((outside["beta"], outside["why"], outside["usage"]), (None, "tie", [["t3", 1]]))
        lost = {"beta": None, "why": "no rule"}
        self.assertEqual(bm.usage_entry(lost, {"js": Counter({"t": 1}), "compound": Counter({"t": 2})}),
                         {"beta": "t", "via": "js+compound", "was": "no rule"})
        split = bm.usage_entry(lost, {"js": Counter({"t": 1}), "compound": Counter({"u": 1})})
        self.assertEqual((split["beta"], sorted(split["usage"])), (None, [["t", 1], ["u", 1]]))


class DecisionTests(unittest.TestCase):
    def test_tie_between_used_copies_is_left_unmapped(self):
        votes = {"s": Counter({"t1": 2, "t2": 2, "dead": 5})}
        self.assertIsNone(bm.css_decisions(votes, {}, {"t1", "t2"})["s"])

    def test_classes_with_one_key_may_share_a_target(self):
        votes = {"s1": Counter({"t": 3}), "s2": Counter({"t": 3}), "s3": Counter({"u": 1})}
        keys = {"s1": {"Field"}, "s2": {"Field"}}
        out = bm.css_decisions(votes, keys, {"t", "u"})
        self.assertEqual((out["s1"], out["s2"]), ("t", "t"))
        keys["s2"] = {"Other"}
        self.assertIsNone(bm.css_decisions(votes, keys, {"t"})["s1"])


class CssTests(unittest.TestCase):
    def test_families_survive_minifier_rewrites(self):
        old = bm.families("top:0;left:0;transition-property:x;transition-duration:1s;"
                          "-webkit-user-select:none;background:url(a;b:c)")
        new = bm.families("transition:x 1s;inset:0;user-select:none;background:red")
        self.assertEqual(old, new)

    def test_keyframes_become_one_rule(self):
        rules = list(bm.style_rules("@media (x){.a{color:red}}"
                                    "@keyframes k1{0%{opacity:0}to{transform:none}}"))
        self.assertEqual(rules[0], ("@media", ".a", frozenset({"color"})))
        self.assertEqual(rules[1], ("@keyframes", ".k1", frozenset({"opacity", "transform"})))

    def test_export_objects_resolve_bindings(self):
        js = "var a=`x1-`,b=`y2-`,o={A:a,\"B-c\":b,d:`5px`},p={A:a,children:n};"
        self.assertEqual(bm.export_objects(js), [{"A": "x1-", "B-c": "y2-", "d": "5px"}])


class TranslateTests(unittest.TestCase):
    def test_rewrites_like_css_loader(self):
        mapping = bm.loader_map({"u": ["mainmenu_Item", "_2w9TpQwxU7vcwaAbf3KGv_", "c1eo-"]})
        css = (".mainmenu_Item{transition:.5s}[class~=\"_2w9TpQwxU7vcwaAbf3KGv_\"]{}"
               ":is(.mainmenu_Item,[class~='_2w9TpQwxU7vcwaAbf3KGv_']){}.gpfocus{}")
        self.assertEqual(bm.translate_css(css, mapping),
                         ".c1eo-{transition:.5s}[class~=\"c1eo-\"]{}"
                         ":is(.c1eo-,[class~='_2w9TpQwxU7vcwaAbf3KGv_']){}.gpfocus{}")

    def test_hash_map_rewrites_quoted_attribute_values(self):
        mapping = bm.loader_map({"u": ["mainmenu_Item", "_2w9Tp00000000000000a",
                                       "_1LoZD00000000000000b", "c1eo-"]})
        hashes = {"_2w9Tp00000000000000a": "K8qC-", "_1LoZD00000000000000b": "c1eo-"}
        css = (":is(.mainmenu_Item,[class~='_2w9Tp00000000000000a']){}"
               "[class*=\"_2w9Tp00000000000000a\"]{}[class^='_3Unknown000000000000c']{}"
               "._2w9Tp00000000000000a{}")
        self.assertEqual(bm.translate_css(css, mapping, hashes),
                         ":is(.c1eo-,[class~='K8qC-']){}[class*=\"K8qC-\"]{}"
                         "[class^='_3Unknown000000000000c']{}.c1eo-{}")
        # CSS Loader alone leaves the single-quoted fallback as it is
        self.assertIn("[class~='_2w9Tp00000000000000a']", bm.translate_css(css, mapping))

    def test_translate_dir_copies_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = os.path.join(tmp, "css"), os.path.join(tmp, "out")
            write_tree(src, {"opt/a.css": ".mainmenu_Item{}", "notes.txt": "x"})
            n = bm.translate_dir(src, out, {"u": ["mainmenu_Item", "c1eo-"]})
            self.assertEqual(n, 1)
            with open(os.path.join(out, "opt", "a.css"), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), ".c1eo-{}")
            self.assertFalse(os.path.exists(os.path.join(out, "notes.txt")))

    def test_cli_map_writes_translations(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_tree(os.path.join(tmp, "stable"), STABLE)
            write_tree(os.path.join(tmp, "beta"), BETA)
            write_tree(tmp, {"t.json": json.dumps(TRANSLATIONS)})
            out = os.path.join(tmp, "beta-local.json")
            args = ["--stable", os.path.join(tmp, "stable"), "--beta", os.path.join(tmp, "beta"),
                    "--translations", os.path.join(tmp, "t.json"), "--out", out]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(bm.main(args), 0)
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["def_Card"][-1], "CardLive000-")

    def test_cli_hash_map_carries_previous_hashes_through_translate(self):
        with tempfile.TemporaryDirectory() as tmp:
            def at(name):
                return os.path.join(tmp, name)
            write_tree(at("stable"), MENU_ROW_STABLE)
            write_tree(at("beta"), MENU_ROW_BETA)
            write_tree(tmp, {"t.json": json.dumps(MENU_ROW_TRANSLATIONS), "css/mainmenu.css":
                             ":is(.mainmenu_Item,[class~='_2ItemOld0000000000000b']){}"})
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(bm.main(["map", "--stable", at("stable"), "--beta", at("beta"),
                                          "--translations", at("t.json"), "--out", at("local.json"),
                                          "--hash-map", at("hashes.json")]), 0)
                self.assertEqual(bm.main(["translate", "--translations", at("local.json"),
                                          "--hash-map", at("hashes.json"), "--src", at("css"),
                                          "--out", at("out")]), 0)
            with open(at("hashes.json"), encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["_2ItemOld0000000000000b"], "betaItemOld-")
            with open(os.path.join(tmp, "out", "mainmenu.css"), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), ":is(.betaItemNew-,[class~='betaItemOld-']){}")


if __name__ == "__main__":
    unittest.main()
