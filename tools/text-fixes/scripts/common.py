"""text-fixes のスクリプトに共通の定義 (標準ライブラリのみ)。

src/ の読み込み、訳語の意味区分への分割、誤りの種類、PROMPT.md の読み込み、pos.tsv の読み込み、
区分の先頭・末尾のタグの読み取りなど。
"""

import datetime
import json
import os
import re
import sys

# スクリプトは tools/text-fixes/scripts/ にあり、データは tools/text-fixes/ に置く
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(HERE))
WORK = os.path.join(HERE, "work")
PROMPTS = os.path.join(HERE, "PROMPT.md")
POS_PATH = os.path.join(HERE, "pos.tsv")
SRC = os.path.join(ROOT, "src")
LETTERS = "abcdefghijklmnopqrstuvwxyz"

PAIRS = {
    "(": ")", "[": "]", "{": "}", "（": "）", "【": "】", "『": "』", "《": "》",
    "「": "」", "〔": "〕", "〖": "〗", "〈": "〉", "｛": "｝",
}

CLOSES = {c: o for o, c in PAIRS.items()}

SEP = " / "


# 誤りの種類と説明 (説明は修正案を出させるプロンプトに使う)。順序は、複数の種類がある見出し語の主な種類を決める優先順
KINDS = {
    "区切りの過剰": "用法の注記や訳語の一部だけが、「 / 」で切り離されて 1 つの区分になっている",
    "括弧の巻き込み": "閉じていない括弧が、後の区分を巻き込んでいる",
    "訳語と見出し語の不一致": "訳語の品詞や内容が見出し語と合わない",
    "区切りの不足": "別の語義が「・」や空白などでつながり、「 / 」で区切られていない",
    "括弧": "括弧の対応が崩れている",
    "重複": "同じ訳語の区分が重複している",
    "誤字": "誤字・脱字がある",
    "文法": "助詞の誤りなど、文法の誤りがある",
    "書式": "先頭・末尾の「・」、末尾のピリオド、『』の中の読点、「…を」の「…」の抜けなど、書き方の誤りがある",
    "取り違え": "別の語の訳語が入っている",
    "注釈の混入": "辞書の訳語でない説明文や感想が入っている",
    "見出し語の綴りの誤り": "見出し語の綴りが誤っている",
    "欠落": "訳語が抜けている、または途中で切れている (注記や構文の表示だけが残り、対応する訳語がない区分を含む)",
}

DEFAULT_NAMES = {"strata": "qwen", "ollama": "gemma"}


def is_balanced(text):
    """括弧が正しく対応していれば True。"""
    stack = []
    for ch in text:
        if ch in PAIRS:
            stack.append(ch)
        elif ch in CLOSES:
            if not stack or stack[-1] != CLOSES[ch]:
                return False
            stack.pop()
    return not stack


def split_naive(meaning):
    return meaning.split(SEP)


def split_senses(meaning):
    """訳語を意味区分のリストに分割する。"""
    if not is_balanced(meaning):
        return split_naive(meaning)
    senses, depth, start, i = [], 0, 0, 0
    while i < len(meaning):
        ch = meaning[i]
        if ch in PAIRS:
            depth += 1
        elif ch in CLOSES:
            depth -= 1
        elif depth == 0 and meaning.startswith(SEP, i):
            senses.append(meaning[start:i])
            i += len(SEP)
            start = i
            continue
        i += 1
    senses.append(meaning[start:])
    return senses


def read_src(letter):
    """src/<letter>.txt の (行番号, 見出し語, 訳語) を順に返す。"""
    path = os.path.join(SRC, f"{letter}.txt")
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line:
                continue
            word, _, meaning = line.partition("\t")
            yield lineno, word, meaning


def parse_letters(spec):
    """"a-c,x" のような指定を文字のリストにする。省略時は a〜z。"""
    if not spec:
        return list(LETTERS)
    result = []
    for part in spec.split(","):
        m = re.fullmatch(r"([a-z])-([a-z])", part)
        if m:
            result += [c for c in LETTERS if m[1] <= c <= m[2]]
        elif part in LETTERS:
            result.append(part)
        else:
            raise ValueError(f"文字の指定が不正: {part}")
    return result


def load_prompt(name):
    """PROMPT.md の「## <name>」の節の文を返す。"""
    sections, current, fenced = {}, None, False
    with open(PROMPTS, encoding="utf-8") as f:
        for line in f:
            if line.startswith("```"):
                fenced = not fenced
            if line.startswith("## ") and not fenced:
                current = line[3:].strip()
                sections[current] = []
            elif current is not None:
                sections[current].append(line)
    if name not in sections:
        sys.exit(f"PROMPT.md に「## {name}」の節がない")
    # 本文との間を 1 行空ける
    return "".join(sections[name]).strip() + "\n\n"


class CallError(Exception):
    pass


def read_words(path):
    if not path:
        return None
    with open(path, encoding="utf-8") as f:
        return {line.rstrip("\n") for line in f if line.strip()}


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def read_pos(path=POS_PATH):
    """pos.tsv (と同じ形式のファイル) を [(見出し語, 区分ごとの値のリスト)] で返す。"""
    with open(path, encoding="utf-8") as f:
        return [(fields[0], fields[1:]) for fields in (line.rstrip("\n").split("\t") for line in f)]


# 区分のタグ (tags.tsv の記法)

# 《U》《C》と、品詞以外の登録されたタグ (tags.tsv)
COUNT_TAGS = ("U", "C")
LABEL_TAGS = ("米", "英", "俗", "話", "文", "古", "まれ", "差別表現", "法", "略")

# 区分の訳語が《…》の注記だけか
NOTE_ONLY = re.compile(r"(\s*《[^《》]*》)+\s*")

LEAD = re.compile(r"\s*《([^《》]*)》")
TRAIL = re.compile(r"\s*《([^《》]*)》\s*$")

# 略語らしい見出し語 (末尾がピリオド、または大文字 2 字以上だけ)
ABBR_WORD = re.compile(r"^[A-Za-z.&/]*\.$|^[A-Z][A-Z&/]+$")


# 区分の先頭で品詞のタグとして扱うもの (tags.tsv の品詞と可算性。固・冠・縮 は新設の提案)
POS_TAG_SET = {"名", "代", "動", "自", "他", "形", "副", "前", "接", "間", "助", "接頭", "接尾",
               "U", "C", "固", "冠", "縮"}


def lead_span(sense):
    """区分の先頭に並ぶ《…》の中身のリストと、並びの終わりの位置。"""
    tags, i = [], 0
    while (m := LEAD.match(sense, i)):
        tags.append(m[1])
        i = m.end()
    return tags, i


def lead_tags(sense):
    """区分の先頭に並ぶ《…》の中身のリスト。"""
    return lead_span(sense)[0]


def trailing_tags(sense, allowed):
    """区分の末尾に並ぶタグのうち allowed に入るものを除いて (残りの文, タグのリスト) を返す。

    区分全体に付くとみなせるものだけを扱い、ほかは (sense, []) を返す。残りの文が「;」を含むもの
    (「移植術《C》; 移植《U》」)、英字で終わるもの (「=etiology 《米》」のように前の英語に付く)、
    タグだけのものは扱わない。
    """
    tags, rest = [], sense
    while (m := TRAIL.search(rest)) and m[1] in allowed:
        tags.insert(0, m[1])
        rest = rest[:m.start()]
    body = rest.strip()
    if (not tags or not body or NOTE_ONLY.fullmatch(rest) or re.search(r"[;；]", rest)
            or re.search(r"[A-Za-z]$", body)):
        return sense, []
    return rest, tags
