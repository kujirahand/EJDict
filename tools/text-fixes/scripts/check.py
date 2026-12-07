"""ejdict-hand の訳語の誤りを見付け、修正の記録 fixes.txt を作る (標準ライブラリのみ)。

サブコマンド (リポジトリの最上位で python3 tools/text-fixes/scripts/check.py <サブコマンド> ...):
  scan     誤りの候補を機械的に検出する。結果は 見出し語<TAB>区分<TAB>種類<TAB>出所<TAB>内容 の TSV
           (区分 0 は行全体に関わるもの)
  detect   ローカル LLM に誤りを探させ、work/<モデル>/detect.jsonl に保存する
  propose  issues.tsv の誤りを示してローカル LLM に修正後の行を出させ、work/<モデル>/fixes.jsonl に保存する。
           1 周目は、issues.tsv にあって fixes.txt にまだない見出し語すべて。2 周目以降は、
           前の周で却下した見出し語 (decisions.tsv) だけを、前の周の案と却下の理由を添えて送り直す
  compare  2 つのモデルの修正案 (--detect なら検出) を突き合わせ、判定用の一覧を work/ に作る
  decide   採否を decisions.tsv に記録し、採用した修正を fixes.txt に書き出す

区分は訳語を " / " で区切った各要素。ただし括弧の内側の " / " では区切らない
(例: acquaint の《acquaint 人 with … / acquaint 人 of …》)。
括弧の対応が行全体で崩れている場合は、括弧を無視して単純に " / " で区切る。

issues.tsv: 確認して誤りと判定したもの (見出し語<TAB>区分<TAB>種類、1 行目は見出し)。
detect と propose の結果は見出し語と元の訳語 (propose は周も) で照合するので、途中で止めても続きから再開できる。
LLM のプロンプトは PROMPT.md の、サブコマンドと同じ名前の節。

decide の入力は 見出し語<TAB>採用<TAB>理由[<TAB>説明] の TSV (1 行目は見出し)。採用は 一致・qwen・gemma・却下。
  理由は、qwen・gemma なら採らなかった方の案の問題、却下なら次の周で直してほしいこと。一致は空でよい。
  説明は、採用した修正を読む人に向けた修正の理由。修正前後の行と種類だけでは意図が分からないもの
  (区分の削除、訳語の書き換えなど) に書き、fixes.txt の理由の行になる。
  decisions.tsv (周<TAB>見出し語<TAB>採用<TAB>理由<TAB>説明) に記録し、同じ周・見出し語の行は置き換える。
  採用した修正は、修正前の行を src/、修正後の行を work/<モデル>/fixes.jsonl の案から取り、
  主な誤りの種類 (KINDS の順で最初のもの) の節に入れて fixes.txt 全体を書き直す。
  既存の修正は fixes.txt から読み直すので、人が直した修正はそのまま残る (同じ見出し語を判定し直したときを除く)。

使い方:
  python3 tools/text-fixes/scripts/check.py scan -o 候補.tsv
  OLLAMA_HOST=host python3 tools/text-fixes/scripts/check.py detect --provider ollama --words 語.txt
  STRATA_HOST=host python3 tools/text-fixes/scripts/check.py propose --provider strata -r 1
  python3 tools/text-fixes/scripts/check.py compare -r 1
  python3 tools/text-fixes/scripts/check.py decide -r 1 判定.tsv
"""

import argparse
import collections
import csv
import difflib
import json
import os
import re
import sys
import time

from apply import FIXES, SECTIONS, head, parse_fixes, src_file, write_fixes
from llm import PROVIDERS, chat, content_of

# このスクリプトは tools/text-fixes/scripts/ にあり、データは tools/text-fixes/ に置く
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(HERE))
ISSUES = os.path.join(HERE, "issues.tsv")
DECISIONS = os.path.join(HERE, "decisions.tsv")
WORK = os.path.join(HERE, "work")
PROMPTS = os.path.join(HERE, "PROMPT.md")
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

assert sorted(SECTIONS) == sorted(KINDS)

