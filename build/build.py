#!/usr/bin/env python3
"""Build every page from src/ templates and data/ JSON.

    python3 build/build.py

Reads:  src/*.html, src/common.js, data/*.json
Writes: assets/common.js and the pages in kanji/, words/ and kana/.
Standard library only. Run it from anywhere; paths are relative to the repo.
"""
import hashlib
import json, re, html as H
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, DATA = ROOT / "src", ROOT / "data"

def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))

def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))

def fill(template, **values):
    text = (SRC / template).read_text(encoding="utf-8")
    for key, val in values.items():
        token = f"__{key}__"
        if token not in text:
            raise SystemExit(f"{template}: placeholder {token} not found")
        text = text.replace(token, val)
    return text

HEAD_EXTRA = ('<link rel="manifest" href="{r}manifest.webmanifest">\n<meta name="theme-color" content="#B3261E">\n'
              '<link rel="apple-touch-icon" href="{r}assets/icons/icon-180.png">\n<meta name="apple-mobile-web-app-capable" content="yes">\n')
WRITTEN = []

INDEX_VERSION = ""
SENTENCES_VERSION = ""
COMMON_VERSION = ""   # set once assets/common.js is written; pages load common.js?v=<version> so a page and its script always match

THEME_BOOT = ('<script>try{var t=localStorage.getItem("theme");'
              'if(t==="dark")document.documentElement.setAttribute("data-theme","dark");'
              'else if(t!=="auto")document.documentElement.setAttribute("data-theme","light")}catch(e){}</script>')

def _theme_rules(inner, prefix):
    """Prefix every selector in a block of CSS rules, so a theme attribute on <html> can switch it on or off."""
    out, i = [], 0
    while True:
        j = inner.find("{", i)
        if j < 0:
            break
        k = inner.find("}", j)
        sels, body = inner[i:j].strip(), inner[j:k + 1]
        def pre(s):
            s = s.strip()
            if s.startswith(":root"):
                return prefix + s[5:]            # ":root" or ":root body" both work
            if s.startswith("html"):
                return "html" + prefix[5:] + s[4:]
            return prefix + " " + s
        out.append(",".join(pre(s) for s in sels.split(",")) + body)
        i = k + 1
    return "".join(out)

def theme_css(text):
    """Every dark-mode block follows the device unless the reader has chosen light or dark by hand:
    @media (dark){X} becomes @media (dark){:root:not([light]) X} plus :root[dark] X."""
    pat = re.compile(r"@media\s*\(prefers-color-scheme:\s*dark\)\s*\{")
    out, pos = [], 0
    for m in pat.finditer(text):
        if m.start() < pos:
            continue
        depth, k = 1, m.end()
        while depth and k < len(text):
            depth += {"{": 1, "}": -1}.get(text[k], 0); k += 1
        inner = text[m.end():k - 1]
        if text[k:k + 14] == "/*theme-dark*/":   # this block has been done already
            continue
        guard = ':root:not([data-theme="light"])'
        raw = inner.replace(guard, ":root")          # some pages were written with the light guard already
        out.append(text[pos:m.start()])
        out.append("@media (prefers-color-scheme: dark){" + _theme_rules(raw, guard) + "}/*theme-dark*/"
                   + _theme_rules(raw, ':root[data-theme="dark"]'))
        pos = k
    out.append(text[pos:])
    return "".join(out)

def write(rel, text):
    if rel.endswith(".html") or rel.endswith(".js"):
        text = theme_css(text)
    if rel.endswith(".html") and "data-theme" not in text.split("</head>")[0].split("<style")[0]:
        text = re.sub(r'(<meta charset="utf-8">)', lambda m: m.group(1) + "\n" + THEME_BOOT, text, count=1)
    if rel.endswith(".html") and "assets/sentences.js" in text and SENTENCES_VERSION:
        text = text.replace('assets/sentences.js"', 'assets/sentences.js?v=' + SENTENCES_VERSION + '"')
    if rel.endswith(".html") and 'id="search"' in text and "search-index.js" not in text:
        depth = "../" * rel.count("/")
        text = text.replace('<script src="' + depth + 'assets/common.js', '<script src="' + depth + 'assets/search-index.js?v=' + INDEX_VERSION + '"></script>\n<script src="' + depth + 'assets/common.js', 1)
    if rel.endswith(".html"):
        # the web font must never hold the page up (offline it can't load): load its stylesheet without blocking
        text = re.sub(r'<link href="(https://fonts\.googleapis\.com/css2\?[^"]+)" rel="stylesheet">',
                      lambda m: '<link href="' + m.group(1) + '" rel="stylesheet" media="print" onload="this.media=' + "'all'" + '">', text)
    if rel.endswith(".html") and COMMON_VERSION:
        text = text.replace('assets/common.js"', 'assets/common.js?v=' + COMMON_VERSION + '"')
    if rel.endswith(".html") and 'rel="manifest"' not in text:
        depth = "../" * rel.count("/")
        text = text.replace("</head>", HEAD_EXTRA.format(r=depth) + "</head>", 1)
    WRITTEN.append(rel)
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"  {rel}  ({len(text)//1024} KB)")

# ---------------------------------------------------------------- data
kanji = load("kanji.json")            # K, CH, LV, P for all N5-N2 kanji
words = load("kanji-words.json")      # words for every kanji, grouped by reading
words_data = words
readings = load("readings.json")      # reading dictionary for the on/kun engine
extra = load("sentences-extra.json")  # sentences written for the situation page
for _lv in (5, 4, 3, 2):                  # sentences written to cover words and kanji, level by level
    if (DATA / f"sentences-n{_lv}.json").exists():
        extra += load(f"sentences-n{_lv}.json")
natural_en = load("sentence-builder-english.json")
KANJI_SET = dump("".join(kanji["K"].keys()))

I_ROW = "いきしちにひみりぎじびぴ"
E_ROW = "えけせてねへめれげぜべぺ"

GODAN = {"う": ("い", "わ", "っ"), "く": ("き", "か", "い"), "ぐ": ("ぎ", "が", "い"), "す": ("し", "さ", "し"), "つ": ("ち", "た", "っ"),
         "ぬ": ("に", "な", "ん"), "ぶ": ("び", "ば", "ん"), "む": ("み", "ま", "ん"), "る": ("り", "ら", "っ")}
END = r"(?![\u3041-\u309f])|(?=[はがをにでへともかやねよの][^\u3041-\u309f]|です|でした|ので|のに|と)"

GODAN_RU = {"かじる", "ちぎる", "しゃべる", "かえる", "はいる", "しる", "きる", "はしる", "へる", "すべる", "ける", "にぎる"}   # look like る-verbs but aren't
HONORIFIC_I = {"いらっしゃる", "なさる", "くださる", "おっしゃる"}   # ます-stem in い: いらっしゃいます

