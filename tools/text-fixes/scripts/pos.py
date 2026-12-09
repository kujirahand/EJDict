"""ejdict-hand の訳語の意味区分ごとに品詞を付ける (標準ライブラリのみ)。

サブコマンド (リポジトリの最上位で python3 tools/text-fixes/scripts/pos.py <サブコマンド> ...):
  tag  ローカル LLM に区分ごとの品詞を付けさせ、work/<モデル>/tag/<文字>.jsonl に保存する。
       訳語を区分ごとの番号付きの箇条書きにして送る。誤りのある区分には、誤りの種類と修正案も
       その場で書かせる (なぜ直すのかが分かる状態で案を出させるため)
  compare  2 つのモデルの tag の記録を突き合わせ、work/compare/<A>-<B>/ に書き出す
       pos.tsv     品詞の食い違った区分 (見出し語, 区分, A の記号, B の記号, 区分の訳語)
       issues.tsv  どちらかが指摘した区分 (見出し語, 区分, 一致, 区分の訳語,
                   A の種類, A の修正案, A の分けた後の記号, B の同じ 3 列)
       一致は 同 (種類と修正案が同じ)、案違 (種類は同じで修正案が違う)、種違 (種類が違う)、
       A のみ、B のみ。修正案は削除が「（削除）」、修正案のないものが「（保留）」
       src/ の今の訳語と両方の記録の訳語が同じ行だけを対象にする。
       採否の記録のある区分は除く
  decide  採否を work/pos-decisions.tsv に記録する。1 行 1 件で、標準入力 (または --file) から
       「見出し語<TAB>区分番号<TAB>対象<TAB>採用<TAB>理由[<TAB>説明]」を読む。
       対象は 品詞 か 指摘。採用は次のどれか:
         モデルの名前  その答えを採る
         却下          指摘を採らない (指摘が誤り)。品詞では、どちらの記号も合わない (値は ?)。
                       品詞の却下は再試行と同じく、次の tag でその見出しを出させ直す (部分的なやり直し)
         再試行        指摘は採るが修正案が悪い。理由を添えて、次の tag でその見出しを出させ直す
         保留          決めずに残す
         人:値         人が決めた値
                       (指摘では、出させ直しで指摘が消えた区分にも、前の採否の記録があれば書ける)
         規則:値       方針を規則として当てた値
       説明は fixes-pos.txt の理由の行になる (修正前後の行と種類だけでは意図が分からないものに書く)
  rules  前の作業で人が決めた方針 (PLAN.md 1.5) を規則として当て、採用「規則:値」で
       work/pos-decisions.tsv に記録する (--write のとき。省略時は当てる区分を表示するだけ)。
         語源    語源の説明だけの区分 → -
         参照    「=X」だけの区分 → - (n't の短縮形と、どちらかのモデルが 縮 とした区分は除く)
         英語    訳語が英語だけの区分 → - (除くものは参照と同じ)
         not     n't の短縮形の「… not の短縮形」 → 助
         変化形  「Xの過去形」などの区分 → 元の語 X の、その変化を持つ品詞 (他・自・助、形・副、名) の
                 最初の区分の品詞。その区分より前に決まっていない区分があれば当てない
       語源・参照・英語は両モデルで決まった区分にも当て、not・変化形は食い違った区分だけに当てる。
       採否の記録のある区分には当てない
  export  すべての指摘の採否が決まった見出しのうち、採用した修正のあるものを fixes-pos.txt に書き出す
       (形式は fixes.txt と同じ。apply.py --fixes で src/ に当てる)
       上書きするので、既存の fixes-pos.txt があるときは -o で別のファイルに書き出して足す
  data  区分ごとの品詞を pos.tsv に書き出す。1 行 1 見出しで、src/ と同じ順に
       「見出し語<TAB>区分 1 の記号<TAB>区分 2 の記号...」(区分の数だけ列が続く)。
       記号は採否の記録、なければ両モデルの一致、片方の記録しかなければその値。決まらなければ ?。
       兼ねる記号は 1.2 の表の順 (名,形・形,副・他,自) に並べる
  sync  pos.tsv を今の src/ に合わせる (--write のとき。省略時は変わる区分の集計と報告だけ)。
       src/ にすでにある品詞のタグを値にし、人の方針 (略語・短縮形・the・to 不定詞など) を当てる。
       data の後に当てる。何度当てても結果は変わらない。次の順に直す:
       1. 区分の数: tag の記録を取った後に区分の数が変わった見出し (SPLITS) は、今の区分ごとに
          元の区分の値を写す。それ以外で区分の数が合わない見出しは止める
       2. 品詞のタグ: 区分の先頭に並ぶ《…》の最初が品詞のタグ (POS_TAGS) なら、その値を採る。
          先頭に品詞のタグが 2 つ以上並び、兼ねる値と同じもの (《形》《副》と 形,副) はそのまま。
          《動》は、値が他・自・他,自ならそのまま (src/ に入れるときに《動》を除く)、`-` なら 動。
          それ以外の値 (名など) はタグの誤りとして値を残し、報告する
       3. 《U》《C》: 区分の先頭に並ぶ《…》の中の《U》《C》で、値が 名 か `-` の区分を U・C にする。
          両方あるものは src/ の順のまま U,C・C,U とし、《C》《C》のような重なりは 1 つにする。
          値が名詞でない区分はタグの誤りとして値を残し、報告する。先頭に《U》《C》がなく、先頭の (…) の
          直後に《U》《C》がある区分 (「(またAleutian)《C》…」) と、区分の末尾に《U》《C》がある区分
          (「キャンプ場《C》」。trailing_tags の条件に合うもの) も同じに扱う
       4. 略語: 略語は、意味を示す区分には品詞を付け、元の語を参照させるだけの区分 (英語の展開だけ) には
          付けない (人の方針)。値が 略 の区分のうち、展開が名詞と機械的に分かるもの (ABBR_NOUNS) を 名 にする。
          残りの 略 は LLM で品詞を調べる
       5. 縮と冠 (人の方針): 縮のうち見出しが n't で終わるもの (助動詞・be・do+not) は 助、O' (of の短縮) は 前。
          the の、用法の注記 (《…に付けて》など) だけで `-` の区分は 冠
       6. `-` の区分: 元素記号 (「…の化学記号」) は 名 (4 の略と同じ)。注記だけの区分で、注記が
          品詞を示すもの (GRAMMAR_NOTES: 《関係代名詞》など) はその品詞
       7. 不定詞 (人の方針): 不定詞に付く to の用法の区分 (INFINITIVE) には品詞を付けず `-` にする

     区分の先頭の《…》だけを見る。区分の途中のタグ (成句の小見出しなど) と《略》は扱わない。
     同じタグの重なり (curl「《C》《C》カールすること」) は 1 つとして読む。

採否の記録 (work/pos-decisions.tsv) は 1 行 1 件:
  見出し語, 区分の訳語, 対象, 種類, 採用, 値, 理由, 説明, 時刻
  区分は訳語で照合するので、src/ の訳語が変わった区分には当たらない。同じ組は後の行が優先。
  種類は指摘の種類 (採ったモデルの指摘、または指摘したモデルのもの)。品詞は空。
  値は、品詞なら記号、指摘なら採った修正案 (削除は「（削除）」、却下・再試行・保留は空)。
  Claude はモデルの答えから選ぶだけで、値を書かない (人・規則の値は人が決めた方針による)
  再試行と品詞の却下は、それより後の tag の記録がある区分では効かない (改めて compare に出る)

区分の分け方、src/ の読み込み、プロンプトの読み込みは common.py にある (check.py と共通)。
LLM のプロンプトは PROMPT.md の、サブコマンドと同じ名前の節。

tag の記録は 1 行 1 見出し:
  {"word": 見出し語, "meaning": 訳語, "pos": [記号...], "issues": [[区分, 種類, 修正案], ...]}
  記号は品詞の記号 1 つ、「,」で繋いだ 2 つ、- (品詞を付けない)、? (決められない) のどれか。
  修正案は区分を直した後の文 (「 / 」で分けたものを含む)。区分の削除は null。
  区分を分けた指摘 (SPLIT_KINDS) は 4 要素目に分けた後の記号のリストを持つ。
  修正案を書けなかった指摘 (「（保留）」) は [区分, 種類] の 2 要素。
  修正案が検査に通らないまま送り直しの回数を使い切った指摘は (保留) にし、
  理由を "rejected": [[区分, 理由], ...] に残す (品詞は捨てない)。種類が不正な指摘は (保留) にせず、
  rejected にだけ残す。読み込むときにも検査し直し (recheck)、記号が不正な記録は失敗として、
  種類が不正な指摘は無いものとして扱う (検査を直す前に書いた記録のため)。
  失敗した見出しは {"word", "meaning", "error"}。どの記録にも書いた時刻 "at" が付く。
  出させ直した記録は同じファイルに積み、最新のものを使う (前の記録は消さない)。
見出し語と訳語の組で照合し、記録のある見出しは飛ばす。途中で止めても続きから再開でき、
src/ の訳語が変わった行と、記録より後に再試行 (品詞では却下) の採否が付いた見出しだけが
改めて対象になる。

使い方:
  STRATA_HOST=host python3 tools/text-fixes/scripts/pos.py tag --provider strata --words 語.txt
  OLLAMA_HOST=host python3 tools/text-fixes/scripts/pos.py tag --provider ollama --letters a-c
  python3 tools/text-fixes/scripts/pos.py compare
  python3 tools/text-fixes/scripts/pos.py rules --write
  python3 tools/text-fixes/scripts/pos.py decide --file 判定.tsv
  python3 tools/text-fixes/scripts/pos.py export
  python3 tools/text-fixes/scripts/pos.py data
  python3 tools/text-fixes/scripts/pos.py sync --write
  python3 tools/text-fixes/scripts/apply.py --fixes tools/text-fixes/fixes-pos.txt --write
"""

