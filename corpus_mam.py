#!/usr/bin/env python3
"""corpus_mam.py MAM_SIMPLE_JSON_DIR WORDS.tsv LINES.tsv : every distinct Hebrew word, and every text string,
of MAM-simple (github.com/bdenckla/MAM-basics, MAM-simple/json-vtrad-mam), in the form collide.py reads.
Every string in the JSON that holds a Hebrew letter is taken; no use is made of the structure."""
import sys, os, glob, json, re, collections
src, out, out2 = sys.argv[1:4]
heb = re.compile("[א-ת]")
cnt, first, lines = collections.Counter(), {}, []


def walk(o, where):
    if isinstance(o, str):
        if heb.search(o):
            lines.append((o, where))
            for w in o.split():
                if heb.search(w):
                    cnt[w] += 1
                    first.setdefault(w, where)
    elif isinstance(o, list):
        for x in o:
            walk(x, where)
    elif isinstance(o, dict):
        for k, v in o.items():
            walk(v, where + "/" + str(k) if len(where) < 40 else where)


for path in sorted(glob.glob(os.path.join(src, "*.json"))):
    walk(json.load(open(path, encoding="utf8")), os.path.basename(path)[:-5])
with open(out, "w", encoding="utf8") as f:
    for w, n in cnt.most_common():
        f.write("%s\t%d\t%s\n" % (w, n, first[w]))
with open(out2, "w", encoding="utf8") as f:
    for t, where in lines:
        f.write("%s\t1\t%s\n" % (t.replace("\t", " ").replace("\n", " "), where))
print(len(cnt), "distinct words,", sum(cnt.values()), "tokens,", len(lines), "strings")
