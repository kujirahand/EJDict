"""ejdict-hand の見出し語の発音を扱う (標準ライブラリのみ)。詳細は PRONUNCIATION.md。

使い方: python3 tools/text-fixes/scripts/pronunciation.py <サブコマンド> ...

pronunciation.tsv (発音のデータ。直接編集する) を扱うサブコマンド:
  check [語...]           pronunciation.tsv を src/ と照合する (見出し語、区分番号、品詞、綴り、発音の文字、
                          ARPAbet と発音の列の一致)
  convert [語...]         アメリカ発音とイギリス発音を ARPAbet から作り直して上書きする (一方向の変換)
  affix 語 派生元の語     派生元の語の読みから派生語の読みを合成して表示する
  french [--first] 語...  フランス語の綴りから英語化した読みを作って表示する
check・convert は、語 (見出し語、またはその綴りの 1 つ) を指定すればその行だけ、省略すればすべての行を扱う。

pronunciation.tsv の形式は 1 行 1 読みで、見出し語<TAB>ARPAbet<TAB>アメリカ発音<TAB>イギリス発音<TAB>属性<TAB>備考。
- ARPAbet が読みの本体。アメリカ発音は arpabet.to_jp(arpabet.to_ipa(...)) で作ったものと一致させる。
- イギリス発音も ARPAbet から作る (make_uk)。空なら英米共通、? なら英音が分からない。
- ARPAbet の {米|英} は英米で違う音で、規則で作れない英音を書く (例 B IH0 K {AO1|OH1} Z)。
  英が米と同じ {X|X} は、規則で決まらない英音を米音と同じに決める。英音にだけ使える母音は
  OH (短い ɔ)・EA・IA・UA (eə・ɪə・ʊə)。{} のある行は -ile の規則で除かない。
属性はコンマ区切り:
  #N       区分番号 (訳語欄を " / " で区切った 1 始まりの番号)。省略時は 1
  綴り:X   カンマ区切りの見出し語のうち、綴り X だけの読み
  品詞     区分の品詞のタグ (他、名 など)。照合用
  英音不明 イギリス発音を作らずに ? にする (規則で誤る英音を除く。{米|英} とは同時に使えない)
  その他   強形・弱形など (照合しない)

初期データを作った手順のサブコマンド (work/pron/ の Moby の原本、LLM の記録、判断の記録を読み書きする。
これらはリポジトリに含めないので、リポジトリだけでは再現できない。pronunciation.tsv を作った後は使っていない):
  moby     Moby Pronunciator II (work/pron/moby/mpron.txt) を IPA と ARPAbet (arpabet.py) に変換し、
           src/ の綴りと照合して work/pron/moby/ipa.tsv に書く
  gen      ローカル LLM に見出し語の米音の発音を書かせ、work/pron/<モデル>/gen/<文字>.jsonl に保存する。
           発音が複数あるものはすべて列挙させる (品詞・語義との対応は書かせない)
  compare  Moby と各モデルの gen の記録を ARPAbet に揃え、比べる段階ごとに比べて work/pron/compare.tsv に書く
  review   Moby の誤りの候補 (2 つのモデルの読みが一致し、強勢・弱母音以外で Moby と違う綴り) を
           work/pron/review-moby.tsv に書く
  derive   Moby にない綴りの読みを、Moby にある別の綴り・語幹・ハイフンの各部分から組み立て、
           work/pron/moby-derived.tsv に書く (--test は規則を Moby にある綴りで試し、work/pron/derive-test.tsv に書く)
  settle   綴りごとの扱い (略語・確定・確定(組み立て)・確定(判定)・確定(再判定)・未定) を work/pron/settle.tsv に書く。
           判定の記録 (work/pron/judge.tsv・judge-review.tsv・rejudge-judge.tsv) を読む
  senses   確定した読みを src/ の区分に割り当てて work/pron/senses.tsv に書く。品詞で読みが変わる語は区分の
           品詞のタグで選ぶ。判断の記録 (work/pron/extra-judge.tsv・senses-judge.tsv) を読む
  rejudge  未定の綴りについて、候補から読みを選んで区分に割り当てるようローカル LLM に 1 綴りずつ聞き、
           work/pron/<モデル>/rejudge.jsonl に保存する
  output   senses.tsv の ARPAbet を IPA に書き戻して work/pron/pron.tsv に書く (pronunciation.tsv の初期データの元)

LLM の記録 (gen/*.jsonl) は凍結したもので、gen 以外のサブコマンドは読むだけで書き換えない。
LLM のプロンプトは PROMPT.md の、サブコマンドと同じ名前の節。gen の記録は 1 行 1 綴り:
  {"word": 綴り, "key": src/ の見出し語, "prons": [発音...], "at": 時刻}
  発音を知らないと答えた語は prons が ["?"]。失敗した綴りは {"word", "key", "error", "at"}。
  綴りで照合し、記録のある綴りは飛ばす (失敗した綴りは改めて対象になる)。

例:
  python3 tools/text-fixes/scripts/pronunciation.py check
  python3 tools/text-fixes/scripts/pronunciation.py convert colour
  python3 tools/text-fixes/scripts/pronunciation.py affix urbanity urbane
  python3 tools/text-fixes/scripts/pronunciation.py french --first pince-nez
  STRATA_HOST=<host> python3 tools/text-fixes/scripts/pronunciation.py gen --provider strata --level
  OLLAMA_HOST=<host> python3 tools/text-fixes/scripts/pronunciation.py gen --provider ollama --letters a-c
"""

import argparse
import datetime
import json
import os
import re
import sys
import time
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arpabet  # noqa: E402
from common import (DEFAULT_NAMES, HERE, ROOT, WORK, CallError, load_prompt, parse_letters,  # noqa: E402
                    read_jsonl, read_src, read_words)
from llm import PROVIDERS, chat, content_of  # noqa: E402


# ==== pronunciation.tsv ====

PATH = os.path.join(HERE, "pronunciation.tsv")
HEADER = ["見出し語", "ARPAbet", "アメリカ発音", "イギリス発音", "属性", "備考"]
# 発音に使う文字 (日本の学習辞書の表記。ɪ・ʊ・ɛ・ɝ・ɚ は使わない) と強勢の結合文字
IPA_CHARS = set("abdefhijklmnoprstuvwzæðŋɑɔəɜɡʃʌʒθː") | {"\u0301", "\u0300"}


def src_entries():
    """src/ の見出し語を順に {見出し語: 区分の品詞のリスト} で返す (空白を含む見出し語も含める)。"""
    out = {}
    for letter in parse_letters(None):
        for _, key, value in read_src(letter):
            out[key] = [section_pos(x) for x in value.split(" / ")]
    return out


def arpa_error(arp):
    """ARPAbet の列の誤りを返す (なければ空)。{米|英} は両方を見る ({X|X} のように同じでもよく、
    規則で決まらない英音を米音と同じに決める)。
    EA・IA は米音では後に R と母音が続くときだけ。英音には OH・UA も使え、
    EA・IA も書いたとおりに使うので単独でよい。"""
    rest = arpabet.DUAL.sub("", arp)
    if "{" in rest or "}" in rest or "|" in rest:
        return "{米|英} の書き方の誤り"
    us, uk, _ = arpabet.split_dual(arp)
    bad = []
    for is_uk, (side, vs) in enumerate(((us, arpabet.VOWELS | arpabet.R_VOWELS), (uk, arpabet.VOWELS | set(arpabet.UK_EXTRA)))):
        ph = side.split()
        bad += [p for p in ph if p not in arpabet.TO_IPA_C and not (p[-1:] in "012" and p[:-1] in vs)]
        # EA・IA に「後に R と母音」を求めるのは米音側だけ。英音側の EA・IA は
        # UK_EXTRA として書いたとおりに使う (eə・ɪə) ので、単独でもよい (#97)
        if is_uk:
            continue
        bad += [p for i, p in enumerate(ph) if p[:-1] in arpabet.R_VOWELS
                and not (i + 2 < len(ph) and ph[i + 1] == "R" and ph[i + 2][-1:].isdigit())]
    return f"ARPAbet の外の記号: {' '.join(dict.fromkeys(bad))}" if bad else ""


def uk_reading(spelling, a):
    """綴り spelling の米音 a (ARPAbet) から英音を作る。(英音, 理由) を返し、付けないものは英音を空にする。
    綴りが -ile で米音が -əl の語 (fertile、missile) は、英音が -aɪl なので規則では作らない。"""
    sp = spelling.lower()
    if re.search(r"iles?$", sp) and re.search(r"AH0 L( Z)?$", a):
        return "", "-ile"
    uk, why = arpabet.to_ipa_uk(a, sp)
    if uk is None:
        return "", "作れない"
    if uk.replace("ː", "") == arpabet.to_ipa(a):
        return "", "米音と同じ"
    return uk, "併記"


def make_uk(key, attr, arp, us):
    """ARPAbet arp からイギリス発音を作る。属性 英音不明、-ile、米音から作れないものは ?。
    アメリカ発音 us と同じなら空 (英米共通)。{米|英} のある行は、英の音を書いたとおりに使い、-ile では除かない。"""
    attrs = attr.split(",")
    if "英音不明" in attrs:
        return "?"
    spell = next((a[3:] for a in attrs if a.startswith("綴り:")), key.split(",")[0])
    if arpabet.DUAL.search(arp):
        _, uk_arp, fixed = arpabet.split_dual(arp)
        uk = arpabet.to_ipa_uk(uk_arp, spell, fixed)[0]
        if uk is None:
            return "?"
    else:
        if uk_reading(spell, arp)[1] in ("-ile", "作れない"):
            return "?"
        uk = arpabet.to_ipa_uk(arp, spell)[0]
    uk = arpabet.jp_letters(uk)
    return "" if uk == us else uk


def make_us(arp):
    """ARPAbet arp (の米の側) からアメリカ発音を作る。"""
    return arpabet.to_jp(arpabet.to_ipa(arpabet.split_dual(arp)[0]))


def selected(key, words):
    """行の見出し語 key が、指定された語 words (空ならすべて) に当たるか。"""
    return not words or key in words or any(w.strip() in words for w in key.split(","))