MODELS = ("qwen", "gemma")
DEFAULT_NAMES = {"strata": "qwen", "ollama": "gemma"}

# detect で探させる誤りの種類。括弧の対応は check.py で機械的に検出できるので LLM には判定させない
DETECT_KINDS = {k: v for k, v in KINDS.items() if k not in ("括弧", "括弧の巻き込み")}

# 出力の上限 (トークン)。繰り返しに入って止まらなくなるのを打ち切る。
# 修正後の行は元の行と同じくらいの長さなので、元の行の文字数の 2 倍に余裕を足す
MAX_TOKENS_BASE = 300

MAX_TOKENS_PER_CHAR = 2

DECISION_COLUMNS = ["周", "見出し語", "採用", "理由", "説明"]

ADOPTIONS = ("一致",) + MODELS + ("却下",)


CHECK_HEADER = ["見出し語", "区分", "種類", "出所", "内容"]

# (automobile)電車 のように、英語の言い換えの直後に区切りなしで別の訳語が続く形
RE_MISSING_SEP = re.compile(r"\([A-Za-z][A-Za-z .,'\-]*\)(?=[一-鿿゠-ヿ『])")

# 「・」が意味区分の区切りとして使われている形 (直後に《C》《法》 や用法の注記が続く、または末尾)
RE_DOT_SEP = re.compile(r"・(?=《(?:[CU]》|法》|哲》|医》|植》|彫》|略》|議会》|校正》|コンピュータ》|インターネットで使われる略語》|複数形|しばしば|単数|補語|名詞の前|the |a |副詞))|・$")

# 注記や括弧書きだけで訳語のない区分 (《…》だけの区分は機能語の用法説明として正当なことが多いので含めない)
RE_NOTES_ONLY = re.compile(r"(?:\([^()]*\)|〈[^〈〉]*〉|《[^《》]*》|\{[^{}]*\}|\s)*")

RE_USAGE_ONLY = re.compile(r"(?:《[^《》]*》|\s)+")

# 日本語の文字
JA = r"[ぁ-ゟ゠-ヿ一-鿿々〆]"

# 括弧の外で、日本語の訳語どうしが " / " でなく空白で区切られている形
RE_SPACE_SEP = re.compile(JA + r"[)）』〉]?[ 　]+[(（『〈]?" + JA)

# 辞書の訳語でない、です・ます調の文
RE_POLITE = re.compile(r"(?:です|でしょう|ません|ください|[しりきいけてれめべぎじちにひみえせねび]ます)(?=[。、,;・]|$)")

# 『』で強調した日本語の末尾に読点が入った形 (《+『名,』+…》の構文表示は正当)
RE_COMMA_IN_EMPH = re.compile(r"『(?!名,』)[^』]*" + JA + r"[^』]*,』")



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


def read_tsv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def load_issues():
    """{見出し語: [(区分, 種類), ...]}。ファイルがなければ空。"""
    issues = {}
    if not os.path.exists(ISSUES):
        return issues
    for row in read_tsv(ISSUES):
        if row["種類"] not in KINDS:
            sys.exit(f"issues.tsv: 不明な種類: {row['見出し語']}: {row['種類']}")
        item = (int(row["区分"]), row["種類"])
        lst = issues.setdefault(row["見出し語"], [])
        if item not in lst:
            lst.append(item)
    for lst in issues.values():
        lst.sort()
    return issues


def src_lines():
    """src/ の (見出し語, 訳語) を a〜z の順にすべて返す。"""
    for letter in LETTERS:
        for _, word, meaning in read_src(letter):
            yield word, meaning


def src_order():
    return {word: i for i, (word, _) in enumerate(src_lines())}


def load_decisions():
    """{(見出し語, 周): {"採用": ..., "理由": ..., "説明": ...}}。ファイルがなければ空。"""
    if not os.path.exists(DECISIONS):
        return {}
    return {(r["見出し語"], int(r["周"])): r for r in read_tsv(DECISIONS)}


