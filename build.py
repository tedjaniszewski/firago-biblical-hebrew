#!/usr/bin/env python3
"""build.py: make the Masoretic fork of FiraGO from an upstream FiraGO TTF.

    python build.py FiraGO-Regular.ttf out/FiraGOBiblicalHebrew-Regular.ttf [--fea out/x.fea]

FiraGO 1.001 (bBox Type, SIL OFL 1.1) has a glyph for every Hebrew point and
accent but positions them one at a time. This script keeps every outline and
every non-Hebrew feature, and gives the script `hebr` a new layout:

  GSUB (ccmp)  medial meteg (hataf + ZWJ + meteg), the orphan hiriq/sheva of
               Yerushalaim, furtive patah, stress-helper forms of the
               postpositive accents and of telisha gedola, the masora circle
               between letters (CGJ + circle), holam floating onto a quiescent
               alef.
  GPOS (mark, mkmk)  every mark attached to its letter by FiraGO's own anchors;
               marks below (and marks above) chained right to left in the order
               of the text; the group centred; narrow letters widened; holam,
               the prepositive and postpositive accents kept clear of the rest.

Everything is computed from the font's own outlines and anchors, so the same
script serves every weight. See README.md for the encoding it expects.
"""
import sys, io, argparse
from collections import defaultdict
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.reverseContourPen import ReverseContourPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.misc.transform import Transform
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString

FAMILY_OLD = "FiraGO"
FAMILY_NEW = "FiraGO Biblical Hebrew"
VERSION_NOTE = "Biblical Hebrew 0.1"

G = 30          # gap between neighbouring marks
TOL = 12        # shifts and widenings smaller than this are not made
OVER = 20       # how far a group of accents may overhang its letter's edge
Q = 20          # quantum for the solver's shifts and widenings

u = lambda cp: "uni%04X" % cp
VOWELS = [u(c) for c in (0x5B0, 0x5B1, 0x5B2, 0x5B3, 0x5B4, 0x5B5, 0x5B6, 0x5B7, 0x5B8, 0x5BB, 0x5C7)]
BELOW_ACC = [u(c) for c in (0x591, 0x596, 0x59B, 0x5A2, 0x5A3, 0x5A4, 0x5A5, 0x5A6, 0x5A7, 0x5AA)]
METEG, LOWDOT, UPDOT, RAFE = u(0x5BD), u(0x5C5), u(0x5C4), u(0x5BF)
PRE_BELOW = [u(0x59A), u(0x5AD)]
ABOVE_ACC = [u(c) for c in (0x593, 0x594, 0x595, 0x597, 0x598, 0x59C, 0x59E, 0x59F, 0x5A1, 0x5A8, 0x5AB, 0x5AC, 0x5AF,
                            0x307, 0x308, 0x30A, 0xFB1E)]
POST = [u(c) for c in (0x592, 0x599, 0x5A9, 0x5AE)]
TG, MUQDAM = u(0x5A0), u(0x59D)
HOLAM, HHASER, DAGESH, SHIN, SIN = u(0x5B9), u(0x5BA), u(0x5BC), u(0x5C1), u(0x5C2)
STRIKE = u(0x336)
CGJ, ZWJ = u(0x34F), u(0x200D)
HATAFS = [u(0x5B1), u(0x5B2), u(0x5B3)]
VAVS = [u(0x5D5), u(0xFB35)]
ALEFS = [u(0x5D0)]
LAMEDS = [u(0x5DC), u(0xFB3C)]
GUTT = [u(0x5D7), u(0x5E2), u(0x5D4), u(0xFB34)]


# ---------------------------------------------------------------- outlines

def bounds(font, name):
    bp = BoundsPen(font.getGlyphSet())
    font.getGlyphSet()[name].draw(bp)
    return bp.bounds  # None for an empty glyph


def contours(font, name):
    """The glyph as a list of contours, each a list of pen operations."""
    rp = DecomposingRecordingPen(font.getGlyphSet())
    font.getGlyphSet()[name].draw(rp)
    out, cur = [], []
    for op, args in rp.value:
        cur.append((op, args))
        if op in ("closePath", "endPath"):
            out.append(cur)
            cur = []
    return out


def contour_bounds(c):
    xs, ys = [], []
    for op, args in c:
        for p in args:
            xs.append(p[0]); ys.append(p[1])
    return min(xs), min(ys), max(xs), max(ys)


def replay(c, pen):
    for op, args in c:
        getattr(pen, op)(*args)


def add_glyph(font, name, glyph, adv):
    order = font.getGlyphOrder()
    if name not in order:
        order = order + [name]
        font.setGlyphOrder(order)
        font["glyf"].glyphOrder = order
    font["glyf"].glyphs[name] = glyph
    glyph.recalcBounds(font["glyf"])
    font["hmtx"][name] = (adv, getattr(glyph, "xMin", 0) if glyph.numberOfContours else 0)


def copy_glyph(font, src, name, t=Transform(), adv=None):
    pen = TTGlyphPen(None)
    for c in contours(font, src):
        replay(c, TransformPen(pen, t))
    add_glyph(font, name, pen.glyph(), font["hmtx"][src][0] if adv is None else adv)


def scaled_about_centre(font, src, name, k):
    x0, y0, x1, y1 = bounds(font, src)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    copy_glyph(font, src, name, Transform().translate(cx, cy).scale(k).translate(-cx, -cy))


