"""Build kanji.js from KANJIDIC2 and check decks.js against JMdict.

Usage: python3 -I build.py kanjidic2.xml.gz [JMdict_e.gz]
Run it again after adding a deck. Fails if a deck is malformed or uses a kanji with no data.
Data: https://www.edrdg.org/ (KANJIDIC2, JMdict; CC BY-SA 4.0)
"""
import gzip, json, re, sys
import xml.etree.ElementTree as ET
from pathlib import Path

here = Path(__file__).parent
src = (here / "decks.js").read_text(encoding="utf-8")
RUBY = re.compile(r"\[([^|\]]+)\|([^\]]+)\]")
is_kanji = lambda c: "一" <= c <= "鿿" or c == "々"

# --- decks ---
words = re.findall(r'\bj:"([^"]+)"', src)
sentences = re.findall(r'\bx:"([^"]+)"', src)
plain = [RUBY.sub(r"\1", w) for w in words]
assert len(words) == len(sentences) == len(re.findall(r'\bxe:"', src)) == len(re.findall(r'\be:"', src)), "a card is missing a field"
assert len(set(plain)) == len(plain), f"duplicate words: {sorted(p for p in set(plain) if plain.count(p) > 1)}"
for s in words + sentences:  # every kanji must sit inside a [漢字|かな] pair
    bare = [c for c in RUBY.sub("", s) if is_kanji(c)]
    assert not bare, f"kanji without furigana {bare} in: {s}"
print(f"{len(words)} cards, {src.count('name:')} deck(s)")

# --- kanji.js: every school/jinmeiyo kanji plus anything else the decks use ---
used = {c for s in words + sentences for c in s if is_kanji(c)}
out = {}
for _, ch in ET.iterparse(gzip.open(sys.argv[1])):
    if ch.tag != "character":
        continue
    lit = ch.findtext("literal")
    if ch.findtext("misc/grade") or lit in used:
        r = lambda t: "、".join(x.text for x in ch.iterfind(f".//reading[@r_type='{t}']"))
        m = "; ".join(x.text for x in ch.iterfind(".//meaning") if "m_lang" not in x.attrib)
        out[lit] = [m, r("ja_on"), r("ja_kun")]
    ch.clear()
missing = used - out.keys() - {"々"}
assert not missing, f"no KANJIDIC entry for {missing}"
(here / "kanji.js").write_text("const KANJI=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
print(f"kanji.js: {len(out)} kanji")

# --- JMdict: confirm each reading is a real (kanji, reading) pair ---
if len(sys.argv) > 2:
    pairs = set()
    for _, e in ET.iterparse(gzip.open(sys.argv[2])):
        if e.tag == "entry":
            rebs = [x.text for x in e.iterfind("r_ele/reb")]
            pairs.update((k.text, r) for k in e.iterfind("k_ele/keb") for r in rebs)
            e.clear()
    def known(k, r):
        return (k, r) in pairs
    def word_ok(w):  # whole word, or without a trailing particle
        k, r = RUBY.sub(r"\1", w), RUBY.sub(r"\2", w)
        return k == r or known(k, r) or any(k.endswith(p) and known(k[:-len(p)], r[:-len(p)]) for p in ("に", "として"))
    bad_words = [RUBY.sub(r"\1", w) for w in words if not word_ok(w)]
    chunks = {(k, r) for s in words + sentences for k, r in RUBY.findall(s)}
    bad_chunks = sorted(f"{k}={r}" for k, r in chunks if not known(k, r))
    print(f"headwords not found in JMdict as written ({len(bad_words)}): {' '.join(bad_words)}")
    print(f"furigana chunks not found as standalone JMdict words ({len(bad_chunks)} of {len(chunks)}; check by eye): {' '.join(bad_chunks)}")