def load_records(name):
    """work/<name>/fixes.jsonl の修正案を {(周, 見出し語, 元の訳語): 記録} で返す。"""
    path = os.path.join(WORK, name, "fixes.jsonl")
    recs = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                recs[(rec["round"], rec["word"], rec["meaning"])] = rec
    return recs


def top_level(text):
    """括弧の外側の文字だけを残す。"""
    out, depth = [], 0
    for ch in text:
        if ch in PAIRS:
            depth += 1
        elif ch in CLOSES:
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def depth_at(text, pos):
    """text[pos] の直後での括弧の深さ。"""
    depth = 0
    for ch in text[:pos + 1]:
        if ch in PAIRS:
            depth += 1
        elif ch in CLOSES:
            depth -= 1
    return depth


def check_line(word, meaning):
    """1 行を検査し、(区分番号, 種類, 内容) を返す。"""
    senses = split_senses(meaning)
    if len(senses) != len(split_naive(meaning)):
        yield 0, "括弧内の区切り", meaning
    if "/" in meaning.replace(SEP, ""):
        yield 0, "区切り以外の/", meaning
    seen = collections.Counter(s for s in senses if s)
    for s, n in seen.items():
        if n > 1:
            yield senses.index(s) + 1, "重複した区分", s
    for i, s in enumerate(senses, 1):
        if not s.strip():
            yield i, "空の区分", s
            continue
        if not is_balanced(s):
            yield i, "括弧の不整合", s
        if RE_NOTES_ONLY.fullmatch(s) and not RE_USAGE_ONLY.fullmatch(s):
            yield i, "注記だけの区分", s
        if any(depth_at(s, m.end() - 1) == 0 for m in RE_MISSING_SEP.finditer(s)):
            yield i, "区切りの不足の疑い", s
        if RE_DOT_SEP.search(s):
            yield i, "中黒区切りの疑い", s
        top = top_level(s)
        if RE_SPACE_SEP.search(top):
            yield i, "空白区切りの疑い", s
        if RE_POLITE.search(top):
            yield i, "です・ます調", s
        if s.startswith("・"):
            yield i, "先頭の中黒", s
        if s.startswith(("を", "'")):
            yield i, "先頭の「を」", s
        if s.rstrip().endswith("を") and not s.rstrip().endswith("…を"):
            yield i, "末尾の「を」", s
        if re.search(r"[^A-Za-z.]\.$", s):
            yield i, "末尾のピリオド", s
        if RE_COMMA_IN_EMPH.search(s):
            yield i, "『』内の読点", s


def check(letters, words=None):
    for letter in letters:
        for _, word, meaning in read_src(letter):
            if words is not None and word not in words:
                continue
            for i, kind, text in check_line(word, meaning):
                yield [word, str(i), kind, "検査", text]


def scan_main(args):
    words = None
    if args.words:
        with open(args.words, encoding="utf-8") as f:
            words = {line.rstrip("\n") for line in f if line.strip()}
    rows = list(check(parse_letters(args.letters), words))
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            for row in [CHECK_HEADER] + rows:
                f.write("\t".join(row) + "\n")
    for kind, n in collections.Counter(r[2] for r in rows).most_common():
        print(f"{n:6d}  {kind}", file=sys.stderr)