def convert_main(args):
    words = set(args.words)
    with open(PATH, encoding="utf-8") as f:
        lines = f.read().rstrip("\n").split("\n")
    changed = skipped = 0
    for i, line in enumerate(lines[1:], 1):
        c = line.split("\t")
        if len(c) != len(HEADER) or not selected(c[0], words) or not c[1]:
            continue
        if e := arpa_error(c[1]):
            print(f"{i + 1}: {c[0]}: {e}")
            skipped += 1
            continue
        us = make_us(c[1])
        uk = make_uk(c[0], c[4], c[1], us)
        if (us, uk) != (c[2], c[3]):
            print(f"{i + 1}: {c[0]}: {c[2] or '(空)'} {c[3] or '(空)'} → {us} {uk or '(空)'}")
            c[2], c[3] = us, uk
            lines[i] = "\t".join(c)
            changed += 1
    if changed:
        with open(PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    print(f"上書き {changed}、ARPAbet の誤りで飛ばした行 {skipped}", file=sys.stderr)
    return 1 if skipped else 0


def check_main(args):
    words = set(args.words)
    entries = src_entries()
    errors = []
    seen = set()
    with open(PATH, encoding="utf-8") as f:
        header = next(f).rstrip("\n").split("\t")
        if header != HEADER:
            errors.append(f"1: 見出しの行が違う: {header}")
        for lineno, line in enumerate(f, 2):
            c = line.rstrip("\n").split("\t")
            if len(c) != len(HEADER):
                errors.append(f"{lineno}: 列の数が {len(c)}")
                continue
            key, arp, us, uk, attr, _ = c
            if not selected(key, words):
                continue
            err = lambda msg: errors.append(f"{lineno}: {key}: {msg}")  # noqa: E731
            if key not in entries:
                err("src/ にない見出し語")
                continue
            poss = entries[key]
            sec, spell, pos = 1, "", ""
            for a in filter(None, attr.split(",")):
                if m := re.fullmatch(r"#(\d+)", a):
                    sec = int(m[1])
                elif a.startswith("綴り:"):
                    spell = a[3:]
                elif a in POS_TO_MOBY or a in ("代", "助", "接", "縮", "冠", "接尾"):
                    pos = a
            if not 1 <= sec <= len(poss):
                err(f"区分番号 {sec} が範囲外 (区分は {len(poss)})")
            elif pos and poss[sec - 1] != pos:
                err(f"区分 {sec} の品詞が {poss[sec - 1] or '(なし)'} (属性は {pos})")
            if spell and spell not in [w.strip() for w in key.split(",")]:
                err(f"綴り {spell} が見出し語にない")
            if (key, sec, spell, attr) in seen:
                err("同じ属性の行が重なる")
            seen.add((key, sec, spell, attr))
            for col, p in (("アメリカ発音", us), ("イギリス発音", "" if uk == "?" else uk)):
                if p != unicodedata.normalize("NFC", p):
                    err(f"{col}が NFC でない")
                if bad := sorted(set(unicodedata.normalize("NFD", p)) - IPA_CHARS
                                 - set(unicodedata.normalize("NFD", "".join(IPA_CHARS)))):
                    err(f"{col}に IPA の外の文字: {' '.join(bad)}")
            if arp:
                if e := arpa_error(arp):
                    err(e)
                elif us != make_us(arp):
                    err(f"アメリカ発音が ARPAbet と合わない ({make_us(arp)})")
                elif uk != (exp := make_uk(key, attr, arp, us)):
                    err(f"イギリス発音が ARPAbet と合わない ({exp or '空'})")
            elif us:
                err("ARPAbet がない")
            if "英音不明" in attr.split(",") and arpabet.DUAL.search(arp):
                err("{米|英} と 英音不明 が両方ある")
            if uk and uk == us:
                err("イギリス発音がアメリカ発音と同じ (英米共通は空にする)")
            if uk and not us:
                err("イギリス発音だけがある")
    for e in errors:
        print(e)
    print(f"誤り {len(errors)}", file=sys.stderr)
    return 1 if errors else 0


# ==== 派生語の読みの合成 (affix) ====

LAX = {"EY": "AE", "IY": "EH", "AY": "IH", "OW": "AA"}


def _vowels(ph):
    return [i for i, p in enumerate(ph) if p[-1:].isdigit()]


def _shift(ph, lax=False):
    """語幹 ph の最後の母音に第 1 強勢を移す。元の第 1 強勢は第 2 強勢にする。"""
    ph = [p[:-1] + "2" if p.endswith("1") else p for p in ph]
    last = _vowels(ph)[-1]
    b = ph[last][:-1]
    if b == "ER":
        pass
    elif lax:
        b = LAX.get(b, b)
    if b == "AH":
        b = "AH"
    ph[last] = b + "1"
    return ph


def _strip(ph, tail):
    if ph[-len(tail):] != tail:
        raise ValueError(f"語幹の読みの末尾が {' '.join(tail)} でない: {' '.join(ph)}")
    return ph[:-len(tail)]


def derive(word, base, base_arpa):
    ph = base_arpa.split()
    w, b = word.lower(), base.lower()
    if b.endswith("y") and w == b[:-1] + "er":
        return " ".join(_strip(ph, ["IY0"]) + ["ER0"])
    if b.endswith("y") and w == b[:-1] + "ist":
        return " ".join(_strip(ph, ["IY0"]) + ["IH0", "S", "T"])
    if w == b + "n":
        return " ".join(ph + ["N"])
    if b == w + "s":
        if ph[-1] not in ("S", "Z"):
            raise ValueError("語幹の読みが S・Z で終わらない")
        return " ".join(ph[:-1])
    if w == b + "ism":
        return " ".join(ph + ["IH2", "Z", "AH0", "M"])
    if w == b + "ist":
        return " ".join(ph + ["IH0", "S", "T"])
    if b.endswith("ism") and w == b[:-3] + "ist":
        return " ".join(_strip(ph, ["IH2", "Z", "AH0", "M"]) + ["IH0", "S", "T"])
    if w.endswith("ity"):
        if b.endswith("ble") and w == b[:-3] + "bility":
            stem = _strip(ph, ["B", "AH0", "L"])
            return " ".join(_shift(stem + ["B", "IH0"]) + ["L", "AH0", "T", "IY0"])
        if b.endswith(("tial", "cial")) and w == b + "ity":
            stem = _strip(ph, ["SH", "AH0", "L"])
            return " ".join(_shift(stem + ["SH", "IY0", "AE0"]) + ["L", "AH0", "T", "IY0"])
        if b.endswith("al") and w == b + "ity":
            stem = _strip(ph, ["AH0", "L"])
            return " ".join(_shift(stem + ["AE0"]) + ["L", "AH0", "T", "IY0"])
        if w == b + "ity" or b.endswith("e") and w == b[:-1] + "ity":
            return " ".join(_shift(ph, lax=True) + ["AH0", "T", "IY0"])
    if w == b + "ic":
        return " ".join(_shift(ph) + ["IH0", "K"])
    if b.endswith("e") and w == b[:-1] + "al":
        return " ".join(_shift(ph) + ["AH0", "L"])
    raise ValueError(f"規則がない: {base} → {word}")


def base_reading(base):
    """派生元の語の読み (ARPAbet) と出どころを返す。pronunciation.tsv、なければ Moby。"""
    with open(PATH, encoding="utf-8") as f:
        next(f)
        for line in f:
            c = line.rstrip("\n").split("\t")
            if base in [x.strip() for x in c[0].split(",")] and c[1] and not c[4]:
                return arpabet.split_dual(c[1])[0], "pronunciation.tsv"
    for key in (base, base.lower()):
        if (ms := load_moby_arpa().get(key)):
            return sorted(ms.values())[0], "Moby"
    raise KeyError(base)


# ==== フランス語の綴りからの読み (french) ====

VOWEL_LETTERS = set("aeiouyàâäéèêëîïôöùûüœæ")
FRONT = set("eiyéèêë\0")        # c・g を s・ʒ にする母音字 (\0 は落とした語末の e)
SILENT_FINAL = set("stdxzpg")   # 語末で読まない子音字
LIAISON = {"s": "Z", "x": "Z", "z": "Z", "d": "D", "t": "T", "p": "P", "g": "G"}  # リエゾンで読む音
SCHWA = "AH"                    # 弱い e。強勢を置かない


def is_vowel(ch):
    return ch in VOWEL_LETTERS


def nasal_at(s, i, n):
    """s[i:i+n] の母音字の後の n・m が鼻母音を作るか (後に母音字も n・m もない)。"""
    j = i + n
    if j >= len(s) or s[j] not in "nm":
        return False
    k = j + 1
    return k >= len(s) or (not is_vowel(s[k]) and s[k] not in "nm\0")


def part_phones(s):
    """ハイフン・空白を含まない 1 つの部分 (小文字) を [音素, 母音か] の列にする。"""
    # 語末の e・es は読まない。ただし子音 + r・l + e は C R AH (oeuvre → V R AH)
    tail = []
    if len(s) > 2 and s.endswith("es") and not s.endswith("ées"):
        s = s[:-2] if len(s) > 3 else s  # mes・des は下の -es で EY にする
    if len(s) > 2 and s[-1] == "e" and s[-2] in "rl" and not is_vowel(s[-3]) and s[-3] not in "rl":
        s, tail = s[:-1], [[SCHWA, True]]
    elif len(s) > 2 and s[-1] == "e":
        s = s[:-1]
        if len(s) > 1 and s[-1] == s[-2] and not is_vowel(s[-1]) and not s.endswith("ill"):
            s = s[:-1]  # terre → ter、-elle → -el
        s += "\0"  # 語末の e を落とした印 (前の子音は読む)
    out = []
    i = 0
    n = len(s)

    def at(k):
        return s[k] if 0 <= k < n else ""

    def final_silent(k):
        """位置 k 以降がすべて読まない語末の子音字か。"""
        rest = s[k:]
        return rest == "" or (all(c in SILENT_FINAL for c in rest) and "\0" not in rest)

    while i < n:
        c = s[i]
        if c == "\0":
            i += 1
            continue
        rest = s[i:]
        v = lambda ph: out.append([ph, True])  # noqa: E731
        k = lambda ph: out.append([ph, False])  # noqa: E731
        # ---- 母音字 ----
        if is_vowel(c):
            if rest.startswith("eau"):
                v("OW"); i += 3; continue
            if rest.startswith("au"):
                v("OW"); i += 2; continue
            if rest.startswith(("oeu", "œu")) or rest.startswith("eu"):
                m = 3 if rest[0] == "o" else 2
                r = s[i + m:]
                if r.startswith("r"):
                    v("ER"); i += m + 1; continue
                if r.startswith(("s\0", "se")) or r == "s":
                    v("UW"); i += m; continue
                v("ER"); i += m; continue
            if rest.startswith("ill") and out and not out[-1][1]:
                # 子音の後の ill は IY Y (fille)。ville・mille は IY L
                v("IY"); k("L" if s[:i] in ("v", "m", "tranqu") else "Y"); i += 3; continue
            if rest.startswith(("oe", "œ")):
                m = 2 if rest[0] == "o" else 1
                v("ER"); i += m; continue
            if rest.startswith(("oin", "oim")) and nasal_at(s, i, 2):
                k("W"); v("AE"); k("N"); i += 3; continue
            if rest.startswith(("oi", "oî")):
                k("W"); v("AA"); i += 2; continue
            if rest.startswith("oy") and is_vowel(at(i + 2)):
                k("W"); v("AA"); k("Y"); i += 2; continue
            if rest.startswith(("ou", "oû", "où")):
                if is_vowel(at(i + 2)):
                    k("W"); i += 2; continue
                v("UW"); i += 2; continue
            if rest.startswith(("ien", "iem")) and nasal_at(s, i, 2):
                k("Y"); v("AE"); k("N"); i += 3; continue
            if rest.startswith("aill"):
                v("AY"); i += 4
                if at(i) in ("", "\0"):
                    pass
                continue
            if rest.startswith("eill") or rest.startswith("eil") and final_silent(i + 3):
                v("EY"); i += 4 if rest.startswith("eill") else 3; continue
            if rest.startswith(("ain", "aim", "ein", "eim")) and nasal_at(s, i, 2):
                v("AE"); k("N"); i += 3; continue
            if rest.startswith(("ai", "ei", "aî")):
                v("EY" if final_silent(i + 2) else "EH"); i += 2; continue
            if c in "aàâ" and nasal_at(s, i, 1) or c == "e" and nasal_at(s, i, 1):
                v("AA"); k("M" if at(i + 1) == "m" and at(i + 2) in "bp" else "N"); i += 2; continue
            if c in "iy" and nasal_at(s, i, 1) or c == "u" and nasal_at(s, i, 1):
                v("AE"); k("M" if at(i + 1) == "m" and at(i + 2) in "bp" else "N"); i += 2; continue
            if c in "oô" and nasal_at(s, i, 1):
                v("AA"); k("M" if at(i + 1) == "m" and at(i + 2) in "bp" else "N"); i += 2; continue
            if c in "iïy" and is_vowel(at(i + 1)) and i + 1 < n:
                if i == 0 or not out:
                    v("IY"); i += 1; continue
                k("Y"); i += 1; continue
            if c in "uüû" and is_vowel(at(i + 1)) and out and not out[-1][1]:
                k("W"); i += 1; continue
            if c in "aàâä":
                v("AA"); i += 1; continue
            if c in "iîïy":
                v("IY"); i += 1; continue
            if c in "oôö":
                v("OW"); i += 1; continue
            if c in "uùûü":
                v("UW"); i += 1; continue
            if c == "é":
                v("EY"); i += 1; continue
            if c in "èêë":
                v("EH"); i += 1; continue
            if c == "e":
                # -er・-ez・-et・-ed (語末) は EY、-es (1 音節) も EY
                if s[i + 1:] in ("r", "z", "t", "d", "s") and (s[i + 1:] != "s" or len(s) <= 3) \
                        and (s[i + 1:] != "r" or any(is_vowel(x) for x in s[:i])):
                    v("EY"); i = n; continue
                nxt = s[i + 1:].replace("qu", "q").replace("gu", "g")
                cons = 0
                for x in nxt:
                    if is_vowel(x) or x == "\0":
                        break
                    cons += 1
                if cons >= 1 and nxt[cons:cons + 1] == "\0":
                    v("EH"); i += 1; continue  # 語末の e を落とした閉音節 (-èque、-ette)
                closed = cons >= 2 and nxt[:2] not in ("ch", "ph", "th", "gn") \
                    and not (cons == 2 and nxt[1] in "rl") \
                    or cons >= 1 and (i + 1 + cons == n or s[i + 1 + cons] == "\0") \
                    and not final_silent(i + 1)
                v("EH" if closed else SCHWA); i += 1; continue
            v("AH"); i += 1; continue
        # ---- 子音字 ----
        if c == "h":
            i += 1; continue
        if final_silent(i) and c in SILENT_FINAL and out:
            i = n; continue
        if rest.startswith("ch"):
            k("SH"); i += 2; continue
        if rest.startswith("gn"):
            k("N"); k("Y"); i += 2; continue
        if rest.startswith("ph"):
            k("F"); i += 2; continue
        if rest.startswith("th"):
            k("T"); i += 2; continue
        if rest.startswith("qu"):
            k("K"); i += 2; continue
        if rest.startswith("gu") and at(i + 2) in FRONT:
            k("G"); i += 2; continue
        if c == "ç":
            k("S"); i += 1; continue
        if c == "c":
            if at(i + 1) == "c":
                k("K"); i += 1; continue
            k("S" if at(i + 1) in FRONT else "K"); i += 1; continue
        if c == "g":
            if at(i + 1) == "e" and at(i + 2) in "aoâôu":
                k("ZH"); i += 2; continue  # ge + a・o・u の e は読まない (bourgeois)
            if out and out[-1][0] in ("N", "M") and not out[-1][1] and len(out) > 1 and out[-2][1] \
                    and not is_vowel(at(i + 1)) and at(i + 1) not in FRONT:
                i += 1; continue  # 鼻母音の後の g は読まない (sangfroid)
            if at(i + 1) == "g":
                k("G"); i += 1; continue
            k("ZH" if at(i + 1) in FRONT else "G"); i += 1; continue
        if c == "j":
            k("ZH"); i += 1; continue
        if c == "x":
            k("K"); k("S"); i += 1; continue
        if c == "s":
            if at(i + 1) == "s":
                k("S"); i += 2; continue
            k("Z" if out and out[-1][1] and is_vowel(at(i + 1)) else "S"); i += 1; continue
        if c == at(i + 1):
            i += 1; continue  # 重ねた子音は 1 つ
        if c in "bdfklmnprtvzw":
            k({"w": "W"}.get(c, c.upper())); i += 1; continue
        i += 1
    return out + tail


def from_french(word, first=False):
    """フランス語の綴り word の英語化した読みを ARPAbet で返す。first=True なら最初の音節、
    そうでなければ最後の音節に第 1 強勢を置く。読みが作れなければ空文字列。"""
    w = unicodedata.normalize("NFC", word.lower())
    w = w.replace("'", "").replace("’", "")
    parts = [p for p in w.replace(" ", "-").split("-") if p]
    seq = [part_phones(p) for p in parts]
    # リエゾン: 読まない語末の子音字は、次の部分が母音字で始まれば読む (pied-à-terre の d)。
    # 英語の辞書に合わせて d は D のまま (フランス語では t)。s・x・z は Z
    for t in range(len(parts) - 1):
        last, nxt = parts[t][-1], parts[t + 1][0]
        if last in LIAISON and is_vowel(nxt) and seq[t] and seq[t][-1][1]:
            seq[t] = seq[t] + [[LIAISON[last], False]]
    # 各部分の強勢を置く母音 (シュワー以外。なければシュワー)
    targets = []
    for ph in seq:
        idx = [j for j, (p, isv) in enumerate(ph) if isv and p != SCHWA] or \
              [j for j, (p, isv) in enumerate(ph) if isv]
        targets.append((idx[0] if first else idx[-1]) if idx else None)
    main = next((t for t in (range(len(seq)) if first else reversed(range(len(seq))))
                 if targets[t] is not None), None)
    if main is None:
        return ""
    out = []
    for t, (ph, tgt) in enumerate(zip(seq, targets)):
        for j, (p, isv) in enumerate(ph):
            if not isv:
                out.append(p)
            elif j == tgt:
                # 第 2 強勢は、強勢を置く部分から最も遠い部分 (最後なら最初の部分) にだけ置く
                far = 0 if not first else len(seq) - 1
                out.append(p + ("1" if t == main else "2" if t == far else "0"))
            else:
                out.append(p + "0")
    # R の前の母音を R の色の付いた形に揃える (ER R → ER)
    res = []
    for p in out:
        if p == "R" and res and res[-1][:-1] == "ER":
            continue
        res.append(p)
    return " ".join(res)


# ==== 初期データを作った手順 (work/pron/ を使う) ====

PRON_WORK = os.path.join(WORK, "pron")
LEVEL = os.path.join(ROOT, "tools", "level.txt")
UNKNOWN = "?"
PRON_SEP = ";"

# 出力の上限 (トークン)。繰り返しに入って止まらなくなるのを打ち切る。1 行は番号・綴り・発音で 20 トークン前後
MAX_TOKENS_BASE = 200
MAX_TOKENS_PER_WORD = 40

# 発音に入っていてはならない文字 (説明や品詞のラベルが混ざったもの)
BAD_CHARS = re.compile(r"[0-9()（）<>{}=:：、。\t]|[぀-ヿ一-鿿]")


def now():
    return datetime.datetime.now().isoformat(timespec="microseconds")


def spellings(letter):
    """src/<letter>.txt の空白を含まない見出し語を、綴りごとに (綴り, 見出し語) で返す。"""
    for _, key, _ in read_src(letter):
        if " " in key:
            continue
        for w in key.split(","):
            w = w.strip()
            if w:
                yield w, key


def level_words():
    with open(LEVEL, encoding="utf-8") as f:
        return {line.split("=")[0].strip() for line in f if line.strip()}


def make_body(batch):
    lines = ["以下が入力です。", ""]
    lines += [f"{i}\t{w}" for i, (w, _) in enumerate(batch, 1)]
    return "\n".join(lines) + "\n"


def clean_pron(p):
    """発音の前後の空白と、囲みの / / や [ ] を除く。"""
    p = p.strip()
    if len(p) >= 2 and (p[0], p[-1]) in (("/", "/"), ("[", "]")):
        p = p[1:-1].strip()
    return p


def parse_line(line):
    """「番号<TAB>綴り<TAB>発音」を (番号, 綴り, [発音...]) にする。形が崩れていれば None。"""
    cols = [c.strip() for c in line.split("\t")]
    if len(cols) != 3 or not cols[0].rstrip(".").isdigit():
        return None
    prons = [clean_pron(p) for p in cols[2].split(PRON_SEP)]
    return int(cols[0].rstrip(".")), cols[1], prons


def validate(word, prons):
    """1 綴り分の発音を検査し、エラー文字列か None を返す。"""
    if not prons or any(not p for p in prons):
        return f"空の発音: {prons}"
    if UNKNOWN in prons and len(prons) > 1:
        return f"? と発音が混在: {prons}"
    for p in prons:
        if p != UNKNOWN and BAD_CHARS.search(p):
            return f"発音に不正な文字: {p}"
    if len(set(prons)) != len(prons):
        return f"同じ発音の重複: {prons}"
    return None


def gen_batch(batch, prompt, args):
    """batch を送り、{綴り: 発音のリストまたはエラー文字列} を返す。通信の失敗は CallError。"""
    max_tokens = MAX_TOKENS_BASE + MAX_TOKENS_PER_WORD * len(batch)
    try:
        # temperature は指定しない (サーバーの既定値)。0 にすると繰り返しに入りやすい
        res = chat([{"role": "user", "content": prompt + make_body(batch)}],
                   provider=args.provider, model=args.model, host=args.host,
                   timeout=args.timeout, max_tokens=max_tokens)
    except Exception as e:
        # 通信の失敗はデータの問題ではないので記録せずに止める (再実行で続きから)
        raise CallError(e) from e
    if res["choices"][0].get("finish_reason") == "length":
        return {w: f"出力が上限 ({max_tokens}) で打ち切られた" for w, _ in batch}
    rows = {}
    for line in content_of(res).splitlines():
        if line.startswith("```"):
            continue
        parsed = parse_line(line.rstrip("\r"))
        if parsed and parsed[0] not in rows:
            rows[parsed[0]] = parsed
    result = {}
    for i, (w, _) in enumerate(batch, 1):
        row = rows.get(i)
        if row is None:
            result[w] = "返答に行がない"
        elif row[1] != w:
            result[w] = f"綴りが違う: {row[1]}"
        else:
            result[w] = validate(w, row[2]) or row[2]
    return result


def make_batches(items, size):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def load_done(path):
    """記録を {綴り: 最新の記録} で返す。"""
    return {rec["word"]: rec for rec in read_jsonl(path)}


def gen_main(args):
    prompt = load_prompt("gen")
    words = read_words(args.words)
    if args.level:
        words = (words or set()) | level_words()
    outdir = os.path.join(PRON_WORK, args.name or DEFAULT_NAMES[args.provider], "gen")
    os.makedirs(outdir, exist_ok=True)
    remaining = args.limit
    n_err = 0
    try:
        for letter in parse_letters(args.letters):
            path = os.path.join(outdir, f"{letter}.jsonl")
            done = load_done(path)
            todo = [(w, k) for w, k in spellings(letter)
                    if (words is None or w in words) and (w not in done or "error" in done[w])]
            if remaining is not None:
                todo = todo[:remaining]
                remaining -= len(todo)
            if not todo:
                continue
            if args.dry_run:
                print(f"{letter}: 対象 {len(todo)} 語", file=sys.stderr)
                print(prompt + make_body(todo[:args.batch]))
                return
            n_err += gen_letter(args, prompt, path, letter, todo)
            if remaining == 0:
                break
    except CallError as e:
        print(f"呼び出しの失敗で中断: {e.__cause__}", file=sys.stderr)
        sys.exit(2)
    sys.exit(1 if n_err else 0)


def gen_letter(args, prompt, path, letter, todo):
    """1 文字分を処理し、失敗した綴りの数を返す。"""
    n_ok = n_err = n_multi = n_unknown = 0
    t0 = time.time()
    with open(path, "a", encoding="utf-8") as out:
        for batch in make_batches(todo, args.batch):
            results = gen_batch(batch, prompt, args)
            for w, k in batch:
                result = results[w]
                for _ in range(args.retries):
                    if not isinstance(result, str):
                        break
                    result = gen_batch([(w, k)], prompt, args)[w]
                rec = {"word": w, "key": k}
                if isinstance(result, str):
                    rec["error"] = result
                    n_err += 1
                    print(f"  失敗: {w}: {result}", file=sys.stderr)
                else:
                    rec["prons"] = result
                    n_ok += 1
                    n_multi += len(result) > 1
                    n_unknown += result == [UNKNOWN]
                rec["at"] = now()
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                out.flush()
            print(f"{letter}: {n_ok + n_err}/{len(todo)} (複数 {n_multi}, 不明 {n_unknown}, 失敗 {n_err}) "
                  f"{time.time() - t0:.0f}s", file=sys.stderr, flush=True)
    return n_err


# ---- moby: Moby Pronunciator II を IPA に変換する ----

MOBY_DIR = os.path.join(PRON_WORK, "moby")
MOBY_SRC = os.path.join(MOBY_DIR, "mpron.txt")
MOBY_IPA = os.path.join(MOBY_DIR, "ipa.tsv")
COMPARE = os.path.join(PRON_WORK, "compare.tsv")

# / / で囲まれた記号 (説明文 3205-0.txt の LEGEND による)。@ と [@] は強勢で分けるので別に扱う
MOBY_VOWELS = {
    "&": "æ", "(@)": "ɛ", "A": "ɑ", "eI": "eɪ", "-": "ə", "E": "ɛ", "i": "i", "I": "ɪ",
    "aI": "aɪ", "Oi": "ɔɪ", "AU": "aʊ", "O": "ɔ", "oU": "oʊ", "u": "u", "U": "ʊ",
    "@": None, "[@]": None,
}
MOBY_CONSONANTS = {
    "tS": "tʃ", "dZ": "dʒ", "N": "ŋ", "S": "ʃ", "Z": "ʒ", "T": "θ", "D": "ð",
    "hw": "hw", "j": "j", "ju": "ju",
}
# Moby の崩れた書き方を、変換の前に直す (z は / / で囲まない。囲むと poison の //Oi//z/ の解析を誤る)
MOBY_REPAIR = [
    (r"(?<!/)O/i/", "/Oi/"),   # alloy '/&/lO/i/ など
    (r"/Ou/", "/oU/"),         # sew s/Ou/
    (r" (?=[',])", ""),        # deckhand 'd/E/k ,h/&/nd など (強勢の前の空白)
    (r"R", "r"),               # pair p/E/R、war w/A/R (外来語のふるえ音も r とする)
]
MOBY_SYMBOLS = sorted({**MOBY_VOWELS, **MOBY_CONSONANTS}, key=len, reverse=True)
# / / の外にそのまま書かれる子音字
MOBY_PLAIN = {c: c for c in "bdfhklmnprstvwz"} | {"g": "ɡ"}
MOBY_STRESS = {"'": "ˈ", ",": "ˌ"}


def moby_tokens(pron):
    """Moby の発音を (種類, 値) の列にする。種類は v (母音)・c (子音)・s (強勢)・w (語の区切り)。
    変換できない文字があれば ValueError。"""
    for a, b in MOBY_REPAIR:
        pron = re.sub(a, b, pron)
    toks = []
    i = 0
    while i < len(pron):
        ch = pron[i]
        if ch == "/":
            for sym in MOBY_SYMBOLS:
                if pron.startswith(sym + "/", i + 1):
                    toks.append(("v" if sym in MOBY_VOWELS else "c", sym))
                    i += len(sym) + 2
                    break
            else:
                i += 1  # 余分な / (例: absinthe_oil の _//Oi//l)
            continue
        if ch in MOBY_PLAIN:
            toks.append(("c", ch))
        elif ch in MOBY_STRESS:
            toks.append(("s", ch))
        elif ch == "_":
            toks.append(("w", ch))
        else:
            raise ValueError(f"変換できない文字: {ch!r}")
        i += 1
    return toks


def moby_to_ipa(pron):
    """Moby の発音を IPA にする。@ は強勢のある音節で ʌ、ほかは ə。[@]r は強勢で ɝ / ɚ。
    強勢の記号がない 1 音節の語は、母音に強勢があるものとして扱う。"""
    toks = moby_tokens(pron)
    # 語 (_ の区切り) ごとに、強勢のある母音の位置を決める
    stressed = set()
    start = 0
    for end in [i for i, t in enumerate(toks) if t[0] == "w"] + [len(toks)]:
        word = range(start, end)
        vowels = [i for i in word if toks[i][0] == "v"]
        if not any(toks[i][0] == "s" for i in word) and len(vowels) == 1:
            stressed.add(vowels[0])
        pending = False
        for i in word:
            if toks[i][0] == "s":
                pending = True
            elif toks[i][0] == "v" and pending:
                stressed.add(i)
                pending = False
        start = end + 1
    out = []
    skip = False
    for i, (kind, val) in enumerate(toks):
        if skip:
            skip = False
            continue
        if kind == "s":
            out.append(MOBY_STRESS[val])
        elif kind == "w":
            out.append(" ")
        elif kind == "c":
            out.append(MOBY_CONSONANTS.get(val) or MOBY_PLAIN[val])
        elif val == "@":
            out.append("ʌ" if i in stressed else "ə")
        elif val == "[@]":
            r_follows = i + 1 < len(toks) and toks[i + 1] == ("c", "r")
            if r_follows:
                out.append("ɝ" if i in stressed else "ɚ")
                skip = True
            else:
                out.append("ɜ" if i in stressed else "ə")
        else:
            out.append(MOBY_VOWELS[val])
    return "".join(out)


def read_moby():
    """mpron.txt を {Moby の見出し語: [(品詞, 原文)]} で返す。見出し語の _ は空白に戻す。"""
    entries = {}
    with open(MOBY_SRC, "rb") as f:
        for raw in f:
            line = raw.decode("mac_roman").rstrip("\r\n")
            if not line:
                continue
            head, _, pron = line.partition(" ")
            word, _, pos = head.partition("/")
            entries.setdefault(word.replace("_", " "), []).append((pos, pron))
    return entries


def all_spellings():
    for letter in parse_letters(None):
        yield from spellings(letter)


def fold_marks(s):
    """アクセント記号を外す (mise-en-scène → mise-en-scene)。"""
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))


