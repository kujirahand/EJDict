"""区分の一部を 2 つのローカル LLM に調べさせ、答えを突き合わせる (標準ライブラリのみ)。

調べること (最初の引数):
  redo  pos.tsv で品詞の決まらなかった区分の品詞を付け直す。記録は work/redo/、プロンプトは
        PROMPT.md の「## redo」の節。対象は次の区分 (人の方針):
          - 値が 略 の区分 (略語は、意味を示す区分には品詞を付ける。元の語を参照させるだけの区分には
            付けない)
          - 値が `-` で、訳語が《…》の注記だけの区分 (用法の小見出し。the の注記を 冠 にしたのと同じく、
            その用法での品詞を付ける)
          - 値が `-` で、《複合語を作って》などの語の要素の区分 (意味の品詞を付ける)
          - 値が `-` で、上のどれでもないが意味を示している区分 (EXTRA)
  uc    pos.tsv の値が 名 の区分 (《U》《C》の付いていない名詞の区分) について、不可算 (U)・可算 (C)・
        両方 (U,C・C,U)・固有名詞 (固。新設する《固》の候補)・どれでもない (-) のどれかを答えさせる。
        記録は work/ucscan/、プロンプトは「## ucscan」の節
  tags  区分の訳語の文がラベル (米・英・俗・話・文・古・まれ・差別表現・法・略) に当たることを示して
        いるのに、タグが付いていない区分を答えさせる。apply.py --tags の機械的な規則では拾えない漏れの
        候補を集める。見出し語の知識だけによる判断は求めない。《U》《C》は対象にしない (uc で扱う)。
        記録は work/tagscan/、プロンプトは「## tagscan」の節。採ったタグは tag.tsv に書く

サブコマンド (リポジトリの最上位で python3 tools/text-fixes/scripts/scan.py <調べること> <サブコマンド> ...):
  tag      対象の見出しをまとめて送り、答えを <記録>/<モデル>.jsonl に足す。答えの記録がある見出しは
           送らない (redo では、採否の記録が再試行で、その後の答えがない区分は理由を添えて送り直す)
  compare  2 つのモデルの答えを突き合わせ、<記録>/compare.tsv に書き出す
             redo  見出し語, 区分番号, 一致, A の記号, B の記号, 区分の訳語。採否の記録のある区分は除く
             uc    見出し語, 区分番号, A の答え, B の答え, 一致, 区分の訳語
             tags  見出し語, 区分番号, タグ, 一致, A の根拠, B の根拠, 区分の訳語。すでにそのタグが
                   ある区分 (apply.py --tags の規則と tag.tsv を当てた後) の答えは除く
  decide   (redo・uc) 採否を <記録>/decisions.tsv に記録する。標準入力 (または --file) から
           「見出し語<TAB>区分番号<TAB>採用<TAB>理由」を読む。採用は次のどれか:
             モデルの名前  その答えを採る (一致したものも、どちらかの名前で採る)
             再試行        (redo のみ) どちらも採らない。理由を添えて、次の tag で出させ直す
             保留          決めずに残す
             人:値         人が決めた値
           Claude はモデルの答えから選ぶだけで、値を書かない
  apply    (redo・uc) 採否の記録の値を pos.tsv に当てる (--write のとき。省略時は表示だけ)。
           pos.py sync の後に redo、redo の後に uc を当てる。uc は値が 名 の区分だけを書き換え、
           値が - の記録は当てない。何度当てても結果は変わらない
  list     (redo) 対象の区分を表示する

区分は訳語で照合するので、src/ の訳語が変わった区分には当たらない。同じ区分は後の記録が優先。
"""

import argparse
import collections
import json
import os
import re
import sys

from common import (DEFAULT_NAMES, LETTERS, NOTE_ONLY, POS_PATH, WORK, CallError, load_prompt, now,
                    parse_letters, read_jsonl, read_pos, read_src, read_words, split_senses)
from apply import fix_sense, read_combined, read_tag
from llm import PROVIDERS, chat, content_of

DIRS = {"redo": os.path.join(WORK, "redo"), "uc": os.path.join(WORK, "ucscan"),
        "tags": os.path.join(WORK, "tagscan")}