def load_prompt(name):
    """PROMPT.md の「## <name>」の節の文を返す。"""
    sections, current = {}, None
    with open(PROMPTS, encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                current = line[3:].strip()
                sections[current] = []
            elif current is not None:
                sections[current].append(line)
    if name not in sections:
        sys.exit(f"PROMPT.md に「## {name}」の節がない")
    # 本文との間を 1 行空ける
    return "".join(sections[name]).strip() + "\n\n"


def call(prompt, body, meaning, args):
    """プロンプトと本文を送り、(返答, エラー) を返す。通信の失敗は CallError。"""
    max_tokens = MAX_TOKENS_BASE + MAX_TOKENS_PER_CHAR * len(meaning)
    try:
        # temperature は指定しない (サーバーの既定値)。0 にすると繰り返しに入りやすい
        res = chat([{"role": "user", "content": prompt + body}],
                   provider=args.provider, model=args.model, host=args.host,
                   timeout=args.timeout, max_tokens=max_tokens)
    except Exception as e:
        # 通信の失敗はデータの問題ではないので記録せずに止める (再実行で続きから)
        raise CallError(e) from e
    if res["choices"][0].get("finish_reason") == "length":
        return None, f"出力が上限 ({max_tokens}) で打ち切られた"
    return content_of(res), None


def make_body(word, meaning, issues, previous=None):
    lines = [f"見出し語: {word}", "訳語 (区分ごと):"]
    lines += [f"{i}. {s}" for i, s in enumerate(split_senses(meaning), 1)]
    lines.append("指摘された問題:")
    for i, kind in issues:
        where = f"区分 {i}" if i else "行全体"
        lines.append(f"- {where}: {kind} ({KINDS[kind]})")
    if previous:
        lines.append("前回の修正案 (採用されなかった):")
        for model, fixed in previous["proposals"]:
            lines.append(f"- {model}: {fixed}")
        if previous["reason"]:
            lines.append(f"採用されなかった理由: {previous['reason']}")
    lines += ["元の行:", f"{word}\t{meaning}"]
    return "\n".join(lines) + "\n"


def parse_response(text, word, issues):
    """返答から修正後の行を取り出す。形式が不正ならエラー文字列を返す。"""
    lines = [l for l in text.strip().splitlines() if l.strip() and not l.startswith("```")]
    if len(lines) != 1:
        return None, f"行の数が 1 でない ({len(lines)})"
    head, sep, meaning = lines[0].partition("\t")
    if not sep or not meaning.strip():
        return None, "見出し語と訳語がタブで区切られていない"
    if "\t" in meaning:
        return None, "タブが多い"
    if head.strip() != word and not any(k == "見出し語の綴りの誤り" for _, k in issues):
        return None, f"見出し語が変わった: {head}"
    return f"{head.strip()}\t{meaning.strip()}", None


class CallError(Exception):
    pass


def propose(task, prompt, args):
    body = make_body(task["word"], task["meaning"], task["issues"], task["previous"])
    text, err = call(prompt, body, task["meaning"], args)
    if err:
        return None, err
    return parse_response(text, task["word"], task["issues"])


def targets(round_):
    """その周で送る見出し語を src/ の順に返す。"""
    issues = load_issues()
    decisions = load_decisions()
    done = {head(e["before"]) for e in parse_fixes()}
    prev = {}
    if round_ > 1:
        for name in MODELS:
            for (r, w, m), rec in load_records(name).items():
                if r == round_ - 1 and "fixed" in rec:
                    prev.setdefault((w, m), []).append((name, rec["fixed"]))
    for word, meaning in src_lines():
        if word not in issues:
            continue
        previous = None
        if round_ == 1:
            if word in done:
                continue
        else:
            d = decisions.get((word, round_ - 1))
            if not d or d["採用"] != "却下":
                continue
            previous = {"proposals": prev.get((word, meaning), []), "reason": d.get("理由", "")}
        yield {"word": word, "meaning": meaning, "issues": issues[word], "previous": previous}


def propose_round(round_, args, prompt, words, name):
    """1 つの周を処理し、失敗した見出しの数を返す。"""
    done = load_records(name)
    todo = []
    for task in targets(round_):
        if words is not None and task["word"] not in words:
            continue
        rec = done.get((round_, task["word"], task["meaning"]))
        if rec and "error" not in rec:
            continue
        todo.append(task)
    if args.limit is not None:
        todo = todo[:args.limit]
    label = f"{round_} 周目"
    if args.dry_run:
        print(f"{label}: 対象 {len(todo)} 語", file=sys.stderr)
        if todo:
            t = todo[0]
            print(prompt + make_body(t["word"], t["meaning"], t["issues"], t["previous"]))
        return 0
    if not todo:
        print(f"{label}: 対象なし", file=sys.stderr)
        return 0

    n_err = 0
    t0 = time.time()
    with open(os.path.join(WORK, name, "fixes.jsonl"), "a", encoding="utf-8") as out:
        for k, task in enumerate(todo, 1):
            for _ in range(1 + args.retries):
                fixed, err = propose(task, prompt, args)
                if fixed:
                    break
            rec = {"round": round_, "word": task["word"], "meaning": task["meaning"],
                   "issues": [list(x) for x in task["issues"]]}
            if fixed:
                rec["fixed"] = fixed
            else:
                rec["error"] = err
                n_err += 1
                print(f"  失敗: {task['word']}: {err}", file=sys.stderr)
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            if k % 10 == 0 or k == len(todo):
                print(f"{label}: {k}/{len(todo)} (失敗 {n_err}) {time.time() - t0:.0f}s",
                      file=sys.stderr, flush=True)
    return n_err


def diff(a, b):
    """a から b への差分を [-削除-]{+追加+} の形で示す。"""
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(a[i1:i2])
        else:
            if i1 < i2:
                out.append(f"[-{a[i1:i2]}-]")
            if j1 < j2:
                out.append(f"{{+{b[j1:j2]}+}}")
    return "".join(out)


def removed_chars(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(i2 - i1 for op, i1, i2, _, _ in sm.get_opcodes() if op in ("delete", "replace"))


def checks(word, meaning, fixed):
    """修正案の自動検査。注意点の文字列のリストを返す。"""
    notes = []
    fword, _, fmeaning = fixed.partition("\t")
    if fixed == f"{word}\t{meaning}":
        return ["変更なし"]
    before = collections.Counter(k for _, k, _ in check_line(word, meaning))
    after = collections.Counter(k for _, k, _ in check_line(fword, fmeaning))
    fixed_kinds = before - after
    new_kinds = after - before
    if fixed_kinds:
        notes.append("検査で消えた: " + ", ".join(f"{k}×{n}" for k, n in fixed_kinds.items()))
    if new_kinds:
        notes.append("検査で増えた: " + ", ".join(f"{k}×{n}" for k, n in new_kinds.items()))
    remain = after & before
    if remain:
        notes.append("検査で残った: " + ", ".join(f"{k}×{n}" for k, n in remain.items()))
    notes.append(f"区分 {len(split_senses(meaning))}→{len(split_senses(fmeaning))}")
    n = removed_chars(meaning, fmeaning)
    if n:
        notes.append(f"削除・置換 {n} 字")
    if fword != word:
        notes.append(f"見出し語の変更: {word} → {fword}")
    return notes


def compare(args):
    recs = {m: load_records(m) for m in MODELS}
    decisions = load_decisions()
    groups = collections.defaultdict(list)
    for task in targets(args.round):
        word, meaning = task["word"], task["meaning"]
        got = {m: recs[m].get((args.round, word, meaning)) for m in MODELS}
        if not any(got.values()):
            continue
        if args.pending and (word, args.round) in decisions:
            continue
        fixed = {m: r.get("fixed") for m, r in got.items() if r}
        if len(fixed) == 2 and all(fixed.values()):
            status = "一致" if fixed["qwen"] == fixed["gemma"] else "不一致"
        elif len(fixed) < 2:
            status = "片方のみ処理済み"
        else:
            status = "失敗あり"
        groups[status].append((word, meaning, task["issues"], got))

    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, f"fixes-round{args.round}.txt")
    with open(path, "w", encoding="utf-8") as f:
        for status in ("一致", "不一致", "失敗あり", "片方のみ処理済み"):
            for word, meaning, issues, got in groups[status]:
                f.write(f"## {word} [{status}]\n")
                f.write("指摘: " + ", ".join(f"{i}:{k}" for i, k in issues) + "\n")
                f.write(f"元: {meaning}\n")
                models = MODELS[:1] if status == "一致" else MODELS
                for m in models:
                    r = got.get(m)
                    label = "両方" if status == "一致" else m
                    if r is None:
                        f.write(f"{label}: (未処理)\n")
                    elif "error" in r:
                        f.write(f"{label}: (失敗) {r['error']}\n")
                    else:
                        fword, _, fmeaning = r["fixed"].partition("\t")
                        f.write(f"{label}: {diff(meaning, fmeaning)}\n")
                        f.write(f"  検査: {' / '.join(checks(word, meaning, r['fixed']))}\n")
                f.write("\n")
    for status in ("一致", "不一致", "失敗あり", "片方のみ処理済み"):
        print(f"{len(groups[status]):6d}  {status}", file=sys.stderr)
    print(f"出力: {path}", file=sys.stderr)


def make_detect_body(word, meaning):
    lines = ["誤りの種類:"]
    lines += [f"- {kind}: {desc}" for kind, desc in DETECT_KINDS.items()]
    lines += [f"見出し語: {word}", "訳語 (区分ごと):"]
    lines += [f"{i}. {s}" for i, s in enumerate(split_senses(meaning), 1)]
    lines += ["元の行:", f"{word}\t{meaning}"]
    return "\n".join(lines) + "\n"


def parse_detect(text, meaning):
    """返答から [[区分, 種類, 内容], ...] を取り出す。形式が不正ならエラー文字列を返す。"""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip() and not l.startswith("```")]
    if lines == ["なし"]:
        return [], None
    n = len(split_senses(meaning))
    found = []
    for line in lines:
        cols = line.split("\t")
        if len(cols) != 3:
            return None, f"「区分<TAB>種類<TAB>内容」の行でない: {line}"
        i, kind, note = cols[0].strip(), cols[1].strip(), cols[2].strip()
        if not i.isdigit() or not 0 <= int(i) <= n:
            return None, f"区分番号が不正: {line}"
        if kind not in DETECT_KINDS:
            return None, f"種類が不正: {line}"
        found.append([int(i), kind, note])
    if not found:
        return None, "空の返答"
    return found, None