def moby_main(args):
    entries = read_moby()
    lower, folded = {}, {}
    for w in entries:
        lower.setdefault(w.lower(), []).append(w)
        folded.setdefault(fold_marks(w).lower(), []).append(w)
    n_sp = n_exact = n_case = n_fold = n_none = n_err = n_arpa_err = 0
    with open(MOBY_IPA, "w", encoding="utf-8") as out:
        out.write("綴り\t見出し語\tMoby\t品詞\tIPA\t原文\t備考\tARPAbet\n")
        for w, key in all_spellings():
            n_sp += 1
            note0 = ""
            if w in entries:
                heads = [w]
                n_exact += 1
            elif len(lower.get(w.lower(), [])) == 1:
                heads = lower[w.lower()]
                n_case += 1
            else:
                # アクセント記号を外して引く。大文字小文字まで同じものを優先する (rosé は rose、Rose でない)。
                # 記号のない綴りが別の語のことがある (résumé と動詞の resume) ので、備考に書いて区別する
                cands = folded.get(fold_marks(w).lower(), [])
                same = [h for h in cands if fold_marks(h) == fold_marks(w)]
                heads = same if len(same) == 1 else cands if len(cands) == 1 else []
                if heads:
                    note0 = "記号を外して一致"
                    n_fold += 1
                else:
                    n_none += 1
                    continue
            for head in heads:
                for pos, pron in entries[head]:
                    try:
                        ipa, note = moby_to_ipa(pron), note0
                    except ValueError as e:
                        ipa, note = "", "; ".join(filter(None, [note0, str(e)]))
                        n_err += 1
                    a, m = arpabet.from_moby(pron, w)
                    if a is None:
                        note = "; ".join(filter(None, [note, f"ARPAbet: {m}"]))
                        n_arpa_err += 1
                    elif m:
                        note = "; ".join(filter(None, [note, ", ".join(sorted(m))]))
                    out.write("\t".join([w, key, head, pos, ipa, pron, note, a or ""]) + "\n")
    print(f"綴り {n_sp}: 一致 {n_exact}, 大文字小文字を無視して一致 {n_case}, 記号を外して一致 {n_fold}, なし {n_none} "
          f"(IPA に変換できない発音 {n_err}、ARPAbet に変換できない発音 {n_arpa_err}) → "
          f"{os.path.relpath(MOBY_IPA, ROOT)}", file=sys.stderr)