DECISIONS_HEADER = ["見出し語", "区分の訳語", "採用", "値", "理由", "時刻"]


def model_path(kind, name):
    return os.path.join(DIRS[kind], f"{name}.jsonl")


def decisions_path(kind):
    return os.path.join(DIRS[kind], "decisions.tsv")


def load_decisions(kind):
    """{(見出し語, 区分の訳語): {choice, value, reason, time}}。後の行が優先。"""
    result, path = {}, decisions_path(kind)
    if not os.path.exists(path):
        return result
    with open(path, encoding="utf-8") as f:
        next(f, None)
        for line in f:
            word, sense, choice, value, reason, time = line.rstrip("\n").split("\t")
            result[(word, sense)] = {"choice": choice, "value": value, "reason": reason, "time": time}
    return result


def write_decisions(kind, rows):
    path = decisions_path(kind)
    os.makedirs(DIRS[kind], exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write("\t".join(DECISIONS_HEADER) + "\n")
        for row in rows:
            f.write("\t".join(row) + "\n")
    print(f"記録した: {len(rows)} 件 ({path})")


def read_decide_input(args):
    """decide の入力を [(行, 見出し語, 区分番号, 採用, 理由)] で返す。"""
    text = open(args.file, encoding="utf-8").read() if args.file else sys.stdin.read()
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) != 4:
            sys.exit(f"列の数が 4 でない: {line}")
        rows.append((line, *cols))
    return rows


