"""ARPAbet と発音の表記の変換 (標準ライブラリのみ)。

ARPAbet は、強勢の数字 (0・1・2) を母音に付けた音素の列 (例: "R EH1 K ER0 D")。
pronunciation.tsv の ARPAbet の列が読みの本体で、発音の列はここの関数で作る。

- to_ipa → to_jp: ARPAbet を米音の IPA にし、日本の学習辞書の表記にする
- to_ipa_uk → jp_letters: ARPAbet と綴りから英音を作る
- split_dual・join_dual: {米|英} を含む ARPAbet を米と英に分ける・まとめる
- from_moby・from_ipa: Moby Pronunciator II の表記・LLM の IPA を ARPAbet にする (比べるために揃える変換)
- key・level_of など: 読みを比べる段階

表記を変えたいときは to_ipa・to_jp・to_ipa_uk などを直し、pronunciation.py convert ですべての行を作り直す。

直接実行すると変換を試せる (使い方は PRONUNCIATION.md):
  python3 arpabet.py arpa "K {AA1|OH1} S T {|Y} UW0 M" [--spell costume]
  python3 arpabet.py moby "r/I/'k/O/rd" [--spell record]
  python3 arpabet.py ipa "ˈrɛkɚd" [--spell record]
from_moby・from_ipa は情報を落とすことがあり、往復の変換で元に戻ること (可逆性) は保証しない。
"""

import difflib
import re
import unicodedata