import argparse
import collections
import datetime
import json
import os
import re
import sys
import time

from common import (COUNT_TAGS, DEFAULT_NAMES, KINDS, LABEL_TAGS, LETTERS, NOTE_ONLY, POS_PATH, WORK,
                    CallError, lead_tags, load_prompt, parse_letters, read_jsonl, read_pos, read_src,
                    read_words, split_senses, trailing_tags)
from apply import FIXES_HEADER, head, src_order
from llm import PROVIDERS, chat, content_of

POS = "名代形副他自前接間冠助縮略"
NO_POS = "-"
UNDECIDED = "?"
DELETE = "（削除）"
HOLD = "（保留）"

# 区切り直すだけの種類。修正案は、区切りの記号と空白を除けば元の区分と同じ文字の並びになる
SPLIT_KINDS = ("品詞の混在", "他自の混在", "区切りの不足")
SPLIT_CHARS = set(" \u3000/,;・、，；")
# 修正案に書かせない説明の印
NOTE_MARKS = ("※", "注:", "注：")

# tag で報告させる誤りの種類。品詞の区切りに関わるものを先に置く。
# 括弧の対応は check.py で機械的に検出でき、見出し語の綴りは区分の誤りではないので除く
TAG_KINDS = {
    "品詞の混在": "1 つの区分に品詞の違う訳語が並んでいる",
    "他自の混在": "1 つの区分に他動詞の訳語と自動詞の訳語が並んでいる",
    "参照の誤り": "「=X」の参照先が見出し語自身か、存在しない語",
    **{k: v for k, v in KINDS.items() if k not in ("括弧", "括弧の巻き込み", "見出し語の綴りの誤り")},
}

# 出力の上限 (トークン)。繰り返しに入って止まらなくなるのを打ち切る。
# 区分の行は 5 トークン前後。修正案は元の区分と同じくらいの長さなので、訳語の文字数の 2 倍を足す
MAX_TOKENS_BASE = 300
MAX_TOKENS_PER_SENSE = 20
MAX_TOKENS_PER_CHAR = 2


def valid_symbol(sym):
    if sym in (NO_POS, UNDECIDED):
        return True
    parts = sym.split(",")
    return len(parts) <= 2 and len(set(parts)) == len(parts) and all(len(p) == 1 and p in POS for p in parts)


def strip_split(text):
    return "".join(c for c in text if c not in SPLIT_CHARS)


def normalize(text):
    return "".join(c for c in text if c not in "『』 \u3000")


def check_fix(sense, kind, fix, split_pos=None):
    """修正案の問題を文字列で返す (問題がなければ None)。split_pos は分けた後の記号の列。"""
    if any(m in fix for m in NOTE_MARKS):
        return "修正案に説明が入っている"
    if fix == sense:
        return "修正案が元の区分と同じ"
    if kind not in SPLIT_KINDS:
        return None
    if strip_split(fix) != strip_split(sense):
        return "区切り直しの修正案で訳語が変わっている"
    parts = fix.split(" / ")
    if split_pos is None:
        return "分けた後の記号がない"
    if len(split_pos) != len(parts):
        return f"分けた後の記号の数が違う ({len(split_pos)}/{len(parts)})"
    if not all(valid_symbol(x) for x in split_pos):
        return "分けた後の記号が不正"
    syms = [set(x.split(",")) for x in split_pos]
    if kind == "品詞の混在" and len({frozenset(x) for x in syms}) < 2:
        return "分けた後の品詞が同じ"
    if kind == "他自の混在" and not (any("他" in x for x in syms) and any("自" in x for x in syms)):
        return "分けた後に他と自の両方がない"
    return None


def check_deletions(senses, issues):
    """削除の指摘を検査し、{区分: 理由} を返す。"""
    errors = {}
    fixes = {it[0]: it[2] for it in issues if len(it) > 2 and it[2]}
    for it in issues:
        if len(it) < 3 or it[2] is not None:
            continue
        i, kind = it[0], it[1]
        sense = senses[i - 1]
        if kind == "重複":
            if not any(normalize(s) == normalize(sense) for j, s in enumerate(senses, 1) if j < i):
                errors[i] = "重複の削除だが、同じ訳語の区分が前にない"
        elif kind == "区切りの過剰":
            if not any(normalize(sense) in normalize(fixes.get(j, "")) for j in (i - 1, i + 1)):
                errors[i] = "区切りの過剰の削除だが、隣の区分の修正案につないでいない"
    return errors