def medial_meteg(font, hataf, name):
    """hataf vowel with the meteg between its two parts."""
    cs = sorted(contours(font, hataf), key=lambda c: contour_bounds(c)[0])
    reach, best, cut = contour_bounds(cs[0])[2], -1, 1
    for i in range(1, len(cs)):
        b = contour_bounds(cs[i])
        if b[0] - reach > best:
            best, cut = b[0] - reach, i
        reach = max(reach, b[2])
    left, right = cs[:cut], cs[cut:]
    lmax = max(contour_bounds(c)[2] for c in left)
    rmin = min(contour_bounds(c)[0] for c in right)
    m = bounds(font, METEG)
    gap = G * 0.8
    pen = TTGlyphPen(None)
    for c in left:
        replay(c, pen)
    for c in contours(font, METEG):
        replay(c, TransformPen(pen, Transform().translate(lmax + gap - m[0], 0)))
    shift = lmax + gap + (m[2] - m[0]) + gap - rmin
    for c in right:
        replay(c, TransformPen(pen, Transform().translate(shift, 0)))
    add_glyph(font, name, pen.glyph(), 0)


def add_glyphs(font):
    cmap_new = {}
    empty = TTGlyphPen(None).glyph()
    if CGJ not in font.getGlyphOrder():
        add_glyph(font, CGJ, empty, 0)
        cmap_new[0x34F] = CGJ
    for h in HATAFS:
        medial_meteg(font, h, h + "_" + METEG)
    for g in POST + [TG]:
        copy_glyph(font, g, g + ".med")
    copy_glyph(font, u(0x5AF), u(0x5AF) + ".btw")
    copy_glyph(font, u(0x5B7), u(0x5B7) + ".furtive")
    copy_glyph(font, u(0x5B4), u(0x5B4) + ".orphan")
    copy_glyph(font, u(0x5B0), u(0x5B0) + ".orphan")
    copy_glyph(font, HOLAM, HOLAM + ".float")
    # Unicode 18 (per the Taamey D documentation): sheva na and dagesh hazaq, drawn heavier
    if 0x5C8 not in font.getBestCmap():
        scaled_about_centre(font, u(0x5B0), u(0x5C8), 1.3); cmap_new[0x5C8] = u(0x5C8)
        scaled_about_centre(font, DAGESH, u(0x5C9), 1.35); cmap_new[0x5C9] = u(0x5C9)
    # white bullet for Dead Sea Scrolls transcription
    if 0x25E6 not in font.getBestCmap() and "bullet" in font.getGlyphOrder():
        x0, y0, x1, y1 = bounds(font, "bullet")
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        pen = TTGlyphPen(None)
        for c in contours(font, "bullet"):
            replay(c, pen)
            replay(c, ReverseContourPen(TransformPen(pen, Transform().translate(cx, cy).scale(0.62).translate(-cx, -cy))))
        add_glyph(font, u(0x25E6), pen.glyph(), font["hmtx"]["bullet"][0]); cmap_new[0x25E6] = u(0x25E6)
    for t in font["cmap"].tables:
        if t.isUnicode():
            for cp, g in cmap_new.items():
                if cp <= 0xFFFF or t.format in (12, 13):
                    t.cmap.setdefault(cp, g)


# ---------------------------------------------------------------- FiraGO's anchors

def firago_anchors(font):
    for lk in font["GPOS"].table.LookupList.Lookup:
        for st in lk.SubTable:
            st = st.ExtSubTable if lk.LookupType == 9 else st
            if type(st).__name__ == "MarkBasePos" and u(0x5D0) in st.BaseCoverage.glyphs:
                marks = {m: (r.Class, r.MarkAnchor.XCoordinate, r.MarkAnchor.YCoordinate)
                         for m, r in zip(st.MarkCoverage.glyphs, st.MarkArray.MarkRecord)}
                bases = {b: [(a.XCoordinate, a.YCoordinate) if a else (0, 0) for a in r.BaseAnchor]
                         for b, r in zip(st.BaseCoverage.glyphs, st.BaseArray.BaseRecord)}
                return marks, bases
    raise SystemExit("no Hebrew mark-to-base lookup found")


