# FiraGO Biblical Hebrew

*Version "Biblical Hebrew 0.1" (2026-12-05) on FiraGO 1.001, upstream commit `5bbcb9d` of github.com/bBoxType/FiraGO.*

A fork of FiraGO (bBox Type; SIL Open Font License 1.1, `OFL.txt`) whose Hebrew
can set the Masoretic Text: every point and accent in any biblical combination,
placed without collision. The outlines are FiraGO's; what is new is the layout
of the script `hebr`, a handful of derived glyphs, and nothing else. Latin,
Greek, Arabic and the rest are untouched.

Guides: the *SBL Hebrew Font User Manual* 1.5x and the documentation of
*Taamey D Web* (bdenckla, MAM-basics). Test corpora: the UXLC
(the `Books` folder of tanach.us's `Tanach.xml.zip`, UXLC 2.6) and MAM (`MAM-simple/json-vtrad-mam` of
github.com/bdenckla/MAM-basics).

## 1. What is here

| | |
|---|---|
| `build.py` | the build: one upstream FiraGO TTF in, one fork TTF out. Everything is computed from the font's own outlines and anchors, so one script serves all weights. `--fea` writes the generated feature file. |
| `build_all.sh` | all fifteen Roman weights, TTF and WOFF2, with the collision check |
| `collide.py` | shapes every word with HarfBuzz, rasterises each glyph and reports marks that touch (hard) or come within 10 units (near) of another mark or a letter |
| `corpus_uxlc.py`, `corpus_mam.py` | word and verse lists from the two corpora |
| `proof_cases.txt`, `proofs/` | the hard cases, rendered in the fork and in upstream FiraGO |
| `fonts/`, `fonts/woff2/` | the built family, `FiraGOBiblicalHebrew-{Weight}.ttf` |
| `reports/` | `collide_*.tsv` for each weight; `collide_firago_upstream.tsv` for FiraGO itself |

Rebuild: clone github.com/bBoxType/FiraGO, then
`sh build_all.sh …/Fonts/FiraGO_TTF_1001/Roman fonts words.tsv`
(Python 3.12 with fonttools, brotli, uharfbuzz, freetype-py, numpy).

## 2. What FiraGO lacked

FiraGO has a glyph for every character of U+0591–05C7 and an anchor for each
on every letter, but attaches marks one at a time: two marks under a letter are
printed on top of each other, and nothing moves for a narrow letter, a
descender, a lamed or a neighbour. On the UXLC's 113,054 distinct words
upstream FiraGO Regular has 1,999 colliding pairs of 118 kinds. Its Hebrew
`ccmp` also turned letter + point into the presentation forms (FB2A …), which
hides the points from positioning; the fork removes that.

## 3. What the fork does

1. **Marks below** are set right to left in the order of the text, the group
   centred on the letter's own anchor; a letter too narrow for its group is
   widened; beside a descender (final kaf, nun, pe, tsadi, qof) the group keeps
   to its side. Prepositive yetiv and dehi stand before the letter.
2. **Marks above** likewise; holam keeps its place at the left (over the vav
   as holam male; `U+05BA` is holam haser on vav), and accents keep clear of
   it, of the shin and sin dots and of lamed's ascender. Prepositive telisha
   gedola and postpositive pashta, zarqa/tsinnor, segolta, telisha qetana stand
   at the letter's edge; a repeated one inside the word (the stress helper,
   `הַמֶּ֙לֶךְ֙`, `לְ֠בַ֠ד`) is centred on its letter.
3. **Meteg**: left of the vowel (vowel + meteg, the default), right
   (meteg + CGJ + vowel), medial in a hataf (hataf + ZWJ + meteg).
4. **Rafe** with accents: the accents go above it.
5. **Yerushalaim**: `לַ͏ִם`, `לָ͏ְמָה` (vowel, CGJ U+034F, hiriq or sheva; also
   without the CGJ where the shaper keeps the order): the orphan vowel stands
   under the gap after the lamed, accents between.
6. **Furtive patah** under final het, ayin, he: shifted right.
7. **Holam haser before a quiescent alef** (`רֹאשׁ`, `בֹּא`) floats toward the
   alef.
8. **Puncta extraordinaria** U+05C4, U+05C5: outside every other mark.
9. **Masora circle** U+05AF: over a letter; CGJ + circle sets it between two
   letters; it also sits on maqaf and space.
10. **Nun hafukha** U+05C6, paseq, sof pasuq, and for transcription the
    combining dot, ring, diaeresis and stroke (U+0307, U+030A, U+0308, U+0336)
    and U+25E6 on Hebrew letters.
11. **Qamats qatan** U+05C7, **atnah hafukh** U+05A2 against yerah ben yomo
    U+05AA: FiraGO's own distinct glyphs, positioned like their kin.
12. **U+05C8 (sheva na) and U+05C9 (dagesh hazaq)**, which the Taamey D
    documentation gives for Unicode 18: provisional glyphs (a larger sheva, a
    larger dagesh). Their code points were not checked against the Unicode
    Standard itself.

Encoding expected: the order of SBL Hebrew's manual (letter, shin/sin dot,
dagesh, rafe, vowels, meteg, accents). HarfBuzz reorders marks by a modified
combining class in any case, so most other orders give the same result; CGJ is
what holds an order that matters.

## 4. Checked, and not

1. `collide.py` on every distinct word of the UXLC and MAM (148,918) in all
   fifteen weights: no pair touching and none within 10 units in Hair to
   Medium. SemiBold, Bold, ExtraBold: 27, 7, 36 pairs within 10 units, none
   touching. Heavy: 65 near and one touching (the orphan sheva of
   `יְרוּשָׁלָ֑͏ְמָה` against the atnah, once, in MAM's Kings). Regular also on the UXLC's
   23,213 whole verses (marks against the neighbouring word): none.
2. The checker does not test dagesh, shin and sin dots against their own
   letter, and it cannot judge whether a placement is the right one, only that
   nothing touches. The proofs were read by eye at one size, Regular chiefly.
3. Shaped only with HarfBuzz 15 (Chrome, Firefox, Android, LibreOffice, XeTeX/LuaTeX use it).
   CoreText (Safari, macOS apps) and DirectWrite/Uniscribe (Word) were not
   tested; they order marks differently and may need the SBL order strictly.
4. The Italic weights of FiraGO also carry Hebrew; they are not built.
5. Vertical extent: three stacked things (rafe + accent, accent + upper
   punctum) rise above FiraGO's line height; set the line spacing at 1.6 or more
   for pointed text.

## 5. Not done

1. Taamey D's stylistic sets ss01–03 (other shapes of qamats qatan) and its
   "top meteg" for the dehi stress helper.
2. Dual cantillation of the Decalogue is set as encoded (both accents on the
   letter); no special arrangement.
3. No new drawing: the medial-meteg hatafs, the stress-helper forms and the
   new marks are composed or scaled from FiraGO's outlines.
4. Kerning between pointed words is FiraGO's; a mark group wider than its
   letter widens the letter rather than overhanging the neighbour.

## 6. Licence

The fonts: SIL OFL 1.1 (`OFL.txt`), as FiraGO. The scripts: MIT (`LICENSE`). FiraGO's `OFL.txt` declares no Reserved Font Name, but
the fork is still named apart ("FiraGO Biblical Hebrew") so that it is not mistaken for
the original. Copyright in the outlines: bBox Type GmbH / Carrois Corporate
and HERE Europe B.V.