def make_body(batch, retries=None):
    """retries は {見出し語: [(区分, 前回の指摘の種類, 前回の修正案, 理由), ...]}。"""
    lines = ["誤りの種類:"]
    lines += [f"- {kind}: {desc}" for kind, desc in TAG_KINDS.items()]
    lines += ["", "以下が入力です。"]
    for word, senses in batch:
        lines += ["", f"## {word}"] + [f"{i}. {s}" for i, s in enumerate(senses, 1)]
        notes = (retries or {}).get(word) or []
        pos_notes = [n for n in notes if n[1] == "品詞"]
        fix_notes = [n for n in notes if n[1] != "品詞"]
        if pos_notes:
            lines.append("前回の品詞 (採用されなかった):")
            for i, _, symbol, reason in pos_notes:
                lines.append(f"- 区分 {i}: {symbol} (採用されなかった理由: {reason})")
        if fix_notes:
            lines.append("前回の修正案 (採用されなかった):")
            for i, kind, fix, reason in fix_notes:
                prev = f"{kind}: {fix}" if kind else "指摘なし"
                lines.append(f"- 区分 {i}: {prev} (採用されなかった理由: {reason})")
    return "\n".join(lines) + "\n"


def parse_response(text):
    """返答を {見出し語: [[列...], ...]} にする (同じ見出し語は最初のもの)。"""
    result, current = {}, None
    for line in text.splitlines():
        line = line.rstrip("\r")
        if line.startswith("```"):
            continue
        if line.startswith("## "):
            word = line[3:].strip()
            current = None if word in result else result.setdefault(word, [])
        elif line.strip() and current is not None:
            current.append([c.strip() for c in line.split("\t")])
    return result


def validate(senses, rows):
    """1 見出し分の行を検査する。

    品詞の行の形が崩れていればエラー文字列を返す。そうでなければ (pos, issues, rejected) を返す。
    rejected は検査に通らなかった指摘で、[区分, 種類, 理由] のリスト (issues には入れない)。
    """
    if len(rows) != len(senses):
        return f"区分の数が違う ({len(rows)}/{len(senses)})"
    pos, issues, rejected = [], [], []
    for i, (sense, cols) in enumerate(zip(senses, rows), 1):
        while len(cols) > 2 and not cols[-1]:  # 末尾の空の列
            cols = cols[:-1]
        if len(cols) not in (2, 4, 5):
            return f"列の数が 2, 4, 5 のどれでもない: {cols}"
        if cols[0].rstrip(".") != str(i):
            return f"番号が違う: {cols}"
        if not valid_symbol(cols[1]):
            return f"記号が不正: {cols}"
        pos.append(cols[1])
        if len(cols) == 2:
            continue
        kind, fix = cols[2], cols[3]
        split_pos = [x.strip() for x in cols[4].split("/")] if len(cols) == 5 else None
        if kind not in TAG_KINDS:
            rejected.append([i, kind, f"種類が不正: {cols}"])
        elif not fix:
            rejected.append([i, kind, f"修正案がない: {cols}"])
        elif fix == HOLD:
            issues.append([i, kind])
        elif fix == DELETE:
            issues.append([i, kind, None])
        elif err := check_fix(sense, kind, fix, split_pos):
            rejected.append([i, kind, f"{err}: {cols}"])
        else:
            issues.append([i, kind, fix, split_pos] if kind in SPLIT_KINDS else [i, kind, fix])
    errors = check_deletions(senses, issues)
    if errors:
        rejected += [[it[0], it[1], errors[it[0]]] for it in issues if it[0] in errors]
        issues = [it for it in issues if it[0] not in errors]
    return pos, issues, rejected


def better(a, b):
    """2 つの結果のうち良い方 (失敗より成功、検査に通らない指摘の少ない方)。"""
    if isinstance(a, str):
        return b
    if isinstance(b, str):
        return a
    return b if len(b[2]) < len(a[2]) else a


def tag_batch(batch, prompt, args, retries=None):
    """batch を送り、{見出し語: (pos, issues, rejected) またはエラー文字列} を返す。通信の失敗は CallError。"""
    n_senses = sum(len(s) for _, s in batch)
    n_chars = sum(len(x) for _, s in batch for x in s)
    max_tokens = MAX_TOKENS_BASE + MAX_TOKENS_PER_SENSE * n_senses + MAX_TOKENS_PER_CHAR * n_chars
    try:
        # temperature は指定しない (サーバーの既定値)。0 にすると繰り返しに入りやすい
        res = chat([{"role": "user", "content": prompt + make_body(batch, retries)}],
                   provider=args.provider, model=args.model, host=args.host,
                   timeout=args.timeout, max_tokens=max_tokens)
    except Exception as e:
        # 通信の失敗はデータの問題ではないので記録せずに止める (再実行で続きから)
        raise CallError(e) from e
    if res["choices"][0].get("finish_reason") == "length":
        # 打ち切られた組は全体を失敗にする (1 見出しずつ送り直される)
        return {word: f"出力が上限 ({max_tokens}) で打ち切られた" for word, _ in batch}
    parsed = parse_response(content_of(res))
    result = {}
    for word, senses in batch:
        rows = parsed.get(word)
        result[word] = "返答に見出しがない" if rows is None else validate(senses, rows)
    return result


def make_batches(items, max_senses, max_lines):
    batch, n = [], 0
    for item in items:
        k = len(item[1])
        if batch and (n + k > max_senses or len(batch) >= max_lines):
            yield batch
            batch, n = [], 0
        batch.append(item)
        n += k
    if batch:
        yield batch


def now():
    return datetime.datetime.now().isoformat(timespec="microseconds")


def recheck(rec):
    """読み込んだ記録を今の検査に合わせる (検査を直す前に書いた記録のため。ファイルは変えない)。
    記号が不正な記録は失敗として扱い (tag で処理し直す)、種類が不正な指摘は除く。"""
    if "pos" not in rec:
        return rec
    symbols = rec["pos"] + [x for it in rec["issues"] if len(it) > 3 for x in it[3]]
    if bad := [x for x in symbols if not valid_symbol(x)]:
        return {"word": rec["word"], "meaning": rec["meaning"], "at": rec.get("at", ""),
                "error": f"記号が不正 (読み込み時の検査): {bad}"}
    if any(it[1] not in TAG_KINDS for it in rec["issues"]):
        rec = dict(rec, issues=[it for it in rec["issues"] if it[1] in TAG_KINDS])
    return rec


def load_tagged(path):
    """記録を {(見出し語, 訳語): 最新の記録} で返す (recheck を通したもの)。"""
    return {(rec["word"], rec["meaning"]): recheck(rec) for rec in read_jsonl(path)}


def compact(path, letter):
    """記録を src/ の順に並べ直す。同じ行の記録は書いた順のまま、前の記録も残す。
    src/ の今の行に当たらない記録 (訳語が変わった行など) はファイルの末尾に残す。"""
    recs = read_jsonl(path)
    order = {(w, m): n for n, (_, w, m) in enumerate(read_src(letter))}
    recs.sort(key=lambda r: order.get((r["word"], r["meaning"]), len(order)))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for rec in recs:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def is_redo(d):
    """出させ直す採否 (指摘の再試行、品詞の却下) なら True。"""
    return d["採用"] == RETRY or (d["対象"] == "品詞" and d["採用"] == REJECT)