def word_forms(key, group):
    """The written forms of a kana verb or adjective, so conjugated words link to the dictionary word."""
    if key.endswith("する"):
        s = key[:-2]
        tails = ("する", "します", "しました", "しません", "しませんでした", "しましょう", "して", "した", "しない", "しなかった",
                 "しよう", "すれば", "させ", "される", "できる", "できます", "しづらい", "しやすい", "しにくい", "しながら", "せず",
                 "されます", "されました", "されて", "された", "させて", "させます", "させました", "させる")
        return [s + x for x in tails]
    if group == "verb" and key[-1] in GODAN:
        if key[-1] == "る" and len(key) >= 2 and key[-2] in I_ROW + E_ROW and key not in GODAN_RU:   # る-verb
            s = key[:-1]
            tails = ("る", "ます", "ました", "ません", "ませんでした", "ましょう", "て", "た", "ない", "なかった", "なくて",
                     "られる", "られます", "させる", "よう", "れば", "たい", "たく", "ながら", "なさい", "ず", "やすい", "にくい", "すぎ")
            return [s + x for x in tails]
        i, a, t = GODAN[key[-1]]
        if key in HONORIFIC_I:
            i = "い"
        e = E_ROW[I_ROW.index(i)] if i in I_ROW else ""
        o = {"い": "お", "き": "こ", "ぎ": "ご", "し": "そ", "ち": "と", "に": "の", "び": "ぼ", "み": "も", "り": "ろ"}.get(i, "")
        s, voiced = key[:-1], key[-1] in "ぐぬぶむ"
        te, ta = ("で", "だ") if voiced else ("て", "た")
        tails = [key, i + "ます", i + "ました", i + "ません", i + "ませんでした", i + "ましょう", i + "たい", i + "たく",
                 i + "ながら", i + "なさい", i + "やすい", i + "にくい", i + "すぎ", t + te, t + ta,
                 a + "ない", a + "なかった", a + "なくて", a + "れる", a + "せる", a + "ず"]
        if e:
            tails += [e + "ば", e + "る", e + "ます", e + "ません"]
        if o:
            tails += [o + "う"]
        return [s + x for x in tails]
    if group == "desc" and key.endswith("い") and len(key) >= 3:        # い-adjective
        s = key[:-1]
        return [key] + [s + x for x in ("く", "くない", "くなかった", "かった", "くて", "ければ", "さ", "そう", "すぎ")]
    return [key]

def kana_word_map():
    """Every written form that should link to a kana word card: {form: [h|k, the word's own spelling]}."""
    out = {}
    for name, tag in (("kana-words.json", "h"), ("katakana-words.json", "k")):
        for w in load(name)["words"]:
            if w.get("g") == "parts":
                continue
            key = w["w"].strip("～〜")
            if "～" in key or "〜" in key:
                continue
            key = key[:-2] if key.endswith("する") and tag == "k" else key
            if len(key) < 2:
                continue
            out.setdefault(key, [tag, key])
            for form in word_forms(key, w.get("g", "")):
                if len(form) >= 2:
                    out.setdefault(form, [tag, key])
    for form, base in (("かもしれません", "かもしれない"), ("いけません", "いけない"), ("いけない", "いけない"),
                       ("ございません", "ございます"), ("ありがとうございます", "ありがとう")):
        if base in out:
            out.setdefault(form, out[base])
    return dump(out)
KANA_WORDS = kana_word_map()

NOTE_RE = re.compile(r"([\u4e00-\u9fff々ヶ]+)\{([^}]+)\}")

def token_roles(n, jr):
    """Hand-marked blocks [[role, text], ...] → one role per space-separated token of the sentence."""
    toks = n.split(" ")
    plains = [NOTE_RE.sub(r"\1", t) for t in toks]
    full = "".join(plains)
    marked = "".join(t for _, t in jr).replace(" ", "")
    if marked != full:
        raise SystemExit(f"block marking doesn't match the sentence:\n  {full}\n  {marked}")
    bounds, pos = [], 0
    for r, t in jr:
        t = t.replace(" ", "")
        bounds.append((pos, pos + len(t), r)); pos += len(t)
    out, pos = [], 0
    for p in plains:
        inside = {r for a, z, r in bounds if a < pos + len(p) and z > pos}
        if len(inside) > 1:                       # a token can only carry one colour
            raise SystemExit("a block boundary falls inside a token (add a space):\n"
                             f"  {' '.join(plains)}\n  token {p!r} spans {sorted(inside)}")
        out.append(next((r for a, z, r in bounds if a <= pos < z), "V")); pos += len(p)
    return out

def english_blocks(en, er):
    """Colour the English: find each marked phrase (or, failing that, its words) and tag it with its block."""
    low = en.lower()
    mask = [""] * len(en)
    def place(t, r):
        t = t.strip().lower()
        if not t:
            return False
        start = 0
        while True:
            k = low.find(t, start)
            if k < 0:
                return False
            if all(m == "" for m in mask[k:k + len(t)]):
                for q in range(k, k + len(t)):
                    mask[q] = r
                return True
            start = k + 1
    for r, t in er:
        if not place(t, r):                       # reordered English: colour the words that are there
            for word in re.findall(r"[\w']+|[?!]", t):
                if len(word) > 1 or word in "?!":
                    place(word, r)
    segs = []
    for ch, r in zip(en, mask):
        if segs and segs[-1][0] == r:
            segs[-1][1] += ch
        else:
            segs.append([r, ch])
    return segs

QUESTION_KA = re.compile(r"^.*[すんたう]か$")

def asks(n):
    """Does this sentence end in the question particle か? That か is coloured as the
    QUESTION block when the line is drawn, so the English '?' has to match it. This has
    to agree exactly with jpFinalKa() in common.js, which decides the Japanese side."""
    toks = (n or "").split(" ")
    t = NOTE_RE.sub(r"\1", toks[-1]).rstrip("。、？?！!") if toks else ""
    return t == "か" or (len(t) > 2 and bool(QUESTION_KA.match(t)))

def mark(s):
    """Add token roles and coloured English to a sentence that has hand-marked blocks."""
    s = dict(s)
    if s.get("jr") and s.get("n"):
        s["roles"] = token_roles(s["n"], s["jr"])
    if s.get("er"):
        er = list(s["er"])
        if asks(s.get("n")) and "?" in s["en"] and not any(r == "Q" for r, _ in er):
            for k in range(len(er) - 1, -1, -1):      # free the ? from whatever block swallowed it
                if er[k][1].rstrip().endswith("?"):
                    er[k] = [er[k][0], er[k][1].rstrip()[:-1].rstrip()]
                    break
            er.append(["Q", "?"])          # か is the question block on both sides
        s["enb"] = english_blocks(s["en"], er)
    s.pop("jr", None); s.pop("er", None)
    return s

_JP_CH = r"[\u3040-\u30ff\u4e00-\u9fff々ヶ～〜]"

def jp_tidy(s):
    """Strip the furigana and close up the spaces that separate Japanese tokens, for text
    shown as prose or on a chip rather than as a marked-up sentence."""
    s = NOTE_RE.sub(r"\1", s)
    for _ in range(3):
        s = re.sub(f"({_JP_CH}) +({_JP_CH})", r"\1\2", s)
    return s.strip()

def check_furigana(where, n):
    """A reading must hang off the kanji it reads, so 冷{つめ}たい and never 冷たい{つめたい},
    and no kanji may go bare. Otherwise NOTE_RE cannot strip it: the braces reach the page
    and the kana and romaji lines show raw kanji. Every other field is checked this way;
    the plain-form lines were not, which is how two of them shipped broken."""
    for m in re.finditer(r".\{[^}]*\}", n):
        if not re.match(r"[\u4e00-\u9fff々ヶ]\{", m.group(0)):
            raise SystemExit(f"{where}: reading does not attach to a kanji: {m.group(0)!r} in {n!r}")
    bare = re.findall(r"[\u4e00-\u9fff々ヶ]", NOTE_RE.sub("", n))
    if bare:
        raise SystemExit(f"{where}: kanji with no reading {''.join(bare)!r} in {n!r}")

