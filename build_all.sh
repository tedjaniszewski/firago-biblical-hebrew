#!/bin/sh
# build_all.sh FIRAGO_ROMAN_DIR OUT_DIR [WORDS.tsv]
# Builds every Roman weight of FiraGO Biblical Hebrew (TTF and WOFF2) from the upstream
# FiraGO 1.001 TTFs (github.com/bBoxType/FiraGO, Fonts/FiraGO_TTF_1001/Roman)
# and, given a word list (corpus_uxlc.py / corpus_mam.py), runs collide.py on each.
# Needs Python 3.12 with fonttools, brotli, uharfbuzz, freetype-py, numpy.
here="$(cd "$(dirname "$0")" && pwd)"
src="$1"; out="$2"; words="$3"
mkdir -p "$out/woff2" "$here/reports"
for f in "$src"/FiraGO-*.ttf; do
  n=$(basename "$f" .ttf | sed 's/FiraGO-/FiraGOBiblicalHebrew-/')
  ${PYTHON:-python3} "$here/build.py" "$f" "$out/$n.ttf" | tail -1
  ${PYTHON:-python3} -c "import sys;from fontTools.ttLib import TTFont;f=TTFont(sys.argv[1]);f.flavor='woff2';f.save(sys.argv[2])" "$out/$n.ttf" "$out/woff2/$n.woff2"
  [ -n "$words" ] && ${PYTHON:-python3} "$here/collide.py" "$out/$n.ttf" "$words" "$here/reports/collide_$n.tsv" | tail -1
done