def retry_notes(word, meaning, rec, decisions):
    """記録より後に出させ直す採否が付いた区分の [(区分, 前回の種類, 前回の答え, 理由)] を返す。
    品詞の却下は、種類を「品詞」、前回の答えをそのモデルの記号にする。"""
    notes = []
    at = rec.get("at", "") if rec else ""
    prev = {it[0]: it for it in rec.get("issues", [])} if rec else {}
    for i, sense in enumerate(split_senses(meaning), 1):
        d = decisions.get((word, sense, "品詞"))
        if d and is_redo(d) and d["時刻"] > at:
            notes.append((i, "品詞", rec["pos"][i - 1] if rec else "", d["理由"]))
        d = decisions.get((word, sense, "指摘"))
        if d and is_redo(d) and d["時刻"] > at:
            it = prev.get(i)
            kind, fix = (issue_cols(it)[:2] if it else ("", ""))
            notes.append((i, kind, fix, d["理由"]))
    return notes


def tag_main(args):
    prompt = load_prompt("tag")
    words = read_words(args.words)
    outdir = os.path.join(WORK, args.name or DEFAULT_NAMES[args.provider], "tag")
    os.makedirs(outdir, exist_ok=True)
    remaining = args.limit
    decisions = load_decisions()
    n_err = 0
    try:
        for letter in parse_letters(args.letters):
            path = os.path.join(outdir, f"{letter}.jsonl")
            done = load_tagged(path)
            todo, retries = [], {}
            for _, w, m in read_src(letter):
                if words is not None and w not in words:
                    continue
                rec = done.get((w, m))
                notes = retry_notes(w, m, rec, decisions) if rec and "pos" in rec else []
                if rec is None or "error" in rec or notes:
                    todo.append((w, m))
                    if notes:
                        retries[w] = notes
            if remaining is not None:
                todo = todo[:remaining]
                remaining -= len(todo)
            if not todo:
                continue
            if args.dry_run:
                print(f"{letter}: 対象 {len(todo)} 語 (うち再試行 {len(retries)})", file=sys.stderr)
                items = [(w, split_senses(m)) for w, m in todo]
                batch = next(make_batches(items, args.batch_senses, args.batch_lines))
                print(prompt + make_body(batch, retries))
                return
            try:
                n_err += tag_letter(args, prompt, path, letter, todo, retries)
            finally:
                compact(path, letter)
            if remaining == 0:
                break
    except CallError as e:
        print(f"呼び出しの失敗で中断: {e.__cause__}", file=sys.stderr)
        sys.exit(2)
    sys.exit(1 if n_err else 0)


def tag_letter(args, prompt, path, letter, todo, retries):
    """1 文字分を処理し、失敗した見出しの数を返す。"""
    meanings = dict(todo)
    items = [(w, split_senses(m)) for w, m in todo]
    n_ok = n_err = n_found = n_rej = 0
    t0 = time.time()
    with open(path, "a", encoding="utf-8") as out:
        for batch in make_batches(items, args.batch_senses, args.batch_lines):
            results = tag_batch(batch, prompt, args, retries)
            for word, senses in batch:
                result = results[word]
                for _ in range(args.retries):
                    if not isinstance(result, str) and not result[2]:
                        break
                    result = better(result, tag_batch([(word, senses)], prompt, args, retries)[word])
                rec = {"word": word, "meaning": meanings[word], "at": now()}
                if isinstance(result, str):
                    rec["error"] = result
                    n_err += 1
                    print(f"  失敗: {word}: {result}", file=sys.stderr)
                else:
                    rec["pos"], issues, rejected = result
                    # 検査に通らなかった指摘は、修正案を捨てて (保留) にする。種類が不正なものは指摘にしない
                    # (記号を 2 列書いて列がずれたものなど)
                    rec["issues"] = sorted(issues + [[i, kind] for i, kind, _ in rejected if kind in TAG_KINDS],
                                           key=lambda x: x[0])
                    if rejected:
                        rec["rejected"] = [[i, reason] for i, _, reason in rejected]
                        n_rej += 1
                        print(f"  修正案を保留: {word}: {rejected[0][2]}", file=sys.stderr)
                    n_ok += 1
                    n_found += bool(rec["issues"])
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                out.flush()
            print(f"{letter}: {n_ok + n_err}/{len(items)} (指摘あり {n_found}, 保留 {n_rej}, 失敗 {n_err}) "
                  f"{time.time() - t0:.0f}s", file=sys.stderr, flush=True)
    return n_err


DECISIONS = os.path.join(WORK, "pos-decisions.tsv")
DECISION_COLUMNS = ("見出し語", "区分の訳語", "対象", "種類", "採用", "値", "理由", "説明", "時刻")
TARGETS = ("品詞", "指摘")
RETRY = "再試行"
REJECT = "却下"
PENDING = (RETRY, "保留")


def load_decisions():
    """{(見出し語, 区分の訳語, 対象): {列: 値}} を返す。同じ組は後の行が優先。"""
    result = {}
    if os.path.exists(DECISIONS):
        with open(DECISIONS, encoding="utf-8") as f:
            for line in f:
                row = dict(zip(DECISION_COLUMNS, line.rstrip("\n").split("\t")))
                result[(row["見出し語"], row["区分の訳語"], row["対象"])] = row
    return result


def is_decided(decisions, word, sense, target, rec_a, rec_b):
    """採否が決まっていて compare に出さなくてよければ True。
    再試行と品詞の却下は、どちらかのモデルにそれより後の記録があれば決まっていない扱い
    (改めて判定する)。"""
    d = decisions.get((word, sense, target))
    if d is None:
        return False
    if is_redo(d):
        return not any(r and r.get("at", "") > d["時刻"] for r in (rec_a, rec_b))
    return True


def load_records(name, letters, words):
    """{(文字, 見出し語): 記録} を src/ の順に返す (src/ の今の訳語と同じ記録だけ)。"""
    result = {}
    for letter in letters:
        done = load_tagged(os.path.join(WORK, name, "tag", f"{letter}.jsonl"))
        for _, w, m in read_src(letter):
            if (words is None or w in words) and (rec := done.get((w, m))) and "pos" in rec:
                result[(letter, w)] = rec
    return result


def issue_cols(issue):
    """指摘を [種類, 修正案, 分けた後の記号] の 3 列にする。指摘がなければ空の 3 列。"""
    if issue is None:
        return ["", "", ""]
    fix = HOLD if len(issue) < 3 else DELETE if issue[2] is None else issue[2]
    split = " / ".join(issue[3]) if len(issue) > 3 else ""
    return [issue[1], fix, split]


def issue_match(a, b):
    if a is None or b is None:
        return "A のみ" if b is None else "B のみ"
    if a[1] != b[1]:
        return "種違"
    return "同" if issue_cols(a) == issue_cols(b) else "案違"