def load_detected(name):
    """work/<name>/detect.jsonl を {(見出し語, 訳語): 記録} で返す。"""
    path = os.path.join(WORK, name, "detect.jsonl")
    recs = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                recs[(rec["word"], rec["meaning"])] = rec
    return recs


def detect_targets(args):
    words = read_words(args.words)
    letters = set(parse_letters(args.letters))
    for word, meaning in src_lines():
        if words is not None and word not in words:
            continue
        if args.letters and src_file(word)[0] not in letters:
            continue
        yield {"word": word, "meaning": meaning}


def detect_main(args):
    prompt = load_prompt("detect")
    name = args.name or DEFAULT_NAMES[args.provider]
    os.makedirs(os.path.join(WORK, name), exist_ok=True)
    done = load_detected(name)
    todo = [t for t in detect_targets(args)
            if "error" in done.get((t["word"], t["meaning"]), {"error": ""})]
    if args.limit is not None:
        todo = todo[:args.limit]
    if args.dry_run:
        print(f"検出: 対象 {len(todo)} 語", file=sys.stderr)
        if todo:
            print(prompt + make_detect_body(todo[0]["word"], todo[0]["meaning"]))
        return
    n_err = n_found = 0
    t0 = time.time()
    try:
        with open(os.path.join(WORK, name, "detect.jsonl"), "a", encoding="utf-8") as out:
            for k, task in enumerate(todo, 1):
                for _ in range(1 + args.retries):
                    text, err = call(prompt, make_detect_body(task["word"], task["meaning"]),
                                     task["meaning"], args)
                    found = None
                    if text is not None:
                        found, err = parse_detect(text, task["meaning"])
                    if found is not None:
                        break
                rec = dict(task)
                if found is not None:
                    rec["issues"] = found
                    n_found += bool(found)
                else:
                    rec["error"] = err
                    n_err += 1
                    print(f"  失敗: {task['word']}: {err}", file=sys.stderr)
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                out.flush()
                if k % 10 == 0 or k == len(todo):
                    print(f"検出: {k}/{len(todo)} (指摘あり {n_found}, 失敗 {n_err}) {time.time() - t0:.0f}s",
                          file=sys.stderr, flush=True)
    except CallError as e:
        print(f"呼び出しの失敗で中断: {e.__cause__}", file=sys.stderr)
        sys.exit(2)
    sys.exit(1 if n_err else 0)