# ---- compare: Moby と LLM の発音を比べる ----

# 表記の差を揃えるための置換 (比べるためのもので、最終的な表記ではない)
NORM_REPLACE = [
    ("t͡ʃ", "tʃ"), ("d͡ʒ", "dʒ"), ("ʧ", "tʃ"), ("ʤ", "dʒ"), ("ɹ", "r"), ("g", "ɡ"), ("ɫ", "l"),
    ("ɝ", "ɜr"), ("ɚ", "ər"), ("ɒ", "ɑ"), ("ɐ", "ə"), ("ʍ", "w"), ("hw", "w"), ("ɾ", "t"),
    ("l̩", "əl"), ("n̩", "ən"), ("m̩", "əm"),
]
# r の前の母音: Moby は oʊr・ir と書き、LLM は ɔr・ɪr・ɪər と書くことが多い。
# 二重母音の後の ər (player の eɪər、tower の aʊər) は 2 音節なので変えない。
# ただし hour・fire の aʊər・aɪər は 1 音節の aʊr・aɪr とも読むので揃える (Moby は our を aʊr と書く)
NORM_R = [
    (r"aʊər", "aʊr"), (r"aɪər", "aɪr"),
    (r"(?<![eaɔo])ɪər", "ɪr"), (r"ɛər", "ɛr"), (r"(?<![ao])ʊər", "ʊr"), (r"ɔər", "ɔr"), (r"oʊr", "ɔr"),
]
# 消す文字: 長音、音節の区切り、語の区切り、LLM が混ぜた囲みや飾り
NORM_DELETE = set("ː.· -_`*\"\\/│『』")
NORM_CHARS = set("abdefhijklmnoprstuvwzæɑɔəɛɜɪʊʌʃʒθðŋɡʔˈˌ")
NUCLEI = set("aeiouæɑɔəɛɜɪʊʌ")


def norm_pron(p):
    """比べるために表記を揃える。揃えても IPA の外の文字が残れば None。"""
    for a, b in NORM_REPLACE:
        p = p.replace(a, b)
    p = "".join(ch for ch in p if ch not in NORM_DELETE)
    for a, b in NORM_R:
        p = re.sub(a, b, p)
    # 二重母音の oʊ を o と書く表記 (ago əɡˈo)。r の前は ɔ (Angora æŋɡˈorə)
    p = re.sub(r"o(?!ʊ)(?=r)", "ɔ", p)
    p = re.sub(r"o(?!ʊ)", "oʊ", p)
    p = re.sub(r"e(?!ɪ)", "ɛ", p)
    if not p or set(p) - NORM_CHARS:
        return None
    vowel = f"[{''.join(NUCLEI)}]"
    p = re.sub(f"ir(?!{vowel})", "ɪr", p)
    # 強勢記号は音節の区切り方で子音の前後に揺れるので、次の母音の直前に動かす
    p = re.sub(f"([ˈˌ])([^{''.join(NUCLEI)}ˈˌ]+)", r"\2\1", p)
    # 1 音節 (母音字の連なりが 1 つ) の語の強勢記号は消す
    if len(re.findall(f"[{''.join(NUCLEI)}]+", p)) <= 1:
        p = p.replace("ˈ", "").replace("ˌ", "")
    return p


def no_stress(p):
    return p.replace("ˈ", "").replace("ˌ", "")


UNSTRESSED_FULL = re.compile("oʊ|eɪ|[æɛɑɔɪʌʊiu]")


def weak(p):
    """弱く読まれやすい母音の違いを無視した形にする。第 1 強勢の記号がある語は、強勢のない音節の
    母音 (Moby は admit の ad- を æd と書く) を ə にする。ほかは ɪ・ʌ と ə、i と ɪ を同じとみなす。"""
    p = p.replace("ˌ", "")
    if "ˈ" in p:
        head, _, tail = p.partition("ˈ")
        m = re.match(f"[{''.join(NUCLEI)}]+", tail)
        nucleus = tail[:m.end()] if m else ""
        rest = tail[len(nucleus):]
        p = UNSTRESSED_FULL.sub("ə", head) + nucleus + UNSTRESSED_FULL.sub("ə", rest)
    return p.replace("i", "ɪ").replace("ɪ", "ə").replace("ʌ", "ə")


def judge(moby, llm):
    """Moby と LLM の読み (ARPAbet) の集合から判定を返す (段階は arpabet.level_of)。"""
    if not moby:
        return "Mobyなし"
    if llm is None:
        return "LLMなし"
    if not llm:
        return "表記外"
    return arpabet.level_of(moby, llm)


# 確定とする判定 (第 2 強勢の違いとゆれまで。4.1)
CONFIRM_LEVELS = ("一致", "一部一致", "第2強勢のみ違う", "ゆれのみ違う")


def llm_arpa(w, prons):
    """LLM の読みのリストを {ARPAbet: 元の読み} にする (変換できない読みは除く。同じものは最初の読み)。"""
    result = {}
    for p in prons:
        if p != UNKNOWN and (a := arpabet.from_ipa(p, w)[0]):
            result.setdefault(a, p)
    return result


def load_llm(name):
    """gen の記録を読み、{綴り: ARPAbet の読みの集合 (不明・失敗は None)} を返す。"""
    result = {}
    for letter in parse_letters(None):
        for w, rec in load_done(os.path.join(PRON_WORK, name, "gen", f"{letter}.jsonl")).items():
            prons = rec.get("prons")
            if not prons or prons == [UNKNOWN]:
                result[w] = None
            else:
                result[w] = set(llm_arpa(w, prons))
    return result


def read_moby_ipa():
    """ipa.tsv の行を (綴り, 品詞, IPA, ARPAbet) で返す。"""
    with open(MOBY_IPA, encoding="utf-8") as f:
        next(f)
        for line in f:
            w, _, _, pos, ipa, _, _, a = line.rstrip("\n").split("\t")
            yield w, pos, ipa, a


def compare_main(args):
    moby = {}
    for w, pos, _, a in read_moby_ipa():
        if a:
            moby.setdefault(w, {})[a] = moby.get(w, {}).get(a) or pos
    names = args.names
    llms = {name: load_llm(name) for name in names}
    counts = {name: {} for name in names}
    with open(COMPARE, "w", encoding="utf-8") as out:
        out.write("\t".join(["綴り", "見出し語", "Moby"] + names + [f"{n}判定" for n in names]) + "\n")
        for w, key in all_spellings():
            m = set(moby.get(w, {}))
            row = [w, key, " ; ".join(f"{pos}:{p}" if pos else p for p, pos in moby.get(w, {}).items())]
            verdicts = []
            for name in names:
                llm = llms[name].get(w)
                v = judge(m, llm)
                counts[name][v] = counts[name].get(v, 0) + 1
                row.append(" ; ".join(sorted(llm)) if llm else "")
                verdicts.append(v)
            out.write("\t".join(row + verdicts) + "\n")
    order = ["一致", "一部一致", *arpabet.LEVELS[1:], "不一致", "表記外", "LLMなし", "Mobyなし"]
    for name in names:
        c = counts[name]
        print(f"{name}: " + ", ".join(f"{k} {c.get(k, 0)}" for k in order), file=sys.stderr)
    print(f"→ {os.path.relpath(COMPARE, ROOT)}", file=sys.stderr)


REVIEW_MOBY = os.path.join(PRON_WORK, "review-moby.tsv")


def load_raw(name):
    """gen の記録を {綴り: 元の発音のリスト} で返す (揃えない)。"""
    result = {}
    for letter in parse_letters(None):
        for w, rec in load_done(os.path.join(PRON_WORK, name, "gen", f"{letter}.jsonl")).items():
            result[w] = rec.get("prons") or []
    return result


# 語義の先頭の《略》は、その語義が略語であることを示す (語義の途中の「(《略》Apr.)」は略し方の注記)
ABBREV_SENSE = re.compile(r"\s*(《[^》]*》)*?《略》")
# 「…の化学記号」だけの語義 (Fe、Co など)。すべての語義がこれなら略語と同じく発音を付けない
SYMBOL_SENSE = re.compile(r"\s*(《[^》]*》)*\s*[A-Za-z]+\s*(\([^)]*\))?\s*の化学記号(\[[^]]*\])?\s*$")
# 語義に《略》のない略記。発音を付けない
ABBREV_SPELLINGS = {"C.inC.", "embryol.", "Hung.", "lb.", "p.j.s"}
# 単独では発音しない縮約形 ('tis・'twas など語として読むものは含めない)
CLITICS = {"'em", "'ll", "'m", "'re", "'s", "'t", "'ve"}
ABBREV_FULL = {"全部", "化学記号", "略記", "縮約", "発音なし"}


def abbrev_status():
    """src/ の語義の先頭の《略》から、綴りごとに "全部" (すべての語義が略語) か "一部" を返す。
    同じ綴りが複数の行にあるときは、すべての行の語義を合わせて数える。
    すべての語義が化学記号の綴りは "化学記号"、ABBREV_SPELLINGS は "略記"、CLITICS は "縮約" (いずれも略語として扱う)。"""
    counts = {}
    for letter in parse_letters(None):
        for _, key, value in read_src(letter):
            if " " in key:
                continue
            senses = value.split(" / ")
            n = sum(bool(ABBREV_SENSE.match(x)) for x in senses)
            m = sum(bool(SYMBOL_SENSE.match(x)) for x in senses)
            for w in key.split(","):
                w = w.strip()
                if w:
                    c = counts.setdefault(w, [0, 0, 0])
                    c[0] += n
                    c[1] += m
                    c[2] += len(senses)
    result = {w: ("全部" if n == total else "一部") for w, (n, _, total) in counts.items() if n}
    result |= {w: "化学記号" for w, (n, m, total) in counts.items() if m == total}
    result |= {w: "略記" for w in ABBREV_SPELLINGS}
    result |= {w: "縮約" for w in CLITICS}
    return result


def load_compare():
    with open(COMPARE, encoding="utf-8") as f:
        head = next(f).rstrip("\n").split("\t")
        return [dict(zip(head, line.rstrip("\n").split("\t"))) for line in f]


def load_moby_raw():
    """ipa.tsv を {綴り: ["品詞:IPA" または "IPA"]} で返す (揃えない)。"""
    result = {}
    for w, pos, ipa, _ in read_moby_ipa():
        if ipa:
            result.setdefault(w, []).append(f"{pos}:{ipa}" if pos else ipa)
    return result


def moby_norm():
    """{綴り: norm_pron で揃えた Moby の IPA の集合} (組み立てに使う)。"""
    result = {}
    for w, _, ipa, _ in read_moby_ipa():
        if ipa and (n := norm_pron(ipa)):
            result.setdefault(w, set()).add(n)
    return result


def load_moby_arpa():
    """ipa.tsv を {綴り: {"品詞:IPA" または "IPA": "品詞:ARPAbet" または "ARPAbet"}} で返す
    (ARPAbet に変換できない読みは除く)。load_moby_raw の読みを ARPAbet に引くのに使う。"""
    result = {}
    for w, pos, ipa, a in read_moby_ipa():
        if ipa and a:
            result.setdefault(w, {})[f"{pos}:{ipa}" if pos else ipa] = f"{pos}:{a}" if pos else a
    return result


def pron_set(cell):
    """compare.tsv の欄 (「品詞:発音 ; …」) を揃えた発音の集合にする。"""
    return {x.split(":", 1)[-1] for x in cell.split(" ; ")} if cell else set()


def review_main(args):
    names = ["qwen", "gemma"]
    rows = load_compare()
    moby_raw = load_moby_raw()
    raws = {name: load_raw(name) for name in names}
    level = level_words()
    abbrev = abbrev_status()
    out_rows = []
    for r in rows:
        if abbrev.get(r["綴り"]) in ABBREV_FULL or any(r[f"{n}判定"] != "不一致" for n in names):
            continue
        agreed = set(r[names[0]].split(" ; ")) & set(r[names[1]].split(" ; "))
        if not agreed:
            continue
        w = r["綴り"]
        out_rows.append([("○" if w in level else ""), w, r["見出し語"], " ; ".join(moby_raw.get(w, [])),
                         " ; ".join(sorted(agreed))] + [" ; ".join(raws[n].get(w, [])) for n in names])
    out_rows.sort(key=lambda x: (x[0] != "○", x[1].lower()))
    with open(REVIEW_MOBY, "w", encoding="utf-8") as out:
        out.write("\t".join(["重要語", "綴り", "見出し語", "Moby", "一致した読み"] + names) + "\n")
        for row in out_rows:
            out.write("\t".join(row) + "\n")
    n_level = sum(row[0] == "○" for row in out_rows)
    print(f"Moby の誤りの候補 {len(out_rows)} (重要語 {n_level}) → {os.path.relpath(REVIEW_MOBY, ROOT)}",
          file=sys.stderr)


SETTLE = os.path.join(PRON_WORK, "settle.tsv")
REVIEW_EXTRA = os.path.join(PRON_WORK, "review-extra.tsv")
PENDING = os.path.join(PRON_WORK, "pending.tsv")
JUDGE = os.path.join(PRON_WORK, "judge.tsv")
JUDGE_SOURCES = ["Moby または組み立て", "qwen", "gemma"]
JUDGE_REVIEW = os.path.join(PRON_WORK, "judge-review.tsv")