def sentence_builder_sentences():
    """The 120 core sentences, from data/sentences-builder.json, grouped by their topic."""
    out = {}
    for t in load("sentences-builder.json"):
        for i, s in enumerate(t["sents"]):
            s = dict(s)
            if s.get("pl"):
                check_furigana(f"sentences-builder.json {t['id']}-{i} plain form", s["pl"]["n"])
            enc = s.pop("enc")
            s["id"] = f"s{t['id']}-{i}"
            s["en"] = natural_en.get(f"{t['id']}-{i}") or " ".join(x[1] for x in enc)
            s["enb"] = english_blocks(s["en"], enc)
            out.setdefault(t["id"], []).append(s)
    return out

SB = sentence_builder_sentences()
EXTRA = {}
for s in extra:
    EXTRA.setdefault(s["topic"], []).append({k: v for k, v in s.items() if k != "topic"})

def words_for(k):
    w = words.get(k)
    if not w:
        return None
    al = w.get("alone")
    return {"r": [[x["t"], x["label"], x["words"]] for x in w["readings"]], "sp": w["sp"],
            "al": [al["w"], al["r"], al["t"]] if al else None}

def word_pattern(key, group):
    """A regex that finds a kana word in a sentence, including the usual conjugated forms of verbs and adjectives."""
    r = word_regex(key, group)
    return re.compile(r)

def spaced(s):
    """Escape a word so it still matches when learner spacing splits it (おいでに なります)."""
    return r"\s?".join(re.escape(c) for c in s)

def word_regex(key, group):
    kata = r"[\u30a0-\u30ffー]"
    # not straight after a kanji or inside a hiragana word, but fine after a particle or a て-form (…は とても, …て もう)
    before = r"(?<![\u4e00-\u9fff" + "".join(c for c in map(chr, range(0x3041, 0x30a0)) if c not in "はがをにでへともかやねよのてた、。") + r"])"
    if key.endswith("する"):                                  # する, コピーする, びっくりする
        stem = key[:-2]
        edge = r"(?<!" + kata + ")" if stem and re.match(kata, stem[0]) else before[:-2] + r"\u30a0-\u30ffー])"
        return (edge + spaced(stem) + r"\s*(?:する|します|しま|した|して|しない|させ|される|しよう|すれ)")
    if re.fullmatch(kata + "+", key):                          # katakana: whole words only (カー is not in カード)
        return (r"(?<!" + kata + ")" + re.escape(key) + r"(?!" + kata + ")")
    if group == "verb" and key[-1] in GODAN:
        stem = spaced(key[:-1])
        if key[-1] == "る" and len(key) >= 3 and key[-2] in I_ROW + E_ROW and key not in GODAN_RU:   # る-verb
            forms = r"(?:る|ます|まし|ません|て|た|ない|なかっ|られ|よう|れば)"
            return (before + stem + forms)
        i, a, t = GODAN[key[-1]]
        if key in HONORIFIC_I:
            i = "い"
        te = ("て" if t in "いし" else "で") if key[-1] in "ぐぬぶむ" else "て"
        ta = "だ" if key[-1] in "ぐぬぶむ" else "た"
        forms = r"(?:" + "|".join([i + "ま", i + "たい", i + "ながら", t + te, t + ta, a + "な", a + "れ", a + "せ", re.escape(key[-1]) + "(?:" + END + ")"]) + ")"
        if key == "いく" or key == "行く":
            forms = forms.replace("いて", "って").replace("いた", "った")
        return (before + stem + forms)
    if group == "desc" and key.endswith("い") and len(key) >= 3:        # い-adjective
        return (before + spaced(key[:-1]) + r"(?:くな|かっ|くて|ければ|く(?![\u3041-\u309f])|い(?:" + END + "))")
    if len(key) <= 2:                                                   # short words: must stand alone
        return (before + spaced(key) + r"(?:" + END + ")")
    if len(key) >= 3:
        return (before + spaced(key))
    return (before + spaced(key) + r"(?:" + END + ")")

def sentence_records(include_phrases=True, include_grammar=False):
    """Every sentence on the site as (record, plain text with spaces between chunks). A record is what the pages render."""
    recs = []
    for sents in SB.values():
        for s in sents:
            recs.append(({k: s[k] for k in ("kj", "kn", "rj", "roles", "en", "enb")}, " ".join(s["kj"])))
    for s in extra:
        r = mark({k: v for k, v in s.items() if k in ("n", "en", "jr", "er")})
        recs.append((r, " ".join(NOTE_RE.sub(r"\1", t) for t in s["n"].split(" "))))
    if include_grammar:
        for g in load("grammar.json"):
            for e in g["ex"]:
                r = mark(e)
                recs.append((r, " ".join(NOTE_RE.sub(r"\1", t) for t in e["n"].split(" "))))
    if include_phrases:
        for c in load("phrasebook.json"):
            for sec in c["phr"]:
                marks = sec.get("marks", {})
                for i, line in enumerate(sec["items"].strip().split("\n")):
                    jp, en = line.split("|")[:2]
                    if "___" not in jp:
                        r = mark({"n": jp, "en": en, **marks.get(str(i), {})})
                        recs.append((r, " ".join(NOTE_RE.sub(r"\1", t) for t in jp.split(" "))))
    return recs

def kana_words(name="kana-words.json"):
    """Kana words plus one example sentence each, found in the site's own sentences."""
    data = load(name)
    corpus = sentence_records()
    byplain = {}
    for _r, _t in corpus:
        byplain.setdefault(_t.replace(" ", ""), _r)
    allkeys = [w["w"].strip("～〜") for w in data["words"]]
    for w in data["words"]:
        key = w["w"].strip("～〜")
        if len(key) < 2:
            continue
        want = w.get("ex")
        if isinstance(want, str):
            if want == "":
                continue          # hand-checked: no sentence in the corpus shows this word properly, so none is attached
            # a hand-checked example named in the data (by its sentence text) beats the automatic shortest match
            chosen = byplain.get(NOTE_RE.sub(r"\1", want).replace(" ", ""))
            if chosen is not None:
                w["ex"] = chosen
                if (key, key) in ACCENTS:
                    w["acc"] = ACCENTS[(key, key)]
                continue
        pat = word_pattern(key, w.get("g", ""))
        longer = [o for o in allkeys if len(o) > len(key) and o.startswith(key)]
        def found(text):
            for m in pat.finditer(text):
                if not any(text.startswith(o, m.start()) for o in longer):   # いつ is not the いつ in いつも
                    return True
            return False
        hits = [(r, t) for r, t in corpus if found(t)]
        if hits:
            w["ex"] = min(hits, key=lambda h: len(h[1].replace(" ", "")))[0]
        if (key, key) in ACCENTS:
            w["acc"] = ACCENTS[(key, key)]
    return data

VARIANTS = {"亻": "人", "氵": "水", "扌": "手", "忄": "心", "訁": "言", "糹": "糸", "飠": "食", "釒": "金"}