def compare_detect(args):
    """2 つのモデルの検出を突き合わせ、指摘のある見出しを work/detect.txt に並べる。"""
    recs = {m: load_detected(m) for m in MODELS}
    issues = load_issues()
    rows = []
    for task in detect_targets(args):
        key = (task["word"], task["meaning"])
        got = {m: recs[m].get(key) for m in MODELS}
        flagged = [m for m, r in got.items() if r and r.get("issues")]
        failed = [m for m, r in got.items() if r and "error" in r]
        if flagged or failed:
            rows.append((task, got))
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, "detect.txt")
    with open(path, "w", encoding="utf-8") as f:
        for task, got in rows:
            word, meaning = task["word"], task["meaning"]
            f.write(f"## {word}{' [issues.tsv にあり]' if word in issues else ''}\n")
            for i, s in enumerate(split_senses(meaning), 1):
                f.write(f"{i}. {s}\n")
            for m in MODELS:
                r = got[m]
                if r is None:
                    f.write(f"{m}: (未処理)\n")
                elif "error" in r:
                    f.write(f"{m}: (失敗) {r['error']}\n")
                elif not r["issues"]:
                    f.write(f"{m}: なし\n")
                else:
                    for i, kind, note in r["issues"]:
                        f.write(f"{m}: {i}:{kind}: {note}\n")
            found = list(check_line(word, meaning))
            if found:
                f.write("check.py: " + ", ".join(f"{i}:{k}" for i, k, _ in found) + "\n")
            f.write("\n")
    print(f"指摘のある見出し {len(rows)}", file=sys.stderr)
    print(f"出力: {path}", file=sys.stderr)