def load_judge():
    """judge.tsv (綴り、候補 1・2・3、判定) を {綴り: (候補のリスト, 判定)} で返す。
    候補 1 は Moby (なければ組み立てた読み)、2・3 は各モデルの読み。判定は 1・2・3・None。"""
    if not os.path.exists(JUDGE):
        return {}
    with open(JUDGE, encoding="utf-8") as f:
        next(f)
        return {(c := line.rstrip("\n").split("\t"))[0]: (c[1:4], c[4]) for line in f}


def load_judge_review():
    """judge-review.tsv (綴り、判定、理由) を {綴り: 判定} で返す。judge.tsv で欄が選ばれなかった綴りを
    見直したもの。判定は 1・2・3・None、または略記 (語義に《略》のない略記。略語として扱う)、
    発音なし (決まった読みがないもの。zzz・cos。略語と同じく発音を付けない)。"""
    if not os.path.exists(JUDGE_REVIEW):
        return {}
    with open(JUDGE_REVIEW, encoding="utf-8") as f:
        next(f)
        return {(c := line.rstrip("\n").split("\t"))[0]: c[1] for line in f}


REJUDGE_REVIEW = os.path.join(PRON_WORK, "rejudge-review.tsv")
REJUDGE_JUDGE = os.path.join(PRON_WORK, "rejudge-judge.tsv")
REJUDGE_NAMES = ["qwen", "gemma"]


def load_rejudge_logs():
    """各モデルの rejudge.jsonl を {(見出し語, 綴り): {モデル: 記録}} で返す (失敗した記録は除き、後のものを使う)。"""
    result = {}
    for name in REJUDGE_NAMES:
        path = os.path.join(PRON_WORK, name, "rejudge.jsonl")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if "error" not in r:
                    result.setdefault((r["key"], r["word"]), {})[name] = r
    return result


def load_rejudge():
    """再判定の結果を ({(見出し語, 綴り): (区分ごとの読み, 根拠)}, 見直す行, 使わなかった数) で返す。
    2 つのモデルの判定で区分ごとの読みが同じなら採る (根拠「一致」)。そろって None なら未定のまま。
    ほかは見直す行 (見出し語, 綴り, 候補, 各モデルの判定と理由, rejudge-judge.tsv の判定) にする。
    rejudge-judge.tsv (見出し語、綴り、判定、理由) があれば、その判定で置き換える (根拠「見直し」、None は未定のまま)。
    判定の番号は記録の候補の順。2 つのモデルの候補が食い違う綴りと、判定が合わない行は使わない。"""
    logs = load_rejudge_logs()
    decided, review = {}, []
    skip = {"候補が食い違う": 0, "判定が合わない": 0}
    judged = {}
    if os.path.exists(REJUDGE_JUDGE):
        with open(REJUDGE_JUDGE, encoding="utf-8") as f:
            next(f)
            for line in f:
                key, w, spec, *_ = line.rstrip("\n").split("\t")
                judged[(key, w)] = spec
    for kw, recs in logs.items():
        if len(recs) < len(REJUDGE_NAMES):
            continue
        rs = [recs[n] for n in REJUDGE_NAMES]
        cands, n = rs[0]["cands"], rs[0]["n"]
        if any(r["cands"] != cands or r["n"] != n for r in rs):
            skip["候補が食い違う"] += 1
            continue
        specs = [r["spec"] for r in rs]
        assigned = [None if x == "None" else apply_senses_judge(x, cands, n) for x in specs]
        agreed = assigned[0] is not None and all(a == assigned[0] for a in assigned)
        if not agreed and any(x != "None" for x in specs):
            sources = [", ".join(x) for x in rs[0]["sources"]]
            review.append([*kw, " ".join(f"{i}) {c} ({s})" for i, (c, s) in enumerate(zip(cands, sources), 1))]
                          + [x for r in rs for x in (r["spec"], r.get("reason", ""))] + [judged.get(kw, "")])
        if kw in judged:
            if judged[kw] == "None":
                continue
            if (a := apply_senses_judge(judged[kw], cands, n)) is None:
                skip["判定が合わない"] += 1
            else:
                decided[kw] = (a, "見直し")
                continue
        if agreed:
            decided[kw] = (assigned[0], "一致")
    return decided, review, skip


def to_arpa_items(w, items, moby_arpa):
    """読みのリスト (Moby の「品詞:IPA」、組み立てた読み、LLM の読み) を [(読み, ARPAbet)] にする。
    Moby の読みは ipa.tsv の ARPAbet を使い (品詞は残す)、ほかは IPA から変換する。変換できない読みは除く。"""
    pairs = []
    plain = {k.partition(":")[2] or k: v.partition(":")[2] or v for k, v in moby_arpa.get(w, {}).items()}
    for x in items:
        if x in moby_arpa.get(w, {}):
            pairs.append((x, moby_arpa[w][x]))
        elif x in plain:
            pairs.append((x, plain[x]))
        elif (a := arpabet.from_ipa(x, w)[0]):
            pairs.append((x, a))
    return pairs


def settle_main(args):
    """綴りごとに扱いを決める。
    略語: すべての語義の先頭に《略》がある。発音を付けない (一部の語義だけなら、理由に書き、
      略語でない語義にだけ発音を付ける)。
    確定: Moby の読み (ARPAbet に変換できるもの) をすべて、2 つのモデルが第 2 強勢の違いとゆれまでで
      挙げている (CONFIRM_LEVELS。Moby の読みを採る)。
      2 つのモデルがそろって Moby にない読みを挙げていれば、捨てずに review-extra.tsv に書く
      (同綴異音語のもう一方の読みや、地域差・揺れ)。
    確定(判定): judge.tsv で候補の欄が選ばれた綴り (選ばれた欄の読みを採る)。未定の綴りのほか、
      LLM の欄 (2・3) を選んだ綴りと、組み立てた読みが裏付けられた綴りにも使う (判断を優先する)。
      judge-review.tsv があれば、その判定で置き換える (略記は略語とする)。
      候補が今の Moby・組み立て・モデルの読みと食い違う行と、空の欄を選んだ行は使わない。
    確定(再判定): 略語でない綴りのうち、再判定 (rejudge) で読みが決まったもの (load_rejudge)。
      読みは区分に割り当てた読み (現れた順)。区分への割り当ては senses が使う。
      決まらなかった綴りは rejudge-review.tsv に書く。
    未定: ほか。理由として 2 つのモデルの判定を残す。
    読みは元の表記 (判断の記録との照合に使う) と ARPAbet の 2 つの欄に、同じ順で書く。"""
    names = ["qwen", "gemma"]
    rows = load_compare()
    moby_raw = load_moby_raw()
    moby_arpa = load_moby_arpa()
    raws = {name: load_raw(name) for name in names}
    level = level_words()
    abbrev = abbrev_status()
    derived = derive_missing(rows, abbrev)
    judged = load_judge()
    for w, k in load_judge_review().items():
        if w in judged:
            judged[w] = (judged[w][0], k)
        if k in ("略記", "発音なし"):
            abbrev[w] = k
    judge_skip = {"候補が食い違う": 0, "空の欄": 0, "変換できない": 0}
    rejudged, rejudge_review, rejudge_skip = load_rejudge()
    stats = {}
    out_rows, extra_rows, pending_rows = [], [], []
    for r in rows:
        w = r["綴り"]
        ms = pron_set(r["Moby"])
        llms = [llm_arpa(w, raws[n].get(w, [])) for n in names]
        sets = [set(x) for x in llms]
        extra = []
        built = ""
        reading = arpa_reading = ""
        checked = {}
        if (d := derived.get(w)):
            name, srcs, ds, conflicts = d
            built = f"{name}: {' ; '.join(srcs)}: {' ; '.join(sorted(ds))}"
            if not conflicts:
                checked = check_derived(name, ds, llms, w)
        # 判断の記録 (judge.tsv)。候補が今のものと同じ行だけ使う
        jres, jskip = None, None
        if (j := judged.get(w)) and j[1] in ("1", "2", "3"):
            cands, k = j
            first = " ; ".join(moby_raw.get(w, [])) or (" ; ".join(sorted(d[2])) if d else "")
            if cands != [first] + [" ; ".join(raws[n].get(w, [])) for n in names]:
                jskip = "候補が食い違う"
            elif not cands[int(k) - 1]:
                jskip = "空の欄"
            elif not (pairs := to_arpa_items(w, cands[int(k) - 1].split(" ; "), moby_arpa)):
                jskip = "変換できない"
            else:
                jres = (f"{k} ({JUDGE_SOURCES[int(k) - 1]}): {cands[int(k) - 1]}",
                        " ; ".join(x for x, _ in pairs), " ; ".join(a for _, a in pairs))
        if abbrev.get(w) in ABBREV_FULL:
            state, reason = "略語", ("" if abbrev[w] == "全部" else abbrev[w])
        elif jres and (j[1] != "1" or checked):
            # 判断で LLM の欄を選んだもの (Moby より読みが多いなど) と、組み立てと重なるものは判断を優先する
            state, (reason, reading, arpa_reading) = "確定(判定)", jres
        elif checked or (ms and all(r[f"{n}判定"] in CONFIRM_LEVELS for n in names)):
            if checked:
                state = "確定(組み立て)"
                # 表記の順に並べる (senses-judge.tsv の読みと照合するため、以前と同じ順にする)
                order = sorted(checked, key=checked.get)
                reading = reason = " ; ".join(checked[a] for a in order)
                arpa_reading = " ; ".join(order)
            else:
                state, reason = "確定", ""
                items = [(x, moby_arpa[w][x]) for x in moby_raw.get(w, []) if x in moby_arpa.get(w, {})]
                reading = " ; ".join(x for x, _ in items)
                arpa_reading = " ; ".join(a for _, a in items)
            # 強勢と弱母音の違いだけのものは同じ読みとみなし、追加の読みにしない。
            # ゆれは HH W と W、AY・AW の後の ER と R だけを揃える (nudist の Y UW と UW などは追加の読みとして判断に回す)
            base = set(checked) or ms
            wk = lambda p: arpabet.key(arpabet.merge_r_hw(p), 5, merge=False)  # noqa: E731
            known = {wk(p) for p in base}
            agreed = ({wk(p) for p in sets[0] - base} & {wk(p) for p in sets[1] - base}) - known
            if agreed:
                for n, s in zip(names, sets):
                    extra.append(" ; ".join(raw for raw in raws[n].get(w, [])
                                            if (a := arpabet.from_ipa(raw, w)[0]) and wk(a) in agreed))
        else:
            state, reason = "未定", " / ".join(r[f"{n}判定"] for n in names)
            if d:
                reason += f" / 組み立て: {'食い違い ' + ' ; '.join(d[3]) if d[3] else '裏付けなし'}"
            if jres:
                state, (reason, reading, arpa_reading) = "確定(判定)", jres
            elif jskip:
                judge_skip[jskip] += 1
        if state != "略語" and (rj := rejudged.get((r["見出し語"], w))):
            items = list(dict.fromkeys(rj[0]))
            if (pairs := to_arpa_items(w, items, moby_arpa)) and len(pairs) == len(items):
                state = "確定(再判定)"
                reading = " ; ".join(items)
                arpa_reading = " ; ".join(a for _, a in pairs)
                reason = f"再判定 ({rj[1]}): {reading}"
            else:
                rejudge_skip["変換できない"] = rejudge_skip.get("変換できない", 0) + 1
        if abbrev.get(w) == "一部":
            # 略語の語義には発音を付けず、ほかの語義にだけ付ける
            reason = " / ".join(x for x in [reason, "一部の語義が略語"] if x)
        stats[state] = stats.get(state, 0) + 1
        moby = " ; ".join(moby_raw.get(w, []))
        out_rows.append([w, r["見出し語"], state, reason, moby, built, reading, arpa_reading])
        if state == "未定":
            pending_rows.append([("○" if w in level else ""), w, r["見出し語"], reason, moby, built]
                                + [" ; ".join(raws[n].get(w, [])) for n in names])
        if extra:
            extra_rows.append([("○" if w in level else ""), w, r["見出し語"], moby] + extra)
    with open(SETTLE, "w", encoding="utf-8") as out:
        out.write("\t".join(["綴り", "見出し語", "扱い", "理由", "Moby", "組み立て", "読み", "ARPAbet"]) + "\n")
        for row in out_rows:
            out.write("\t".join(row) + "\n")
    extra_rows.sort(key=lambda x: (x[0] != "○", x[1].lower()))
    with open(REVIEW_EXTRA, "w", encoding="utf-8") as out:
        out.write("\t".join(["重要語", "綴り", "見出し語", "Moby"] + [f"{n}の追加の読み" for n in names]) + "\n")
        for row in extra_rows:
            out.write("\t".join(row) + "\n")
    total = len(out_rows)
    print(", ".join(f"{k} {v} ({v / total:.1%})" for k, v in stats.items()), f"/ 全 {total}", file=sys.stderr)
    print(f"→ {os.path.relpath(SETTLE, ROOT)}", file=sys.stderr)
    if judged:
        print(f"判定 {os.path.relpath(JUDGE, ROOT)} {len(judged)} 綴り、使わなかった行: "
              + ", ".join(f"{k} {v}" for k, v in judge_skip.items()), file=sys.stderr)
    review_keys = {row[0] for row in rejudge_review}
    listings = {key: " | ".join(f"{i}:{section_pos(x) or '-'}:{SECTION_TAGS.sub('', x, 1)[:30]}"
                                for i, x in enumerate(value.split(" / "), 1))
                for letter in parse_letters(None) for _, key, value in read_src(letter) if key in review_keys}
    with open(REJUDGE_REVIEW, "w", encoding="utf-8") as out:
        out.write("\t".join(["見出し語", "綴り", "候補"]
                            + [f"{n}{x}" for n in REJUDGE_NAMES for x in ("判定", "理由")] + ["見直し", "区分"]) + "\n")
        for row in rejudge_review:
            out.write("\t".join(row + [listings.get(row[0], "")]) + "\n")
    print(f"再判定で決まった綴り {len(rejudged)}、見直す綴り {len(rejudge_review)} "
          f"(未判断 {sum(not row[-1] for row in rejudge_review)}) → "
          f"{os.path.relpath(REJUDGE_REVIEW, ROOT)}、使わなかった記録: "
          + ", ".join(f"{k} {v}" for k, v in rejudge_skip.items()), file=sys.stderr)
    n_level = sum(row[0] == "○" for row in extra_rows)
    with open(PENDING, "w", encoding="utf-8") as out:
        out.write("\t".join(["重要語", "綴り", "見出し語", "理由", "Moby", "組み立て"] + names) + "\n")
        for row in pending_rows:
            out.write("\t".join(row) + "\n")
    print(f"未定 {len(pending_rows)} (重要語 {sum(row[0] == '○' for row in pending_rows)}) と候補 → "
          f"{os.path.relpath(PENDING, ROOT)}", file=sys.stderr)
    print(f"2 つのモデルがそろって挙げた Moby にない読み {len(extra_rows)} (重要語 {n_level}) → "
          f"{os.path.relpath(REVIEW_EXTRA, ROOT)}", file=sys.stderr)