def compare_main(args):
    letters = parse_letters(args.letters)
    words = read_words(args.words)
    a = load_records(args.a, letters, words)
    b = load_records(args.b, letters, words)
    outdir = os.path.join(WORK, "compare", f"{args.a}-{args.b}")
    os.makedirs(outdir, exist_ok=True)
    n_heads = n_senses = n_agree = 0
    pos_rows, issue_rows = [], []
    matches = {}
    decided = load_decisions()
    n_decided = 0
    for key, ra in a.items():
        if (rb := b.get(key)) is None:
            continue
        word = key[1]
        senses = split_senses(ra["meaning"])
        n_heads += 1
        for i, (sa, sb) in enumerate(zip(ra["pos"], rb["pos"]), 1):
            n_senses += 1
            if sa == sb:
                n_agree += 1
            elif is_decided(decided, word, senses[i - 1], "品詞", ra, rb):
                n_decided += 1
            else:
                pos_rows.append([word, str(i), sa, sb, senses[i - 1]])
        ia = {it[0]: it for it in ra["issues"]}
        ib = {it[0]: it for it in rb["issues"]}
        for i in sorted(ia.keys() | ib.keys()):
            if is_decided(decided, word, senses[i - 1], "指摘", ra, rb):
                n_decided += 1
                continue
            m = issue_match(ia.get(i), ib.get(i))
            matches[m] = matches.get(m, 0) + 1
            issue_rows.append([word, str(i), m, senses[i - 1]]
                              + issue_cols(ia.get(i)) + issue_cols(ib.get(i)))
    for fname, rows in (("pos.tsv", pos_rows), ("issues.tsv", issue_rows)):
        with open(os.path.join(outdir, fname), "w", encoding="utf-8") as f:
            for row in rows:
                f.write("\t".join(row) + "\n")
    print(f"見出し {n_heads} (A のみ {len(a.keys() - b.keys())}, B のみ {len(b.keys() - a.keys())})",
          file=sys.stderr)
    if n_senses:
        print(f"品詞: {n_senses} 区分中 {n_agree} 一致 ({100 * n_agree / n_senses:.1f}%)、"
              f"{len(pos_rows)} 食い違い", file=sys.stderr)
    print("指摘: " + ", ".join(f"{k} {v}" for k, v in matches.items()) if matches else "指摘: なし",
          file=sys.stderr)
    print(f"採否の記録で除いたもの: {n_decided}", file=sys.stderr)
    print(f"出力: {outdir}", file=sys.stderr)


def issue_of(rec, i):
    return next((it for it in rec.get("issues", []) if it[0] == i), None) if rec else None


def decide_value(target, choice, ra, rb, args, i, prev=None):
    """採用から (種類, 値) を求める。不正なら ValueError。prev はその区分の前の採否の記録。"""
    # 種類は、採ったモデルの指摘、なければどちらかのモデルの指摘のもの
    flagged = [it for it in (issue_of(ra, i), issue_of(rb, i)) if it]
    kind = flagged[0][1] if target == "指摘" and flagged else ""
    if choice == REJECT and target == "品詞":
        return "", UNDECIDED
    if choice in (REJECT, RETRY, "保留"):
        if choice == RETRY and target == "品詞":
            raise ValueError(f"品詞に{choice}は使えない (却下を使う)")
        if choice != "保留" and not flagged:
            raise ValueError("どちらのモデルもこの区分を指摘していない")
        return kind, ""
    for prefix in ("人:", "規則:"):
        if choice.startswith(prefix):
            value = choice[len(prefix):]
            if target == "品詞" and not valid_symbol(value):
                raise ValueError(f"記号が不正: {value}")
            if not value:
                raise ValueError("値がない")
            if target == "指摘" and not kind:
                # 人の値は、今の記録で指摘されていなくても、前に指摘されて採否を記録した区分なら受け付ける
                # (出させ直しで指摘が消えた区分。種類は前の記録のもの)
                if prefix == "人:" and prev and prev["種類"]:
                    return prev["種類"], value
                raise ValueError("どちらのモデルもこの区分を指摘していない")
            return kind, value
    recs = {args.a: ra, args.b: rb}
    if choice not in recs:
        raise ValueError(f"採用が不正: {choice}")
    rec = recs[choice]
    if rec is None:
        raise ValueError(f"{choice} の記録がない")
    if target == "品詞":
        return "", rec["pos"][i - 1]
    issue = issue_of(rec, i)
    if issue is None:
        raise ValueError(f"{choice} はこの区分を指摘していない")
    if len(issue) < 3:
        raise ValueError(f"{choice} の指摘には修正案がない")
    return issue[1], DELETE if issue[2] is None else issue[2]


def decide_main(args):
    f = open(args.file, encoding="utf-8") if args.file else sys.stdin
    lines = [line.rstrip("\n") for line in f if line.strip()]
    src = {w: (letter, m) for letter in parse_letters(None) for _, w, m in read_src(letter)}
    decisions = load_decisions()
    out, n_err = [], 0
    for line in lines:
        cols = line.split("\t")
        try:
            if len(cols) not in (5, 6):
                raise ValueError("列の数が 5 でも 6 でもない")
            word, num, target, choice, reason = cols[:5]
            note = cols[5] if len(cols) == 6 else ""
            if choice in (RETRY, "却下") and not reason:
                raise ValueError(f"{choice}には理由が要る")
            if target not in TARGETS:
                raise ValueError(f"対象が不正: {target}")
            if word not in src:
                raise ValueError("見出し語が src/ にない")
            letter, meaning = src[word]
            senses = split_senses(meaning)
            i = int(num)
            if not 1 <= i <= len(senses):
                raise ValueError(f"区分番号が範囲外 (1〜{len(senses)})")
            ra = load_tagged(os.path.join(WORK, args.a, "tag", f"{letter}.jsonl")).get((word, meaning))
            rb = load_tagged(os.path.join(WORK, args.b, "tag", f"{letter}.jsonl")).get((word, meaning))
            prev = decisions.get((word, senses[i - 1], target))
            kind, value = decide_value(target, choice, ra, rb, args, i, prev)
            out.append([word, senses[i - 1], target, kind, choice, value, reason, note, now()])
        except ValueError as e:
            n_err += 1
            print(f"エラー: {e}: {line}", file=sys.stderr)
    if n_err:
        print(f"{n_err} 件のエラーがあるので、記録しない", file=sys.stderr)
        sys.exit(1)
    with open(DECISIONS, "a", encoding="utf-8") as f:
        for row in out:
            f.write("\t".join(row) + "\n")
    print(f"{len(out)} 件を記録した: {DECISIONS}", file=sys.stderr)