class Metrics:
    def __init__(self, font):
        self.font = font
        self.marks, bases = firago_anchors(font)
        cm = font.getBestCmap()
        order = set(font.getGlyphOrder())
        k = {n: self.marks[g][0] for n, g in (("below", u(0x5B8)), ("pre", u(0x59A)), ("dag", DAGESH),
                                              ("above", u(0x597)), ("left", HOLAM), ("right", SHIN), ("sin", SIN))}
        self.letters = [g for g in bases if g in order and
                        (0x5D0 <= int(g[3:7], 16) <= 0x5EA or 0xFB1D <= int(g[3:7], 16) <= 0xFB4F)]
        self.base = {}
        self.yabove = self.marks[u(0x597)][2]          # 527 in every weight
        for g in self.letters:
            a = bases[g]
            adv = font["hmtx"][g][0]
            x0, y0, x1, y1 = bounds(font, g)
            d = dict(adv=adv, x0=x0, x1=x1, y0=y0, y1=y1,
                     below=a[k["below"]], pre=a[k["pre"]][0], dag=a[k["dag"]], above=a[k["above"]][0],
                     left=a[k["left"]][0], right=a[k["right"]][0], sin=a[k["sin"]][0])
            pts = [p for c in contours(font, g) for op, args in c for p in args]
            low = [p[0] for p in pts if p[1] < -60]           # a descender
            high = [p[0] for p in pts if p[1] > y1 - 40] if g in LAMEDS else []   # lamed's ascender
            d["lo"] = d["hi"] = d["alo"] = None
            if low:
                a_, b_ = min(low), max(low)
                if d["below"] == (0, 0):      # final nun, pe, tsadi: FiraGO gives no place; left of the stem
                    d["below"] = (min((x0 + a_) / 2, a_ - G / 2 - 33), 0)
                if d["below"][0] > b_:
                    d["lo"] = b_ + G / 2
                elif d["below"][0] < a_:
                    d["hi"] = a_ - G / 2
                if d["hi"] is not None and d["below"][1] > 0:      # final kaf: dagesh above the vowel
                    stem = b_ - a_
                    dh = self.marks[DAGESH]
                    d["dag"] = (d["dag"][0], y1 - stem - 22 - 33 + (dh[2] - 279))
            if high:
                d["alo"] = max(high) + G / 2
            if d["dag"] == (0, 0):
                d["dag"] = ((x0 + x1) // 2, (y0 + y1) // 2 if y0 >= 0 else 282)
            if d["above"] == 0:
                d["above"] = (x0 + x1) // 2
            self.base[g] = d
        rw = None
        for g in self.letters:
            d = self.base[g]
            if d["alo"] is not None:          # room for a rafe beside the ascender
                if rw is None:
                    b = bounds(font, RAFE); rw = (b[2] - b[0]) / 2
                d["above"] = max(d["above"], d["alo"] + rw)
        for g in ("space", u(0xA0), u(0x5BE), u(0x25CC), u(0x5C6), u(0x5C0), u(0x5C3), u(0x25E6), "bullet"):
            if g in order and g not in self.base:
                adv = font["hmtx"][g][0]
                b = bounds(font, g) or (0, 0, adv, 0)
                self.base[g] = dict(adv=adv, x0=b[0], x1=b[2], y0=b[1], y1=b[3], below=(adv // 2, 0), pre=b[2] - 20,
                                    dag=(adv // 2, 282), above=adv // 2, left=b[0] + 10, right=b[2] - 20, sin=b[0] + 60,
                                    lo=None, hi=None, alo=None)
        self.extra = [g for g in self.base if g not in self.letters]
        self.bb = {}

    def mb(self, g):
        if g not in self.bb:
            self.bb[g] = bounds(self.font, g)
        return self.bb[g]

    def w(self, g):
        b = self.mb(g)
        return b[2] - b[0]

    def cx(self, g):
        b = self.mb(g)
        return (b[0] + b[2]) / 2


# ---------------------------------------------------------------- the feature file

def qz(v):
    return int(round(v / Q)) * Q


def width_classes(M, glyphs, edges):
    """Group marks by width (bin edges in units of the hiriq dot); a class is as wide as its widest member."""
    d = M.w(u(0x5B4))
    bins = defaultdict(list)
    for g in glyphs:
        bins[sum(1 for e in edges if M.w(g) > e * d)].append(g)
    return {max(M.w(g) for g in gs): gs for gs in bins.values()}


def make_fea(font, M):
    order = set(font.getGlyphOrder())
    has = lambda g: g in order
    r = lambda v: int(round(v))
    L = []
    emit = L.append
    cl = lambda gs: "[" + " ".join(gs) + "]"

    lig = [h + "_" + METEG for h in HATAFS]
    sheva_na = [u(0x5C8)] if has(u(0x5C8)) else []
    dag_h = [u(0x5C9)] if has(u(0x5C9)) else []
    furt, orph = u(0x5B7) + ".furtive", [u(0x5B4) + ".orphan", u(0x5B0) + ".orphan"]
    postm, tgm = [g + ".med" for g in POST], TG + ".med"
    btw, flo = u(0x5AF) + ".btw", HOLAM + ".float"

    bchain = VOWELS + sheva_na + [METEG] + BELOW_ACC + lig + [furt]          # marks below, in a row
    achain = [g for g in ABOVE_ACC if has(g)] + postm + [tgm]                   # accents above, in a row
    belowset = bchain + [LOWDOT]
    aboveset = achain + [MUQDAM, UPDOT]
    letters = M.letters
    anybase = letters + M.extra
    vowelish = VOWELS + sheva_na + lig + [furt] + orph + [HOLAM, HHASER, flo]

    emit("languagesystem DFLT dflt;\nlanguagesystem hebr dflt;\n")
    emit("@LET = %s;" % cl(letters))
    emit("@ANYBASE = %s;" % cl(anybase))
    emit("@BCHAIN = %s;" % cl(bchain))
    emit("@BELOWSET = %s;" % cl(belowset))
    emit("@BELOWPRE = %s;" % cl(bchain + PRE_BELOW))
    emit("@ACHAIN = %s;" % cl(achain))
    emit("@ABOVESET = %s;" % cl(aboveset))
    emit("@ABOVEALL = %s;" % cl(aboveset + [HOLAM, HHASER, TG] + POST))
    emit("@ABOVERAFE = %s;" % cl(aboveset + [RAFE]))
    emit("@POST = %s;\n@POSTMED = %s;" % (cl(POST), cl(postm)))

    # ---- GSUB
    emit("\nfeature ccmp {")
    emit(" lookup MedialMeteg {")
    for h, l in zip(HATAFS, lig):
        emit("  sub %s %s %s by %s;" % (h, ZWJ, METEG, l))
    emit(" } MedialMeteg;")
    emit(" lookup Orphan {\n  lookupflag UseMarkFilteringSet @BELOWSET;")
    av, ov = cl([u(0x5B7), u(0x5B8)]), cl([u(0x5B4), u(0x5B0)])
    for mid in ("", "@BCHAIN ", "@BCHAIN @BCHAIN "):
        emit("  sub %s %s %s%s' by %s;" % (cl(LAMEDS), av, mid, ov, cl(orph)))
    emit(" } Orphan;")
    emit(" lookup Furtive {\n  lookupflag UseMarkFilteringSet [%s];" % u(0x5B7))
    emit("  ignore sub %s %s' @LET;" % (cl(GUTT), u(0x5B7)))
    emit("  sub %s %s' by %s;\n } Furtive;" % (cl(GUTT), u(0x5B7), furt))
    emit(" lookup PostMedial {\n  lookupflag UseMarkFilteringSet @POST;")
    emit("  sub @POST' @LET by @POSTMED;\n } PostMedial;")
    emit(" lookup TelishaMedial {\n  lookupflag UseMarkFilteringSet [%s];" % TG)
    emit("  sub @LET [%s %s] @LET %s' by %s;" % (TG, tgm, TG, tgm))
    emit("  sub @LET @LET %s' by %s;\n } TelishaMedial;" % (TG, tgm))
    emit(" lookup CircleBetween {\n  lookupflag UseMarkFilteringSet [%s %s];" % (u(0x5AF), CGJ))
    emit("  sub %s %s' by %s;\n } CircleBetween;" % (CGJ, u(0x5AF), btw))
    emit(" lookup HolamFloat {\n  lookupflag UseMarkFilteringSet %s;" % cl(vowelish + [DAGESH] + dag_h))
    emit("  ignore sub %s' %s %s;" % (HOLAM, cl(ALEFS), cl(vowelish)))
    emit("  ignore sub %s' %s %s %s;" % (HOLAM, cl(ALEFS), cl(VAVS), cl([HOLAM, DAGESH])))
    emit("  ignore sub %s %s';" % (cl(VAVS), HOLAM))
    emit("  ignore sub %s %s %s';" % (cl(VAVS), DAGESH, HOLAM))
    emit("  sub %s' %s by %s;\n } HolamFloat;" % (HOLAM, cl(ALEFS), flo))
    emit("} ccmp;\n")

    # ---- mark classes
    def mk(g, x, y, c):
        emit("markClass %s <anchor %d %d> @%s;" % (g, r(x), r(y), c))

    ya = M.yabove
    for g in bchain + [LOWDOT]:
        x = M.cx(g) - (0.13 * M.base[u(0x5D7)]["adv"] if g == furt else 0)
        mk(g, x, 0, "mBELOW")
    for g in PRE_BELOW:
        mk(g, M.marks[g][1], 0, "mPRE")
    for g in [DAGESH] + dag_h:
        mk(g, M.cx(g), M.marks[DAGESH][2], "mDAG")
    for g in achain + [UPDOT, RAFE]:
        mk(g, M.cx(g), ya, "mABOVE")
    mk(HOLAM, M.cx(HOLAM), ya, "mHOLAM")
    mk(HHASER, M.cx(HHASER), ya, "mLEFT")
    for g in POST:
        mk(g, M.cx(g), ya, "mPOST")              # half over the letter's left edge, half beyond it
    mk(SHIN, M.cx(SHIN), ya, "mRIGHT")
    mk(MUQDAM, M.cx(MUQDAM), ya, "mMUQ")
    mk(SIN, M.cx(SIN), ya, "mSIN")
    mk(TG, M.cx(TG), ya, "mTG")
    for g in orph:
        mk(g, M.cx(g), 0, "mORPH")
    mk(btw, M.cx(btw), ya, "mBTW")
    mk(flo, M.cx(flo), ya, "mFLOAT")
    if has(STRIKE):
        b = M.mb(STRIKE)
        mk(STRIKE, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, "mMID")
    # chains
    for g in bchain:
        mk(g, M.mb(g)[2] + G / 2, 0, "mBCH")
    mk(LOWDOT, M.cx(LOWDOT), M.mb(LOWDOT)[3], "mLOW")
    for g in achain:
        mk(g, M.mb(g)[2] + G / 2, ya, "mACH")
    mk(UPDOT, M.cx(UPDOT), M.mb(UPDOT)[1], "mUP")

    alef = M.base[ALEFS[0]]
    shins = [b for b in anybase if b[:7] in ("uni05E9", "uniFB2A", "uniFB2B", "uniFB2C", "uniFB2D", "uniFB49")]
    hard = [b for b in anybase if M.base[b]["lo"] is not None or M.base[b]["hi"] is not None]
    soft = [b for b in anybase if b not in hard]
    tall = [b for b in anybase if M.base[b]["alo"] is not None]
    tgx, postx = {}, {}
    emit("\nfeature mark {")
    emit(" lookup MarkBase {")
    for b in anybase:
        d = M.base[b]
        hol = d["left"]
        if b in VAVS:                                   # holam male stands over the vav
            hol = (d["above"] + d["left"]) / 2 + 12
        tgx[b] = d["x1"] - 0.2 * M.w(TG)
        postx[b] = d["left"] + 8
        if d["alo"] is not None:                        # left of the ascender
            postx[b] = min(postx[b], d["x0"] - G / 2 - max(M.w(g) for g in POST) / 2)
        muq = d["right"]
        if b in shins:                                  # clear of the shin dot
            tgx[b] = max(tgx[b], d["right"] + M.w(SHIN) / 2 + G * 0.7 + M.w(TG) / 2)
            muq = d["right"] - M.w(SHIN) / 2 - G * 0.7 - M.w(MUQDAM) / 2
        parts = ["<anchor %d %d> mark @mBELOW" % (r(d["below"][0]), r(d["below"][1])),
                 "<anchor %d %d> mark @mPRE" % (r(d["pre"]), 0),
                 "<anchor %d %d> mark @mDAG" % (r(d["dag"][0]), r(d["dag"][1])),
                 "<anchor %d %d> mark @mABOVE" % (r(d["above"]), ya),
                 "<anchor %d %d> mark @mHOLAM" % (r(hol), ya),
                 "<anchor %d %d> mark @mLEFT" % (r(d["left"]), ya),
                 "<anchor %d %d> mark @mPOST" % (r(postx[b]), ya),
                 "<anchor %d %d> mark @mRIGHT" % (r(d["right"]), ya),
                 "<anchor %d %d> mark @mMUQ" % (r(muq), ya),
                 "<anchor %d %d> mark @mSIN" % (r(d["sin"]), ya),
                 "<anchor %d %d> mark @mTG" % (r(tgx[b]), ya),
                 "<anchor %d %d> mark @mORPH" % (r(0.03 * d["adv"]), 0),
                 "<anchor %d %d> mark @mBTW" % (0, ya),
                 "<anchor %d %d> mark @mFLOAT" % (r(-(alef["adv"] - alef["right"] - 12)), ya)]
        if has(STRIKE):
            parts.append("<anchor %d %d> mark @mMID" % (r(d["adv"] / 2), r((max(d["y0"], 0) + d["y1"]) / 2)))
        emit("  pos base %s\n    %s;" % (b, "\n    ".join(parts)))
    emit(" } MarkBase;\n} mark;\n")

    emit("feature mkmk {")
    emit(" lookup BelowChain {\n  lookupflag UseMarkFilteringSet @BELOWSET;")
    for g in bchain:
        b = M.mb(g)
        emit("  pos mark %s <anchor %d 0> mark @mBCH <anchor %d %d> mark @mLOW;" %
             (g, r(b[0] - G / 2), r((b[0] + b[2]) / 2), r(b[1] - 25)))
    emit(" } BelowChain;")
    emit(" lookup AboveChain {\n  lookupflag UseMarkFilteringSet @ABOVERAFE;")
    for g in achain + [MUQDAM, RAFE]:
        b = M.mb(g)
        emit("  pos mark %s <anchor %d %d> mark @mACH <anchor %d %d> mark @mUP;" %
             (g, r(b[0] - G / 2), ya, r((b[0] + b[2]) / 2), r(b[3] + 25)))
    emit(" } AboveChain;")

    # single adjustments, made on demand
    singles = {}

    def shx(n):                       # move a mark n units to the right
        n = r(n)
        singles.setdefault("SHX_%s" % str(n).replace("-", "m"), "pos @ANYMARK <%d 0 0 0>;" % n)
        return "SHX_%s" % str(n).replace("-", "m")

    def wide(l, rt):                  # widen a letter: l units on its left, rt on its right
        l, rt = r(l), r(rt)
        singles.setdefault("WIDE_%d_%d" % (l, rt), "pos @ANYBASE <%d 0 %d 0>;" % (l, l + rt))
        return "WIDE_%d_%d" % (l, rt)

    body = []
    bemit = body.append

    # ---- centring: each further mark of a group moves the first one right by half its width
    def centring(tag, fset, first, chain, low):
        wcl = defaultdict(list)
        for g in chain:
            wcl[r((M.w(g) + G) / 2)].append(g)
        for pos in (1, 2, 3):
            bemit(" lookup %sCentre%d {\n  lookupflag UseMarkFilteringSet %s;" % (tag, pos, fset))
            mid = " ".join(["%s" % cl(chain + [low])] * (pos - 1))
            for sh, gs in sorted(wcl.items()):
                bemit("  pos @ANYBASE %s' lookup %s %s %s;" % (first, shx(sh), mid, cl(gs)))
            bemit(" } %sCentre%d;" % (tag, pos))

    centring("Below", "@BELOWSET", "@BCHAIN", bchain, LOWDOT)
    centring("Above", "@ABOVESET", "@ACHAIN", achain, UPDOT)

    # ---- marks below: room under the letter
    # A sequence of marks decides only the width W of its group; what each letter does about a
    # group of width W is one single-adjustment lookup with a value per letter.
    wq = width_classes(M, bchain, (0.7, 1.2, 1.55, 2.2, 3.3, 4.7))
    widths = sorted(wq)

    def seqs(k, ws):
        if k == 0:
            yield ()
            return
        for s in seqs(k - 1, ws):
            for w in ws:
                yield s + (w,)

    def room_lookup(W, sh=0):
        """Widening for a group of width W centred under the letter, moved sh units to the left."""
        W = qz(W)
        name = "ROOM_%d_%d" % (W, sh)
        if name not in singles:
            vals = []
            for b in soft:
                d = M.base[b]
                c, adv = d["below"][0], d["adv"]
                el = max(0, G / 2 - (c - W / 2 - sh))
                er = 0 if sh else max(0, (c + W / 2) - (adv - G / 2))
                el, er = (qz(el) if el >= TOL else 0), (qz(er) if er >= TOL else 0)
                if el or er:
                    vals.append("pos %s <%d 0 %d 0>;" % (b, el, el + er))
            singles[name] = " ".join(vals)
        return name if singles[name] else None

    pre_reach = max(M.marks[g][1] - M.mb(g)[0] for g in PRE_BELOW)     # anchor to left edge
    rho = defaultdict(list)            # room between the group's centre and a prepositive accent
    for b in soft:
        rho[qz(M.base[b]["pre"] - pre_reach - G - M.base[b]["below"][0])].append(b)
    nb = 0
    bemit(" lookup BelowRoom {\n  lookupflag UseMarkFilteringSet @BELOWPRE;")
    # letters with a descender: the group keeps to its side of the stem
    hrules = defaultdict(list)
    for b in hard:
        d = M.base[b]
        c, adv = d["below"][0], d["adv"]
        for pre in (1, 0):
            for k in ((3, 2, 1) if (not pre and d["below"][1] > 0) else (2, 1)):   # three only inside final kaf
                for s in seqs(k, widths):
                    W = sum(s) + (k - 1) * G
                    lft, rgt = c - W / 2, c + W / 2
                    sh = pp = 0
                    hi = d["hi"]
                    if pre:
                        ph = d["pre"] - pre_reach - G
                        hi = ph if hi is None else min(hi, ph)
                    if hi is not None and rgt > hi:
                        sh = hi - rgt
                    if d["lo"] is not None and lft + sh < d["lo"]:
                        need = d["lo"] - (lft + sh)
                        if pre:                       # nowhere to go: the prepositive accent moves out
                            pp = need
                        sh += need
                    el = max(0, G / 2 - (lft + sh)) if d["lo"] is None else 0
                    er = max(0, (rgt + sh) - (adv - G / 2)) if (d["hi"] is None and not pre) else pp
                    q = lambda v: (qz(v) if abs(v) >= TOL else 0)
                    key = (pre, k, s, q(sh), q(el), q(er), q(pp))
                    if any(key[3:]):
                        hrules[key].append(b)
    for (pre, k, s, sh, el, er, pp), bs in sorted(hrules.items(), key=lambda kv: (-kv[0][0], -kv[0][1], kv[0][2:])):
        first = cl(wq[s[0]]) + "'" + (" lookup %s" % shx(sh) if sh else "")
        rest = " ".join(cl(wq[w]) + "'" for w in s[1:])
        tail = (cl(PRE_BELOW) + ("' lookup %s" % shx(pp) if pp else "")) if pre else ""
        bemit("  pos %s'%s %s %s %s;" % (cl(bs), " lookup %s" % wide(el, er) if (el or er) else "", first, rest, tail))
        nb += 1
    for k in (2, 1):                   # with yetiv or dehi at the letter's right foot
        for s in seqs(k, widths):
            W = sum(s) + (k - 1) * G
            for rv, bs in sorted(rho.items()):
                sh = max(0, W / 2 - rv)
                sh = qz(sh) if sh >= TOL else 0
                lk = room_lookup(W, sh) if sh else None
                if not sh:
                    lk = room_lookup(W)
                if sh or lk:
                    first = cl(wq[s[0]]) + "'" + (" lookup %s" % shx(-sh) if sh else "")
                    rest = " ".join(cl(wq[w]) + "'" for w in s[1:])
                    bemit("  pos %s'%s %s %s %s;" % (cl(bs), " lookup %s" % lk if lk else "", first, rest, cl(PRE_BELOW)))
                    nb += 1
    for k in (3, 2, 1):
        for s in seqs(k, widths):
            lk = room_lookup(sum(s) + (k - 1) * G)
            if lk:
                bemit("  pos @ANYBASE' lookup %s %s;" % (lk, " ".join(cl(wq[w]) + "'" for w in s)))
                nb += 1
    bemit(" } BelowRoom;")

    # ---- accents above: holam, the postpositive accents, telisha gedola
    aq = width_classes(M, achain, (1.2, 2.2, 3.3, 4.2))
    awidths = sorted(aq)
    hr, ga = M.w(HOLAM) / 2, G * 0.7
    tg_half = M.w(TG) / 2
    na = 0

    def holx(b, hol):
        d = M.base[b]
        return (d["above"] + d["left"]) / 2 + 12 if (hol == HOLAM and b in VAVS) else d["left"]

    def aseq(s, first_lookup):
        return " ".join(cl(aq[w]) + "'" + (" lookup %s" % first_lookup if (i == 0 and first_lookup) else "")
                        for i, w in enumerate(s))

    def solve(W, lam, rm):
        """Group of width W: lam is the free half-room on the crowded side, rm the room to give way."""
        dfc = max(0, W / 2 - lam)
        sh = min(dfc, max(0, rm - W / 2))
        rem = dfc - sh
        return (qz(sh) if sh >= TOL else 0), (qz(rem) if rem >= TOL else 0)

    bemit(" lookup AboveRoom {\n  lookupflag UseMarkFilteringSet @ABOVEALL;")
    for b in tall:
        d = M.base[b]
        for k in (2, 1):
            for s in seqs(k, awidths):
                W = sum(s) + (k - 1) * G
                sh = d["alo"] - (d["above"] - W / 2)
                if sh >= TOL:
                    bemit("  pos %s' %s;" % (b, aseq(s, shx(qz(sh)))))
                    bemit("  pos %s' %s' %s;" % (b, cl([HOLAM, HHASER]), aseq(s, shx(qz(sh)))))
                    na += 2
    for hol in (HOLAM, HHASER):        # holam at the letter's left shoulder: accents give way to the right
        grp = defaultdict(list)
        for b in anybase:
            d = M.base[b]
            grp[(qz(d["above"] - (holx(b, hol) + hr) - ga), qz(d["adv"] + OVER - d["above"]))].append(b)
        for k in ((2, 1) if hol == HOLAM else (1,)):
            for s in seqs(k, awidths):
                W = sum(s) + (k - 1) * G
                for (lam, rm), bs in sorted(grp.items()):
                    sh, rem = solve(W, lam, rm)
                    if sh or rem:
                        bemit("  pos %s'%s %s'%s %s;" % (cl(bs), " lookup %s" % wide(rem, 0) if rem else "", hol,
                                                         " lookup %s" % shx(-rem) if rem else "", aseq(s, shx(sh) if sh else None)))
                        na += 1
    pq = width_classes(M, POST, (2.2,))        # pashta and telisha qetana; segolta and zinor
    for pw, pgs in sorted(pq.items()):   # an accent and a postpositive accent on the last letter
        grp = defaultdict(list)
        for b in anybase:
            d = M.base[b]
            grp[(qz(d["above"] - (postx[b] + pw / 2) - ga), qz(d["adv"] + OVER - d["above"]))].append(b)
        for s in seqs(1, awidths):
            for (lam, rm), bs in sorted(grp.items()):
                sh, rem = solve(s[0], lam, rm)
                if sh or rem:
                    p = cl(pgs) + "'" + (" lookup %s" % shx(-rem) if rem else "")
                    a = aseq(s, shx(sh) if sh else None)
                    bemit("  pos %s' %s %s;" % (cl(bs), a, p))
                    bemit("  pos %s' %s %s;" % (cl(bs), p, a))
                    na += 2
    grp = defaultdict(list)            # an accent and telisha gedola on the first letter
    for b in anybase:
        d = M.base[b]
        grp[(qz(tgx[b] - tg_half - ga - d["above"]), qz(d["above"] + OVER))].append(b)
    for s in seqs(1, awidths):
        for (lam, rm), bs in sorted(grp.items()):
            sh, rem = solve(s[0], lam, rm)
            if sh or rem:
                t = TG + "'" + (" lookup %s" % shx(rem) if rem else "")
                a = aseq(s, shx(-sh) if sh else None)
                bemit("  pos %s' %s %s;" % (cl(bs), a, t))
                bemit("  pos %s' %s %s;" % (cl(bs), t, a))
                na += 2
    grp = defaultdict(list)            # holam and a postpositive accent
    for hol in (HOLAM, HHASER):
        for pw, pgs in sorted(pq.items()):
            for b in anybase:
                dfc = (postx[b] + pw / 2) - (holx(b, hol) - hr - ga)
                if dfc >= TOL:
                    grp[(hol, pw, qz(dfc))].append(b)
    for (hol, pw, dfc), bs in sorted(grp.items()):
        bemit("  pos %s' %s' %s' lookup %s;" % (cl(bs), hol, cl(pq[pw]), shx(-dfc)))
        na += 1
    bemit(" } AboveRoom;")

    # ---- rafe: the accents go above it
    rb = M.mb(RAFE)
    lift = r(rb[3] - M.mb(u(0x597))[1] + 25)
    singles["LIFT"] = "pos @ANYMARK <0 %d 0 0>;" % lift
    bemit(" lookup RafeLift {\n  lookupflag UseMarkFilteringSet @ABOVERAFE;")
    bemit("  pos %s %s' lookup LIFT;" % (RAFE, cl(aboveset)))
    bemit("  pos %s %s %s' lookup LIFT;" % (RAFE, cl(aboveset), cl(aboveset)))
    bemit("  pos %s %s %s %s' lookup LIFT;\n } RafeLift;" % (RAFE, cl(aboveset), cl(aboveset), cl(aboveset)))

    acc_h = M.mb(u(0x597))[3] - M.mb(u(0x597))[1]
    singles["DOTUP"] = "pos %s <0 %d 0 0>;" % (UPDOT, r(M.mb(u(0x594))[3] + 25 - M.mb(UPDOT)[1]))
    singles["DOTUP2"] = "pos %s <0 %d 0 0>;" % (UPDOT, r(M.w(HOLAM) + 25))
    singles["DOTDOWN"] = "pos %s <0 %d 0 0>;" % (LOWDOT, -r(M.mb(LOWDOT)[3] - M.mb(u(0x591))[1] + 25))
    bemit(" lookup Puncta {\n  lookupflag UseMarkFilteringSet %s;" % cl(aboveset + belowset + [HOLAM, HHASER]))
    bemit("  pos %s' lookup DOTUP @ACHAIN;" % UPDOT)
    bemit("  pos %s' lookup DOTDOWN %s;" % (LOWDOT, cl(BELOW_ACC)))
    bemit("  pos %s %s %s' lookup DOTUP2;" % (cl(VAVS), cl([HOLAM, HHASER]), UPDOT))
    bemit(" } Puncta;")
    if shins:                          # a postpositive accent on a sin: left of the sin dot
        shin = u(0x5E9)
        d = M.base[shin]
        bemit(" lookup SinPost {\n  lookupflag UseMarkFilteringSet %s;" % cl([SIN] + POST))
        for pw, pgs in sorted(pq.items()):
            need = (postx[shin] + pw / 2) - (d["sin"] - M.w(SIN) / 2 - ga)
            if need >= TOL:
                bemit("  pos %s %s' lookup %s;" % (SIN, cl(pgs), shx(-qz(need))))
        bemit(" } SinPost;")
    if tall and shins:
        bemit(" lookup HolamShin {\n  lookupflag UseMarkFilteringSet %s;" % cl([HOLAM, SHIN]))
        bemit("  pos %s' lookup %s %s %s %s;\n } HolamShin;" % (cl(tall), wide(30, 0), HOLAM, cl(shins), SHIN))

    allmarks = sorted(set(belowset + aboveset + PRE_BELOW + POST + [TG, HOLAM, HHASER, RAFE, flo, btw] + orph))
    at = L.index("feature mkmk {")          # the single adjustments stand outside any feature
    L[at:at] = ["@ANYMARK = %s;" % cl(allmarks)] + \
               ["lookup %s { %s } %s;" % (name, rule, name) for name, rule in singles.items() if rule]
    L.extend(body)
    emit("} mkmk;")
    stats = dict(below_rules=nb, above_rules=na, singles=len(singles))
    newmarks = lig + postm + [tgm, btw, furt, flo] + orph + sheva_na + dag_h + [CGJ]
    return "\n".join(L) + "\n", newmarks, stats


# ---------------------------------------------------------------- merging the new lookups in

def walk(obj, fn):
    if isinstance(obj, (list, tuple)):
        for o in obj:
            walk(o, fn)
    elif hasattr(obj, "__dict__"):
        fn(obj)
        for v in list(obj.__dict__.values()):
            if isinstance(v, (list, tuple)) or hasattr(v, "__dict__"):
                walk(v, fn)


def merge_layout(font, tmp, replace):
    gd, ngd = font["GDEF"].table, tmp["GDEF"].table
    nsets = getattr(ngd, "MarkGlyphSetsDef", None)
    setoff = 0
    if nsets is not None:
        if getattr(gd, "MarkGlyphSetsDef", None) is None:
            gd.MarkGlyphSetsDef = nsets
            gd.Version = max(gd.Version, 0x00010002)
        else:
            setoff = len(gd.MarkGlyphSetsDef.Coverage)
            gd.MarkGlyphSetsDef.Coverage.extend(nsets.Coverage)
            gd.MarkGlyphSetsDef.MarkSetCount = len(gd.MarkGlyphSetsDef.Coverage)
    for tag in ("GSUB", "GPOS"):
        if tag not in tmp:
            continue
        T, N = font[tag].table, tmp[tag].table
        off = len(T.LookupList.Lookup)

        def fix(o):
            if type(o).__name__ in ("SubstLookupRecord", "PosLookupRecord"):
                o.LookupListIndex += off
        for lk in N.LookupList.Lookup:
            walk(lk.SubTable, fix)
            if lk.LookupFlag & 0x10:
                lk.MarkFilteringSet += setoff
            T.LookupList.Lookup.append(lk)
        T.LookupList.LookupCount = len(T.LookupList.Lookup)
        # the new features, as the feature file gave them to hebr
        nheb = [s for s in N.ScriptList.ScriptRecord if s.ScriptTag == "hebr"][0].Script.DefaultLangSys
        new_idx = []
        for fi in nheb.FeatureIndex:
            fr = N.FeatureList.FeatureRecord[fi]
            rec = ot.FeatureRecord()
            rec.FeatureTag = fr.FeatureTag
            rec.Feature = ot.Feature()
            rec.Feature.FeatureParams = None
            rec.Feature.LookupListIndex = [i + off for i in fr.Feature.LookupListIndex]
            rec.Feature.LookupCount = len(rec.Feature.LookupListIndex)
            T.FeatureList.FeatureRecord.append(rec)
            new_idx.append(len(T.FeatureList.FeatureRecord) - 1)
        T.FeatureList.FeatureCount = len(T.FeatureList.FeatureRecord)
        heb = [s for s in T.ScriptList.ScriptRecord if s.ScriptTag == "hebr"][0].Script
        for ls in [heb.DefaultLangSys] + [l.LangSys for l in heb.LangSysRecord]:
            keep = [i for i in ls.FeatureIndex if T.FeatureList.FeatureRecord[i].FeatureTag not in replace[tag]]
            ls.FeatureIndex = keep + new_idx
            ls.FeatureCount = len(ls.FeatureIndex)
        # feature list back in alphabetical order
        recs = T.FeatureList.FeatureRecord
        perm = sorted(range(len(recs)), key=lambda i: (recs[i].FeatureTag, i))
        newpos = {old: new for new, old in enumerate(perm)}
        T.FeatureList.FeatureRecord = [recs[i] for i in perm]
        for s in T.ScriptList.ScriptRecord:
            for ls in ([s.Script.DefaultLangSys] if s.Script.DefaultLangSys else []) + [l.LangSys for l in s.Script.LangSysRecord]:
                ls.FeatureIndex = sorted(newpos[i] for i in ls.FeatureIndex)
                if ls.ReqFeatureIndex != 0xFFFF:
                    ls.ReqFeatureIndex = newpos[ls.ReqFeatureIndex]
        fv = getattr(T, "FeatureVariations", None)
        if fv is not None:
            for rec in fv.FeatureVariationRecord:
                for sub in rec.FeatureTableSubstitution.SubstitutionRecord:
                    sub.FeatureIndex = newpos[sub.FeatureIndex]


def rename(font, style_hint=None):
    name = font["name"]
    for n in name.names:
        s = n.toUnicode()
        if n.nameID in (1, 3, 4, 16, 18, 21):
            s = s.replace(FAMILY_OLD, FAMILY_NEW)
        elif n.nameID in (6, 20):
            s = s.replace(FAMILY_OLD, FAMILY_NEW.replace(" ", ""))
        elif n.nameID == 5:
            s = s + "; " + VERSION_NOTE
        elif n.nameID == 0:
            s = s + " Hebrew layout for the Masoretic text: Biscop.org, 2026."
        else:
            continue
        n.string = s


def build(src, dst, fea_out=None):
    font = TTFont(src)
    for t in ("hdmx", "LTSH", "VDMX", "DSIG"):
        if t in font:
            del font[t]
    font["glyf"].keys()                       # load
    add_glyphs(font)
    M = Metrics(font)
    fea, newmarks, stats = make_fea(font, M)
    if fea_out:
        open(fea_out, "w").write(fea)
    cd = font["GDEF"].table.GlyphClassDef.classDefs
    for g in newmarks:
        cd[g] = 3
    if "uni25E6" in font.getGlyphOrder():
        cd.setdefault("uni25E6", 1)
    buf = io.BytesIO()
    font.save(buf)
    buf.seek(0)
    tmp = TTFont(buf)
    addOpenTypeFeaturesFromString(tmp, fea, tables=["GSUB", "GPOS", "GDEF"])
    buf.seek(0)
    font = TTFont(buf)
    merge_layout(font, tmp, {"GSUB": ("ccmp",), "GPOS": ("mark", "mkmk", "abvm", "blwm")})
    rename(font)
    font.save(dst)
    return stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst"); ap.add_argument("--fea")
    a = ap.parse_args()
    print(a.dst, build(a.src, a.dst, a.fea))