# ---- senses: 確定した読みを src/ の区分に割り当てる ----

SENSES = os.path.join(PRON_WORK, "senses.tsv")
SENSES_REVIEW = os.path.join(PRON_WORK, "senses-review.tsv")
EXTRA_JUDGE = os.path.join(PRON_WORK, "extra-judge.tsv")
SENSES_JUDGE = os.path.join(PRON_WORK, "senses-judge.tsv")
SENSES_CANDS = os.path.join(PRON_WORK, "senses-cands.tsv")
CONFIRMED = ("確定", "確定(組み立て)", "確定(判定)", "確定(再判定)")
# src/ の品詞のタグ → Moby の品詞の略号
POS_TO_MOBY = {"名": "n", "C": "n", "U": "n", "固": "n", "他": "v", "自": "v", "動": "v",
               "形": "aj", "副": "av", "間": "inj", "前": "prp"}
SECTION_TAGS = re.compile(r"\s*((?:《[^》]*》)*)")


def section_pos(sense):
    """区分の先頭のタグから品詞のタグ (最初に現れたもの) を返す。なければ空。"""
    for tag in re.findall(r"《([^》]*)》", SECTION_TAGS.match(sense)[1]):
        if tag in POS_TO_MOBY or tag in ("代", "助", "接", "縮", "冠", "接尾"):
            return tag
    return ""


def parse_ranges(spec):
    """"1-3,7" を {1, 2, 3, 7} にする。"""
    result = set()
    for part in filter(None, spec.split(",")):
        a, _, b = part.partition("-")
        result |= set(range(int(a), int(b or a) + 1))
    return result


def load_extra_judge():
    """extra-judge.tsv を {綴り: (判定, 読み, 区分の集合)} で返す (判定が「なし」の行は除く)。
    読みは review-extra.tsv の、選んだ欄 (2: qwen、3: gemma) の追加の読み。"""
    result = {}
    if not os.path.exists(EXTRA_JUDGE):
        return result
    with open(REVIEW_EXTRA, encoding="utf-8") as f:
        next(f)
        alts = {r[1]: r[4:6] for r in (line.rstrip("\n").split("\t") for line in f)}
    with open(EXTRA_JUDGE, encoding="utf-8") as f:
        next(f)
        for line in f:
            w, kind, col, ranges, *_ = line.rstrip("\n").split("\t")
            if kind != "なし":
                result[w] = (kind, alts[w][int(col) - 2], frozenset(parse_ranges(ranges)))
    return result


def load_senses_judge():
    """senses-judge.tsv を {見出し語: (判断したときの読み, 判定)} で返す。"""
    result = {}
    if not os.path.exists(SENSES_JUDGE):
        return result
    with open(SENSES_JUDGE, encoding="utf-8") as f:
        next(f)
        for line in f:
            key, rd, spec, *_ = line.rstrip("\n").split("\t")
            result[key] = (rd, spec)
    return result


def apply_senses_judge(spec, parts, n):
    """判定 ("2" や "1:1-3 2:4-8") を区分ごとの読みのリストにする。合わなければ None。
    番号は読み (「 ; 」区切り) の順。品詞の接頭辞 (n: など) は外す。"""
    ipas = [x.partition(":")[2] if ":" in x else x for x in parts]
    assigned = [None] * n
    for tok in spec.split():
        k, sep, ranges = tok.partition(":")
        if not k.isdigit() or not 1 <= int(k) <= len(ipas):
            return None
        idx = parse_ranges(ranges) if sep else set(range(1, n + 1))
        if not idx or max(idx) > n or any(assigned[i - 1] for i in idx):
            return None
        for i in idx:
            assigned[i - 1] = ipas[int(k) - 1]
    return assigned if all(assigned) else None


def reading_key(rd, amap):
    """読みを、強勢と弱母音の違いを除いて比べるための形にする。amap は {元の読み: ARPAbet}。
    以前の norm_pron の weak と同じ考え方: 第 1 強勢のある読みは、ほかの母音を AH にする (AY・AW・ER は残す)。
    第 1 強勢の母音と、強勢のない読みの母音は、IH・IY・AH だけを揃える。ゆれは HH W と W、AY・AW の後の
    ER と R だけを揃える (以前の norm_pron と同じ。toffee と toffy は別)。"""
    def weak(a):
        a = arpabet.merge_r_hw(a)
        toks = a.split()
        has1 = any(t.endswith("1") for t in toks)
        seen1 = False
        out = []
        for t in toks:
            base, st = (t[:-1], t[-1]) if t[-1:].isdigit() else (t, None)
            if st is not None:
                # 第 1 強勢が複数あれば、最初のものだけを第 1 強勢とみなす
                primary = not has1 or (st == "1" and not seen1)
                seen1 = seen1 or st == "1"
                if primary:
                    base = "AH" if base in ("IH", "IY") else base
                elif base not in ("AY", "AW", "ER"):
                    base = "AH"
            out.append(base)
        return " ".join(out)
    result = set()
    for x in rd.split(" ; "):
        pos, sep, ipa = x.rpartition(":")
        a = amap.get(ipa)
        result.add((pos, weak(a) if a else ipa))
    return frozenset(result)


def arpa_map(w, rd, arpa_rd):
    """settle.tsv の読みと ARPAbet の欄 (同じ順) を {元の読み: ARPAbet} にする (品詞は外す)。"""
    strip = lambda x: x.partition(":")[2] if re.match(r"[a-z]+:", x) else x  # noqa: E731
    return {strip(x): strip(a) for x, a in zip(rd.split(" ; "), arpa_rd.split(" ; ")) if a}


def senses_main(args):
    """確定した綴りの読みを、src/ の行の区分に割り当てる。
    読みが 1 つ: 区分 1 に入れる。
    Moby の品詞付きの読み (n:… v:…): 区分の品詞のタグで選ぶ (品詞のない読みは、対応しない区分に使う)。
    extra-judge.tsv の追加: 指定した区分に追加の読みを入れる。置換: 確定した読みの代わりに使う。
    読みが変わる区分の先頭に入れる (#83)。
    見出し語の綴りで読みが違えば、綴りごとに割り当てて綴りの欄に綴りを書く (判断の見出し語は「見出し語 綴り」)。
    割り当てられないもの (品詞のない読みが複数、対応しない品詞、未定の綴りを含む、判断で候補なし) は
    senses-review.tsv に書く。"""
    extra = load_extra_judge()
    judges = load_senses_judge()
    # 再判定で決まった区分ごとの読み。見出し語と「見出し語 綴り」で引き、読みが今のものと同じときに使う
    rejudges = {}
    for (key, w), (a, _) in load_rejudge()[0].items():
        for jkey in (key, f"{key} {w}"):
            rejudges.setdefault(jkey, []).append((" ; ".join(dict.fromkeys(a)), a))
    moby_raw = load_moby_raw()
    raws = {name: load_raw(name) for name in ("qwen", "gemma")}
    levels = level_words()
    cands = []
    settled = {}
    with open(SETTLE, encoding="utf-8") as f:
        head = next(f).rstrip("\n").split("\t")
        for line in f:
            r = dict(zip(head, line.rstrip("\n").split("\t")))
            settled[r["綴り"]] = r
    out_rows, review_rows = [], []
    stats = {}

    def count(k):
        stats[k] = stats.get(k, 0) + 1

    def assign(jkey, rd, adds, senses, tags):
        """読み rd を区分に割り当て、(区分ごとの読み, 根拠) を返す。
        割り当てられなければ (None, 理由)。jkey は判断 (senses-judge.tsv) の見出し語。"""
        parts = rd.split(" ; ")
        by_pos = {}
        plain = []
        for x in parts:
            pos, sep, ipa = x.partition(":")
            if sep:
                by_pos[pos] = ipa
            else:
                plain.append(x)
        for rrd, a in rejudges.get(jkey, []):
            if rrd == rd and len(a) == len(senses) and not adds:
                return a, "再判定"
        judged = judges.get(jkey)
        if judged and judged[0] != rd:
            count("判断の読みが古い")
            judged = None
        if judged and judged[1] == "None":
            return None, "判断で候補なし"
        if judged:
            assigned = apply_senses_judge(judged[1], parts, len(senses))
            if assigned is None:
                count("判断が区分に合わない")
                judged = None
        if judged:
            kind = "判断"
        elif by_pos:
            # Moby の品詞に対応しない区分 (record の《形》など) は前の区分の読みを使う。
            # 先頭の区分が対応しなければ、最初に対応した区分の読みを使う
            assigned = [by_pos.get(POS_TO_MOBY.get(t)) for t in tags]
            if all(a is None for a in assigned):
                return None, "品詞が対応しない"
            first = next(a for a in assigned if a)
            for i, a in enumerate(assigned):
                if a is None:
                    assigned[i] = assigned[i - 1] if i else first
            kind = "品詞"
        elif len(set(plain)) > 1:
            return None, "読みが複数"
        else:
            assigned = [plain[0]] * len(senses)
            kind = "単一"
        if adds:
            alt, ranges = adds
            if max(ranges) > len(senses) or " ; " in alt:
                return None, "追加の区分が合わない"
            assigned = [alt if i in ranges else a for i, a in enumerate(assigned, 1)]
            kind = "追加"
        return assigned, kind

    for letter in parse_letters(None):
        for _, key, value in read_src(letter):
            if " " in key:
                continue
            words = [w.strip() for w in key.split(",") if w.strip()]
            rs = [settled[w] for w in words if w in settled]
            states = {r["扱い"] for r in rs}
            if not rs or states == {"略語"}:
                continue
            senses = value.split(" / ")
            tags = [section_pos(x) for x in senses]
            listing = " / ".join(f"{i}:{t or '-'}" for i, t in enumerate(tags, 1))
            if "未定" in states:
                count("未定を含む")
                review_rows.append([key, "未定を含む", listing, ""])
                continue
            # 綴りごとの読み。extra-judge の置換・追加を反映する
            readings, amaps = {}, {}
            for r in rs:
                if r["扱い"] not in CONFIRMED:
                    continue
                w, rd = r["綴り"], r["読み"]
                amap = arpa_map(w, rd, r["ARPAbet"])
                adds = None
                if (e := extra.get(w)):
                    kind, alt, ranges = e
                    if (a := arpabet.from_ipa(alt, w)[0]):
                        amap[alt] = a
                    if kind == "置換":
                        rd = alt
                    else:
                        adds = (alt, ranges)
                readings[w] = (rd, adds)
                amaps[w] = amap
            # 表記・弱母音の違いだけなら同じ読みとみなし、最初の綴りの読みを使う (綴りの欄は空)。
            # 綴りで読みが違えば、綴りごとに割り当てる (綴りの欄に綴りを書く。【】の書き方は決めない)
            if len({(reading_key(rd, amaps[w]), a) for w, (rd, a) in readings.items()}) > 1:
                items = [(w, f"{key} {w}", rd, adds) for w, (rd, adds) in readings.items()]
            else:
                w0, (rd, adds) = next(iter(readings.items()))
                items = [("", key, rd, adds)]
            results = []
            for w, jkey, rd, adds in items:
                r = assign(jkey, rd, adds, senses, tags)
                if r[0] is None:
                    review_rows.append([jkey, r[1], listing, rd])
                    if r[1] in ("読みが複数", "品詞が対応しない"):
                        cands.append((jkey, r[1], rd, senses, tags))
                    break
                results.append((w, *r))
            else:
                for w, assigned, kind in results:
                    amap = amaps[w or w0]
                    prev = None
                    n_marks = 0
                    for i, (t, a) in enumerate(zip(tags, assigned), 1):
                        if a != prev:
                            out_rows.append([key, str(i), t, w, a, kind, amap.get(a, "")])
                            if a not in amap:
                                count("ARPAbet なし")
                            n_marks += 1
                        prev = a
                    if not w:
                        count(kind if n_marks > 1 or kind == "単一" else f"{kind} (読みは 1 つ)")
                if len(items) > 1:
                    count("綴りごと")
                continue
            count(r[1] + (" (綴りごと)" if len(items) > 1 else ""))
    with open(SENSES, "w", encoding="utf-8") as out:
        out.write("\t".join(["見出し語", "区分番号", "品詞", "綴り", "発音", "根拠", "ARPAbet"]) + "\n")
        for row in out_rows:
            out.write("\t".join(row) + "\n")
    with open(SENSES_REVIEW, "w", encoding="utf-8") as out:
        out.write("\t".join(["見出し語", "理由", "区分の品詞", "読み"]) + "\n")
        for row in review_rows:
            out.write("\t".join(row) + "\n")
    # 判断用の一覧: 品詞が 2 種類以上の見出し語、重要語を先にする
    def order(c):
        key, _, _, _, tags = c
        multi = len({POS_TO_MOBY.get(t, t) for t in tags if t}) > 1
        level = any(w.strip() in levels for w in key.split(" ")[0].split(","))
        return (not multi, not level)
    cands.sort(key=order)
    with open(SENSES_CANDS, "w", encoding="utf-8") as out:
        out.write("\t".join(["見出し語", "理由", "読み", "Moby", "qwen", "gemma", "区分"]) + "\n")
        for key, why, rd, senses, tags in cands:
            w = key.split(" ")[1] if " " in key else \
                next(w.strip() for w in key.split(",") if w.strip() in settled)
            nums = " ".join(f"{i}) {x}" for i, x in enumerate(rd.split(" ; "), 1))
            secs = " | ".join(f"{i}:{t or '-'}:{SECTION_TAGS.sub('', x, 1)[:30]}"
                              for i, (t, x) in enumerate(zip(tags, senses), 1))
            out.write("\t".join([key, why, nums, " ; ".join(moby_raw.get(w, [])),
                                  " ; ".join(raws["qwen"].get(w, [])),
                                  " ; ".join(raws["gemma"].get(w, [])), secs]) + "\n")
    print(", ".join(f"{k} {v}" for k, v in stats.items()), file=sys.stderr)
    print(f"判断用の一覧 {len(cands)} → {os.path.relpath(SENSES_CANDS, ROOT)}", file=sys.stderr)
    print(f"区分への割り当て {len(out_rows)} → {os.path.relpath(SENSES, ROOT)}", file=sys.stderr)
    print(f"割り当てられない見出し語 {len(review_rows)} → {os.path.relpath(SENSES_REVIEW, ROOT)}", file=sys.stderr)