# Pitch accent for the classic homophone sets, keyed by (word, reading): the mora after which
# the pitch drops, 0 when it never drops (heiban). Applied wherever a word's data is built:
# the kana word pages and the vocabulary. はし: 橋 drops after the second mora, 箸 after the
# first, 端 not at all — the difference between bridge, chopsticks and edge.
ACCENTS = {("橋", "はし"): 2, ("箸", "はし"): 1, ("端", "はし"): 0, ("雨", "あめ"): 1, ("飴", "あめ"): 0,
           ("今", "いま"): 1, ("居間", "いま"): 0, ("紙", "かみ"): 2, ("髪", "かみ"): 2, ("神", "かみ"): 1,
           ("酒", "さけ"): 0, ("鮭", "さけ"): 1, ("花", "はな"): 2, ("鼻", "はな"): 0, ("秋", "あき"): 1,
           ("空き", "あき"): 0, ("春", "はる"): 1, ("張る", "はる"): 0, ("帰る", "かえる"): 1, ("蛙", "かえる"): 0,
           ("着る", "きる"): 0, ("切る", "きる"): 1, ("柿", "かき"): 0, ("牡蠣", "かき"): 1}

KANA_ROWS = [("あ", "あいうえお"), ("か", "かきくけこがぎぐげご"), ("さ", "さしすせそざじずぜぞ"), ("た", "たちつてとだぢづでど"),
              ("な", "なにぬねの"), ("は", "はひふへほばびぶべぼぱぴぷぺぽ"), ("ま", "まみむめも"), ("や", "やゆよ"),
              ("ら", "らりるれろ"), ("わ", "わをん")]
ADVERB_EN = re.compile(r"\b(\w+ly)\b|^(very|quite|almost|always|often|sometimes|soon|already|still|again|about|roughly|at all|a little|completely|suddenly|gradually)\b", re.I)

def word_pos(word, kana, en, group=""):
    """Part of speech, worked out from the word and its English. Imperfect, but good enough to group by."""
    if word.endswith("する") or word.endswith("する"):
        return "suru"
    if en.lower().startswith("to "):
        return "verb"
    if group in ("time", "degree", "manner", "sound"):
        return "adverb"
    if group in ("desc",):
        return "adj-i" if word.endswith("い") else "adj-na"
    if word.endswith("い") and kana.endswith("い") and len(kana) >= 3 and not en.lower().startswith(("a ", "the ")):
        return "adj-i"
    if ADVERB_EN.search(en):
        return "adverb"
    if group in ("greet", "inter", "expr", "link", "question", "point", "parts"):
        return "phrase"
    return "noun"

NOT_ADJ_ENDINGS = ("ください", "なさい", "合い", "洗い", "互い", "舞い", "祝い", "住まい", "めまい", "違い", "勢い", "がい", "らっしゃい", "ちょうだい")
NOT_ADJ = {"幸い", "あいまい", "かもしれない", "下さい"}

def verb_class(w, r, pos):
    """Conjugation class for the forms table: v1 る-verb, v5 う-verb, v5i 行く, vs する, vk 来る, ai/aii/an adjectives."""
    if pos == "adj-i":
        return "aii" if w in ("いい", "良い") else "ai"
    if pos == "adj-na":
        return "an"
    if w.endswith("する") or pos == "suru":
        return "vs" if w.endswith("する") else ""
    if pos != "verb" or not r or r[-1] not in GODAN:
        return ""
    if r == "くる":
        return "vk"
    if w in ("行く", "いく"):
        return "v5i"
    if r[-1] == "る" and len(r) >= 2 and r[-2] in I_ROW + E_ROW and r not in GODAN_RU:
        return "v1"
    return "v5"

def vocabulary():
    """Every word the site knows: the kanji words from the kanji cards, plus the kana word pages."""
    words = {}
    for k, w in words_data.items():
        for r in w["readings"]:
            for z in r["words"]:
                words.setdefault(z[0], {"w": z[0], "r": z[1], "en": z[2], "l": z[3], "kana": False})
        for z in (w.get("sp") or []):
            words.setdefault(z[0], {"w": z[0], "r": z[1], "en": z[2], "l": z[3] if len(z) > 3 else 2, "kana": False})
    for name, tag in (("kana-words.json", "kw"), ("katakana-words.json", "kt")):
        for z in load(name)["words"]:
            key = z["w"].strip("～〜")
            if "～" in z["w"] or "〜" in z["w"] or len(key) < 1:
                continue
            words.setdefault(key, {"w": key, "r": key, "en": z["en"], "l": z["l"], "kana": tag, "g": z.get("g", "")})
            if isinstance(z.get("ex"), str):
                words[key]["exwant"] = z["ex"]
    corpus = sentence_records()
    byplain = {}
    for _r, _t in corpus:
        byplain.setdefault(_t.replace(" ", ""), _r)
    allkeys = list(words)
    # 願い, 違い, 思い: nouns made from a verb (願う), not い-adjectives
    verbish = {w for w, v in words.items() if v["en"].lower().startswith("to ")}
    for v in words.values():
        v["pos"] = word_pos(v["w"], v["r"], v["en"], v.get("g", ""))
        if v["pos"] == "adj-i" and (any(v["w"][:-1] + x in verbish for x in "うくぐすつぬぶむる")
                                    or v["w"].startswith(("～", "〜"))
                                    or v["w"].endswith(NOT_ADJ_ENDINGS) or v["w"] in NOT_ADJ):
            v["pos"] = "phrase" if v["w"].endswith(("さい", "しゃい", "だい")) else "noun"
        cls = verb_class(v["w"], v["r"], v["pos"])
        if cls:
            v["c"] = cls
        v.pop("g", None)
        v["row"] = next((row for row, chars in KANA_ROWS if v["r"] and rdhira(v["r"])[0] in chars), "わ")
        pat = word_pattern(v["w"], {"verb": "verb", "adj-i": "desc"}.get(v["pos"], ""))
        hits = [(r, t) for r, t in corpus if pat.search(t)]
        if hits:
            v["ex"] = min(hits, key=lambda h: len(h[1].replace(" ", "")))[0]
        want = v.pop("exwant", None)
        if isinstance(want, str):
            if want == "":
                v.pop("ex", None)          # hand-checked: no suitable example (see the kana word data)
            else:
                # a hand-checked example named in the kana word data beats the automatic shortest match
                chosen = byplain.get(NOTE_RE.sub(r"\1", want).replace(" ", ""))
                if chosen is not None:
                    v["ex"] = chosen
        if (v["w"], v["r"]) in ACCENTS:
            v["acc"] = ACCENTS[(v["w"], v["r"])]
    order = {r: i for i, (r, _) in enumerate(KANA_ROWS)}
    return sorted(words.values(), key=lambda v: (-v["l"], order.get(v["row"], 9), v["r"]))

def rdhira(s):
    return re.sub(r"[\u30a1-\u30f6]", lambda m: chr(ord(m.group()) - 0x60), s)