def export_main(args):
    decisions = load_decisions()
    entries, n_pending, pending_words = [], 0, []
    for letter in parse_letters(None):
        da = load_tagged(os.path.join(WORK, args.a, "tag", f"{letter}.jsonl"))
        db = load_tagged(os.path.join(WORK, args.b, "tag", f"{letter}.jsonl"))
        for _, word, meaning in read_src(letter):
            ra, rb = da.get((word, meaning)), db.get((word, meaning))
            ra = ra if ra and "pos" in ra else None
            rb = rb if rb and "pos" in rb else None
            senses = split_senses(meaning)
            flagged = {it[0] for r in (ra, rb) if r for it in r["issues"]}
            # 指摘されていなくても、人の値を記録した区分は書き出す
            flagged |= {i for i, s in enumerate(senses, 1)
                        if (d := decisions.get((word, s, "指摘"))) and d["採用"].startswith("人:")}
            rows = {i: decisions.get((word, senses[i - 1], "指摘")) for i in flagged}
            # 指摘の採否がすべて決まっていない見出しは書き出さない
            if any(d is None or d["採用"] in PENDING
                   or not is_decided(decisions, word, senses[i - 1], "指摘", ra, rb)
                   for i, d in rows.items()):
                n_pending += 1
                pending_words.append(word)
                continue
            adopted = {i: d for i, d in rows.items() if d["採用"] != "却下"}
            if not adopted:
                continue
            new = []
            for i, sense in enumerate(senses, 1):
                if i in adopted:
                    if adopted[i]["値"] != DELETE:
                        new.append(adopted[i]["値"])
                else:
                    new.append(sense)
            kinds = [adopted[i]["種類"] for i in sorted(adopted)]
            kind = min(kinds, key=lambda k: list(TAG_KINDS).index(k) if k in TAG_KINDS else len(TAG_KINDS))
            notes = [adopted[i]["説明"] for i in sorted(adopted) if adopted[i]["説明"]]
            entries.append({"kind": kind, "reason": "。".join(n.rstrip("。") for n in notes),
                            "before": f"{word}\t{meaning}", "after": f"{word}\t{' / '.join(new)}"})
    write_pos_fixes(entries, args.output)
    print(f"{len(entries)} 語を書き出した: {args.output}", file=sys.stderr)
    if n_pending:
        print(f"採否の決まっていない指摘のある見出し: {n_pending} 語 ({', '.join(pending_words[:10])}"
              f"{' ...' if n_pending > 10 else ''})", file=sys.stderr)


SEPARATORS = re.compile(r"\s*/\s*|[,;・、，；\s]")


def is_separation(e):
    """区分の区切りだけを変えた修正 (品詞のための分割・統合、分けるための並べ替え) なら True。
    区分の数が変わり、区切りの記号と空白を除いた文字が (順を問わず) 前後で同じもの。
    区分の数が同じまま記号や空白だけを直したもの (「,」の補い、「;」の削除など) は誤記の修正とする。"""
    b, a = e["before"], e["after"]
    return (b.count(" / ") != a.count(" / ")
            and sorted(SEPARATORS.sub("", b)) == sorted(SEPARATORS.sub("", a)))


def write_pos_fixes(entries, path):
    """fixes.txt と同じ形式で書く。誤記の修正を先に、区切りだけの修正 (is_separation) を後に置く。
    それぞれの中で節は TAG_KINDS の順、節の中は理由のある修正を先に src/ の順。
    1 行に両方を含むものは誤記の修正に入れる。2 つの部の見出しは注記の行 (「# 」) で、apply.py は読み飛ばす。"""
    order = src_order()
    kinds = list(TAG_KINDS)
    entries = sorted(entries, key=lambda e: (is_separation(e),
                                             kinds.index(e["kind"]) if e["kind"] in kinds else len(kinds),
                                             not e["reason"], order.get(head(e["before"]), len(order))))
    out = [FIXES_HEADER.replace("check.py decide", "pos.py export").replace("本文の誤り", "区分の誤り")]
    part = kind = None
    for e in entries:
        if is_separation(e) != part:
            part, kind = is_separation(e), None
            out += ["", "# ---- 区切りだけの修正 (品詞のための分割・統合。分けるための並べ替えを含む) ----" if part
                    else "# ---- 誤記の修正 (訳語の文字・記号・空白を直すもの。区切りの修正を含む行もここに置く) ----"]
        if e["kind"] != kind:
            kind = e["kind"]
            out += ["", f"## {kind}"]
        out += [""] + ([e["reason"]] if e["reason"] else []) + ["- " + e["before"], "+ " + e["after"]]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


# rules: 前の作業で人が決めた方針 (PLAN.md 1.5) のうち、機械的に当てられるもの
LABELS = re.compile(r"^(?:\s*(?:《[^》]*》|〔[^〕]*〕|〈[CU]〉|\([^)]*\)))*\s*")
CJK = re.compile(r"[　-鿿＀-￯]")
REFERENCE = re.compile(r"=\s*([^=;:(（《]+?)\s*(\d+)?")
ETYMOLOGY = re.compile(r"(に由来|が語源。?)$")
NOT = re.compile(r"\bnot\s*の短縮形$")
INFLECTION = re.compile(r"^(.+?)\s*の\s*([過去現在分詞一二三人称単数複数直説法比較級最上形・、,()（）\s]+)$")
INFLECTION_KINDS = [(re.compile(r"過去|分詞|人称|現在形"), ("他", "自", "助"), "変化形 (動詞)"),
                    (re.compile(r"比較級|最上級"), ("形", "副"), "変化形 (比較)"),
                    (re.compile(r"複数"), ("名",), "変化形 (複数)")]
RULE_ETYMOLOGY = "方針 (人): 語源の説明だけの区分は品詞を付けない"
RULE_REFERENCE = "方針 (人): 「=X」だけの区分は品詞を付けない (参照先で分かる)"
RULE_ENGLISH = "方針 (人): 訳語が英語だけの区分 (略語の展開など) は品詞を付けない (英語の語で分かる)"
RULE_NOT = "方針 (PLAN 1.5): be 動詞・助動詞と not の短縮形は 助"


def rule_any(word, sense, pair):
    """両モデルで決まった区分にも当てる規則 (語源・参照・英語)。(記号, 理由) または None。
    n't の短縮形と、どちらかのモデルが 縮 とした区分は、参照・英語の規則から除く
    (縮 かどうかは人が決める。'twas =it was は 縮)。"""
    s = LABELS.sub("", sense).strip()
    if ETYMOLOGY.search(s) and not re.search(r"[,;・]", s):  # 訳語の後に語源を添えたもの (honcho 1) は除く
        return NO_POS, RULE_ETYMOLOGY
    if word.endswith("n't") or "縮" in pair:
        return None
    t = re.sub(r"\s*\{[^}]*\}\s*(\d*)", r" \1", s).replace("『", "").replace("』", "").strip()
    m = REFERENCE.fullmatch(t)
    if m and not CJK.search(m.group(1)):
        return NO_POS, RULE_REFERENCE
    if s and not s.startswith("=") and re.search(r"[A-Za-z]", s) and not CJK.search(s):
        return NO_POS, RULE_ENGLISH
    return None


def first_pos(pos, allowed):
    """品詞列のうち allowed に入る最初の区分の (品詞, 区分番号)。その区分より前に、
    決まっていない区分 (?・-・2 つの記号で allowed に掛かるもの) があれば (None, 番号)。"""
    for j, p in enumerate(pos, 1):
        parts = p.split(",")
        if p in (UNDECIDED, NO_POS) or (len(parts) > 1 and set(parts) & set(allowed)):
            return None, j
        if p in allowed:
            return p, j
    return None, None


def rule_undecided(word, sense, effective, spell):
    """両モデルで決まらなかった区分に当てる規則 (not の短縮形・変化形)。(記号, 理由) または None。"""
    s = LABELS.sub("", sense).strip()
    if word.endswith("n't") and NOT.search(s):
        return "助", RULE_NOT
    m = INFLECTION.match(s)
    if not m or s.startswith("="):
        return None
    name = m.group(1).strip()
    base = spell.get(name) or next((spell[n.strip()] for n in name.split(",") if n.strip() in spell), None)
    if not base or base == word or base not in effective:
        return None
    for pattern, allowed, label in INFLECTION_KINDS:
        if pattern.search(m.group(2)):
            p, j = first_pos(effective[base], allowed)
            return (p, f"方針 (PLAN 1.5): {label}は元の語の最初の該当区分 ({base} {j})") if p else None
    return None


