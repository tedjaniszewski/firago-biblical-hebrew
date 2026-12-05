#!/usr/bin/env python3
"""corpus_uxlc.py UXLC_BOOKS_DIR OUT.tsv : every distinct pointed word of the UXLC, with its count and first place.

Reads the tanach.us book files (w, k and q elements; the note marks x and the samekh/pe/reversed-nun
elements are left out; the morphological slash is removed). A word joined by maqaf to the next is kept
with its maqaf, since the font's word-end rules look at it.
"""
import sys, os, glob, collections
from lxml import etree
src, out = sys.argv[1], sys.argv[2]
cnt, first = collections.Counter(), {}
for path in sorted(glob.glob(os.path.join(src, "*.xml"))):
    name = os.path.basename(path)[:-4]
    if name.endswith(".DH") or name in ("TanachHeader", "TanachIndex"):
        continue
    for v in etree.parse(path).iter("v"):
        c = v.getparent().get("n")
        for el in v.iter("w", "k", "q"):
            t = (el.text or "") + "".join((x.tail or "") for x in el)
            t = t.replace("/", "").strip()
            if t:
                cnt[t] += 1
                first.setdefault(t, "%s %s:%s" % (name, c, v.get("n")))
if len(sys.argv) > 3:          # also every verse, as one line of text
    with open(sys.argv[3], "w", encoding="utf8") as f:
        for path in sorted(glob.glob(os.path.join(src, "*.xml"))):
            name = os.path.basename(path)[:-4]
            if name.endswith(".DH") or name in ("TanachHeader", "TanachIndex"):
                continue
            for v in etree.parse(path).iter("v"):
                ws = []
                for el in v.iter("w", "q"):
                    t = ((el.text or "") + "".join((x.tail or "") for x in el)).replace("/", "").strip()
                    if t:
                        ws.append(t)
                line = " ".join(ws).replace("\u05be ", "\u05be")
                f.write("%s\t1\t%s %s:%s\n" % (line, name, v.getparent().get("n"), v.get("n")))
with open(out, "w", encoding="utf8") as f:
    for w, n in cnt.most_common():
        f.write("%s\t%d\t%s\n" % (w, n, first[w]))
print(len(cnt), "distinct words,", sum(cnt.values()), "tokens")