def study_data():
    """Everything the daily study plan needs, for all N5-N2 kanji, from data/kanji.json."""
    K, CH = kanji["K"], kanji["CH"]
    NOTE = re.compile(r"([\u4e00-\u9fff々ヶ]+)\{([^}]+)\}")
    chap = {k: i for i, c in enumerate(CH) for k in c["kanji"]}
    def example(k):
        x = K[k]
        if x.get("ex"):                          # hand-picked word (N5 and N4)
            return [NOTE.sub(r"\1", x["ex"]), NOTE.sub(r"\2", x["ex"]), x.get("exEn", "")]
        w = words.get(k)
        if not w:
            return [k, "", ""]
        cands = [z for r in w["readings"] for z in r["words"]]
        al = w.get("alone")
        if al:
            hit = next((z for z in cands if z[0] == al["w"]), None)
            if hit:
                return hit[:3]
        cands.sort(key=lambda z: (-z[3], abs(len(z[0]) - 2)))
        return cands[0][:3] if cands else [k, "", ""]
    def deps(k):
        out = set()
        for g, _ in K[k]["parts"]:
            for c in g:
                c = VARIANTS.get(c, c)
                if c in K and c != k:
                    out.add(c)
        return out
    base = load("study.json")
    def extend(order):
        done = set(order)
        out = list(order)
        for lv in (3, 2):
            todo = sorted([k for k in K if K[k]["l"] == lv], key=lambda k: (chap.get(k, 999), K[k]["n"]))
            while todo:
                for k in todo:
                    if all(d in done or K[d]["l"] < lv for d in deps(k)):
                        break
                else:
                    k = todo[0]
                todo.remove(k); out.append(k); done.add(k)
        return out
    SK = {k: {"m": x["m"], "on": x["on"], "kun": x["kun"], "l": x["l"], "parts": x["parts"],
              "story": x.get("story", ""), "traps": x.get("traps", []), "ex": example(k)} for k, x in K.items()}
    CHT = {k: (f"Chapter {i+1}: {c['title']}" if c["key"] != "other" else f"Chapter {i+1}: standalone shapes")
           for i, c in enumerate(CH) for k in c["kanji"]}
    FAM = {k: (c.get("glyph", "") if c["key"] != "other" else "") for c in CH for k in c["kanji"]}
    VOC = [[v["w"], v["r"], v["en"], v["l"]] for v in vocabulary()]
    CUM = {str(lv): f"{sum(1 for x in K.values() if x['l'] >= lv):,}" for lv in (4, 3, 2)}   # the level switch counts, from the data
    return {"K": SK, "CHT": CHT, "FAM": FAM, "VOC": VOC, "CUM": CUM, "order": extend(base["order"]), "order_n5": extend(base["order_n5"])}


print("Building:")
# ---------------------------------------------------------------- shared script
def search_index():
    """A compact index of every page's entries, so a search on one page can point at the others."""
    key = lambda *parts: re.sub(r"[\u30a1-\u30f6]", lambda m: chr(ord(m.group()) - 0x60), " ".join(str(p) for p in parts if p)).lower()
    out = []
    for name, page in (("kana-words.json", "kw"), ("katakana-words.json", "kt")):
        for w in load(name)["words"]:
            if w.get("g") == "parts":
                continue
            out.append([key(w["w"], krRomaji(w["w"]), w["en"], w.get("note", "")), page, w["w"], w["w"]])
    for k, x in kanji["K"].items():
        out.append([key(k, x["m"], " ".join(x.get("on", []) + x.get("kun", [])), krRomaji(" ".join(x.get("on", []) + x.get("kun", [])))), "km", k, k + " " + x["m"].split(",")[0]])
    for g in load("grammar.json"):
        out.append([key(NOTE_RE.sub(r"\1", g["pat"]), g["mean"], g["group"]), "gr", g["id"], NOTE_RE.sub(r"\1", g["pat"])])
    for f in load("patterns.json")["frames"]:
        out.append([key(f["jp"], f["en"], f["note"]), "pt", f["id"], f["jp"]])
    for v in vocabulary():
        if v["kana"]:
            continue                                   # the kana pages already carry these
        out.append([key(v["w"], v["r"], v["en"]), "vo", v["w"], v["w"]])
    return out

def krRomaji(kana):
    """Rough Hepburn, only for the search index."""
    BASE = {"あ":"a","い":"i","う":"u","え":"e","お":"o","か":"ka","き":"ki","く":"ku","け":"ke","こ":"ko","さ":"sa","し":"shi","す":"su","せ":"se","そ":"so",
            "た":"ta","ち":"chi","つ":"tsu","て":"te","と":"to","な":"na","に":"ni","ぬ":"nu","ね":"ne","の":"no","は":"ha","ひ":"hi","ふ":"fu","へ":"he","ほ":"ho",
            "ま":"ma","み":"mi","む":"mu","め":"me","も":"mo","や":"ya","ゆ":"yu","よ":"yo","ら":"ra","り":"ri","る":"ru","れ":"re","ろ":"ro","わ":"wa","を":"o","ん":"n",
            "が":"ga","ぎ":"gi","ぐ":"gu","げ":"ge","ご":"go","ざ":"za","じ":"ji","ず":"zu","ぜ":"ze","ぞ":"zo","だ":"da","ぢ":"ji","づ":"zu","で":"de","ど":"do",
            "ば":"ba","び":"bi","ぶ":"bu","べ":"be","ぼ":"bo","ぱ":"pa","ぴ":"pi","ぷ":"pu","ぺ":"pe","ぽ":"po"}
    hira = re.sub(r"[\u30a1-\u30f6]", lambda m: chr(ord(m.group()) - 0x60), kana)
    def conv(s):
        out = []
        for i, ch in enumerate(s):
            if ch in "ゃゅょ" and out:
                # しゃ is "sha", ちょ is "cho", じゅ is "ju", but きゃ is "kya": the sh/ch/j
                # rows drop the i, the rest keep a y. Same rule as krRomaji in common.js.
                b, v = out[-1], {"ゃ": "a", "ゅ": "u", "ょ": "o"}[ch]
                if b.endswith("i"):
                    out[-1] = (b[:-1] if b in ("shi", "chi", "ji") else b[:-1] + "y") + v
            elif ch == "ー" and out and out[-1]:
                out.append(out[-1][-1])
            elif ch == "っ":
                # the doubled letter comes from the next syllable, exactly as krRomaji in common.js does it:
                # がっこう is "gakkou", and before a ち-row sound it is "t" (まっちゃ is "matcha")
                r = conv(s[i + 1:i + 3])
                out.append("t" if r.startswith("ch") else (r[0] if r else ""))
            else:
                out.append(BASE.get(ch, ""))
        return "".join(out)
    return conv(hira)

_voc = vocabulary()
_verbs = [[v["w"], v["r"], v["c"]] for v in _voc if v.get("c")]
_verbs.append(["お願いする", "おねがいする", "vs"])
_tailwords = [v["w"] for v in _voc if not v.get("c") and re.search(r"[\u4e00-\u9fff]", v["w"]) and re.search(r"[\u3041-\u309f]$", v["w"]) and not v["w"].startswith(("～", "〜"))]
_src_common = (SRC / "common.js").read_text(encoding="utf-8")
for _tok in ("__READINGS__", "__VERBS__", "__TAILWORDS__"):
    assert _src_common.count(_tok) == 1, f"src/common.js: {_tok} must appear exactly once in the source"
_common = _src_common.replace("__READINGS__", dump(readings)).replace("__VERBS__", dump(_verbs)).replace("__TAILWORDS__", dump(_tailwords))
assert "__READINGS__" not in _common and "__VERBS__" not in _common and "__TAILWORDS__" not in _common, \
    "a data placeholder survived into assets/common.js"