# ---- rejudge: 未定の綴りの読みを、候補から選んで区分に割り当てるようローカル LLM に聞く ----

REJUDGE_MAX_TOKENS = 16384
REJUDGE_LINE = re.compile(r"^\W*判定\W*[:：]\s*(.+?)\s*$")
REASON_LINE = re.compile(r"^\W*理由\W*[:：]\s*(.+?)\s*$")


def rejudge_pool(w, built, moby_raw, raws):
    """綴り w の読みの候補を [(読み, [出どころ...])] で返す。norm_pron で同じになるものはまとめ、
    最初に現れた表記を使う。揃えられない表記の読みは除く。built は settle.tsv の組み立ての欄。"""
    items = []
    for x in moby_raw.get(w, []):
        pos, sep, ipa = x.partition(":")
        items.append((ipa, f"Moby {pos}") if sep else (x, "Moby"))
    if built:
        items += [(ipa, "組み立て") for ipa in built.rsplit(": ", 1)[1].split(" ; ")]
    for name, raw in raws.items():
        items += [(ipa, name) for ipa in raw.get(w, [])]
    out, seen = [], {}
    for ipa, src in items:
        k = norm_pron(ipa)
        if not k:
            continue
        if k in seen:
            if src not in out[seen[k]][1]:
                out[seen[k]][1].append(src)
        else:
            seen[k] = len(out)
            out.append((ipa, [src]))
    return out


def rejudge_items():
    """再判定の対象を [(見出し語, 綴り, 区分のリスト, 候補)] で返す。対象は未定の綴りと、
    senses-judge.tsv で候補なし (None) とした見出し語の綴り。候補のない綴りは除く。"""
    settled = {}
    with open(SETTLE, encoding="utf-8") as f:
        head = next(f).rstrip("\n").split("\t")
        for line in f:
            r = dict(zip(head, line.rstrip("\n").split("\t")))
            settled[r["綴り"]] = r
    none_keys = {k.split(" ")[0] for k, (_, spec) in load_senses_judge().items() if spec == "None"}
    moby_raw = load_moby_raw()
    raws = {name: load_raw(name) for name in ("qwen", "gemma")}
    items = []
    for letter in parse_letters(None):
        for _, key, value in read_src(letter):
            if " " in key:
                continue
            for w in (x.strip() for x in key.split(",")):
                r = settled.get(w)
                if r and (r["扱い"] == "未定" or (key in none_keys and r["扱い"] != "略語")):
                    cands = rejudge_pool(w, r["組み立て"], moby_raw, raws)
                    if cands:
                        items.append((key, w, value.split(" / "), cands))
    return items


def rejudge_body(key, w, senses, cands):
    lines = ["以下が入力です。", "", f"見出し語: {key}"]
    if key != w:
        lines.append(f"判定する綴り: {w}")
    lines += ["", f"区分 ({len(senses)}):"]
    lines += [f"{i}. {x.strip()}" for i, x in enumerate(senses, 1)]
    lines += ["", "候補:"]
    lines += [f"{i}) {ipa} ({', '.join(srcs)})" for i, (ipa, srcs) in enumerate(cands, 1)]
    return "\n".join(lines) + "\n"


def parse_rejudge(text, n_cands, n_senses):
    """返答の最後の「判定:」と「理由:」の行を取り出し、(判定, 理由) かエラー文字列を返す。"""
    spec = reason = None
    for line in text.splitlines():
        line = line.replace("*", "").replace("`", "")
        if (m := REJUDGE_LINE.match(line)):
            spec = m[1]
        elif (m := REASON_LINE.match(line)):
            reason = m[1]
    if spec is None:
        return "判定の行がない"
    if spec != "None" and apply_senses_judge(spec, [str(i) for i in range(n_cands)], n_senses) is None:
        return f"判定が候補・区分に合わない: {spec}"
    return spec, reason or ""


def rejudge_main(args):
    prompt = load_prompt("rejudge")
    items = rejudge_items()
    name = args.name or DEFAULT_NAMES[args.provider]
    path = os.path.join(PRON_WORK, name, "rejudge.jsonl")
    done = {(rec["key"], rec["word"]): rec for rec in read_jsonl(path)}

    def is_done(key, w, cands):
        rec = done.get((key, w))
        return rec and "error" not in rec and rec["cands"] == [ipa for ipa, _ in cands]

    todo = [it for it in items if not is_done(it[0], it[1], it[3])]
    n_done = len(items) - len(todo)
    if args.limit is not None:
        todo = todo[:args.limit]
    print(f"対象 {len(items)} (済み {n_done})、今回 {len(todo)} → {os.path.relpath(path, ROOT)}",
          file=sys.stderr)
    if args.dry_run:
        if todo:
            print(prompt + rejudge_body(*todo[0]))
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    n_ok = n_err = 0
    t0 = time.time()
    with open(path, "a", encoding="utf-8") as out:
        for key, w, senses, cands in todo:
            rec = {"word": w, "key": key, "cands": [ipa for ipa, _ in cands],
                   "sources": [srcs for _, srcs in cands], "n": len(senses), "think": args.think}
            for _ in range(1 + args.retries):
                try:
                    # temperature は指定しない (サーバーの既定値)。--think で思考を有効にする
                    res = chat([{"role": "user", "content": prompt + rejudge_body(key, w, senses, cands)}],
                               provider=args.provider, model=args.model, host=args.host,
                               timeout=args.timeout, think=args.think, max_tokens=args.max_tokens)
                except Exception as e:
                    print(f"呼び出しの失敗で中断: {e}", file=sys.stderr)
                    sys.exit(2)
                msg = res["choices"][0]["message"]
                rec["content"] = content_of(res)
                rec["thinking"] = msg.get("reasoning_content") or msg.get("reasoning") or ""
                if res["choices"][0].get("finish_reason") == "length":
                    result = f"出力が上限 ({args.max_tokens}) で打ち切られた"
                else:
                    result = parse_rejudge(rec["content"], len(cands), len(senses))
                if not isinstance(result, str):
                    break
            rec.pop("error", None)
            if isinstance(result, str):
                rec["error"] = result
                n_err += 1
                print(f"  失敗: {key} {w}: {result}", file=sys.stderr)
            else:
                rec["spec"], rec["reason"] = result
                n_ok += 1
            rec["at"] = now()
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            print(f"{n_ok + n_err}/{len(todo)} {w}: {rec.get('spec', '失敗')} "
                  f"(失敗 {n_err}) {time.time() - t0:.0f}s", file=sys.stderr, flush=True)
    sys.exit(1 if n_err else 0)


# ---- derive: Moby にない綴りの読みを、Moby にある別の綴りや語幹から組み立てる ----

DERIVE_TEST = os.path.join(PRON_WORK, "derive-test.tsv")
VOICELESS = ("p", "t", "k", "f", "θ")
SIBILANTS = ("s", "z", "ʃ", "ʒ", "tʃ", "dʒ")
VOWEL_RE = f"[{''.join(NUCLEI)}]"


def last_sound(p):
    p = no_stress(p)
    return p[-2:] if p[-2:] in ("tʃ", "dʒ") else p[-1:]


def attach(stem, suffix, spelled=""):
    """語幹の読みに語尾の読みを付けて揃える。強勢記号のない 1 音節の語幹は、語幹に第 1 強勢を置く。
    -le で終わる語幹は、母音で始まる語尾の前で əl を l にする (fiddle → fiddling fˈɪdlɪŋ)。
    l で終わる語幹に li を付けるときは l を重ねない (capital → capitally)。"""
    if spelled.endswith("le") and stem.endswith("əl") and suffix[:1] in NUCLEI:
        stem = stem[:-2] + "l"
    if stem.endswith("l") and suffix == "li":
        suffix = suffix[1:]
    if "ˈ" not in stem:
        stem = "ˈ" + stem.replace("ˌ", "")
    return norm_pron(stem + suffix)


def ending_s(p):
    s = last_sound(p)
    return "ɪz" if s in SIBILANTS else "s" if s in VOICELESS else "z"


def ending_ed(p):
    s = last_sound(p)
    return "ɪd" if s in ("t", "d") else "t" if s in VOICELESS + ("s", "ʃ", "tʃ") else "d"


def stems(w, n, e=False, double=False, y=False):
    """語尾 n 文字を除いた語幹の綴りの候補。e: e の脱落 (make→making)、double: 子音の重ね
    (stop→stopped)、y: y→i (happy→happier。語尾の前の i を y に戻す)。"""
    base = w[:-n]
    out = [base]
    if e:
        out.append(base + "e")
    if double and len(base) >= 4 and base[-1] == base[-2] and base[-1] not in "aeiouy":
        out.append(base[:-1])
    if y and base.endswith("i"):
        out.append(base[:-1] + "y")
    return out


def suffix_rule(suffix, sound, e=False, double=False, y=False):
    """語尾の綴り suffix と読み sound (関数なら語幹の読みから決める) による規則。"""
    def rule(w, moby):
        if not w.endswith(suffix) or len(w) - len(suffix) < 3:
            return []
        out = []
        for s in stems(w, len(suffix), e, double, y):
            for p in moby.get(s, ()):
                snd = sound(p) if callable(sound) else sound
                if y and s.endswith("y") and p.endswith("i") and snd[:1] in NUCLEI:
                    p = p[:-1]  # happy hˈæpi + ɪst → hˈæpɪst (語尾が母音で始まるときは i を落とす)
                out.append((s, attach(p, snd, s)))
        return out
    return rule


def rule_s(w, moby):
    if not w.endswith("s") or w.endswith("ss") or len(w) < 4:
        return []
    cands = [w[:-1]]
    if w.endswith("es"):
        cands.append(w[:-2])
    if w.endswith("ies"):
        cands.append(w[:-3] + "y")
    return [(s, attach(p, ending_s(p))) for s in cands for p in moby.get(s, ())]


def rule_ed(w, moby):
    if not w.endswith("ed") or len(w) < 5:
        return []
    return [(s, attach(p, ending_ed(p))) for s in stems(w, 2, e=False, double=True)
            + [w[:-1]] + ([w[:-3] + "y"] if w.endswith("ied") else []) for p in moby.get(s, ())]


def rule_ly(w, moby):
    if not w.endswith("ly") or len(w) < 5:
        return []
    out = [(s, attach(p, "li")) for s in [w[:-2]] for p in moby.get(s, ())]
    if w.endswith("ily"):  # happy → happily (hˈæpi → hˈæpəli)
        out += [(s, attach(p[:-1], "əli")) for s in [w[:-3] + "y"] for p in moby.get(s, ()) if p.endswith("i")]
    if w.endswith("ally"):  # basic → basically (Moby は bˈeɪsɪkli と書く)
        out += [(s, attach(p, "li")) for s in [w[:-4]] for p in moby.get(s, ())]
    # possible → possibly、gentle → gently (語幹の末尾の əl を li に)
    out += [(s, attach(p[:-2], "li")) for s in [w[:-1] + "e"] if s.endswith("le")
            for p in moby.get(s, ()) if p.endswith("əl")]
    out += [(s, attach(p, "li")) for s in [w[:-2] + "e"] if not s.endswith("le") for p in moby.get(s, ())]
    return out


def rule_eer(w, moby):
    """詩語の縮約 e'er: ever の語の読みから v を除く (whatever → whate'er。e'er・where'er の Moby と同じ形)。"""
    if not w.endswith("e'er"):
        return []
    s = w[:-4] + "ever"
    return [(s, norm_pron(p[:-4] + "ɛr")) for p in moby.get(s, ()) if p.endswith("ɛvər")]


def rule_hyphen(w, moby):
    """ハイフンでつないだ語: 各部分の読みをつなぐ。最初の部分に第 1 強勢、後の部分に第 2 強勢を置く。"""
    parts = w.split("-")
    if len(parts) < 2 or not all(parts):
        return []
    combos = [""]
    for i, part in enumerate(parts):
        ps = moby.get(part) or moby.get(part.lower())
        if not ps:
            return []
        new = []
        for p in ps:
            if "ˈ" not in p:
                p = "ˈ" + p.replace("ˌ", "")
            if i:
                p = p.replace("ˌ", "").replace("ˈ", "ˌ")
            new += [c + p for c in combos]
        combos = new[:16]
    return [("+".join(parts), n) for c in combos if (n := norm_pron(c))]


