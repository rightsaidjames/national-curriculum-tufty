#!/usr/bin/env python3
"""Build the app's font, fonts/curriculum-sans.af: Lexend plus the IPA, Greek and
maths glyphs the curriculum uses.

1. Lexend covers most of the data's characters. Noto Sans supplies the rest
   (mostly IPA), scaled to Lexend's cap height. Both are SIL Open Font Licence
   fonts from google/fonts, pinned to a commit and checked against SHA-256 digests.
2. Badgeware draws each glyph at the pen position, with no mark positioning, so a
   combining mark (the ̯ in /aɪ̯/, the ̃ in /ɛ̃/) would land beside its letter.
   tools/build_data.py lists every letter + mark sequence in the data under
   "compose" in data/index.json, each with a private-use code point. This script
   draws each sequence as one glyph at that code point, and the app swaps the
   sequence for it when the font has it. The data itself is unchanged.
3. The merged font is written as a TTF, then packed into .af by Pimoroni's
   badgeware-fonts with the same settings as its own Lexend build (cap 81,
   quality 20, the "latin" charset), plus the extra characters.

Run it after tools/build_data.py, so the font covers every character in the data:

    uv run --with fonttools --with badgeware-fonts==1.0.0 python3 tools/build_font.py
"""

import hashlib
import json
import os
import subprocess
import sys
import unicodedata
import urllib.request

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache", "fonts")
APP = os.path.join(ROOT, "app", "national_curriculum")
OUT_DIR = os.path.join(APP, "fonts")
NAME = "curriculum-sans"

GOOGLE_FONTS = "https://raw.githubusercontent.com/google/fonts/ea38d571f5afd617cab890d5e86377c75ced3e99/ofl/"
SOURCES = {
    "lexend": ("lexend/Lexend%5Bwght%5D.ttf",
               "3add53e641fbc81da64da4bb254285e2831b52b029527bc0714e2b9610832ee6", {"wght": 400}),
    "noto": ("notosans/NotoSans%5Bwdth,wght%5D.ttf",
             "bfb7bb691513f12e734dc346c03a03f784912432d7e3fa8e56efcf906fe86b3d", {"wght": 400, "wdth": 100}),
}
LICENCES = {"lexend": "lexend/OFL.txt", "noto": "notosans/OFL.txt"}
# Pimoroni's settings for its Lexend text font (badgeware-fonts' fonts.toml)
CAP, QUALITY = 81, 20


def download(url, path):
    if not os.path.exists(path):
        print("Downloading", url)
        req = urllib.request.Request(url, headers={"User-Agent": "national-curriculum-tufty-build"})
        with urllib.request.urlopen(req, timeout=60) as r, open(path + ".part", "wb") as f:
            f.write(r.read())
        os.replace(path + ".part", path)
    return path