write("assets/common.js", _common)
_index = "// Where every word, kanji and pattern lives, for the cross-page search hints.\nconst JP_SEARCH_INDEX=" + dump(search_index()) + ";\n"
write("assets/search-index.js", _index)
INDEX_VERSION = hashlib.sha1(_index.encode("utf-8")).hexdigest()[:10]
import hashlib as _h
COMMON_VERSION = _h.sha1(_common.encode("utf-8")).hexdigest()[:10]

# ---------------------------------------------------------------- master deck
def kanji_sentences(limit=3):
    """Up to three short sentences for each kanji, easiest first, from all the site's sentences."""
    LV = kanji["LV"]
    out = {}
    for r, text in sentence_records(include_phrases=False, include_grammar=True):
        ks = [c for c in text if "\u4e00" <= c <= "\u9fff"]
        lvl = min([LV.get(c, 1) for c in ks] or [5])
        for c in sorted(set(ks)):                  # sorted: the same build twice gives the same file
            if c in LV:
                out.setdefault(c, []).append((lvl, len(text), r))
    return {k: [dict(r, lv=lvl) for lvl, _, r in sorted(v, key=lambda x: (-x[0], x[1]))[:limit]] for k, v in sorted(out.items())}

write("kanji/master-kanji-shapes.html",
      fill("master.html", KANA_WORDS=KANA_WORDS, DATA=dump({"K": kanji["K"], "CH": kanji["CH"], "LV": kanji["LV"], "W": words, "P": kanji["P"], "S": kanji_sentences()}),
           KANJI_TOTAL=f"{len(kanji['K']):,}", CH_COUNT=f"{len(kanji['CH']):,}"))

# ---------------------------------------------------------------- kanji by situation
sit = load("situation.json")
topics = sit["topics"]
for t in topics:
    t["sents"] = []
tix = {t["id"]: t for t in topics}
for sb_topic, sents in SB.items():
    tix[sit["sb_map"][sb_topic]]["sents"] += [{k: s[k] for k in ("kj", "kn", "rj", "en", "why", "roles", "enb")} for s in sents]
for topic, sents in EXTRA.items():
    if topic not in tix:          # sentence-builder-only topics (dating) have no kanji chapter here
        continue
    tix[topic]["sents"] += [dict({"n": s["n"], "en": s["en"], "why": s["why"]},
                                 **{k: v for k, v in mark(s).items() if k in ("roles", "enb")})
                            for s in sents]
K = {r["k"]: r for t in topics for g in t["groups"] for r in g["rows"]}
W = {k: words_for(k) for k in K if words_for(k)}
write("kanji/kanji-by-situation.html",
      fill("situation.html", KANA_WORDS=KANA_WORDS, DATA=dump({"T": topics, "K": K, "W": W, "LV": kanji["LV"], "apx": sit["apx"], "lede": sit["lede"],
                 "VK": "".join(sorted({c for v in vocabulary() for c in v["w"] if "\u4e00" <= c <= "\u9fff"}))}),
           SENT_TOTAL=f"{sum(len(v) for v in SB.values()) + len(extra):,}"))

# ---------------------------------------------------------------- phrasebook
chapters = load("phrasebook.json")
for c in chapters:
    for sec in c["phr"]:                       # hand-marked blocks → roles per token and coloured English
        lines = sec["items"].strip().split("\n")
        sec["marks"] = {i: mark({"n": lines[int(i)].split("|")[0], "en": lines[int(i)].split("|")[1], **m})
                        for i, m in sec.get("marks", {}).items()}
        for m in sec["marks"].values():
            m.pop("n", None); m.pop("en", None)
for c in chapters:                                   # sentences now live in the sentence builder; point at them
    _sitmap = load("situation.json")["sb_map"]
    c["sit"] = list(dict.fromkeys(list(c.pop("extra")) + [_sitmap.get(t, t) for t in c.pop("sb")]))
    c.pop("_count_check", None)
PB_CHAPTERS = chapters


# ---------------------------------------------------------------- sentence builder
PATTERN_RULES = [   # ordered: the most specific ending wins, and nothing is tagged unless a rule is sure
    ("kadouka", r"かどうか"), ("dekiru", r"ことができ"), ("nakereba", r"なければ|なきゃ"),
    ("temoii", r"てもいい|でもいい"), ("dame", r"てはいけ|てはだめ|ては駄目"),
    ("kudasai", r"てください|でください|ていただけ|て下さい"), ("mashou", r"ましょう|ませんか"),
    ("tai", r"たいです|たくない|たかった"), ("hoshii", r"ほしい|欲しい"),
    ("potential", r"られます|られません|られる|えます|えません|けます|けません|せます|めます|れます|げます"),
    ("teita", r"ていました|でいました"), ("teiru", r"ています|でいます|ている|でいる"),
    ("toki", r"とき|時に"), ("tara", r"たら|だら"), ("ba", r"ければ|えば|せば|けば|めば|べば"),
    ("temo", r"ても、|でも、|ても$|でも$"), ("node", r"ので"), ("kara", r"から、|ですから|だから"),
    ("ga", r"ですが|ますが|だが"), ("te-join", r"て、|で、"),
    ("itsu", r"いつ"), ("doko-de", r"どこで"), ("nani-o", r"何を|なにを"), ("dare-ga", r"だれ|誰"),
    ("doushite", r"どうして|なぜ"), ("ikura", r"いくら|いくつ|何人|何回|何枚"), ("dore", r"どれ|どの|どちら"),
    ("ne", r"ですね|ますね"), ("ka", r"ですか|ますか"),
    ("aru", r"があります|はありますか|がありました"), ("iru", r"がいます|はいますか|がいました"),
    ("adj-past", r"かったです|かった"), ("desu-past", r"でした"),
    ("o-ga", r"が(好き|上手|得意|嫌い)"), ("suru-noun", r"をします|をしました|を します"),
    ("verb-o", r"を.{1,12}(ます|ました|ません)"), ("place-de", r"で.{1,12}(ます|ました|ません)"),
    ("time-ni", r"時に|日に|曜日に"), ("direction", r"へ|に行|に来"),
    ("adj-i", r"いです$"), ("masu-plain", r"ます$|ました$|ません$"), ("desu", r"です$"),
]

def sentence_pattern(text):
    """Which frame on the patterns page does this sentence show? None when no rule is sure."""
    t = text.replace(" ", "")
    for fid, pat in PATTERN_RULES:
        if re.search(pat, t):
            return fid
    return None