V, C = "V", "C"
VOWELS = {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY", "OW", "OY", "UH", "UW"}

# ---- 共通の後処理 ----

R_MERGE = {"IY": "IH", "UW": "UH", "OW": "AO"}   # R の前で揃える (serious、jury、story)
R_COLOR = {"IH", "EH", "UH", "AO"}               # この後の ER0 は母音と R にする (Moby の ɪər、ɛər)


def finish(toks, marks):
    """[音素, 強勢 (母音のみ。子音は None)] の列を正規の形にし、(ARPAbet, 印の集合) を返す。
    母音がなければ (None, 理由)。"""
    merged = []
    for t in toks:
        if merged and (merged[-1][0], t[0]) in (("T", "SH"), ("D", "ZH")):
            merged[-1] = ["CH" if t[0] == "SH" else "JH", None]
            continue
        merged.append(t)
    # 強勢のない ɚ に母音が続くもの (coloring ˈkʌlɚɪŋ) は AH R
    toks = []
    for k, t in enumerate(merged):
        nxt = merged[k + 1] if k + 1 < len(merged) else None
        if t[0] == "ER" and t[1] == "0" and nxt is not None and nxt[1] is not None:
            toks += [["AH", "0"], ["R", None]]
            continue
        toks.append(t)
    # r の後に母音がなければ ə r は ER (butter)、母音があれば AH R (arrive、every)。
    # ER の後の R は落とす (hurry ˈhɝri)。強勢のない ER の後の R に母音が続けば AH R
    out = []
    for k, t in enumerate(toks):
        nxt = toks[k + 1] if k + 1 < len(toks) else None
        nxt_v = nxt is not None and nxt[1] is not None
        if t[0] == "R" and out and out[-1][1] is not None:
            prev = out[-1]
            if prev[0] == "ER":
                if nxt_v and prev[1] == "0":
                    prev[0] = "AH"
                    out.append(t)
                continue
            if prev[0] == "AH" and not nxt_v:
                prev[0] = "ER"
                continue
        out.append(t)
    # r の前の母音を揃える: ɪə r・ɛə r (IH ER0) は IH R、ir・ur・oʊr は ɪr・ʊr・ɔr
    toks, out = out, []
    for t in toks:
        if t[0] == "ER" and t[1] == "0" and out and out[-1][0] in R_COLOR:
            out.append(["R", None])
            continue
        out.append(t)
    toks, out = out, []
    for k, t in enumerate(toks):
        if (t[0] == "AH" and t[1] == "0" and out and out[-1][0] in R_COLOR | set(R_MERGE)
                and k + 1 < len(toks) and toks[k + 1][0] == "R"):
            continue  # neural の ʊə r
        out.append(t)
    for k, t in enumerate(out[:-1]):
        if t[0] in R_MERGE and t[1] is not None and out[k + 1][0] == "R":
            t[0] = R_MERGE[t[0]]
    vowels = [t for t in out if t[1] is not None]
    if not vowels:  # psst、sh など
        marks.add("母音がない")
        return " ".join(t[0] for t in out) or None, marks
    if all(t[1] == "0" for t in vowels):
        if len(vowels) == 1:
            vowels[0][1] = "1"
        else:
            marks.add("強勢なし")
    if sum(t[1] == "1" for t in vowels) > 1:
        marks.add("第1強勢が複数")
    return " ".join(t[0] + (t[1] or "") for t in out), marks


# ---- Moby ----

MOBY_V = {
    "&": "AE", "(@)": "EH", "A": "AA", "eI": "EY", "-": "AH", "E": "EH", "i": "IY", "I": "IH",
    "aI": "AY", "Oi": "OY", "AU": "AW", "O": "AO", "oU": "OW", "u": "UW", "U": "UH", "@": "AH",
    "[@]": "ER", "y": "y",  # /y/ は後で ER か破棄
}
MOBY_C = {
    "tS": ["CH"], "dZ": ["JH"], "N": ["NG"], "S": ["SH"], "Z": ["ZH"], "T": ["TH"], "D": ["DH"],
    "hw": ["HH", "W"], "j": ["Y"], "ju": ["Y", "UW*"], "x": ["K"],
}
MOBY_SYMS = sorted({**MOBY_V, **MOBY_C}, key=len, reverse=True)
MOBY_PLAIN = {c: c.upper() for c in "bdfgklmnprstvwz"} | {"h": "HH", "R": "R"}
# / の外の外来の記号: A (ami の a)、N (鼻母音 → n)、Y (Dubois の u)。x は ks
MOBY_FOREIGN = {"A": ("AA", V), "N": ("N", None), "Y": ("UW", V)}
MOBY_REPAIR = [(r"(?<!/)O/i/", "/Oi/"), (r"/Ou/", "/oU/"), (r" (?=[',])", "")]


def from_moby(pron, word):
    """Moby の元の表記を ARPAbet にする。(ARPAbet, 印) か (None, 理由) を返す。
    語 (_ の区切り) ごとに、強勢の記号のない母音は 0、強勢の記号のない 1 音節の語は 1。
    /y/ は後に R があれば ER、なければ読みを捨てる。"""
    for a, b in MOBY_REPAIR:
        pron = re.sub(a, b, pron)
    marks, pending, i = set(), None, 0
    words = [[]]
    while i < len(pron):
        ch = pron[i]
        if ch == "/":
            for sym in MOBY_SYMS:
                if pron.startswith(sym + "/", i + 1):
                    break
            else:
                i += 1  # 余分な / (absinthe_oil の _//Oi//l)
                continue
            i += len(sym) + 2
            if sym in MOBY_V:
                words[-1].append([MOBY_V[sym], pending or "0"])
                pending = None
            else:
                for ph in MOBY_C[sym]:
                    if ph == "UW*":
                        words[-1].append(["UW", pending or "0"])
                        pending = None
                    else:
                        words[-1].append([ph, None])
            if sym == "x":
                marks.add("外来音")
            continue
        if ch in "',":
            pending = "1" if ch == "'" else "2"
        elif ch == "_":
            words.append([])
        elif ch == "x":
            if word.lower().startswith("chutzpa"):
                words[-1].append(["K", None])  # /x/ の書き誤り
            else:
                words[-1] += [["K", None], ["S", None]]
        elif ch in MOBY_FOREIGN:
            ph, kind = MOBY_FOREIGN[ch]
            words[-1].append([ph, (pending or "0") if kind else None])
            if kind:
                pending = None
            marks.add("外来音")
        elif ch in MOBY_PLAIN:
            words[-1].append([MOBY_PLAIN[ch], None])
        else:
            return None, f"変換できない文字 {ch!r}"
        i += 1
    toks = []
    for w in words:
        vs = [t for t in w if t[1] is not None]
        if len(vs) == 1 and vs[0][1] == "0":
            vs[0][1] = "1"
        toks += w
    out = []
    for k, t in enumerate(toks):
        if t[0] == "y":
            if k + 1 < len(toks) and toks[k + 1][0] == "R":
                t[0] = "ER"
            else:
                return None, "/y/ (後に R がない)"
        out.append(t)
    # [@] (ER) の後の r は ER に含める
    toks = [t for k, t in enumerate(out) if not (t[0] == "R" and k and out[k - 1][0] == "ER")]
    return finish(toks, marks)


# ---- LLM の IPA ----

# 消す文字 (長音、区切り、囲み、気息などの補助記号。『』 は gemma の出力に混じる崩れ)
IPA_DELETE = set("ːˑ.·-‿͡ /[]│_`*\"\\ʰ̬̯̚ʲ『』")
IPA_PRE = [("ɹ", "r"), ("ɡ", "g"), ("ʧ", "tʃ"), ("ʤ", "dʒ"), ("ɫ", "l"), ("'", "ˈ"), ("ˈˈ", "ˈ")]
IPA_VOWEL_CHARS = "aeiouæɑɒɔəɛɜɪʊʌ"
IPA_MACRON = [("ā", "eɪ"), ("ē", "i"), ("ī", "aɪ"), ("ō", "oʊ"), ("ū", "u")]
# 長いものから照合する。(IPA, [(ARPAbet, 種類)], 印)。印「英音」は r の落ちた英音の形などを米音に揃えたもの
IPA_TABLE = [
    # r の前の母音 ( は hiatus_or_r が付けた英音の印)
    ("ɪ", [("IH", V), ("R", C)], "英音"), ("ʊ", [("UH", V), ("R", C)], "英音"),
    ("ɪər", [("IH", V), ("R", C)], ""),
    ("ɛər", [("EH", V), ("R", C)], ""), ("eər", [("EH", V), ("R", C)], ""),
    ("ʊər", [("UH", V), ("R", C)], ""),
    ("ɔər", [("AO", V), ("R", C)], ""), ("oʊr", [("AO", V), ("R", C)], ""),
    ("ɜr", [("ER", V)], ""), ("ɝr", [("ER", V)], ""),
    # 二重母音
    ("eɪ", [("EY", V)], ""), ("aɪ", [("AY", V)], ""), ("aʊ", [("AW", V)], ""),
    ("ɔɪ", [("OY", V)], ""), ("oʊ", [("OW", V)], ""), ("əʊ", [("OW", V)], "英音"),
    ("eə", [("EH", V), ("R", C)], "英音"), ("ɛə", [("EH", V), ("R", C)], "英音"),
    # y を半母音に使ったもの (treys、ˈdeymɑːrʃ)
    ("ey", [("EY", V)], ""), ("ay", [("AY", V)], ""), ("oy", [("OY", V)], ""),
    ("r̩", [("ER", V)], ""),
    # 成節子音
    ("l̩", [("AH", V), ("L", C)], ""), ("n̩", [("AH", V), ("N", C)], ""), ("m̩", [("AH", V), ("M", C)], ""),
    # 子音の連続
    ("tʃ", [("CH", C)], ""), ("dʒ", [("JH", C)], ""), ("hw", [("HH", C), ("W", C)], ""),
    # 単母音
    ("i", [("IY", V)], ""), ("ɪ", [("IH", V)], ""), ("ᵻ", [("IH", V)], ""), ("ɨ", [("IH", V)], ""),
    ("e", [("EH", V)], ""), ("ɛ", [("EH", V)], ""), ("æ", [("AE", V)], ""),
    ("a", [("AA", V)], ""), ("ɑ", [("AA", V)], ""), ("ɒ", [("AA", V)], "英音"),
    ("ɔ", [("AO", V)], ""), ("o", [("OW", V)], ""), ("ʊ", [("UH", V)], ""), ("u", [("UW", V)], ""),
    ("ʌ", [("AH", V)], ""), ("ə", [("AH", V)], ""), ("ɐ", [("AH", V)], ""),
    ("ɝ", [("ER", V)], ""), ("ɚ", [("ER", V)], ""), ("ɜ", [("ER", V)], "英音"),
    # 子音
    ("p", [("P", C)], ""), ("b", [("B", C)], ""), ("t", [("T", C)], ""), ("d", [("D", C)], ""),
    ("k", [("K", C)], ""), ("g", [("G", C)], ""), ("f", [("F", C)], ""), ("v", [("V", C)], ""),
    ("θ", [("TH", C)], ""), ("ð", [("DH", C)], ""), ("s", [("S", C)], ""), ("z", [("Z", C)], ""),
    ("ʃ", [("SH", C)], ""), ("ʒ", [("ZH", C)], ""), ("h", [("HH", C)], ""), ("m", [("M", C)], ""),
    ("n", [("N", C)], ""), ("ŋ", [("NG", C)], ""), ("l", [("L", C)], ""), ("r", [("R", C)], ""),
    ("w", [("W", C)], ""), ("j", [("Y", C)], ""), ("ʍ", [("HH", C), ("W", C)], ""),
    ("ɾ", [("T", C)], ""), ("ʔ", [("T", C)], ""), ("x", [("K", C)], ""),
]
IPA_TABLE.sort(key=lambda t: -len(t[0]))
IPA_STRESS = {"ˈ": "1", "ˌ": "2"}


def hiatus_or_r(p, word):
    """後に r のない ɪə・ʊə を、英音の r の落ちた形 (ɪr・ʊr) か母音の連続 (iə・uə) に書き分ける。
    n・l・母音・強勢の記号が続くもの (Andean、actual) と、綴りに r がないものは母音の連続とする。
    二重母音の後の語末の ə (英音 fire ˈfaɪə) は、綴りが r・re などで終わるものだけ ər にする。
    空白・区切りを消す前に行う (Afro-American の o と A をつなげない)。"""
    has_r = "r" in word.lower()

    def rep(m):
        v, nxt = m.group(1), m.group(2)
        if nxt in ("n", "l", "ˈ", "ˌ", ".") or not has_r or re.match(f"[{IPA_VOWEL_CHARS}]", nxt):
            return ("i" if v == "ɪ" else "u") + "ə" + nxt
        return v + "" + nxt

    def rep_diph(m):
        if re.search(r"r(e|es|s|ed)?$", word.lower()):
            return m.group(1) + "ər" + m.group(2)
        return m.group(0)

    p = re.sub(r"([aeoɔə][ɪʊ])ə([zds]?)(?=$| )", rep_diph, p)
    return re.sub(r"(?<![aeoɔə])([ɪʊ])ə(?!r)(.?)", rep, p)


def from_ipa(ipa, word=""):
    """LLM の IPA を ARPAbet にする。(ARPAbet, 印) か (None, 理由) を返す。word は綴り (英音の r の判断に使う)。"""
    p = unicodedata.normalize("NFC", ipa)
    for a, b in IPA_PRE:
        p = p.replace(a, b)
    p = re.sub(f"y(?=[{IPA_VOWEL_CHARS}])", "j", p)
    # 辞書式の長音符 (gemma の ˌɪnkəɡˈnitō)。l・n・m・r でない成節の記号は消す (ˌɑbsəˈlɛsns̩)
    for x, y in IPA_MACRON:
        p = p.replace(x, y)
    p = re.sub("(?<![lnmr])\u0329", "", p)
    p = hiatus_or_r(p, word)
    if word.lower().endswith("ing"):
        p = re.sub(r"ɔɪŋ$", "ɔɪŋ", p)  # drawing の ɔ と ɪŋ ( は二重母音にしない区切り)
    p = "".join(ch for ch in p if ch not in IPA_DELETE)
    # 外来の音は Moby と同じ扱い: 口蓋垂音の r は r、鼻母音は母音と n (後に n があればそのまま)
    p = p.replace("ʁ", "r")
    p = re.sub("̃(?![nŋ])", "n", p).replace("̃", "")
    toks, marks, pending, i = [], set(), None, 0
    while i < len(p):
        ch = p[i]
        if ch == "":
            i += 1
            continue
        if ch in IPA_STRESS:
            pending = IPA_STRESS[ch]
            i += 1
            continue
        for ipa_s, out, mark in IPA_TABLE:
            if p.startswith(ipa_s, i):
                break
        else:
            return None, f"変換できない文字 {ch!r} (U+{ord(ch):04X})"
        for ph, kind in out:
            if kind == V:
                toks.append([ph, pending or "0"])
                pending = None
            else:
                toks.append([ph, None])
        if mark:
            marks.add(mark)
        i += len(ipa_s)
    if pending:
        marks.add("強勢の記号が末尾")
    return finish(toks, marks)


# ---- 比べる段階 ----

LEVELS = ["一致", "第2強勢のみ違う", "ゆれのみ違う", "強勢のみ違う", "弱母音のみ違う"]


def variants(arpa):
    """ゆれを揃える (強勢の数字は残す)。AO と AA、HH W と W、Y UW と UW、AY・AW の後の ER と R、
    Moby の AA IH (midpoint) と OY。強勢の記号のない読み (Moby の hire) は最初の母音を第 1 強勢とみなす。"""
    s = re.sub(r"\bAO(\d)", r"AA\1", arpa)
    s = s.replace("HH W", "W").replace("Y UW", "UW")
    s = re.sub(r"\b(AY|AW)(\d) (?:ER\d|AH\d R)\b", r"\1\2 R", s)
    return promote(re.sub(r"\bAA(\d) IH\d", r"OY\1", s))


def promote(arpa_):
    """強勢の記号のない読み (Moby の hire・fire) は、最初の母音を第 1 強勢とみなす。"""
    return arpa_ if "1" in arpa_ else re.sub(r"\d", "1", arpa_, count=1)



def merge_r_hw(arpa_):
    """ゆれのうち、HH W と W、AY・AW の後の ER (AH R) と R だけを揃える (以前の norm_pron が揃えていたもの)。
    同じ読みかどうかを見る settle の追加の読みと senses の綴りごとの比較に使う。AO と AA、Y UW と UW は別の読み。"""
    return re.sub(r"\b(AY|AW)(\d) (?:ER\d|AH\d R)\b", r"\1\2 R", arpa_.replace("HH W", "W"))

def key(arpa, level, merge=True):
    """段階 level (1〜5) で比べるための形。1 完全一致、2 第 2 強勢を無視、3 2 に加えてゆれを無視、
    4 3 に加えて強勢を無視、5 4 に加えて弱母音 (第 1 強勢のない母音。ER を除く) を AH に揃える。
    merge が偽ならゆれは揃えない (強勢の記号のない読みの扱いは同じ)。"""
    if level >= 3:
        arpa = variants(arpa) if merge else promote(arpa)
    ph = arpa.split()
    if level >= 2:
        ph = [p.replace("2", "0") for p in ph]
    if level >= 5:
        ph = ["AH0" if p.endswith("0") and not p.startswith("ER") else p for p in ph]
    if level >= 4:
        ph = [p.rstrip("012") for p in ph]
    return " ".join(ph)


def level_of(moby, llm):
    """Moby の読みの集合 moby をすべて llm が挙げている最初の段階の名前を返す。
    段階 1 で集合が違えば「一部一致」。どの段階でも挙げていなければ「不一致」。"""
    for lv in range(1, 6):
        ks = {key(a, lv) for a in llm}
        if all(key(m, lv) in ks for m in moby):
            if lv == 1 and ks != {key(m, 1) for m in moby}:
                return "一部一致"
            return LEVELS[lv - 1]
    return "不一致"


def weak(arpa_, merge=True):
    """弱母音の違いを無視した形 (第 1 強勢の位置は残す)。第 1 強勢のない母音を、ER を除いて AH0 にする
    (ER は ER0)。merge が真ならゆれも揃える。"""
    out = []
    for p in (variants(arpa_) if merge else arpa_).split():
        if p[-1:] in "02":
            p = "ER0" if p.startswith("ER") else "AH0"
        out.append(p)
    return " ".join(out)



def loose(arpa_):
    """組み立てた読みの裏付けに使う緩い形の集合 (以前の norm_pron の weak に近い)。IH・IY・AH の違いは
    強勢があっても無視する (LLM の強勢の誤りで裏付けを外さない)。そのうえで、強勢を外しただけの形
    (段階 4) と、第 1 強勢のない母音を AH に揃えた形 (段階 5) の 2 つを返す。どちらかが重なれば同じとみなす。"""
    def m(k):
        return " ".join("AH" if p in ("IH", "IY") else p for p in k.split())
    return {(4, m(key(arpa_, 4))), (5, m(key(arpa_, 5)))}


# ---- IPA への書き戻し (米音) ----

TO_IPA_V = {"IY": "i", "IH": "ɪ", "EY": "eɪ", "EH": "ɛ", "AE": "æ", "AA": "ɑ", "AO": "ɔ", "OW": "oʊ",
            "UH": "ʊ", "UW": "u", "AY": "aɪ", "AW": "aʊ", "OY": "ɔɪ",
            "EA": "ɛə", "IA": "ɪə"}   # EA・IA は R と母音の前だけ (Mary・serious)
R_VOWELS = {"EA", "IA"}           # ARPAbet の列で、後に R と母音が続くときだけ使う母音
TO_IPA_C = {"P": "p", "B": "b", "T": "t", "D": "d", "K": "k", "G": "ɡ", "F": "f", "V": "v", "TH": "θ",
            "DH": "ð", "S": "s", "Z": "z", "SH": "ʃ", "ZH": "ʒ", "HH": "h", "M": "m", "N": "n", "NG": "ŋ",
            "L": "l", "R": "r", "W": "w", "Y": "j", "CH": "tʃ", "JH": "dʒ"}
TO_IPA_MARK = {"1": "́", "2": "̀", "0": ""}


def vowel_ipa(ph, stress):
    """母音 ph (数字なし) を IPA にし、強勢 stress ("0"・"1"・"2") を最初の字の上に付ける。"""
    if ph == "AH":
        s = "ə" if stress == "0" else "ʌ"
    elif ph == "ER":
        s = "ɚ" if stress == "0" else "ɝ"
    else:
        s = TO_IPA_V[ph]
    return s[0] + TO_IPA_MARK[stress] + s[1:]


def to_ipa(arpa_):
    """ARPAbet の読みを米音の IPA にする。AH は 0 なら ə、1・2 なら ʌ。ER は 0 なら ɚ、
    1・2 なら ɝ。強勢は母音字の上に付ける (第 1 強勢はアキュート、第 2 強勢はグレーブ。二重母音は最初の字)。
    合成済みの文字があるものは NFC にする。"""
    out = []
    for p in arpa_.split():
        out.append(vowel_ipa(p[:-1], p[-1]) if p[-1:].isdigit() else TO_IPA_C[p])
    return unicodedata.normalize("NFC", "".join(out))


def long_marks(ipa):
    """米音の IPA に、日本の学習辞書の折衷式の長音記号を付ける。強勢のある母音のうち
    i・u → iː・uː、ɔ (ɔɪ を除く) → ɔː、ɑ + r (後に母音がない。car) → ɑːr、ɝ → ɚː。強勢のない母音は変えない。"""
    s = unicodedata.normalize("NFD", ipa)
    out = []
    n = len(s)
    for i, ch in enumerate(s):
        out.append(ch)
        if ch not in ("\u0301", "\u0300") or i == 0:
            continue
        v, nxt = s[i - 1], s[i + 1:i + 2]
        if nxt == "ː":
            continue  # 付いていれば変えない
        if v in "iu" or v == "ɔ" and nxt != "ɪ":
            out.append("ː")
        elif v == "ɑ" and nxt == "r" and s[i + 2:i + 3] not in VOWEL_CHARS:
            out.append("ː")
        elif v == "ɝ":
            out[-2] = "ɚ"
            out.append("ː")
    return unicodedata.normalize("NFC", "".join(out))


VOWEL_CHARS = set("aeiouæɑɔəɚɛɝɪʊʌ")


def jp_letters(ipa):
    """ɪ・ʊ・ɛ を i・u・e にする (日本の学習辞書の表記。二重母音の eɪ・aʊ・ɪə なども含む)。"""
    s = unicodedata.normalize("NFD", ipa).replace("ɪ", "i").replace("ʊ", "u").replace("ɛ", "e")
    return unicodedata.normalize("NFC", s)


def to_jp(ipa):
    """米音の IPA (to_ipa の出力) を pronunciation.tsv の表記にする。long_marks の後に jp_letters で ɪ・ʊ を
    i・u にし、ɚ を ər (強勢のある ɚː は əːr) にし、r の前の i・e・u を iər・eər・uər にする。
    強勢のある ʊ の後に r と母音が続くものも uər にする。"""
    s = unicodedata.normalize("NFD", long_marks(ipa))
    # 強勢のある ʊ の後に r と母音が続くもの (UH R。during dúəriŋ、tourist、jury) は uər にする
    s = re.sub("ʊ([\u0301\u0300])r(?=[aeiouæɑɔəɛɜʌɚɪʊ])", "ʊ\\1ər", s)
    s = unicodedata.normalize("NFD", jp_letters(s))
    s = re.sub("ɚ([\u0301\u0300])ː", "ə\\1ːr", s).replace("ɚ", "ər")
    # r の前の i・e・u (二重母音の後半を含む) は iər・eər・uər にする (here híər、care kéər、tour túər、fire fáiər)。
    # r の後に母音が続くもの (serious・Mary) は ARPAbet の IA・EA で書き分ける
    s = R_BEFORE.sub(lambda m: m[1] + m[2] + "ər", s)
    return unicodedata.normalize("NFC", s)


R_BEFORE = re.compile("([ieu])([\u0301\u0300]?)ː?r(?![aeiouæɑɔəɛɜʌː])")


# ---- 英音 (米音から機械的に作れるものだけ) ----

UK_R = {"IH": "ɪə", "IY": "ɪə", "EH": "eə", "EY": "eə", "UH": "ʊə", "UW": "ʊə", "AO": "ɔː", "OW": "ɔː",
        "AA": "ɑː", "AY": "aɪə", "AW": "aʊə", "OY": "ɔɪə", "AH": "ɜː"}   # 後に母音のない R の前の母音
UK_V = {"OW": "əʊ", "IY": "iː", "UW": "uː"}                   # 強勢のある (1・2) ときの長母音


def spell_vowels(spelling, arpa_):
    """綴りの母音字のまとまりを、ARPAbet の母音に順に当てる。数が合わなければ None。
    まとまりごとに (前の文字列, 母音字, 後の文字列) を返す。語末の黙字の e は数が 1 つ多いときだけ落とす。
    数が合わないときは、足りない数・多すぎる数とちょうど同じだけ候補があるときに限って、分けたり落としたりする。
    候補は段階を踏んで広げ、どの段階でも数がちょうど合わなければ None にする。"""
    w = re.sub("[^a-z]", "", spelling.lower()).replace("qu", "qw")   # qu の u は子音 (quality)
    groups = [m.span() for m in re.finditer("[aeiou]+|(?<=.)y(?![aeiou])", w)]
    n = sum(1 for x in arpa_.split() if x[-1:].isdigit())
    if len(groups) == n + 1 and w[groups[-1][0]:] == "e" and groups[-1][0] > 0:
        groups.pop()
    if len(groups) < n:
        # 2 音節にまたがる母音字 (audio の io、Austria の ia、video の eo) を、足りない数とちょうど同じだけあれば分ける
        cuts = {a + m.end() for a, b in groups for m in re.finditer("i(?=[aou])|e(?=o)|u(?=[ao])", w[a:b])}
        if len(cuts) != n - len(groups):
            # 広げた候補: au・ou・ee を除く 2 つの母音字の間 (Korea・chaos・naif・albeit・copier)、
            # co-・zo- の oo (co-opt・zoology)
            cuts = {a + i for a, b in groups for i in range(1, b - a)
                    if w[a + i - 1:a + i + 1] not in ("au", "ou", "ee", "oo")
                    or w[a + i - 1:a + i + 1] == "oo" and a + i == 2 and w[0] in "cz"}
        if len(cuts) == n - len(groups):
            bounds = sorted({x for g in groups for x in g} | cuts)
            groups = [(x, y) for x, y in zip(bounds, bounds[1:]) if any(a <= x and y <= b for a, b in groups)]
        else:
            # 母音字のない音節 (-ism・-asm の m、rhythm の m、axolotl の l) と、子音の後で母音の前の y (lobbyist・carryon) を足す
            extra = [m.span() for m in re.finditer("(?<=s)m(?=s?$)|(?<=th)m(?=s?$)|(?<=t)l(?=s?$)|(?<=[^aeiou])y(?=[aeiou])", w)]
            if len(cuts) + len(extra) == n - len(groups):
                bounds = sorted({x for g in groups for x in g} | cuts)
                groups = [(x, y) for x, y in zip(bounds, bounds[1:]) if any(a <= x and y <= b for a, b in groups)]
                groups = sorted(groups + extra)
    elif len(groups) > n:
        # 多すぎるときに落とす・まとめる候補
        drop, merge = set(), set()
        for k, (a, b) in enumerate(groups):
            g, pre, post = w[a:b], w[:a], w[b:]
            if g == "y" and k > 0 and groups[k - 1][1] == a:
                merge.add(k)   # 母音字の後の y (always・hockey・boycott)
            elif g == "e" and pre and pre[-1] not in "aeiou" and post:
                if (k > 0 and k + 1 < len(groups) and re.fullmatch("[^aeiou]|dg", w[groups[k - 1][1]:a])
                        and re.fullmatch("[^aeiouy]+", w[b:groups[k + 1][0]])):
                    drop.add(k)   # 母音字 + 子音字 1 つの後の黙字の e (baseball・lifelong・awesome・positively・hedgehog)
                elif post == "d" and pre[-1] not in "td" or post == "s" and not re.search("(s|z|x|ch|sh|g|c)$", pre):
                    drop.add(k)   # -ed・-es の黙字の e (crossed・polished)
            elif g == "e" and not post and k > 0 and pre[-1] not in "aeiou":
                drop.add(k)   # 語末の黙字の e
            elif g == "ue" and not post and pre.endswith("g"):
                drop.add(k)   # -gue (dialogue・colleague・Prague)
            elif g == "a" and pre.endswith("ic") and post.startswith("lly"):
                drop.add(k)   # -ically の a
        if len(drop) + len(merge) == len(groups) - n:
            out = []
            for k, (a, b) in enumerate(groups):
                if k in merge:
                    out[-1] = (out[-1][0], b)
                elif k not in drop:
                    out.append((a, b))
            groups = out
    if len(groups) != n:
        return None
    return [(w[:a], w[a:b], w[b:]) for a, b in groups]


def uk_lot(b, s, sv, nxt):
    """米音の AA・AO の英音を綴りで決める。sv は spell_vowels の 1 つ。決まらなければ None。
    英音の ɒ は日本の辞書の書き方で ɔ と書く。長母音の ː は強勢のあるときだけ付ける。"""
    if sv is None:
        return None
    pre, g, post = sv
    long_ = lambda v: v + "ː" if s != "0" else v
    after_w = pre.endswith(("w", "wh")) and not re.match("n[aeiou]", post)   # Botswana・bwana は ɑː
    if b == "AA":
        if g == "o" or g == "a" and after_w or g == "ou" and nxt == "F":
            return "ɔ"
        if g == "au":
            return long_("ɔ")   # naught・staunch (米音 ɑ)。短い ɔ の語は ARPAbet の列に {AA1|OH1} と書く
        if g == "a":
            return long_("ɑ")   # spa・calm・father・drama。英音が æ などの語 (pasta・taco・yacht) は ARPAbet の列に {AA1|AE1} と書く
    else:
        if g in ("a", "au", "oa"):
            return long_("ɔ")   # water・walk。英音が短い ɔ の語 (mouthwash) は ARPAbet の列に {AO2|OH2} と書く
        if g == "ou" and post.startswith("gh"):
            return "ɔ" if nxt == "F" else long_("ɔ")
        if g == "o":
            return "ɔ"
    return None


UK_EXTRA = {"OH": "ɔ", "EA": "eə", "IA": "ɪə", "UA": "ʊə"}   # 英音だけで使う母音 (OH・UA は {} の英音だけ)


DUAL = re.compile(r"\{([^{}|]*)\|([^{}|]*)\}")


def split_dual(arpa_):
    """{米|英} を含む ARPAbet を (米音の ARPAbet, 英音の ARPAbet, 英音で {} から来た位置の集合) に分ける。
    {} の外は米英共通。{|Y} のように片方を空にすれば、片方にだけある音になる。"""
    us, uk, fixed = [], [], set()
    pos = 0
    for m in DUAL.finditer(arpa_):
        common = arpa_[pos:m.start()].split()
        us += common
        uk += common
        us += m[1].split()
        fixed |= set(range(len(uk), len(uk) + len(m[2].split())))
        uk += m[2].split()
        pos = m.end()
    common = arpa_[pos:].split()
    return " ".join(us + common), " ".join(uk + common), fixed


def join_dual(us, uk):
    """米音と英音の ARPAbet を、違うところだけ {米|英} にした 1 つの ARPAbet にする (split_dual の逆)。"""
    a, b = us.split(), uk.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out += a[i1:i2]
        else:
            out.append("{" + " ".join(a[i1:i2]) + "|" + " ".join(b[j1:j2]) + "}")
    return " ".join(out)


def uk_fixed_vowel(b, s):
    """{} の英音に書いた母音。AA は ɑː、AO は ɔː、OH は短い ɔ (日本の辞書の ɒ)、EA・IA・UA は eə・ɪə・ʊə、
    UW は (前の T・D・N などに関わらず) uː。長音記号は強勢のあるときだけ。"""
    long_ = (lambda v: v + "ː") if s != "0" else (lambda v: v)
    if b in UK_EXTRA:
        return UK_EXTRA[b]
    if b == "ER":
        return long_("ɜ") if s != "0" else "ə"
    if b == "AH":
        return "ʌ" if s != "0" else "ə"
    if b in ("AA", "AO"):
        return long_(TO_IPA_V[b])
    if b in UK_V:
        return UK_V[b] if s != "0" else ("əʊ" if b == "OW" else TO_IPA_V[b])
    return TO_IPA_V[b]


def to_ipa_uk(arpa_, spelling=None, fixed=frozenset()):
    """米音の ARPAbet から英音の IPA を作る。英音の約束 (iː uː ɑː ɔː ɜː、əʊ、母音の前にない r を落とす) で書く。
    fixed は英音として書いた ({米|英} の英の) 母音の位置で、規則を使わず uk_fixed_vowel で書く。
    作り方が 1 つに決まらない音があれば (None, 理由の集合) を返す。
    - AA (ɒ か ɑː か)、AO (ɒ か ɔː か)。綴り spelling があれば uk_lot で決める
    AE は英音も æ とする。bath・dance などの ɑː は ARPAbet の列に {AE1|AA1} と書く
    UW は英音も u とする。tune・new などの juː は ARPAbet の列に {|Y} と書く
    R の後に母音が続くものは米音と同じに r を残す。AO は ɔː (story)、強勢のある UH は ʊə (during)、
    綴りが a の AA は ɑː (safari)、語末の -ory の AO2 と -ary・-ery の EH は ə。米音の AA の o・au は uk_lot (sorry ɔ)。
    英米で違う語 (orange・hurry) は ARPAbet の列に {米|英} と書く。very・Mary、mirror・serious は EH・EA、IH・IA
    米音と英音の違いが列に表れない語 (tomato、either) は見分けられないので、使う側で除く。"""
    ph = arpa_.split()
    n = len(ph)
    isv = lambda i: i < n and ph[i][-1:].isdigit()
    out, why = [], set()
    svs = spell_vowels(spelling, arpa_) if spelling else None
    vi = -1
    i = 0
    while i < n:
        vi += isv(i)
        p = ph[i]
        if not isv(i):
            out.append(TO_IPA_C[p])
            i += 1
            continue
        b, s = p[:-1], p[-1]
        nxt = ph[i + 1] if i + 1 < n else None
        if i in fixed or b in UK_EXTRA:
            v = uk_fixed_vowel(b, s)
            if nxt == "R" and not isv(i + 2) and b != "ER":
                v = UK_EXTRA[b] if b in UK_EXTRA else "ə" if s == "0" and b == "AH" else UK_R.get(b, v)
                i += 1
            out.append((v, s))
            i += 1
            continue
        if b == "ER":
            out.append(("ɜː" if s != "0" else "ə", s))   # 後に母音が続いても ɜː r (furry)。hurry は {ER1|AH1 R}
            if isv(i + 1):
                out.append("r")
            i += 1
            continue
        if nxt == "R":
            if isv(i + 2):
                # 後に R と母音が続くものは米音と同じにする。英米で違う語は ARPAbet の列に {米|英} と書く
                sv = svs[vi] if svs else None
                if b == "AO" and s == "2" and i + 3 == n - (ph[-1] == "Z") and ph[i + 2] == "IY0":
                    out.append(("ə", "0"))   # -ory: 米音 -ɔ̀ːri、英音 -əri
                    i += 1
                    continue
                if (b == "EH" and s != "1" and " ".join(ph[i + 2:]) in ("IY0", "AH0 L IY0", "IY0 N IH0 S")
                        and spelling and re.search(r"(ar|er|err|ur)(y|ily|iness)$", spelling)):
                    out.append(("ə", "0"))   # -ary・-ery・-berry・-bury: 米音 -èri、英音 -əri
                    i += 1
                    continue
                if b == "AO" and s != "0":
                    out.append(("ɔː", s))   # story。orange・moral は {AO1|OH1}
                    i += 1
                    continue
                if b == "AA" and s != "0" and sv and sv[1] == "a":
                    out.append(("ɑː", s))   # safari・starry
                    i += 1
                    continue
                if b == "UH":
                    out.append(("ʊə" if s != "0" else "ʊ", s))   # during・tourist・jury
                    i += 1
                    continue
            else:
                out.append(("ə" if s == "0" and b == "AH" else UK_R.get(b, TO_IPA_V.get(b, "ə")), s))
                i += 2
                continue
        if b in ("AA", "AO"):
            v = uk_lot(b, s, svs[vi] if svs else None, nxt)
            if v is None:
                why.add(b)
            else:
                out.append((v, s))
                i += 1
                continue
        if b == "AH":
            v = "ʌ" if s != "0" else "ə"
        elif s != "0" and b in UK_V:
            v = UK_V[b]
        else:
            v = "əʊ" if b == "OW" else TO_IPA_V[b]
        out.append((v, s))
        i += 1
    if why:
        return None, why
    ipa = "".join(x if isinstance(x, str) else x[0][0] + TO_IPA_MARK[x[1]] + x[0][1:] for x in out)
    return unicodedata.normalize("NFC", ipa), set()


# ---- 変換の実験 (python3 arpabet.py ...) ----

def show(arpa_, spelling=None):
    """ARPAbet ({米|英} を含んでよい) を、米音・英音の表記にして表示する。"""
    us, uk, fixed = split_dual(arpa_)
    us_ipa = to_ipa(us)
    uk_ipa, why = to_ipa_uk(uk, spelling, fixed)
    rows = [("ARPAbet", arpa_), ("米音 IPA", us_ipa), ("米音", to_jp(us_ipa)),
            ("英音", jp_letters(uk_ipa) if uk_ipa is not None else "? (決まらない音: " + "・".join(sorted(why)) + ")")]
    for k, v in rows:
        print(f"{k}\t{v}")


def main():
    import argparse
    ap = argparse.ArgumentParser(
        description="ARPAbet と発音の表記を変換して表示する (変換の実験用)。",
        epilog="moby・ipa は比べるために ARPAbet に揃える変換で、情報を落とすことがある。"
               "ARPAbet → IPA → ARPAbet などの往復で元に戻ること (可逆性) は保証しない。")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("arpa", help="ARPAbet ({米|英} を含んでよい) を米音・英音の表記にする")
    p.add_argument("arpabet", help='例: "R EH1 K ER0 D"、"K {AA1|OH1} S T {|Y} UW0 M"')
    p.add_argument("--spell", help="綴り (英音の AA・AO を決めるのに使う)")
    p = sub.add_parser("moby", help="Moby Pronunciator II の表記を ARPAbet にし、表記にする")
    p.add_argument("pron", help="例: \"r/I/'k/O/rd\"")
    p.add_argument("--spell", default="", help="綴り (/x/ の扱いと英音に使う)")
    p = sub.add_parser("ipa", help="IPA を ARPAbet にし、表記にする")
    p.add_argument("ipa", help="例: ˈrɛkɚd")
    p.add_argument("--spell", default="", help="綴り (英音の r の扱いと英音に使う)")
    args = ap.parse_args()
    try:
        if args.command == "arpa":
            show(args.arpabet, args.spell)
            return
        a, info = from_moby(args.pron, args.spell) if args.command == "moby" else from_ipa(args.ipa, args.spell)
        if a is None:
            raise SystemExit(f"変換できない: {info}")
        if info:
            print("印\t" + "・".join(sorted(info)))
        show(a, args.spell or None)
    except KeyError as e:
        # 未定義の音素や不正な強勢番号は、トレースバックではなく理由を表示する (#93)
        key = str(e.args[0]) if e.args else "?"
        if key.isdigit():
            raise SystemExit(f"変換できない: 強勢番号は 0・1・2 のいずれかです: {key}") from None
        raise SystemExit(f"変換できない: 未定義の音素です: {key} (母音には強勢番号 0・1・2 が必要です)") from None


if __name__ == "__main__":
    main()
