"""One-off: convert shared/fonts/*.woff to WOFF2 and verify nothing changed but the packaging.

Needs the `brotli` module, which the system Python lacks, so run it with the fonts venv:

    ~/.cache/nier-fonts-venv/bin/python shared/dev/tools/fonts_woff2.py

(any Python with `fonttools` and `brotli` works). For each shared/fonts/<name>.woff it writes
shared/fonts/<name>.woff2, decompresses it again and checks that every table is identical to the
WOFF's: byte for byte for all tables except glyf/loca (WOFF2 rebuilds those from its
transformed form, so their padding can differ), and glyph by glyph (compiled outline and
instructions) for glyf; in head only the checksum and the flag bit 11 that WOFF2 sets
when it transforms glyf may differ, and the DSIG signature table is dropped (WOFF2 encoders
remove it; it does not affect rendering). On success it deletes the .woff; on any difference it stops and
keeps both. The repository's tests never import this script.
"""
import glob
import io
import os
import sys

from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def sfnt(font_bytes):
    font = TTFont(io.BytesIO(font_bytes), recalcTimestamp=False)
    font.flavor = None
    out = io.BytesIO()
    font.save(out, reorderTables=False)
    return TTFont(io.BytesIO(out.getvalue()), recalcTimestamp=False)


def compare(a, b):
    """Return a list of differences between two decompressed fonts."""
    diffs = []
    # DSIG (a digital signature, no effect on rendering) is dropped by the WOFF2 encoder:
    # a transformed glyf would invalidate it anyway.
    ta = sorted(t for t in a.reader.keys() if t != "DSIG")
    tb = sorted(b.reader.keys())
    if ta != tb:
        diffs.append(f"tables {ta} != {tb}")
    for tag in sorted(set(ta) & set(tb)):
        if tag in ("glyf", "loca", "head"):
            continue
        if a.reader[tag] != b.reader[tag]:
            diffs.append(f"table {tag} differs")
    # head: only checkSumAdjustment (it covers the whole file) and flags bit 11, which the
    # WOFF2 spec requires an encoder to set when it transforms glyf/loca, may change.
    ha, hb = bytearray(a.reader["head"]), bytearray(b.reader["head"])
    ha[8:12] = hb[8:12] = b"\0\0\0\0"
    ha[16] &= ~0x08 & 0xFF
    hb[16] &= ~0x08 & 0xFF
    if ha != hb:
        diffs.append("table head differs")
    if "glyf" in a:
        ga, gb = a["glyf"], b["glyf"]
        if ga.glyphOrder != gb.glyphOrder:
            diffs.append("glyph order differs")
        for name in ga.glyphOrder:
            if ga[name].compile(ga) != gb[name].compile(gb):
                diffs.append(f"glyph {name} differs")
                break
    return diffs


def main():
    woffs = sorted(glob.glob(os.path.join(ROOT, "shared", "fonts", "*.woff")))
    if not woffs:
        print("no hay fonts/*.woff")
        return 0
    for path in woffs:
        with open(path, "rb") as fh:
            original = fh.read()
        font = TTFont(io.BytesIO(original), recalcTimestamp=False)
        font.flavor = "woff2"
        buf = io.BytesIO()
        font.save(buf, reorderTables=False)
        data = buf.getvalue()
        diffs = compare(sfnt(original), sfnt(data))
        if diffs:
            print(f"{os.path.basename(path)}: NO coincide: {diffs[:5]}")
            return 1
        out = path + "2"
        with open(out, "wb") as fh:
            fh.write(data)
        os.remove(path)
        print(f"{os.path.basename(out)}: {len(original)} -> {len(data)} bytes, tablas idénticas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