def builder_sections():
    """One set of topics: the builder's own sentences first in each, then every other marked sentence.
    Every sentence keeps the id the phrasebook used, so stars carry over."""
    LV, NOTE = kanji["LV"], NOTE_RE
    def level(text):
        ks = [c for c in text if "\u4e00" <= c <= "\u9fff"]
        return min([LV.get(c, 2) for c in ks] or [5])
    sit = load("situation.json")
    topics = {t["id"]: {"id": t["id"], "title": t["en"], "jp": t["jp"], "blurb": t["blurb"], "sents": []} for t in sit["topics"]}
    order = [t["id"] for t in sit["topics"]]
    for btid, sents in SB.items():                            # the 120 core sentences, in their topic's slot
        tid = sit["sb_map"].get(btid, btid)
        for s in sents:
            s = {k: s[k] for k in ("id", "kj", "kn", "rj", "roles", "en", "enb", "why", "pl") if k in s}
            s["lv"] = level("".join(s["kj"])); s["core"] = True
            s["pat"] = sentence_pattern("".join(s["kj"]))
            topics[tid]["sents"].append(s)
    for s in extra:                                           # everything else, in the same topics
        r = mark({k: v for k, v in s.items() if k in ("id", "n", "en", "why", "jr", "er")})
        if s.get("gram"):
            r["gram"] = s["gram"]                             # promoted off the grammar page: link back to the pattern
        r["lv"] = level(NOTE.sub(r"\1", s["n"]))
        r["pat"] = sentence_pattern(NOTE.sub(r"\1", s["n"]))
        extra_topic = {"love": ("Dating and romance", "恋愛", "Chatting someone up, asking them out, dates and relationships.")}.get(s["topic"], ("More sentences", "", ""))
        topics.setdefault(s["topic"], {"id": s["topic"], "title": extra_topic[0], "jp": extra_topic[1], "blurb": extra_topic[2], "sents": []})["sents"].append(r)
    for t in topics.values():                                 # core sentences first, then the rest
        t["sents"].sort(key=lambda s: (not s.get("core"), -s["lv"]))
    return [topics[i] for i in order if topics[i]["sents"]] + [t for i, t in topics.items() if i not in order and t["sents"]]

_sections = builder_sections()
_by_sit = {t["id"]: t for t in _sections}
for c in PB_CHAPTERS:
    c["sn"] = sum(len(_by_sit[t]["sents"]) for t in c["sit"] if t in _by_sit)
_sent_index = [[t["id"], s["id"], (" ".join(s["kj"]) + " " + " ".join(s["kn"]) if s.get("kj") else NOTE_RE.sub(r"\1", s["n"]) + " " + NOTE_RE.sub(r"\2", s["n"])) + " " + s["en"]]
               for t in _sections for s in t["sents"]]
_nphr = sum(len(s["items"].strip().split("\n")) for c in PB_CHAPTERS for s in c["phr"])
write("words/phrasebook.html", fill("phrasebook.html", DATA=dump(PB_CHAPTERS), SENTS=dump(_sent_index), KANJI_SET=KANJI_SET, KANA_WORDS=KANA_WORDS, PHRASES=f"{_nphr:,}",
      SITUATIONS=str(len(PB_CHAPTERS) - sum(1 for c in PB_CHAPTERS if c["id"] == "patterns"))))   # chapters minus "Useful patterns", which is not a situation
_patterns = load("patterns.json")
_pat_count = {}
for _t in _sections:
    for _s in _t["sents"]:
        if _s.get("pat"):
            _pat_count[_s["pat"]] = _pat_count.get(_s["pat"], 0) + 1
for _f in _patterns["frames"]:
    _f["n"] = _pat_count.get(_f["id"], 0)
for _f in _patterns["frames"]:
    _f["ex"] = mark(_f["ex"])
    _f["q"] = [mark(q) for q in _f.get("q", [])]
_pmap = load("particles.json")
for _s in _pmap["slots"]:
    for _m in _s["markers"]:
        _m["ex"] = mark(_m["ex"])
for _o in _pmap["overlays"]:
    _o["ex"] = mark(_o["ex"])
_flat = [{k: v for k, v in dict(s, sec=t["id"], sect=t["title"]).items()
          if k in ("id", "n", "kj", "kn", "rj", "roles", "en", "enb", "lv", "pat", "why", "sec", "sect")}
         for t in _sections for s in t["sents"]]
_sent_total = len(_flat)                                    # headline sentence counts, from the data
_sent_n5 = sum(1 for s in _flat if s["lv"] >= 5)
_sent_n4 = sum(1 for s in _flat if s["lv"] >= 4)
_sjs = "// Every marked sentence, for the practice pages.\nconst JP_SENTENCES=" + dump(_flat) + ";\n"
write("assets/sentences.js", _sjs)
SENTENCES_VERSION = hashlib.sha1(_sjs.encode("utf-8")).hexdigest()[:10]
write("words/sentence-builder.html", fill("sentence-builder.html", PAT=dump({f["id"]: f["jp"] for f in _patterns["frames"]}),
                                          GRAM=dump({g["id"]: jp_tidy(g["pat"]) for g in load("grammar.json")}),
                                          KANJI_SET=KANJI_SET, KANA_WORDS=KANA_WORDS, DATA=dump(_sections),
      SB_TOTAL=f"{_sent_total:,}", SB_N5=f"{_sent_n5:,}", SB_N4=f"{_sent_n4:,}"))

# ---------------------------------------------------------------- study plan
write("kanji/learn.html", fill("study.html", DATA=dump(study_data()), KANJI_TOTAL=f"{len(kanji['K']):,}"))
write("kanji/learn-n5-n4.html", '<!DOCTYPE html><meta charset="utf-8"><title>Moved</title>'
      '<meta http-equiv="refresh" content="0; url=learn.html">'
      '<p>The daily study plan now covers N5 to N2 and lives at <a href="learn.html">learn.html</a>.</p>')
write("words/phrase-guide.html", '<!DOCTYPE html><meta charset="utf-8"><title>Moved</title>'
      '<meta http-equiv="refresh" content="0; url=phrasebook.html">'
      '<p>The phrase guide now lives in the phrasebook at <a href="phrasebook.html">phrasebook.html</a>.</p>')

# ---------------------------------------------------------------- kana
_vocab = vocabulary()
write("words/vocabulary.html", fill("vocabulary.html", DATA=dump(_vocab), KANJI_SET=KANJI_SET, KANA_WORDS=KANA_WORDS,
      COUNT=f"{len(_vocab):,}"))
_hira = load("hiragana.json")
write("kana/hiragana.html", fill("hiragana.html", DATA=dump(_hira), LEDE=_hira["lede"],
      TITLE="Hiragana: the full chart", H1="ひらがな", STORE="hiragana"))
_kata = load("katakana.json")
write("kana/katakana.html", fill("hiragana.html", DATA=dump(_kata), LEDE=_kata["lede"],
      TITLE="Katakana: the full chart", H1="カタカナ", STORE="katakana"))
write("kana/kana-sounds.html", fill("kana-sounds.html", KANJI_SET=KANJI_SET))
write("kana/kana-words.html", fill("kana-words.html", DATA=dump(kana_words("kana-words.json")), KANJI_SET=KANJI_SET, KANA_WORDS=KANA_WORDS,
      TITLE="Kana words: the Japanese you write without kanji", H1="かなの言葉", STORE="kana-words", FROM="kw",
      INTRO=f"The words you'll write in hiragana, not kanji: greetings, question words, pointing words, the little words that link sentences, adverbs, sound words, and everyday nouns and verbs. {len(load('kana-words.json')['words'])} words from N5 to N2, grouped by what you use them for, each with a real example sentence where there is one. For loanwords, see <a href=\"katakana-words.html\">katakana words</a>."))
write("kana/katakana-words.html", fill("kana-words.html", DATA=dump(kana_words("katakana-words.json")), KANJI_SET=KANJI_SET, KANA_WORDS=KANA_WORDS,
      TITLE="Katakana words: loanwords by topic", H1="カタカナの言葉", STORE="katakana-words", FROM="kt",
      INTRO=f"{len(load('katakana-words.json')['words'])} loanwords from N5 to N2, grouped by topic, from コーヒー to パスポート. Red notes flag the ones that don't mean what English speakers expect (マンション, コンセント, スマート) and the ones borrowed from other languages (パン, アルバイト). Each has a real example sentence where there is one. For words written in hiragana, see <a href=\"kana-words.html\">kana words</a>."))