DERIVE_RULES = [
    ("別の綴り", None),
    ("-s", rule_s),
    ("-ed", rule_ed),
    ("-ing", lambda w, m: suffix_rule("ing", "ɪŋ", e=True, double=True)(w, m)
     + (suffix_rule("ying", "aɪɪŋ")(w, {k[:-2] + "y" if k.endswith("ie") else k: v for k, v in m.items()
                                          if k.endswith("ie")}) if w.endswith("ying") else [])),
    ("-er", suffix_rule("er", "ər", e=True, double=True, y=True)),
    ("-est", suffix_rule("est", "ɪst", e=True, double=True, y=True)),
    ("-ly", rule_ly),
    ("-ness", suffix_rule("ness", "nɪs", y=True)),
    ("-less", suffix_rule("less", "lɪs", y=True)),
    ("-ful", suffix_rule("ful", "fəl", y=True)),
    ("-ment", suffix_rule("ment", "mənt")),
    ("-ship", suffix_rule("ship", "ʃˌɪp")),
    ("-ish", suffix_rule("ish", "ɪʃ", e=True, double=True)),
    ("-able", suffix_rule("able", "əbəl", e=True, double=True, y=True)),
    ("-ism", suffix_rule("ism", "ˌɪzəm", e=True)),
    ("-ist", suffix_rule("ist", "ɪst", e=True, y=True)),
    ("ハイフン", rule_hyphen),
    ("e'er", rule_eer),
]


def derive_all(w, key, moby, keys):
    """綴り w について、規則ごとに (元の語, 組み立てた読みの集合) を返す。w 自身の Moby は使わない。"""
    result = {}
    sib = [s for s in keys.get(key, ()) if s != w and s in moby]
    if sib:
        result["別の綴り"] = (sib, set().union(*(moby[s] for s in sib)))
    for name, rule in DERIVE_RULES[1:]:
        cands = [(s, p) for s, p in rule(w, moby) if p and s != w]
        if cands:
            result[name] = (sorted({s for s, _ in cands}), {p for _, p in cands})
    return result


# 段階 2 で使う規則 (derive --test で選んだもの)。並びは優先順 (別の綴り、屈折、派生、ハイフン)
USED_RULES = ["別の綴り", "-s", "-ed", "-ing", "-er", "-ly", "-ness", "-less", "-ful", "-ment", "-ish", "-able",
              "ハイフン", "e'er"]
MOBY_DERIVED = os.path.join(PRON_WORK, "moby-derived.tsv")


def derive_missing(rows, abbrev):
    """Moby にない綴り (すべての語義が略語のものを除く) の読みを組み立てる。
    {綴り: (規則, 元の語, 読みの集合, 食い違った規則)} を返す。優先順で最初に読みが出た規則を採る。
    後の規則の読みが弱母音の違いを除いても重ならなければ、食い違いとして残す (確定しない)。
    組み立ては Moby の IPA の上で行い、読みは norm_pron で揃えた IPA (judge.tsv・rejudge の候補と同じ形)。"""
    moby = moby_norm()
    keys = {}
    for r in rows:
        keys.setdefault(r["見出し語"], []).append(r["綴り"])
    result = {}
    for r in rows:
        w = r["綴り"]
        if w in moby or abbrev.get(w) in ABBREV_FULL:
            continue
        derived = derive_all(w, r["見出し語"], moby, keys)
        found = [(name, *derived[name]) for name in USED_RULES if name in derived]
        if not found:
            continue
        name, srcs, ds = found[0]
        key = no_stress if name == "ハイフン" else (lambda x: x)
        base = {weak(key(p)) for p in ds}
        conflicts = [n for n, _, d in found[1:] if not base & {weak(key(p)) for p in d}]
        result[w] = (name, srcs, ds, conflicts)
    return result


def check_derived(name, ds, llms, w):
    """組み立てた読みを 2 つのモデルの読み ({ARPAbet: 元の読み}) で裏付ける。ARPAbet に変換し、
    arpabet.loose (強勢と弱母音の違い、ɪ・i・ʌ・ə の違いを無視) で比べる (組み立てた語尾の弱母音は
    Moby の書き方に合わせている。強勢は Moby の語幹のもの)。裏付けた読みを {ARPAbet: 表記} で返す (なければ空)。
    ハイフンの語は、2 つのモデルが強勢の位置までそろえた読みのうち、最初のモデルの読みを使う
    (表記は norm_pron で揃えたもの)。"""
    da = {}
    for d in ds:
        if not (a := arpabet.from_ipa(d, w)[0]):
            return {}
        da[a] = d
    loose_sets = [set().union(*(arpabet.loose(p) for p in s)) for s in llms]
    if name != "ハイフン":
        return da if all(arpabet.loose(a) & ls for a in da for ls in loose_sets) else {}
    # ハイフンの語: 組み立てた読みと音のつながりが合い、2 つのモデルが強勢の位置まで (段階 3) そろえた読み
    segs = set().union(*(arpabet.loose(a) for a in da))
    agreed = set.intersection(*({arpabet.key(p, 3) for p in s if arpabet.loose(p) & segs} for s in llms))
    return {p: norm_pron(raw) or raw for p, raw in llms[0].items() if arpabet.key(p, 3) in agreed}


def derive_main(args):
    if not args.test:
        rows = load_compare()
        abbrev = abbrev_status()
        derived = derive_missing(rows, abbrev)
        counts = {}
        with open(MOBY_DERIVED, "w", encoding="utf-8") as out:
            out.write("\t".join(["綴り", "見出し語", "規則", "元の語", "組み立てた読み", "食い違った規則"]) + "\n")
            for r in rows:
                if (d := derived.get(r["綴り"])):
                    name, srcs, ds, conflicts = d
                    counts[name] = counts.get(name, 0) + 1
                    out.write("\t".join([r["綴り"], r["見出し語"], name, " ; ".join(srcs), " ; ".join(sorted(ds)),
                                         " ; ".join(conflicts)]) + "\n")
        n_conf = sum(bool(d[3]) for d in derived.values())
        print(", ".join(f"{k} {v}" for k, v in counts.items()), f"/ 計 {len(derived)} (食い違い {n_conf})",
              f"→ {os.path.relpath(MOBY_DERIVED, ROOT)}", file=sys.stderr)
        return
    rows = load_compare()
    moby = moby_norm()
    moby_a = {r["綴り"]: ms for r in rows if (ms := pron_set(r["Moby"]))}
    keys = {}
    for r in rows:
        keys.setdefault(r["見出し語"], []).append(r["綴り"])
    abbrev = abbrev_status()
    order = ["一致", "一部一致", *arpabet.LEVELS[1:], "不一致", "表記外"]
    stats = {name: {} for name, _ in DERIVE_RULES}
    reach = {name: 0 for name, _ in DERIVE_RULES}
    with open(DERIVE_TEST, "w", encoding="utf-8") as out:
        out.write("\t".join(["規則", "綴り", "元の語", "組み立てた読み", "Moby", "判定"]) + "\n")
        for r in rows:
            w = r["綴り"]
            if abbrev.get(w) in ABBREV_FULL:
                continue
            derived = derive_all(w, r["見出し語"], moby, keys)
            for name, (srcs, ds) in derived.items():
                if w not in moby or w not in moby_a:
                    reach[name] += 1
                    continue
                v = judge(moby_a[w], {a for d in ds if (a := arpabet.from_ipa(d, w)[0])})
                stats[name][v] = stats[name].get(v, 0) + 1
                out.write("\t".join([name, w, " ; ".join(srcs), " ; ".join(sorted(ds)),
                                     " ; ".join(sorted(moby_a[w])), v]) + "\n")
    print("規則\t試した数\t" + "\t".join(order) + "\t一致率\t弱母音まで\tMobyにない綴りへの適用数", file=sys.stderr)
    for name, _ in DERIVE_RULES:
        c = stats[name]
        n = sum(c.values()) or 1
        rate = (c.get("一致", 0) + c.get("一部一致", 0)) / n
        rate2 = rate + c.get("弱母音のみ違う", 0) / n
        print("\t".join([name, str(sum(c.values()))] + [str(c.get(k, 0)) for k in order]
                        + [f"{rate:.1%}", f"{rate2:.1%}", str(reach[name])]), file=sys.stderr)
    print(f"(一致率は一致と一部一致の割合。弱母音までは弱母音のみ違うものも含める) → "
          f"{os.path.relpath(DERIVE_TEST, ROOT)}", file=sys.stderr)



PRON_OUT = os.path.join(PRON_WORK, "pron.tsv")


def output_main(args):
    """senses.tsv の ARPAbet の欄を米音の IPA に書き戻して pron.tsv に書く。
    英音は米音から機械的に作れて、長音記号のほかに米音と違うものだけ書く。"""
    n, count = 0, {}
    with open(SENSES, encoding="utf-8") as f, open(PRON_OUT, "w", encoding="utf-8") as out:
        next(f)
        out.write("見出し語\t区分番号\t品詞\t綴り\t発音\t英音\n")
        for line in f:
            r = line.rstrip("\n").split("\t")
            a = arpabet.promote(r[6])   # 強勢の記号のない読み (Moby の fire) は最初の母音を第 1 強勢にする
            us = arpabet.to_ipa(a)
            uk, why = uk_reading(r[3] or r[0].split(",")[0], a)
            count[why] = count.get(why, 0) + 1
            out.write("\t".join(r[:4] + [us, uk]) + "\n")
            n += 1
    print(f"区分 {n} → {os.path.relpath(PRON_OUT)}")
    print("英音: " + ", ".join(f"{k} {v}" for k, v in count.items()))


# ==== コマンド ====

def affix_main(args):
    a, src = base_reading(args.base)
    d = derive(args.word, args.base, a)
    print("\t".join([args.word, arpabet.to_jp(arpabet.to_ipa(d)), d,
                     f"{args.base} ({src}): {arpabet.to_jp(arpabet.to_ipa(a))}"]))


def french_main(args):
    for w in args.words:
        a = from_french(w, args.first)
        uk = arpabet.jp_letters(arpabet.to_ipa_uk(a)[0] or "") if a else ""
        print("\t".join([w, a, arpabet.to_jp(arpabet.to_ipa(a)) if a else "", uk or ""]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)

    for name, func, help_ in (("check", check_main, "pronunciation.tsv を src/ と照合する"),
                              ("convert", convert_main, "アメリカ発音とイギリス発音を ARPAbet から作り直して上書きする")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("words", nargs="*", help="見出し語または綴り (省略時はすべて)")
        p.set_defaults(func=func)

    p = sub.add_parser("affix", help="派生元の語の読みから派生語の読みを合成する")
    p.add_argument("word", help="派生語")
    p.add_argument("base", help="派生元の語 (読みは pronunciation.tsv の属性のない行、なければ Moby)")
    p.set_defaults(func=affix_main)

    p = sub.add_parser("french", help="フランス語の綴りから英語化した読みを作る")
    p.add_argument("words", nargs="+")
    p.add_argument("--first", action="store_true", help="最初の音節に第 1 強勢を置く (既定は最後の音節)")
    p.set_defaults(func=french_main)


    p = sub.add_parser("gen", help="ローカル LLM に見出し語の発音を書かせる")
    p.add_argument("--provider", choices=PROVIDERS, default="strata")
    p.add_argument("--model", help="モデル名 (省略時は provider ごとの既定)")
    p.add_argument("--host", help="[http://]host[:port] (STRATA_HOST / OLLAMA_HOST より優先)")
    p.add_argument("--timeout", type=float, default=600)
    p.add_argument("--name", help="結果のディレクトリ名 (既定: strata→qwen, ollama→gemma)")
    p.add_argument("--retries", type=int, default=2, help="失敗した綴りを単独で送り直す回数")
    p.add_argument("--limit", type=int, help="処理する綴りの上限")
    p.add_argument("--dry-run", action="store_true", help="対象の数と最初のリクエストを表示して終了")
    p.add_argument("--words", help="対象の綴りを 1 行 1 語で書いたファイル")
    p.add_argument("--level", action="store_true", help="tools/level.txt の重要語を対象にする")
    p.add_argument("--letters", help="対象の文字 (例: a-c,x)。省略時は a〜z")
    p.add_argument("--batch", type=int, default=50, help="1 回に送る綴りの数")
    p.set_defaults(func=gen_main)

    p = sub.add_parser("moby", help="Moby Pronunciator II を IPA に変換し、src/ の綴りと照合する")
    p.set_defaults(func=moby_main)

    p = sub.add_parser("compare", help="Moby と LLM の発音を比べる")
    p.add_argument("names", nargs="*", default=["qwen", "gemma"], help="比べるモデルの名前 (既定: qwen gemma)")
    p.set_defaults(func=compare_main)

    p = sub.add_parser("review", help="Moby の誤りの候補を書き出す")
    p.set_defaults(func=review_main)

    p = sub.add_parser("settle", help="綴りごとの扱い (略語・確定・確定(判定)・確定(再判定)・未定) を決める")
    p.set_defaults(func=settle_main)

    p = sub.add_parser("senses", help="確定した読みを src/ の区分に割り当てる")
    p.set_defaults(func=senses_main)

    p = sub.add_parser("rejudge", help="未定の綴りの読みを候補から選んで区分に割り当てるよう LLM に聞く")
    p.add_argument("--provider", choices=PROVIDERS, default="strata")
    p.add_argument("--model", help="モデル名 (省略時は provider ごとの既定)")
    p.add_argument("--host", help="[http://]host[:port] (STRATA_HOST / OLLAMA_HOST より優先)")
    p.add_argument("--timeout", type=float, default=1800)
    p.add_argument("--name", help="結果のディレクトリ名 (既定: strata→qwen, ollama→gemma)")
    p.add_argument("--retries", type=int, default=2, help="返答の形が崩れたときに送り直す回数")
    p.add_argument("--max-tokens", type=int, default=REJUDGE_MAX_TOKENS, help="出力の上限 (思考を含む)")
    p.add_argument("--think", action="store_true", help="思考を有効にする (既定は無効で、理由は返答の中に書かせる)")
    p.add_argument("--limit", type=int, help="処理する綴りの上限")
    p.add_argument("--dry-run", action="store_true", help="対象の数と最初のリクエストを表示して終了")
    p.set_defaults(func=rejudge_main)

    p = sub.add_parser("output", help="senses.tsv の読みを米音の IPA に書き戻して pron.tsv に書く")
    p.set_defaults(func=output_main)

    p = sub.add_parser("derive", help="Moby にない綴りの読みを別の綴りや語幹から組み立てる")
    p.add_argument("--test", action="store_true", help="規則を Moby にある綴りで試し、Moby の読みと比べる")
    p.set_defaults(func=derive_main)

    args = ap.parse_args()
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()
