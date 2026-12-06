#!/usr/bin/env python3
"""engines.py FONT WORDS.tsv [REPORT.tsv]: shape every word of the list with HarfBuzz's own
shaper and with CoreText (macOS; `hb-shape --shaper=coretext`, HarfBuzz built with CoreText),
and report the words whose glyphs or glyph positions differ by more than 2 units.
CoreText is the engine of Safari and of macOS applications; collide.py tests only HarfBuzz."""
import sys, re, subprocess, tempfile, collections, os

def parse(line):
    out, pen = [], 0
    for g in line.strip()[1:-1].split("|"):
        m = re.match(r"([^@+]+)(?:@(-?\d+),(-?\d+))?(?:\+(-?\d+))?$", g)
        dx, dy, adv = (int(m.group(i) or 0) for i in (2, 3, 4))
        out.append((m.group(1), pen + dx, dy)); pen += adv
    return out, pen

def shape(font, textfile, shaper):
    return subprocess.run(["hb-shape", "--shaper=" + shaper, "--no-clusters", "--text-file=" + textfile, font],
                          capture_output=True, text=True, check=True).stdout.split("\n")

def main():
    font, words = sys.argv[1], sys.argv[2]
    ws = [l.split("\t")[0] for l in open(words, encoding="utf-8").read().split("\n") if l]
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as t:
        t.write("\n".join(ws))
    a, b = shape(font, t.name, "ot"), shape(font, t.name, "coretext")
    os.unlink(t.name)
    kinds, ex, same = collections.Counter(), {}, 0
    for w, la, lb in zip(ws, a, b):
        A, pa = parse(la); B, pb = parse(lb)
        if [g[0] for g in A] != [g[0] for g in B]:
            k = "glyphs"
        else:
            bad = [x[0] for x, y in zip(A, B) if abs(x[1] - y[1]) > 2 or abs(x[2] - y[2]) > 2]
            k = ("position of " + bad[0]) if bad else ("advance" if abs(pa - pb) > 2 else None)
        if k is None:
            same += 1
        else:
            kinds[k] += 1; ex.setdefault(k, w)
    print("%d words; %d the same in both engines; %d differ (%d kinds)" % (len(ws), same, len(ws) - same, len(kinds)))
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w", encoding="utf-8") as f:
            f.write("kind\twords\texample\n")
            for k, c in kinds.most_common():
                f.write("%s\t%d\t%s\n" % (k, c, ex[k]))
    for k, c in kinds.most_common(12):
        print("  %6d  %s  %s" % (c, k, ex[k]))

main()