# ---------------------------------------------------------------- grammar
ATTACH_RULES = [   # what does this pattern attach to? read off the "how to form it" line
    ("te",    r"て-form|で-form"),
    ("stem",  r"[Vv]erb stem|ます-stem|Adjective stem"),
    ("nai",   r"ない-form|ない form"),
    ("ta",    r"た-form"),
    ("plain", r"[Pp]lain form|Dictionary form|辞書"),
    ("noun",  r"^Noun|noun \+|Thing \+|Reason \+|Sentence \+"),
    ("adj",   r"い-adjective|な-adjective|Adjective"),
]
ATTACH_NAMES = {"te": ("て-form + …", "て"), "stem": ("ます-stem + …", "ます"), "nai": ("ない-form + …", "ない"),
                "ta": ("た-form + …", "た"), "plain": ("plain form + …", "辞書"), "noun": ("a noun + …", "名詞"),
                "adj": ("an adjective + …", "形容"), "other": ("everything else", "他")}
ENDING_RULES = [   # and what do you attach after it? this is what decides how the whole sentence ends
    ("join", r"(から|ので|のに|とき|たら|ば|ても|し|が|なら|ながら|うちに|たびに|ように|ずに|かどうか|ついでに|ものの|くせに|からには|まま|と|ために|おかげで|せいで|前\{まえ\}に|後\{あと\}で|とおりに|につれて|によって|に対\{たい\}して|に関\{かん\}して|にとって|に比\{くら\}べて|に基\{もと\}づいて|にもかかわらず|どころか|ばかりか|上\{うえ\}で)$"),
    ("iadj", r"(たい|ほしい|やすい|にくい|ない|らしい|っぽい|がたい|いい|よい|多\{おお\}い)$"),
    ("noun", r"(つもり|はず|ところ|ばかり|ため|よう|そう|みたい|わけ|限\{かぎ\}り|一方\{いっぽう\}|次第\{しだい\}| こと|もの|です|だ)$"),
    ("verb", r"(ください|ませんか|なさい|る|う|く|ぐ|す|つ|ぬ|ぶ|む|ます|ません|ましょう|できる|なる|する|ある|いる|しまう|おく|みる|くれる|もらう|あげる)$"),
]
ENDING_NAMES = {"verb": ("ends in a verb → ます, ました, ません", "動詞"),
                "iadj": ("ends in an い-adjective → です, かった, くない", "形容"),
                "noun": ("ends in a noun or な-adjective → です, でした", "名詞"),
                "join": ("joins two clauses, the ending comes later", "接続"),
                "other": ("everything else", "他")}

def classify(form, pat):
    att = next((k for k, r in ATTACH_RULES if re.search(r, form)), "other")
    tail = re.sub(r"\([^)]*\)|[A-Za-z]+|[～〜\s]", "", pat.split("/")[0]).strip()
    end = next((k for k, r in ENDING_RULES if re.search(r, tail)), "other")
    return att, end

_grammar = load("grammar.json")
for _g in _grammar:
    _g["ex"] = [mark(e) for e in _g["ex"]]
    _g["att"], _g["end"] = classify(_g["form"], _g["pat"])
write("words/weakness.html", fill("weakness.html", DATA=dump({"K": {k: {"m": x["m"], "l": x["l"]} for k, x in kanji["K"].items()}, "VOC": [[v["w"], v["r"], v["en"], v["l"]] for v in _voc]})))
write("words/drill.html", fill("drill.html", KANA_WORDS=KANA_WORDS, KANJI_SET=KANJI_SET))
write("words/listening.html", fill("listening.html", KANA_WORDS=KANA_WORDS))
write("words/patterns.html", fill("patterns.html", DATA=dump(_patterns), PMAP=dump(_pmap), KANJI_SET=KANJI_SET, KANA_WORDS=KANA_WORDS))
write("words/grammar.html", fill("grammar.html", DATA=dump(_grammar), KANJI_SET=KANJI_SET, KANA_WORDS=KANA_WORDS,
      ATT=dump({k: list(v) for k, v in ATTACH_NAMES.items()}), END=dump({k: list(v) for k, v in ENDING_NAMES.items()})))

# ---------------------------------------------------------------- home page and README counts
# Headline counts are generated from the data, never typed: the home page and the README carry
# them in <span data-cnt="..."> spans, and this step fills the spans in. A count can only drift
# if a page types its own number somewhere else.
_counts = {"kanji": f"{len(kanji['K']):,}", "chapters": f"{len(kanji['CH']):,}", "vocab": f"{len(_vocab):,}",
           "phrases": f"{_nphr:,}", "situations": str(len(PB_CHAPTERS) - sum(1 for c in PB_CHAPTERS if c["id"] == "patterns")),
           "sentences": f"{_sent_total:,}", "sb5": f"{_sent_n5:,}", "sb4": f"{_sent_n4:,}",
           "kanawords": f"{len(load('kana-words.json')['words']):,}", "katawords": f"{len(load('katakana-words.json')['words']):,}",
           "grammar": f"{len(_grammar):,}", "patterns": f"{len(_patterns['frames']):,}"}
def _apply_counts(text):
    for _k, _v in _counts.items():
        text = re.sub(r'(<span data-cnt="' + _k + r'">)[^<]*(</span>)',
                      lambda m: m.group(1) + _v + m.group(2), text)
    return text
write("index.html", _apply_counts((ROOT / "index.html").read_text(encoding="utf-8")))   # the home page gets the theme step too
_readme_path = ROOT / "README.md"
_readme_new = _apply_counts(_readme_path.read_text(encoding="utf-8"))
if _readme_new != _readme_path.read_text(encoding="utf-8"):
    _readme_path.write_text(_readme_new, encoding="utf-8")
    print("  README.md  (counts refreshed)")

# ---------------------------------------------------------------- offline support
import hashlib
files = list(dict.fromkeys(["index.html", "manifest.webmanifest", "assets/icons/icon-192.png", "assets/icons/icon-512.png", "assets/icons/icon-180.png"] + WRITTEN))
digest = hashlib.sha1()
for f in files:
    digest.update((ROOT / f).read_bytes())
# Only the core is precached at install. The four megabyte-plus reference pages are cached by
# the fetch handler the first time they are visited instead, so a first install stays small.
LAZY = {"kanji/master-kanji-shapes.html", "words/vocabulary.html", "kanji/kanji-by-situation.html", "words/sentence-builder.html"}
sw = (SRC / "sw.js").read_text(encoding="utf-8").replace("__VERSION__", digest.hexdigest()[:10]).replace("__FILES__", dump(["./"] + ["./" + f for f in files if f not in LAZY] + ["./assets/common.js?v=" + COMMON_VERSION, "./assets/search-index.js?v=" + INDEX_VERSION, "./assets/sentences.js?v=" + SENTENCES_VERSION]))
(ROOT / "sw.js").write_text(sw, encoding="utf-8")
print("  sw.js")
# The one file the app is allowed to read past its own cache, so the home page can ask
# GitHub which version is published and compare it with the one running on the device.
# It is deliberately outside the digest above: it carries that digest.
(ROOT / "version.json").write_text(dump({"v": digest.hexdigest()[:10]}) + "\n", encoding="utf-8")
print("  version.json")
print("Done.")