def write_pos(rows):
    with open(POS_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")
    print(f"書き出した: {POS_PATH}")


def batch_by_count(items, count, max_count, max_words):
    """見出しを、count(見出し) の合計が max_count を超えず、見出しが max_words 以下の組に分ける。"""
    batches, batch, n = [], [], 0
    for item in items:
        k = count(item)
        if batch and (n + k > max_count or len(batch) >= max_words):
            batches.append(batch)
            batch, n = [], 0
        batch.append(item)
        n += k
    if batch:
        batches.append(batch)
    return batches


def parse_response(text):
    """返答を {見出し語: [行のリスト]} にする (同じ見出し語は最初のもの)。"""
    result, current = {}, None
    for line in text.splitlines():
        line = line.rstrip("\r")
        if line.startswith("```"):
            continue
        if line.startswith("## "):
            word = line[3:].strip()
            current = None if word in result else result.setdefault(word, [])
        elif line.strip() and current is not None:
            current.append(line.strip())
    return result


def send(args, kind, name, queue, prompt, make_body, max_tokens, validate, record):
    """組を順に送り、答えを <記録>/<モデル>.jsonl に足す。

    make_body(組) はプロンプトに続ける本文、max_tokens(組) は出力の上限、validate(見出し, 返答の行) は
    答えかエラー文字列、record(見出し, 答え) は記録に書く辞書 (時刻は足す) を返す。
    失敗した見出しは 1 見出しずつ送り直し、1 見出しでも失敗したものは次の tag に回す。
    """
    os.makedirs(DIRS[kind], exist_ok=True)
    path = model_path(kind, name)
    while queue:
        batch = queue.pop(0)
        try:
            # temperature は指定しない (サーバーの既定値)。0 にすると繰り返しに入りやすい
            res = chat([{"role": "user", "content": prompt + make_body(batch)}],
                       provider=args.provider, model=args.model, host=args.host,
                       timeout=args.timeout, max_tokens=max_tokens(batch))
        except Exception as e:
            raise CallError(e) from e
        truncated = res["choices"][0].get("finish_reason") == "length"
        parsed = {} if truncated else parse_response(content_of(res))
        failed = []
        with open(path, "a", encoding="utf-8") as f:
            for item in batch:
                word = item[0]
                result = "出力が上限で打ち切られた" if truncated else validate(item, parsed.get(word))
                if isinstance(result, str):
                    print(f"  {word}: {result}", file=sys.stderr)
                    failed.append(item)
                    continue
                rec = {**record(item, result), "time": now()}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if failed and len(batch) > 1:
            queue = [[item] for item in failed] + queue  # 1 見出しずつ送り直す
        elif failed:
            print(f"  {failed[0][0]}: 失敗 (次の tag で再び送る)", file=sys.stderr)
        print(f"  残り {len(queue)} 組", file=sys.stderr)


# redo: 品詞の付け直し

# 答えに使える記号 (順は兼ねる記号を並べる順)
REDO_SYMBOLS = ["名", "代", "形", "副", "他", "自", "前", "接", "間", "冠", "助", "接尾", "縮"]

COMPOUND = re.compile(r"複合語|の意(味)?を表す")

# 値が `-` で、意味を示している区分 (2026-12-07 の洗い出しの「その他」)。見出し語と区分番号 (1 から)
EXTRA = {
    ("'s", 1), ("demand", 5), ("dotted", 2), ("heck", 2), ("let", 3), ("loop", 2), ("more", 8),
    ("no", 9), ("not", 3), ("not", 4), ("parcel post", 2), ("qui vive", 2),
    ("South-West Africa", 2), ("scull", 2), ("squaw", 1), ("wilco", 2),
}

REDO_BATCH_WORDS = 10
REDO_MAX_TOKENS_BASE = 300
REDO_MAX_TOKENS_PER_TARGET = 40


def redo_is_target(word, i, sense, value):
    if value == "略":
        return True
    if value != "-":
        return False
    return bool(NOTE_ONLY.fullmatch(sense) or COMPOUND.search(sense) or (word, i + 1) in EXTRA)


def redo_items():
    """[(見出し語, 訳語, 区分のリスト, 値のリスト, 対象の番号のリスト)] を src/ の順に返す。"""
    pos = dict(read_pos())
    items = []
    for letter in LETTERS:
        for _, word, meaning in read_src(letter):
            senses, values = split_senses(meaning), pos[word]
            if len(senses) != len(values):
                sys.exit(f"区分の数が合わない: {word} (pos.py sync を先に当てる)")
            targets = [i for i, (s, v) in enumerate(zip(senses, values)) if redo_is_target(word, i, s, v)]
            if targets:
                items.append((word, meaning, senses, values, targets))
    return items


def redo_answers(name):
    """{(見出し語, 区分の訳語): (記号, 時刻)}。後の記録が優先。"""
    answers = {}
    for rec in read_jsonl(model_path("redo", name)):
        senses = split_senses(rec["meaning"])
        for key, sym in rec["pos"].items():
            answers[(rec["word"], senses[int(key) - 1])] = (sym, rec["time"])
    return answers


def awaiting(decision, answer_time):
    """再試行にした区分で、その後の答えがまだないなら True。"""
    return decision["choice"] == "再試行" and (answer_time is None or answer_time <= decision["time"])


def normalize_symbol(sym):
    sym = sym.strip()
    if sym in ("-", "?") or sym in REDO_SYMBOLS:
        return sym
    parts = [p.strip() for p in sym.split(",")]
    if len(parts) == 2 and parts[0] != parts[1] and all(p in REDO_SYMBOLS for p in parts):
        return ",".join(sorted(parts, key=REDO_SYMBOLS.index))
    return None


def redo_body(batch, retries):
    lines = ["以下が入力です。"]
    for word, meaning, senses, values, targets in batch:
        lines += ["", f"## {word}"]
        for i, s in enumerate(senses):
            mark = "[対象] " if i in targets else ""
            lines.append(f"{i + 1}. {mark}{s}")
        notes = retries.get(word) or []
        if notes:
            lines.append("前回の答え (採用されなかった):")
            for i, prev, reason in notes:
                lines.append(f"- 区分 {i + 1}: {prev} (採用されなかった理由: {reason})")
    return "\n".join(lines) + "\n"


def redo_validate(item, lines):
    """{番号の文字列: 記号} か、エラー文字列を返す。"""
    if lines is None:
        return "返答に見出しがない"
    answer = {}
    for line in lines:
        cols = [c.strip() for c in line.split("\t")]
        if len(cols) >= 2:
            answer.setdefault(cols[0].rstrip("."), cols[1])
    targets = item[4]
    expected = {str(i + 1) for i in targets}
    if set(answer) != expected:
        return f"番号が違う ({sorted(answer)} / {sorted(expected)})"
    result = {}
    for key, sym in answer.items():
        norm = normalize_symbol(sym)
        if norm is None:
            return f"記号が不正: {key} {sym}"
        result[key] = norm
    return result


def redo_tag(args):
    name = args.name or DEFAULT_NAMES[args.provider]
    prompt = load_prompt("redo")
    decisions = load_decisions("redo")
    answers = redo_answers(name)
    words = read_words(args.words)
    todo, retries = [], {}
    for word, meaning, senses, values, targets in redo_items():
        if words and word not in words:
            continue
        open_targets = []
        for i in targets:
            d = decisions.get((word, senses[i]))
            ans = answers.get((word, senses[i]))
            if d is None:
                if ans and not args.redo:
                    continue  # 答え済み
            elif awaiting(d, ans[1] if ans else None):
                retries.setdefault(word, []).append((i, d["value"] or "-", d["reason"]))
            else:
                continue  # 決まった区分と保留
            open_targets.append(i)
        if open_targets:
            todo.append((word, meaning, senses, values, open_targets))
    print(f"{name}: {len(todo)} 見出し、{sum(len(t[4]) for t in todo)} 区分", file=sys.stderr)
    queue = [todo[k:k + REDO_BATCH_WORDS] for k in range(0, len(todo), REDO_BATCH_WORDS)]
    send(args, "redo", name, queue, prompt,
         make_body=lambda batch: redo_body(batch, retries),
         max_tokens=lambda batch: REDO_MAX_TOKENS_BASE + REDO_MAX_TOKENS_PER_TARGET * sum(len(t[4]) for t in batch),
         validate=redo_validate,
         record=lambda item, result: {"word": item[0], "meaning": item[1], "pos": result})


def redo_compare(args):
    a, b = args.names
    ans_a, ans_b = redo_answers(a), redo_answers(b)
    decisions = load_decisions("redo")
    rows, stats = [], collections.Counter()
    for word, _, senses, _, targets in redo_items():
        for i in targets:
            key = (word, senses[i])
            ra, rb = ans_a.get(key), ans_b.get(key)
            if ra is None or rb is None:
                stats["答えが揃わない"] += 1
                continue
            d = decisions.get(key)
            if d and d["choice"] == "再試行":
                if awaiting(d, min(ra[1], rb[1])):
                    stats["再試行の答え待ち"] += 1
                    continue
            elif d:
                stats["採否の記録あり"] += 1  # 決まった区分と保留
                continue
            same = "同" if ra[0] == rb[0] else "違"
            stats[same] += 1
            rows.append([word, str(i + 1), same, ra[0], rb[0], senses[i]])
    path = os.path.join(DIRS["redo"], "compare.tsv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\t".join(["見出し語", "区分", "一致", a, b, "区分の訳語"]) + "\n")
        for row in rows:
            f.write("\t".join(row) + "\n")
    print(f"{path}: {dict(stats)}")


def redo_decide(args):
    names = args.names
    answers = {n: redo_answers(n) for n in names}
    items = {word: senses for word, _, senses, _, _ in redo_items()}
    out = []
    for line, word, num, choice, reason in read_decide_input(args):
        senses = items.get(word)
        if senses is None or not num.isdigit() or not 1 <= int(num) <= len(senses):
            sys.exit(f"対象にない区分: {word} {num}")
        sense = senses[int(num) - 1]
        if choice in names:
            ans = answers[choice].get((word, sense))
            if ans is None:
                sys.exit(f"{choice} の答えがない: {word} {num}")
            value = ans[0]
        elif choice == "再試行":
            prev = [f"{n} {answers[n][(word, sense)][0]}" for n in names if (word, sense) in answers[n]]
            value = "、".join(prev)
        elif choice == "保留":
            value = ""
        elif choice.startswith("人:"):
            value = normalize_symbol(choice[2:])
            if value is None:
                sys.exit(f"記号が不正: {line}")
            choice = "人"
        else:
            sys.exit(f"採用が不正: {line}")
        out.append([word, sense, choice, value, reason, now()])
    write_decisions("redo", out)


def redo_apply(args):
    decisions = load_decisions("redo")
    targets = {}
    for word, _, senses, _, idx in redo_items():
        for i in idx:
            targets[(word, senses[i])] = i
    stats, out = collections.Counter(), []
    src = {word: split_senses(meaning) for letter in LETTERS for _, word, meaning in read_src(letter)}
    for word, values in read_pos():
        values = list(values)
        for i, sense in enumerate(src[word]):
            d = decisions.get((word, sense))
            if d is None or d["choice"] in ("再試行", "保留") or (word, sense) not in targets:
                continue
            stats[(values[i], d["value"])] += 1
            values[i] = d["value"]
        out.append("\t".join([word] + values))
    for (old, new), n in sorted(stats.items(), key=lambda kv: -kv[1]):
        print(f"  {old} → {new}\t{n}")
    if args.write:
        write_pos(out)


def redo_list(args):
    stats = collections.Counter()
    for word, _, senses, values, targets in redo_items():
        for i in targets:
            stats[values[i]] += 1
            print(f"{word}\t{i + 1}\t{values[i]}\t{senses[i]}")
    print(f"{sum(stats.values())} 区分 {dict(stats)}", file=sys.stderr)


# uc: 名詞の区分の《U》《C》と固有名詞

# 答えに使える値
UC_VALUES = ("U", "C", "U,C", "C,U", "固", "-")

UC_BATCH_TARGETS = 40
UC_BATCH_WORDS = 20
UC_MAX_TOKENS_BASE = 300
UC_MAX_TOKENS_PER_WORD = 15
UC_MAX_TOKENS_PER_TARGET = 10


def uc_answers(name):
    """{(見出し語, 訳語): {区分番号: 値}}。後の記録が優先。"""
    return {(r["word"], r["meaning"]): {int(k): v for k, v in r["values"].items()}
            for r in read_jsonl(model_path("uc", name))}


def uc_items(letters, words):
    """(見出し語, 訳語, 区分, 対象の区分番号 (1 から)) のリスト。対象のない見出しは除く。"""
    pos = dict(read_pos())
    items = []
    for letter in letters:
        for _, word, meaning in read_src(letter):
            if words and word not in words:
                continue
            senses = split_senses(meaning)
            values = pos[word]
            if len(values) != len(senses):
                sys.exit(f"pos.tsv と区分の数が合わない: {word}")
            targets = [i for i, v in enumerate(values, 1) if v == "名"]
            if targets:
                items.append((word, meaning, senses, targets))
    return items


def uc_body(batch):
    lines = ["以下が入力です。"]
    for word, _, senses, targets in batch:
        lines += ["", f"## {word}"]
        lines += [f"{i}. {s}" for i, s in enumerate(senses, 1)]
        lines.append(f"対象: {', '.join(map(str, targets))}")
    return "\n".join(lines) + "\n"


def uc_validate(item, lines):
    """{区分番号: 値} か、エラー文字列を返す。"""
    targets = item[3]
    if lines is None:
        return "返答に見出しがない"
    result = {}
    for line in lines:
        cols = [c.strip() for c in line.split("\t")]
        if len(cols) != 2:
            return f"形式が違う: {line}"
        num, value = cols[0].rstrip("."), cols[1].strip("《》").replace(" ", "").replace("》《", ",")
        if not num.isdigit() or int(num) not in targets:
            return f"番号が違う: {line}"
        if value not in UC_VALUES:
            return f"値が違う: {line}"
        if int(num) in result:
            return f"番号が重なる: {line}"
        result[int(num)] = value
    if set(result) != set(targets):
        return f"答えのない区分: {sorted(set(targets) - set(result))}"
    return result


def uc_tag(args):
    name = args.name or DEFAULT_NAMES[args.provider]
    prompt = load_prompt("ucscan")
    answers = uc_answers(name)
    items = [it for it in uc_items(parse_letters(args.letters), read_words(args.words))
             if (it[0], it[1]) not in answers or set(answers[(it[0], it[1])]) != set(it[3])]
    if args.limit:
        items = items[:args.limit]
    queue = batch_by_count(items, lambda it: len(it[3]), UC_BATCH_TARGETS, UC_BATCH_WORDS)
    print(f"{name}: {len(items)} 見出し、{sum(len(it[3]) for it in items)} 区分、{len(queue)} 組",
          file=sys.stderr)
    if args.dry_run:
        if queue:
            print(prompt + uc_body(queue[0]))
        return
    send(args, "uc", name, queue, prompt, make_body=uc_body,
         max_tokens=lambda batch: (UC_MAX_TOKENS_BASE + UC_MAX_TOKENS_PER_WORD * len(batch)
                                   + UC_MAX_TOKENS_PER_TARGET * sum(len(it[3]) for it in batch)),
         validate=uc_validate,
         record=lambda item, result: {"word": item[0], "meaning": item[1], "values": result})


def agreement(va, vb):
    if va == vb:
        return "同"
    if {va, vb} == {"U,C", "C,U"}:
        return "順が違う"
    if "-" in (va, vb):
        return "片方が -"
    if "固" in (va, vb):
        return "片方が 固"
    if set(va.split(",")) & set(vb.split(",")):
        return "一部が同じ"
    return "違う"


def uc_compare(args):
    a, b = args.names
    ans_a, ans_b = uc_answers(a), uc_answers(b)
    rows, stats, values = [], collections.Counter(), collections.Counter()
    for word, meaning, senses, targets in uc_items(LETTERS, None):
        ra, rb = ans_a.get((word, meaning)), ans_b.get((word, meaning))
        if ra is None or rb is None or set(ra) != set(targets) or set(rb) != set(targets):
            stats["答えが揃わない区分"] += len(targets)
            continue
        for num in targets:
            same = agreement(ra[num], rb[num])
            stats[same] += 1
            if same == "同":
                values[ra[num]] += 1
            rows.append((word, num, ra[num], rb[num], same, senses[num - 1]))
    path = os.path.join(DIRS["uc"], "compare.tsv")
    os.makedirs(DIRS["uc"], exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\t".join(["見出し語", "区分", a, b, "一致", "区分の訳語"]) + "\n")
        for row in rows:
            f.write("\t".join(map(str, row)) + "\n")
    print(f"{path}: {dict(stats)}")
    print(f"一致した値: {dict(values)}")


def uc_decide(args):
    answers = {n: uc_answers(n) for n in args.names}
    items = {word: (meaning, senses, targets) for word, meaning, senses, targets in uc_items(LETTERS, None)}
    out = []
    for line, word, num, choice, reason in read_decide_input(args):
        if word not in items or not num.isdigit() or int(num) not in items[word][2]:
            sys.exit(f"対象にない区分: {word} {num}")
        meaning, senses, _ = items[word]
        if choice in args.names:
            ans = answers[choice].get((word, meaning))
            if ans is None or int(num) not in ans:
                sys.exit(f"{choice} の答えがない: {word} {num}")
            value = ans[int(num)]
        elif choice == "保留":
            value = ""
        elif choice.startswith("人:") and choice[2:] in UC_VALUES:
            choice, value = "人", choice[2:]
        else:
            sys.exit(f"採用が不正: {line}")
        out.append([word, senses[int(num) - 1], choice, value, reason, now()])
    write_decisions("uc", out)


def uc_apply(args):
    decisions = load_decisions("uc")
    pos = dict(read_pos())
    stats, out = collections.Counter(), []
    for letter in LETTERS:
        for _, word, meaning in read_src(letter):
            values = list(pos.pop(word))
            for i, sense in enumerate(split_senses(meaning)):
                d = decisions.get((word, sense))
                if d is None or d["choice"] == "保留" or d["value"] == "-":
                    continue
                if values[i] != "名":
                    stats["名でない (当て済みなど)"] += 1
                    continue
                stats[f"名 → {d['value']}"] += 1
                values[i] = d["value"]
            out.append("\t".join([word] + values))
    if pos:
        sys.exit(f"src/ にない見出し (pos.tsv): {', '.join(list(pos)[:10])}")
    for key, n in sorted(stats.items(), key=lambda kv: -kv[1]):
        print(f"  {key}\t{n}")
    if args.write:
        write_pos(out)


# tags: 品詞以外のタグの付け漏れ

# 答えに使えるタグ
TAGS = ["米", "英", "俗", "話", "文", "古", "まれ", "差別表現", "法", "略"]

# すでに付いているとみなすタグの書き方: 《米》のほか、《おもに米》《米・英話》のような組み合わせ
LABEL = "(?:" + "|".join(sorted(TAGS, key=len, reverse=True)) + ")"
LABELS = re.compile(rf"《((?:おもに|主に|時に|しばしば|通例|まれに)?{LABEL}(?:・?{LABEL})*)》")

TAGS_BATCH_SENSES = 40
TAGS_BATCH_WORDS = 20
TAGS_MAX_TOKENS_BASE = 300
TAGS_MAX_TOKENS_PER_WORD = 40


def tags_answers(name):
    """{(見出し語, 訳語): (答えのリスト, 時刻)}。後の記録が優先。"""
    return {(r["word"], r["meaning"]): (r["tags"], r["time"]) for r in read_jsonl(model_path("tags", name))}


def has_tag(sense, tag):
    return any(tag in re.findall(LABEL, m[1]) for m in LABELS.finditer(sense))


def tags_body(batch):
    lines = ["以下が入力です。"]
    for word, _, senses in batch:
        lines += ["", f"## {word}"]
        lines += [f"{i}. {s}" for i, s in enumerate(senses, 1)]
    return "\n".join(lines) + "\n"


def tags_validate(item, lines):
    """[[番号, タグ, 根拠]] か、エラー文字列を返す。"""
    senses = item[2]
    if lines is None:
        return "返答に見出しがない"
    if lines == ["なし"]:
        return []
    result = []
    for line in lines:
        cols = [c.strip() for c in line.split("\t")]
        if len(cols) < 2:
            return f"形式が違う: {line}"
        num, tag = cols[0].rstrip("."), cols[1].strip("《》")
        if not num.isdigit() or not 1 <= int(num) <= len(senses):
            return f"番号が違う: {line}"
        if tag not in TAGS:
            return f"タグが違う: {line}"
        result.append([int(num), tag, cols[2] if len(cols) > 2 else ""])
    return result


def tags_items(letters, words):
    items = []
    for letter in letters:
        for _, word, meaning in read_src(letter):
            if words and word not in words:
                continue
            items.append((word, meaning, split_senses(meaning)))
    return items


def tags_tag(args):
    name = args.name or DEFAULT_NAMES[args.provider]
    prompt = load_prompt("tagscan")
    answers = tags_answers(name)
    items = [it for it in tags_items(parse_letters(args.letters), read_words(args.words))
             if (it[0], it[1]) not in answers]
    if args.limit:
        items = items[:args.limit]
    queue = batch_by_count(items, lambda it: len(it[2]), TAGS_BATCH_SENSES, TAGS_BATCH_WORDS)
    print(f"{name}: {len(items)} 見出し、{sum(len(it[2]) for it in items)} 区分、{len(queue)} 組",
          file=sys.stderr)
    if args.dry_run:
        if queue:
            print(prompt + tags_body(queue[0]))
        return
    send(args, "tags", name, queue, prompt, make_body=tags_body,
         max_tokens=lambda batch: TAGS_MAX_TOKENS_BASE + TAGS_MAX_TOKENS_PER_WORD * len(batch),
         validate=tags_validate,
         record=lambda item, result: {"word": item[0], "meaning": item[1], "tags": result})


def tags_compare(args):
    a, b = args.names
    ans_a, ans_b = tags_answers(a), tags_answers(b)
    rows, stats = [], collections.Counter()
    recorded, combined = read_tag(), read_combined()
    for word, meaning, senses in tags_items(LETTERS, None):
        ra, rb = ans_a.get((word, meaning)), ans_b.get((word, meaning))
        if ra is None or rb is None:
            stats["答えが揃わない見出し"] += 1
            continue
        found = collections.defaultdict(dict)
        for name, (tags, _) in ((a, ra), (b, rb)):
            for num, tag, evidence in tags:
                found[(num, tag)].setdefault(name, evidence)
        for (num, tag), ev in sorted(found.items()):
            sense = senses[num - 1]
            # apply.py --tags の規則と tag.tsv を当てた後の区分で見る
            done = fix_sense(word, sense, recorded.get(word, [[]] * num)[num - 1], combined,
                             collections.Counter())
            if has_tag(done, tag):
                stats["タグがすでにある"] += 1
                continue
            same = "同" if len(ev) == 2 else (a if a in ev else b)
            stats[same] += 1
            rows.append((word, num, tag, same, ev.get(a, ""), ev.get(b, ""), sense))
    path = os.path.join(DIRS["tags"], "compare.tsv")
    os.makedirs(DIRS["tags"], exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\t".join(["見出し語", "区分", "タグ", "一致", f"{a} の根拠", f"{b} の根拠", "区分の訳語"]) + "\n")
        for row in rows:
            f.write("\t".join(map(str, row)) + "\n")
    tag_count = collections.Counter((r[2], r[3]) for r in rows)
    print(f"{path}: {dict(stats)}")
    for tag in TAGS:
        counts = {k: tag_count[(tag, k)] for k in ("同", a, b) if tag_count[(tag, k)]}
        if counts:
            print(f"  {tag}\t{counts}")


COMMANDS = {
    "redo": {"list": redo_list, "tag": redo_tag, "compare": redo_compare, "decide": redo_decide,
             "apply": redo_apply},
    "uc": {"tag": uc_tag, "compare": uc_compare, "decide": uc_decide, "apply": uc_apply},
    "tags": {"tag": tags_tag, "compare": tags_compare},
}
KIND_HELP = {"redo": "品詞の決まらなかった区分の品詞を付け直す",
             "uc": "名詞の区分の《U》《C》・固有名詞を調べる",
             "tags": "品詞以外のタグの付け漏れを探す"}
COMMAND_HELP = {"list": "対象の区分を表示する", "tag": "ローカル LLM に答えさせる",
                "compare": "2 つのモデルの答えを突き合わせる", "decide": "採否を記録する",
                "apply": "採否の記録の値を pos.tsv に当てる"}


def add_options(p, kind, command):
    if command == "tag":
        p.add_argument("--provider", choices=PROVIDERS, default="strata")
        p.add_argument("--model", help="モデル名 (省略時は provider ごとの既定)")
        p.add_argument("--host", help="[http://]host[:port] (STRATA_HOST / OLLAMA_HOST より優先)")
        p.add_argument("--timeout", type=float, default=600)
        p.add_argument("--name", help="記録の名前 (既定: strata→qwen, ollama→gemma)")
        p.add_argument("--words", help="対象の見出し語を 1 行 1 語で書いたファイル")
        if kind == "redo":
            p.add_argument("--redo", action="store_true", help="答え済みの区分も出させ直す")
        else:
            p.add_argument("--letters", help="対象の文字 (例: a-c,x)。省略時は a〜z")
            p.add_argument("--limit", type=int, help="処理する見出しの上限")
            p.add_argument("--dry-run", action="store_true", help="対象の数と最初のリクエストを表示して終了")
    elif command in ("compare", "decide"):
        p.add_argument("--names", nargs=2, default=["qwen", "gemma"])
        if command == "decide":
            p.add_argument("--file", help="入力のファイル (省略時は標準入力)")
    elif command == "apply":
        p.add_argument("--write", action="store_true", help="pos.tsv を書き換える (省略時は集計だけ)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    kinds = ap.add_subparsers(dest="kind", required=True)
    for kind, commands in COMMANDS.items():
        k = kinds.add_parser(kind, help=KIND_HELP[kind])
        sub = k.add_subparsers(dest="command", required=True)
        for command, func in commands.items():
            p = sub.add_parser(command, help=COMMAND_HELP[command])
            add_options(p, kind, command)
            p.set_defaults(func=func)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