def fetch(name):
    path, digest, location = SOURCES[name]
    os.makedirs(CACHE, exist_ok=True)
    local = download(GOOGLE_FONTS + path, os.path.join(CACHE, name + ".ttf"))
    with open(local, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != digest:
            os.remove(local)
            sys.exit("Checksum mismatch for %s - deleted, run again" % name)
    return instantiateVariableFont(TTFont(local), location)


class Source:
    """One font, drawn in Lexend's units."""

    def __init__(self, font, scale=1.0):
        self.font = font
        self.glyphs = font.getGlyphSet()
        self.cmap = font.getBestCmap()
        self.scale = scale

    def has(self, cp):
        return cp in self.cmap

    def advance(self, cp):
        return self.font["hmtx"][self.cmap[cp]][0] * self.scale

    def draw(self, cp, pen, dx=0.0):
        rec = DecomposingRecordingPen(self.glyphs)
        self.glyphs[self.cmap[cp]].draw(rec)
        rec.replay(TransformPen(pen, (self.scale, 0, 0, self.scale, dx, 0)))

    def bounds(self, cp):
        bp = BoundsPen(None)
        self.draw(cp, bp)
        return bp.bounds


def pick(cp, lexend, noto):
    return lexend if lexend.has(cp) else noto if noto.has(cp) else None


def mark_dx(src, mark, centre):
    """Offset that centres a combining mark's outline on x = centre."""
    b = src.bounds(mark)
    return centre - (b[0] + b[2]) / 2.0


def composed_parts(seq, lexend, noto):
    """(advance, [(source, code point, dx)]) for a letter + mark(s), or letter + tie + letter."""
    base = ord(seq[0])
    src = pick(base, lexend, noto)
    parts, advance = [(src, base, 0.0)], src.advance(base)
    rest = seq[1:]
    if len(rest) == 2 and unicodedata.combining(rest[0]) and not unicodedata.combining(rest[1]):
        # A double mark over two letters (the tie in p͡f): letters side by side, mark over the join
        second = ord(rest[1])
        s2, tie = pick(second, lexend, noto), pick(ord(rest[0]), lexend, noto)
        parts.append((s2, second, advance))
        parts.append((tie, ord(rest[0]), mark_dx(tie, ord(rest[0]), advance)))
        return advance + s2.advance(second), parts
    b = src.bounds(base)
    centre = (b[0] + b[2]) / 2.0
    for ch in rest:
        msrc = pick(ord(ch), lexend, noto)
        parts.append((msrc, ord(ch), mark_dx(msrc, ord(ch), centre)))
    return advance, parts


def add_glyph(font, name, cp, advance, parts):
    pen = TTGlyphPen(None)
    for src, part_cp, dx in parts:
        src.draw(part_cp, pen, dx)
    glyph = pen.glyph()
    order = font.getGlyphOrder()
    if name not in order:
        font.setGlyphOrder(order + [name])
    font["glyf"][name] = glyph
    glyph.recalcBounds(font["glyf"])
    font["hmtx"][name] = (int(round(advance)), glyph.xMin if hasattr(glyph, "xMin") else 0)
    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap[cp] = name


def main():
    with open(os.path.join(APP, "data", "index.json"), encoding="utf-8") as f:
        index = json.load(f)
    compose = index.get("compose") or {}

    font = fetch("lexend")
    noto_font = fetch("noto")
    lexend = Source(font)
    noto_cap = noto_font["OS/2"].sCapHeight
    noto = Source(noto_font, font["OS/2"].sCapHeight / float(noto_cap))

    # Lone combining marks are left out: badgeware-fonts refuses a glyph with no advance, and
    # the marks are drawn inside the composed glyphs instead
    wanted = sorted(cp for cp in set(ord(ch) for ch in index.get("glyphs", {})) | set(range(0x20, 0x7F))
                    if not unicodedata.combining(chr(cp)))
    borrowed, missing = [], []
    for cp in wanted:
        if lexend.has(cp):
            continue
        if not noto.has(cp):
            missing.append(cp)
            continue
        borrowed.append(cp)
        add_glyph(font, "uni%04X" % cp, cp, noto.advance(cp), [(noto, cp, 0.0)])
    for seq, pua in compose.items():
        advance, parts = composed_parts(seq, lexend, noto)
        add_glyph(font, "uni%04X" % ord(pua), ord(pua), advance, parts)

    # A modified font may not use Lexend's Reserved Font Name
    for rec in font["name"].names:
        if rec.nameID in (1, 3, 4, 6, 16, 17):
            rec.string = {6: "CurriculumSans-Regular", 17: "Regular"}.get(rec.nameID, "Curriculum Sans")
    font["maxp"].numGlyphs = len(font.getGlyphOrder())
    for tag in ("GSUB", "GPOS", "GDEF", "STAT", "HVAR", "MVAR", "DSIG"):
        if tag in font:
            del font[tag]       # layout tables are unused on the badge
    ttf = os.path.join(CACHE, NAME + ".ttf")
    font.save(ttf)

    # Pack with badgeware-fonts: its "latin" set (as its own Lexend build) plus our extras
    extras = sorted(set(cp for cp in wanted if cp > 0x7E) | set(ord(p) for p in compose.values()))
    manifest = os.path.join(CACHE, "fonts.toml")
    with open(manifest, "w", encoding="utf-8") as f:
        f.write("[defaults]\ncap = %d\n\n[defaults.text]\nquality = %d\n\n" % (CAP, QUALITY))
        f.write('[[font]]\nname = "%s"\ntype = "text"\nsource = "file:%s.ttf"\ncharset = "latin"\n' % (NAME, NAME))
        f.write("ranges = [%s]\n" % ", ".join('"U+%04X"' % cp for cp in extras))
    os.makedirs(OUT_DIR, exist_ok=True)
    subprocess.run([sys.executable, "-m", "badgeware_fonts", "--manifest", manifest, "build", NAME,
                    "--loose", "--out", OUT_DIR, "--cache", os.path.join(CACHE, "sources")], check=True)

    # The OFL travels with the font
    with open(os.path.join(OUT_DIR, "OFL.txt"), "w", encoding="utf-8") as out:
        out.write("fonts/%s.af is a Modified Version of Lexend and Noto Sans, built by tools/build_font.py.\n"
                  "Both are licensed under the SIL Open Font License, Version 1.1:\n\n" % NAME)
        for n, (name, path) in enumerate(LICENCES.items()):
            with open(download(GOOGLE_FONTS + path, os.path.join(CACHE, name + "-OFL.txt")), encoding="utf-8") as f:
                text = f.read()
            # The licence text is the same for both; print the copyright lines, then the licence once
            head, _, body = text.partition("This Font Software is licensed")
            out.write(head.strip() + "\n")
            if n == len(LICENCES) - 1:
                out.write("\nThis Font Software is licensed" + body)

    print("From Noto Sans: %s" % "".join(chr(c) for c in borrowed))
    print("Composed: %s" % "  ".join(compose))
    if missing:
        print("WARNING: no glyph in either font for: %s" % " ".join("U+%04X" % c for c in missing))


if __name__ == "__main__":
    main()
