#!/usr/bin/env python3
"""collide.py FONT WORDS.tsv REPORT.tsv [--limit N] : shape every word and report marks whose ink meets other ink.

WORDS.tsv is the output of corpus_uxlc.py (word, count, first place). Each word is shaped with HarfBuzz
(right to left, script Hebr); every glyph is rasterised with FreeType at 0.2 px per font unit; a mark is
reported when its ink overlaps, or comes within NEAR font units of, the ink of another glyph. Dagesh and the
shin and sin dots are not tested against their own letter. The report groups the cases by the pair of
glyphs and the cluster they stand in.
"""
import sys, collections, argparse
import numpy as np, uharfbuzz as hb, freetype
from fontTools.ttLib import TTFont

ap = argparse.ArgumentParser()
ap.add_argument("font"); ap.add_argument("words"); ap.add_argument("report")
ap.add_argument("--limit", type=int, default=0); ap.add_argument("--near", type=int, default=10)
a = ap.parse_args()
S = 0.2
tt = TTFont(a.font)
order = tt.getGlyphOrder()
cd = tt["GDEF"].table.GlyphClassDef.classDefs
ismark = [cd.get(g) == 3 for g in order]
INSIDE = {g for g in order if g.split(".")[0] in ("uni05BC", "uni05C1", "uni05C2", "uni05C9", "uni0336")}
blob = hb.Blob.from_file_path(a.font)
font = hb.Font(hb.Face(blob))
ft = freetype.Face(a.font)
ft.set_pixel_sizes(0, int(tt["head"].unitsPerEm * S))
masks = {}
pad = max(1, int(round(a.near * S / 2)))


def mask(gid):
    if gid not in masks:
        ft.load_glyph(gid, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
        bm = ft.glyph.bitmap
        if bm.width == 0:
            masks[gid] = None
        else:
            m = np.array(bm.buffer, dtype=np.uint8).reshape(bm.rows, bm.pitch)[:, :bm.width] > 100
            big = np.zeros((m.shape[0] + 2 * pad, m.shape[1] + 2 * pad), bool)      # dilated copy, for nearness
            for dy in range(-pad, pad + 1):
                for dx in range(-pad, pad + 1):
                    big[pad + dy:pad + dy + m.shape[0], pad + dx:pad + dx + m.shape[1]] |= m
            masks[gid] = (m, big, ft.glyph.bitmap_left, ft.glyph.bitmap_top)
    return masks[gid]


def overlap(A, ax, ay, B, bx, by):
    """Number of shared pixels of masks A, B with top-left corners (ax, ay), (bx, by), y downward."""
    x0, y0 = max(ax, bx), max(ay, by)
    x1, y1 = min(ax + A.shape[1], bx + B.shape[1]), min(ay + A.shape[0], by + B.shape[0])
    if x1 <= x0 or y1 <= y0:
        return 0
    return int((A[y0 - ay:y1 - ay, x0 - ax:x1 - ax] & B[y0 - by:y1 - by, x0 - bx:x1 - bx]).sum())


def check(word):
    buf = hb.Buffer()
    buf.add_str(word)
    buf.direction, buf.script, buf.language = "rtl", "Hebr", "he"
    hb.shape(font, buf)
    out, pen, items = [], 0, []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        m = mask(info.codepoint)
        if m is not None:
            px = int(round((pen + pos.x_offset) * S)) + m[2]
            py = -(int(round(pos.y_offset * S)) + m[3])
            items.append((info.codepoint, info.cluster, px, py, m))
        pen += pos.x_advance
    for i, (g, c, x, y, m) in enumerate(items):
        if not ismark[g]:
            continue
        for j, (g2, c2, x2, y2, m2) in enumerate(items):
            if j == i or (ismark[g2] and j < i):
                continue
            if order[g] in INSIDE and not ismark[g2]:
                continue
            if order[g2] in INSIDE and order[g] in INSIDE:
                continue
            hard = overlap(m[0], x, y, m2[0], x2, y2)
            near = hard or overlap(m[1], x - pad, y - pad, m2[1], x2 - pad, y2 - pad)
            if near:
                out.append((order[g], order[g2], hard, c, c2))
    return out


groups = collections.defaultdict(lambda: [0, 0, 0, None, None])      # key -> words, tokens, hard px, example, place
n = 0
for line in open(a.words, encoding="utf8"):
    w, cnt, place = line.rstrip("\n").split("\t")
    n += 1
    if a.limit and n > a.limit:
        break
    for g, g2, hard, c, c2 in check(w):
        k = (g, g2, "hard" if hard > 2 else "near")
        r = groups[k]
        r[0] += 1; r[1] += int(cnt); r[2] = max(r[2], hard)
        if r[3] is None:
            r[3], r[4] = w, place
with open(a.report, "w", encoding="utf8") as f:
    f.write("mark\tother\tkind\twords\ttokens\tmax_px\texample\tplace\n")
    for k, r in sorted(groups.items(), key=lambda kv: (kv[0][2], -kv[1][0])):
        f.write("%s\t%s\t%s\t%d\t%d\t%d\t%s\t%s\n" % (k[0], k[1], k[2], r[0], r[1], r[2], r[3], r[4]))
hard = sum(r[0] for k, r in groups.items() if k[2] == "hard")
near = sum(r[0] for k, r in groups.items() if k[2] == "near")
print("%d words; pairs meeting: %d hard (in %d kinds), %d near (in %d kinds)" % (
    n, hard, sum(1 for k in groups if k[2] == "hard"), near, sum(1 for k in groups if k[2] == "near")))