def rules_main(args):
    decided = load_decisions()
    a = load_records(args.a, parse_letters(None), None)
    b = load_records(args.b, parse_letters(None), None)
    # 区分ごとの決まった品詞 (採否の記録、なければ両モデルの一致、どちらもなければ ?)
    effective, spell = {}, {}
    for key, ra in a.items():
        if (rb := b.get(key)) is None:
            continue
        word = key[1]
        senses = split_senses(ra["meaning"])
        pos = []
        for i, (pa, pb) in enumerate(zip(ra["pos"], rb["pos"]), 1):
            d = decided.get((word, senses[i - 1], "品詞"))
            pos.append(d["値"] if d and d["値"] else pa if pa == pb else UNDECIDED)
        effective[word] = pos
        for name in word.split(","):
            spell.setdefault(name.strip(), word)
    out = []
    for key, ra in a.items():
        if (rb := b.get(key)) is None:
            continue
        word = key[1]
        senses = split_senses(ra["meaning"])
        for i, (pa, pb) in enumerate(zip(ra["pos"], rb["pos"]), 1):
            sense = senses[i - 1]
            if (word, sense, "品詞") in decided:
                continue
            got = rule_any(word, sense, (pa, pb))
            if not got and pa != pb:
                got = rule_undecided(word, sense, effective, spell)
            if not got or (pa == pb == got[0]):
                continue
            out.append([word, sense, "品詞", "", "規則:" + got[0], got[0], got[1], "", now()])
            print(f"{word}\t{i}\t{pa}\t{pb}\t{got[0]}\t{got[1]}\t{sense}")
    summary = {}
    for row in out:
        label = re.sub(r" \([^()]* \d+\)$", "", row[6])
        summary[label] = summary.get(label, 0) + 1
    for label, n in sorted(summary.items(), key=lambda x: -x[1]):
        print(f"{n}\t{label}", file=sys.stderr)
    print(f"{len(out)} 区分", file=sys.stderr)
    if args.write and out:
        with open(DECISIONS, "a", encoding="utf-8") as f:
            for row in out:
                f.write("\t".join(row) + "\n")
        print(f"記録した: {DECISIONS}", file=sys.stderr)


def final_symbol(decisions, word, sense, i, ra, rb):
    """区分の品詞を決める。採否の記録 (出させ直しのものは後の記録がなければ)、
    なければ両モデルの一致、片方の記録しかなければその値。決まらなければ ?。"""
    d = decisions.get((word, sense, "品詞"))
    if d and d["値"] and is_decided(decisions, word, sense, "品詞", ra, rb):
        return d["値"]
    va = ra["pos"][i - 1] if ra else None
    vb = rb["pos"][i - 1] if rb else None
    if ra and rb:
        return va if va == vb else UNDECIDED
    return va or vb or UNDECIDED


def sort_symbol(sym):
    """兼ねる記号を 1.2 の表の順 (POS の並び) にする。"""
    if "," not in sym:
        return sym
    return ",".join(sorted(sym.split(","), key=POS.index))


def data_main(args):
    decisions = load_decisions()
    n_lines = n_senses = n_undecided = 0
    with open(args.output, "w", encoding="utf-8") as f:
        for letter in parse_letters(None):
            da = load_tagged(os.path.join(WORK, args.a, "tag", f"{letter}.jsonl"))
            db = load_tagged(os.path.join(WORK, args.b, "tag", f"{letter}.jsonl"))
            for _, word, meaning in read_src(letter):
                ra, rb = da.get((word, meaning)), db.get((word, meaning))
                ra = ra if ra and "pos" in ra else None
                rb = rb if rb and "pos" in rb else None
                senses = split_senses(meaning)
                syms = [sort_symbol(final_symbol(decisions, word, s, i, ra, rb))
                        for i, s in enumerate(senses, 1)]
                f.write("\t".join([word] + syms) + "\n")
                n_lines += 1
                n_senses += len(syms)
                n_undecided += syms.count(UNDECIDED)
    print(f"{n_lines} 行 {n_senses} 区分 (? {n_undecided}) を書き出した: {args.output}", file=sys.stderr)


# sync: pos.tsv を今の src/ に合わせる

# 品詞のタグ (tags.tsv の「品詞」) と pos.tsv の記号。《接頭》《接尾》は区分の先頭にない
POS_TAGS = {
    "名": "名", "代": "代", "動": "動", "自": "自", "他": "他", "形": "形", "副": "副",
    "前": "前", "接": "接", "間": "間", "助": "助",
}
VERBS = {"他", "自", "他,自", "動"}
NOUN_VALUES = {"名", "-", "固"}
# 名詞の区分の細かい値 (《名》のタグがあっても 名 に戻さない。固 は scan.py uc の固有名詞)
NOUN_DETAILS = {"U", "C", "U,C", "C,U", "固"}

# 区分の数が変わった見出し: 今の区分ごとの、元の区分の番号
SPLITS = {
    # tag の記録では「…必然,当然のこと・必要品〈C〉…」が 1 区分だった
    "necessity": [0, 0, 1],
    # 注記だけの 8 番目《+of+名》を 7 番目に統合した (人の判断)。7 番目の値を残す
    "review": [0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11],
}

# 値が 略 の区分で、展開が名詞と分かる形: 元素記号と州名 (「諸州」などに当たらないよう州の前はカタカナ)
ABBR_NOUNS = re.compile(r"の化学記号|[ァ-ヴー]州")

# 注記だけの区分で品詞を示す注記
GRAMMAR_NOTES = {
    "関係代名詞": "代", "疑問代名詞": "代", "関係副詞": "副", "疑問副詞": "副", "関係形容詞": "形",
}

# 不定詞に付く to の用法を示す、区分の先頭の注記
INFINITIVE = {"名詞的用法", "形容詞的用法", "副詞的用法", "独立用法", "文全体を修飾する慣用語句"}

# 区分の先頭のタグの並びと (…) の後に続くタグの並びの位置
AFTER_PAREN = re.compile(r"(\s*《[^《》]*》)*\s*\([^()]*\)")


def count_value(tags):
    """先頭のタグの《U》《C》を src/ の順に、重なりを除いて「,」でつなぐ。なければ None。"""
    seen = []
    for t in tags:
        if t in COUNT_TAGS and t not in seen:
            seen.append(t)
    return ",".join(seen) or None