def read_words(path):
    if not path:
        return None
    with open(path, encoding="utf-8") as f:
        return {line.rstrip("\n") for line in f if line.strip()}


def propose_main(args):
    prompt = load_prompt("propose")
    words = read_words(args.words)
    name = args.name or DEFAULT_NAMES[args.provider]
    os.makedirs(os.path.join(WORK, name), exist_ok=True)
    n_err = 0
    try:
        for round_ in args.round or [1]:
            n_err += propose_round(round_, args, prompt, words, name)
    except CallError as e:
        print(f"呼び出しの失敗で中断: {e.__cause__}", file=sys.stderr)
        sys.exit(2)
    sys.exit(1 if n_err else 0)


def write_decisions(rows):
    order = src_order()
    rows.sort(key=lambda r: (int(r["周"]), order.get(r["見出し語"], len(order))))
    with open(DECISIONS, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, DECISION_COLUMNS, delimiter="\t", quoting=csv.QUOTE_NONE,
                           lineterminator="\n", restval="")
        w.writeheader()
        w.writerows(rows)


def decide(args):
    issues = load_issues()
    src = dict(src_lines())
    recs = {m: load_records(m) for m in MODELS}

    new, errors = [], []
    for r in read_tsv(args.decisions):
        word, adopt, reason = r["見出し語"], r["採用"], (r["理由"] or "").strip()
        note = (r.get("説明") or "").strip()
        if adopt not in ADOPTIONS:
            errors.append(f"{word}: 採用が不正: {adopt}")
            continue
        if adopt != "一致" and not reason:
            errors.append(f"{word}: 理由がない")
            continue
        if word not in issues or word not in src:
            errors.append(f"{word}: issues.tsv または src/ にない")
            continue
        got = {m: recs[m].get((args.round, word, src[word]), {}).get("fixed") for m in MODELS}
        after = None
        if adopt == "一致":
            if not got["qwen"] or got["qwen"] != got["gemma"]:
                errors.append(f"{word}: 両方の案が一致していない")
                continue
            after, reason = got["qwen"], ""
        elif adopt != "却下":
            after = got[adopt]
            if not after:
                errors.append(f"{word}: {adopt} の修正案がない")
                continue
        if note and not after:
            errors.append(f"{word}: 却下に説明がある")
            continue
        new.append({"row": {"周": str(args.round), "見出し語": word, "採用": adopt, "理由": reason, "説明": note},
                    "entry": after and {"kind": min((k for _, k in issues[word]), key=list(KINDS).index),
                                        "reason": note, "before": f"{word}\t{src[word]}", "after": after}})
    if errors:
        sys.exit("\n".join(errors))

    rows = read_tsv(DECISIONS) if os.path.exists(DECISIONS) else []
    keys = {(n["row"]["周"], n["row"]["見出し語"]) for n in new}
    rows = [r for r in rows if (r["周"], r["見出し語"]) not in keys] + [n["row"] for n in new]
    write_decisions(rows)

    # 今回の判定に含まれる見出し語は、採否にかかわらず以前の記録から外す (採用を却下に改めた場合を含む)
    redo = {n["row"]["見出し語"] for n in new}
    adopted = [n["entry"] for n in new if n["entry"]]
    write_fixes([e for e in parse_fixes() if head(e["before"]) not in redo] + adopted)
    print(f"{args.round} 周目: {len(new)} 語を記録 (採用 {len(adopted)}) → "
          f"{os.path.relpath(DECISIONS)}, {os.path.relpath(FIXES)}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)

    def add_conn(p):
        p.add_argument("--provider", choices=PROVIDERS, default="strata")
        p.add_argument("--model", help="モデル名 (省略時は provider ごとの既定)")
        p.add_argument("--host", help="[http://]host[:port] (STRATA_HOST / OLLAMA_HOST より優先)")
        p.add_argument("--timeout", type=float, default=600)
        p.add_argument("--name", help="結果のディレクトリ名 (既定: strata→qwen, ollama→gemma)")
        p.add_argument("--retries", type=int, default=2, help="失敗した見出しを送り直す回数")
        p.add_argument("--limit", type=int, help="処理する見出しの上限")
        p.add_argument("--dry-run", action="store_true", help="対象の数と最初のリクエストを表示して終了")

    p = sub.add_parser("scan", help="誤りの候補を機械的に検出する")
    p.add_argument("--letters", help="対象の文字 (例: a-c,x)。省略時は a〜z")
    p.add_argument("--words", help="対象の見出し語を 1 行 1 語で書いたファイル")
    p.add_argument("-o", "--output", help="TSV の出力先 (省略時は件数の集計のみ表示)")
    p.set_defaults(func=scan_main)

    p = sub.add_parser("detect", help="ローカル LLM に誤りを探させる")
    add_conn(p)
    p.add_argument("--words", help="対象の見出し語を 1 行 1 語で書いたファイル")
    p.add_argument("--letters", help="対象の文字 (例: a-c,x)。--words も --letters もなければ全体")
    p.set_defaults(func=detect_main)

    p = sub.add_parser("propose", help="ローカル LLM に修正案を出させる")
    add_conn(p)
    p.add_argument("-r", "--round", type=int, action="append",
                   help="周 (既定: 1)。繰り返すと順に処理する (例: -r 2 -r 3)")
    p.add_argument("--words", help="対象の見出し語を 1 行 1 語で書いたファイル (試行用)")
    p.set_defaults(func=propose_main)

    p = sub.add_parser("compare", help="2 つのモデルの修正案 (--detect なら検出) を突き合わせる")
    p.add_argument("-r", "--round", type=int, default=1, help="周 (既定: 1)")
    p.add_argument("--pending", action="store_true", help="判定が済んでいない見出しだけを出力する")
    p.add_argument("--detect", action="store_true", help="検出の結果を突き合わせる (--words, --letters で絞る)")
    p.add_argument("--words", help="対象の見出し語を 1 行 1 語で書いたファイル (--detect のとき)")
    p.add_argument("--letters", help="対象の文字 (例: a-c,x) (--detect のとき)")
    p.set_defaults(func=lambda a: compare_detect(a) if a.detect else compare(a))

    p = sub.add_parser("decide", help="採否を記録し、fixes.txt を書き出す")
    p.add_argument("decisions", help="見出し語<TAB>採用<TAB>理由[<TAB>説明] の TSV")
    p.add_argument("-r", "--round", type=int, required=True, help="周")
    p.set_defaults(func=decide)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