def update(word, senses, values, stats, report):
    if len(senses) != len(values):
        if word not in SPLITS or len(SPLITS[word]) != len(senses):
            sys.exit(f"区分の数が合わない: {word} (src/ {len(senses)}、pos.tsv {len(values)})")
        values = [values[i] for i in SPLITS[word]]
        stats["区分の数"] += 1
    result = []
    for i, (sense, value) in enumerate(zip(senses, values)):
        tags = lead_tags(sense)
        if tags[:1] == ["略"]:
            tags = tags[1:]  # 《略》は品詞のタグより前に置く
        new = value
        run = []  # 先頭に並ぶ品詞のタグ (《形》《副》は 形,副)
        for t in tags:
            if t not in POS_TAGS:
                break
            run.append(POS_TAGS[t])
        if len(run) > 1 and sort_symbol(",".join(run)) == value:
            pass
        elif tags and tags[0] in POS_TAGS:
            tag = POS_TAGS[tags[0]]
            if tag == "動":
                if value in VERBS:
                    pass
                elif value == "-":
                    new = "動"
                else:
                    report.append((word, i, "《動》", value, sense))
            elif value != tag and not (tag == "名" and value in NOUN_DETAILS):
                new = tag
        count = count_value(tags)
        if not count and (m := AFTER_PAREN.match(sense)):
            count = count_value(lead_tags(sense[m.end():]))
        if not count:
            count = count_value(trailing_tags(sense, COUNT_TAGS + LABEL_TAGS)[1])
        if count:
            if new in NOUN_VALUES:
                new = count
            elif new not in ("U", "C", "U,C", "C,U"):
                report.append((word, i, f"《{'》《'.join(count.split(','))}》", new, sense))
        if new == "略" and ABBR_NOUNS.search(sense):
            new = "名"
        if new == "縮" and word.endswith("n't"):
            new = "助"
        elif new == "縮" and word == "O'":
            new = "前"
        elif new == "-" and word == "the" and NOTE_ONLY.fullmatch(sense):
            new = "冠"
        elif new == "-" and "の化学記号" in sense:
            new = "名"
        elif new == "-" and NOTE_ONLY.fullmatch(sense):
            notes = [GRAMMAR_NOTES[t] for t in tags if t in GRAMMAR_NOTES]
            if len(set(notes)) == 1:
                new = notes[0]
        if word == "to" and tags and tags[0] in INFINITIVE:
            new = "-"
        if new != value:
            stats[(value, new)] += 1
        result.append(new)
    return result


def sync_main(args):
    pos = dict(read_pos(args.pos))
    stats, report, out = collections.Counter(), [], []
    for letter in LETTERS:
        for _, word, meaning in read_src(letter):
            if word not in pos:
                sys.exit(f"pos.tsv にない見出し: {word}")
            values = update(word, split_senses(meaning), pos.pop(word), stats, report)
            out.append("\t".join([word] + values))
    if pos:
        sys.exit(f"src/ にない見出し: {', '.join(list(pos)[:10])}")

    print("変わる区分 (前 → 後):")
    for key, n in sorted(stats.items(), key=lambda kv: (-kv[1], str(kv[0]))):
        label = key if isinstance(key, str) else f"{key[0]} → {key[1]}"
        print(f"  {label}\t{n}")
    print(f"タグと値が合わない区分 (値を残す): {len(report)}")
    for word, i, tag, value, sense in report:
        print(f"  {word}\t{i + 1}\t{tag}\t{value}\t{sense}")

    if args.write:
        path = args.output or args.pos
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
        print(f"書き出した: {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("tag", help="ローカル LLM に区分ごとの品詞を付けさせる")
    p.add_argument("--provider", choices=PROVIDERS, default="strata")
    p.add_argument("--model", help="モデル名 (省略時は provider ごとの既定)")
    p.add_argument("--host", help="[http://]host[:port] (STRATA_HOST / OLLAMA_HOST より優先)")
    p.add_argument("--timeout", type=float, default=600)
    p.add_argument("--name", help="結果のディレクトリ名 (既定: strata→qwen, ollama→gemma)")
    p.add_argument("--retries", type=int, default=2, help="失敗した見出しを単独で送り直す回数")
    p.add_argument("--limit", type=int, help="処理する見出しの上限")
    p.add_argument("--dry-run", action="store_true", help="対象の数と最初のリクエストを表示して終了")
    p.add_argument("--words", help="対象の見出し語を 1 行 1 語で書いたファイル")
    p.add_argument("--letters", help="対象の文字 (例: a-c,x)。省略時は a〜z")
    p.add_argument("--batch-senses", type=int, default=40, help="1 回に送る区分数の目安")
    p.add_argument("--batch-lines", type=int, default=20, help="1 回に送る見出しの上限")
    p.set_defaults(func=tag_main)

    p = sub.add_parser("compare", help="2 つのモデルの tag の記録を突き合わせる")
    p.add_argument("--a", default="qwen", help="1 つ目の結果のディレクトリ名 (既定: qwen)")
    p.add_argument("--b", default="gemma", help="2 つ目の結果のディレクトリ名 (既定: gemma)")
    p.add_argument("--words", help="対象の見出し語を 1 行 1 語で書いたファイル")
    p.add_argument("--letters", help="対象の文字 (例: a-c,x)。省略時は a〜z")
    p.set_defaults(func=compare_main)

    p = sub.add_parser("decide", help="採否を記録する")
    p.add_argument("--a", default="qwen", help="1 つ目の結果のディレクトリ名 (既定: qwen)")
    p.add_argument("--b", default="gemma", help="2 つ目の結果のディレクトリ名 (既定: gemma)")
    p.add_argument("--file", help="採否を書いたファイル (省略時は標準入力)")
    p.set_defaults(func=decide_main)

    p = sub.add_parser("rules", help="人が決めた方針を規則として当てる")
    p.add_argument("--a", default="qwen", help="1 つ目の結果のディレクトリ名 (既定: qwen)")
    p.add_argument("--b", default="gemma", help="2 つ目の結果のディレクトリ名 (既定: gemma)")
    p.add_argument("--write", action="store_true", help="採否の記録に書く (省略時は表示だけ)")
    p.set_defaults(func=rules_main)

    p = sub.add_parser("export", help="採用した修正を fixes-pos.txt に書き出す")
    p.add_argument("--a", default="qwen", help="1 つ目の結果のディレクトリ名 (既定: qwen)")
    p.add_argument("--b", default="gemma", help="2 つ目の結果のディレクトリ名 (既定: gemma)")
    p.add_argument("-o", "--output", default=os.path.join(os.path.dirname(WORK), "fixes-pos.txt"),
                   help="書き出すファイル (既定: tools/text-fixes/fixes-pos.txt)")
    p.set_defaults(func=export_main)

    p = sub.add_parser("data", help="区分ごとの品詞を pos.tsv に書き出す")
    p.add_argument("--a", default="qwen", help="1 つ目の結果のディレクトリ名 (既定: qwen)")
    p.add_argument("--b", default="gemma", help="2 つ目の結果のディレクトリ名 (既定: gemma)")
    p.add_argument("-o", "--output", default=os.path.join(os.path.dirname(WORK), "pos.tsv"),
                   help="書き出すファイル (既定: tools/text-fixes/pos.tsv)")
    p.set_defaults(func=data_main)

    p = sub.add_parser("sync", help="pos.tsv を今の src/ に合わせる")
    p.add_argument("--pos", default=POS_PATH, help="入力の pos.tsv (既定: tools/text-fixes/pos.tsv)")
    p.add_argument("-o", "--output", help="書き出すファイル (既定: 入力と同じ)")
    p.add_argument("--write", action="store_true", help="書き出す (省略時は集計と報告だけ)")
    p.set_defaults(func=sync_main)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
