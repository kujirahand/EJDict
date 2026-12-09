"""修正の記録 fixes.txt を src/ に適用する (標準ライブラリのみ)。

--split のときは修正の記録の代わりに区分の途中の《U》《C》で区分を分け、--pos のときは pos.tsv の品詞のタグを、
--tags のときは品詞以外のタグを src/ に入れる (後述)。src/ の書き換えには作者の承認が要るので、どれも --write は
承認の後に使う。--split・--pos・--tags の順に当てる。

fixes.txt の形式:
  「## <誤りの種類>」の行は種類の見出し。それ以外の「#」で始まる行は注記。
  1 つの修正は次の 2 行 (理由があれば 3 行) で、修正ごとに空行で区切る。
    [<理由>]
    - <修正前の行>
    + <修正後の行>
  行は src/ と同じ「見出し語<TAB>訳語」。1 つの見出し語は 1 回だけ現れる。
  無関係な語が 1 つの見出しになっているものは、「+」の行を複数にして見出しを分ける (prise,prize を
  prise と prize に分けるなど)。2 つ目からの見出し語が src/ にすでにあるものは適用せずに報告する。
「+」の行がすべて src/ にすでにあるものは適用済みとして扱う (再実行しても失敗にしない)。
「-」の行とも「+」の行とも一致しないものは適用せずに報告する。
適用した後、各行を見出し語の頭文字のファイルに置き、ファイルの中を見出し語の UTF-8 のバイト順に並べる
(tools/check_quality.py の検査に合わせる。見出し語の綴りを直した行の位置が変わる)。
fixes.txt は check.py decide が書き出す (このファイルの write_fixes を使う)。

使い方 (リポジトリの最上位で):
  python3 tools/text-fixes/scripts/apply.py           # 適用できるかの確認だけ
  python3 tools/text-fixes/scripts/apply.py --write   # src/ を書き換える
  python3 tools/text-fixes/scripts/apply.py --fixes tools/text-fixes/fixes-pos.txt --write
  python3 tools/text-fixes/scripts/apply.py --split          # 分ける区分の一覧と数 (--write で書き換える)
  python3 tools/text-fixes/scripts/apply.py --pos            # 規則ごとの集計 (--diff で変わる行の一覧も)
  python3 tools/text-fixes/scripts/apply.py --pos --write    # src/ を書き換える (作者の承認の後)
  python3 tools/text-fixes/scripts/apply.py --tags           # 変わる行の一覧と規則ごとの集計
  python3 tools/text-fixes/scripts/apply.py --tags --write   # src/ を書き換える (作者の承認の後)

区分を分ける (--split):
区分の途中で、括弧の外の「;」の直後に《U》《C》を含むタグが続くところで区分を分ける (abalone「《C》アワビ;《U》アワビの身」→
「《C》アワビ / 《U》アワビの身」。PR #86 の作者の指摘)。区分の先頭に《形》《形容詞的に》などの名詞でない品詞のタグがある
区分 (budget「《形》『budget book』;《C》予算書…」の複合語の例) は分けない。分けた後ろの区分の pos.tsv の値は、その先頭の
《U》《C》から決まり、前の区分は元の値のまま (前の区分の《U》《C》は区分全体に付いていたもので、見直しの対象)。
何度当てても結果は変わらない。pos.tsv・tag.tsv は分けた後の区分に合わせて記録する。

品詞のタグ (--pos):
pos.tsv の値を区分の先頭のタグにする。名・代・形・副・他・自・前・接・間・助・動・接尾・U・C は同じ名前の
タグ、固・冠・縮 は《固》《冠》《縮》。他,自 は《動》、ほかの兼ねる値は並べる (形,副 は《形》《副》、
U,C は《U》《C》)。- と ? には入れない。何度当てても結果は変わらない (当てた後の src/ で pos.py sync を
当てても pos.tsv は変わらない)。区分の数と、訳語の文は変えない。区分ごとに次のように扱う:

  1. 入れる: 区分の先頭に品詞のタグ (POS_TAG_SET) がなければ、先頭に入れる
  2. 合っている: 先頭の品詞のタグが値と合えばそのまま
  3. 置き換える: 先頭の《名》で値が U・C・固 など (commendation「《名》推薦」→《U》《C》。「《名》《U》」の
     重なりも《U》にする)、先頭の《動》で値が他・自のものは、値のタグに置き換える
  4. 並べ替える: 品詞のタグは区分の一番先頭に置く。先頭の並びで品詞のタグより前にあるタグ (「《文》《U》」) は、
     品詞のタグの後に移す
  5. 後ろ・(…) の後の《U》《C》: 区分の末尾の《U》《C》 (「キャンプ場《C》」。common.trailing_tags の条件) と、
     先頭の (…) の直後の《U》《C》 (「(またAleutian)《C》…」) は、先頭に入れるタグと重なるので除く
  6. まとめる: 先頭の並びで同じタグが重なるもの (curl「《C》《C》カールすること」) は 1 つにまとめる
  7. タグと値が合わない区分 (先頭・末尾・(…) の後の《U》《C》《動》と値が合わないもの) は変えずに報告する

品詞以外のタグ (--tags):
機械的に導き出せる修正はこのスクリプトの規則で行い、LLM の調査や人の目視で決めたものだけを
データファイルに記録する。タグは、区分の先頭の品詞のタグ (--pos で入れたもの) の後に入れる。
何度当てても結果は変わらない (すでに当たっている区分は変えない)。区分の数と、訳語の文は変えない。

  tag-combined.tsv  組み合わせのラベルと分けた形。元のラベルと、分けたタグを「,」でつないだものを
                    タブで区切る (「米・英話<TAB>米,英,話」)。自動で処理する置き換えの記録として作者に確かめる
  tag.tsv           LLM の調査や人の判断で、区分に付けると決めたタグ (形式は pos.tsv と同じ)。見出し語に
                    続けて、区分ごとのタグを「,」でつないで (なければ `-`) タブで区切って並べる。
                    タグを付ける区分のある見出しだけを載せる

規則 (区分ごとに、この順に当てる):

  1. 組み合わせのラベル: タグを 2 つ以上つないだラベル (《米話》《古・文》など) を、tag-combined.tsv の
     組み合わせのとおり、書いてある位置のまま分ける (《米》《話》)。「おもに」「時に」などの付くもの
     (《おもに英》) は意味が変わるので載せない
  2. 別の書き方: tags.tsv の旧表記にない書き方 (〔俗〕〈米〉(英話)《英語》《略式》(古風) など、VARIANTS) を、
     書いてある位置のまま登録されたタグに直す。《略式》は《話》、古風・古語は《古》 (人の判断 2026-12-08)
  3. 法: 「(法律用語で)」「(法律用語)」を、書いてある位置のまま《法》に直す
  4. 後ろのタグ: タグは区分の先頭に付けるので、区分の末尾に付いた登録されたタグ (「重大なこと《話》」) を
     先頭に移す。区分全体に付くとみなせないもの (common.trailing_tags の条件) は扱わない。
     《U》《C》は --pos で扱う
  5. 略: 見出し語が略語らしく (ABBR_WORD: 末尾がピリオド、または大文字 2 字以上だけ)、元の語を示す区分 (is_expansion:
     先頭のタグの後が「=」で始まらず、日本語を含まないか、先頭の (…) を除いて英字で始まる) に《略》を入れる。
     略語らしくない見出し語 (arith・cert など) の区分と、規則に当たらない略語の意味の区分は tag.tsv に載せる。
     《略》は品詞のタグより前の、区分の先頭に置く (すでに品詞の後にあるものも移す。人の判断 2026-12-09)
  6. tag.tsv: 載っているタグのうち、区分の先頭にないものを先頭に入れる
  7. 途中の《名》の重なり: 区分の途中の「《名》《C》」「《名》《U》」(「『August heat wave』《名》《C》8月の熱波」) から
     《名》を除く (区分の先頭のものは --pos で除く。PR #86 の作者の判断)。《名》だけのものは残す
  8. 品詞と同じ用法: 区分の先頭の「《形》《形容詞的に》」「《副》《副詞的に》」から、品詞のタグと同じことを示す
     用法の注記を除く (PR #86 の作者の指摘)。区分の途中のものは残す
  9. 大文字の表示: 頭文字を大文字 (小文字) で書くことを示す表示 (《C-》《the A-》《しばしばM-》《a-》) を、可算の
     《C》と紛らわしいので、見出し語の語を前から順に当てて綴りに書き戻す (Curie「《C-》」→「《Curie》」、abbey
     「《the A-》」→「《the Abbey》」、air force「《A- F-》」→「《Air Force》」、Alpine「《a-》」→「《alpine》」。
     PR #86 の作者の指摘)。書き戻せないものは止める (fixes-pos.txt で直す)
  10. タグの後の空白: 区分の先頭のタグの間と直後の空白を除く (「《話》 にせの」→「《話》にせの」。人の判断 2026-12-09)
"""

import argparse
import collections
import os
import re
import sys

from common import (ABBR_WORD, COUNT_TAGS, HERE, LABEL_TAGS, LEAD, LETTERS, POS_PATH, POS_TAG_SET, SEP, SRC,
                    lead_span, lead_tags, read_pos, split_senses, trailing_tags)

FIXES = os.path.join(HERE, "fixes.txt")
TAG_PATH = os.path.join(HERE, "tag.tsv")
COMBINED_PATH = os.path.join(HERE, "tag-combined.tsv")

FIXES_HEADER = "# 本文の誤り。check.py decide が書き出し、人が確認して直す。形式は README.md を参照"
# fixes.txt の節の順。関係する種類を並べる (どの節に入れるかは check.KINDS の順で決める)
SECTIONS = ("区切りの不足", "区切りの過剰", "括弧の巻き込み", "括弧", "重複",
            "訳語と見出し語の不一致", "取り違え", "欠落", "注釈の混入",
            "誤字", "文法", "書式", "見出し語の綴りの誤り")


class FormatError(Exception):
    pass


def parse_fixes(path=FIXES):
    """修正の記録を読み、[{"kind": 種類, "reason": 理由 (なければ ""), "before": 修正前の行,
    "after": 修正後の行, "more": 2 つ目からの修正後の行のリスト}] を返す。ファイルがなければ空。
    形式が崩れていれば FormatError。"""
    if not os.path.exists(path):
        return []
    entries, seen = [], set()
    kind, rec = None, []
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    for n, line in enumerate(lines + [""], 1):
        where = f"{os.path.basename(path)}:{n}"
        if line and not line.startswith("#"):
            rec.append((where, line))
            continue
        if rec:
            reason = rec.pop(0)[1] if not rec[0][1].startswith(("- ", "+ ")) else ""
            if len(rec) < 2:
                raise FormatError(f"{rec[0][0]}: 修正が「[理由]」「- 修正前」「+ 修正後」の行でない")
            (w1, before), *afters = rec
            for w, text, mark in [(w1, before, "- ")] + [(w, t, "+ ") for w, t in afters]:
                if not text.startswith(mark) or "\t" not in text:
                    raise FormatError(f"{w}: 「{mark.strip()} 見出し語<TAB>訳語」の行でない")
            if kind is None:
                raise FormatError(f"{w1}: 種類の見出しの前に修正がある")
            word = before[2:].split("\t", 1)[0]
            if word in seen:
                raise FormatError(f"{w1}: {word} が重複している")
            seen.add(word)
            entries.append({"kind": kind, "reason": reason, "before": before[2:], "after": afters[0][1][2:],
                            "more": [t[2:] for _, t in afters[1:]]})
            rec = []
        if line.startswith("## "):
            kind = line[3:]
    return entries


def head(line):
    return line.split("\t", 1)[0]


def src_order(src=SRC):
    """src/ の見出し語の順 {見出し語: 番号}。"""
    words = []
    for name in sorted(n for n in os.listdir(src) if re.fullmatch(r"[a-z]\.txt", n)):
        with open(os.path.join(src, name), encoding="utf-8") as f:
            words += [head(line) for line in f.read().split("\n") if line]
    return {word: i for i, word in enumerate(words)}


def write_fixes(entries, path=FIXES):
    order = src_order()
    # すべての修正に理由がある節を先に置き、節の中は理由のある修正を先に置く
    all_reasoned = {k for k in SECTIONS if all(e["reason"] for e in entries if e["kind"] == k)}
    entries = sorted(entries, key=lambda e: (e["kind"] not in all_reasoned, SECTIONS.index(e["kind"]),
                                             not e["reason"], order.get(head(e["before"]), len(order))))
    out = [FIXES_HEADER]
    kind = None
    for e in entries:
        if e["kind"] != kind:
            kind = e["kind"]
            out += ["", f"## {kind}"]
        out += [""] + ([e["reason"]] if e["reason"] else []) + ["- " + e["before"], "+ " + e["after"]]
        out += ["+ " + line for line in e.get("more", [])]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def src_file(word):
    """見出し語を入れる src/ のファイル名。tools/split-text.php と同じく、英字で始まらなければ a.txt。"""
    ch = word[:1].lower()
    return f"{ch}.txt" if re.fullmatch(r"[a-z]", ch) else "a.txt"


def sort_key(line):
    """tools/check_quality.py と同じく、見出し語の UTF-8 のバイト順。"""
    return head(line).encode("utf-8")


def apply(args):
    try:
        todo = {head(e["before"]): e for e in parse_fixes(args.fixes)}
    except FormatError as e:
        sys.exit(f"形式の誤り: {e}")
    names = sorted(n for n in os.listdir(args.src) if re.fullmatch(r"[a-z]\.txt", n))
    old = {}
    for name in names:
        with open(os.path.join(args.src, name), encoding="utf-8") as f:
            old[name] = [line for line in f.read().split("\n") if line]
    present = {line for lines in old.values() for line in lines}
    heads = {head(line) for line in present}
    # 適用済み (修正後の行がすべて src/ にある。見出し語の綴りを直したもの、見出しを分けたものを含む)
    already = 0
    for word, e in list(todo.items()):
        if all(line in present for line in [e["after"]] + e["more"]):
            del todo[word]
            already += 1
    # 分けた見出しの見出し語がすでにあるものは適用しない
    clash = {word: e for word, e in todo.items() if any(head(line) in heads for line in e["more"])}
    for word in clash:
        del todo[word]
    # 適用し、見出し語の頭文字のファイルに振り分ける
    new = {name: [] for name in names}
    applied = 0
    for name in names:
        for line in old[name]:
            e = todo.get(head(line))
            if e is not None and line == e["before"]:
                del todo[head(line)]
                for after in [e["after"]] + e["more"]:
                    new.setdefault(src_file(head(after)), []).append(after)
                applied += 1
                continue
            new.setdefault(src_file(head(line)), []).append(line)
    # 並べ替える (同じ見出し語の順は変えない)
    resorted = []
    for name, lines in new.items():
        before = list(lines)
        lines.sort(key=sort_key)
        if lines != before:
            resorted.append(name)
    files = [name for name in new if new[name] != old.get(name)]
    if args.write:
        for name in files:
            with open(os.path.join(args.src, name), "w", encoding="utf-8") as f:
                f.write("".join(line + "\n" for line in new[name]))
    print(f"{'適用' if args.write else '適用できる'} {applied} 行、適用済み {already} 行"
          f" ({'書き換えた' if args.write else '書き換える'}ファイル {len(files)}、うち並べ替え {', '.join(resorted) or 'なし'})",
          file=sys.stderr)
    for word in clash:
        print(f"  適用できない (分けた見出しの見出し語が src/ にすでにある): {word}", file=sys.stderr)
    for word in todo:
        print(f"  適用できない (src/ の行が修正前とも修正後とも違う、または見出し語がない): {word}", file=sys.stderr)
    sys.exit(0 if not todo and not clash else 1)


# --pos: 品詞のタグ

# 名詞を細分した値 (《名》の代わりに《U》《C》《固》を付ける)
NOUN_DETAILS = {"U", "C", "U,C", "C,U", "固"}
VERB_VALUES = {"他", "自"}
POS_RULES = ("入れる", "置き換える", "並べ替える", "まとめる", "後ろの《U》《C》", "(…) の後の《U》《C》")
# 区分の先頭の (…)
PAREN = re.compile(r"\s*\([^()]*\)")


def value_tags(value):
    """pos.tsv の値を、区分の先頭に入れるタグのリストにする。"""
    if value in ("-", "?"):
        return []
    if value == "他,自":
        return ["動"]
    return value.split(",")


def tag_text(tags):
    return "".join(f"《{t}》" for t in tags)


def pos_sense(sense, value, stats):
    """品詞のタグを入れた区分と、入れられなかった理由 (なければ None) を返す。stats に規則ごとの数を足す。"""
    want = value_tags(value)
    hits = []  # 当てた規則 (入れられなかった区分は数えない)
    tags, end = lead_span(sense)
    body = sense[end:]
    uniq = list(dict.fromkeys(tags))  # 同じタグの重なり (「《C》《C》」) は 1 つにまとめる
    have = [t for t in uniq if t in POS_TAG_SET]
    # 《略》は品詞のタグより前に置く (人の判断 2026-12-09)。ほかのタグは品詞のタグの後
    front = ["略"] if "略" in uniq else []
    others = [t for t in uniq if t not in POS_TAG_SET and t != "略"]
    if not want:
        return sense, (f"値が {value} で、先頭に{tag_text(have)}がある" if have else None)
    if not have:
        new_have = want
        hits.append("入れる")
    elif set(have) == set(want):
        new_have = have  # 合っている
    elif set(have) <= set(want) | ({"名"} if value in NOUN_DETAILS else set()) | (
            {"動"} if value in VERB_VALUES else set()):
        new_have = want  # 《名》を《U》《C》《固》に、《動》を《他》《自》に (「《名》《U》」の重なりも《U》にする。作者の判断 2026-12-09)
        hits.append("置き換える")
    else:
        return sense, f"先頭の{tag_text(have)}と値 {value} が合わない"
    if have and uniq != front + have + others:
        hits.append("並べ替える")
    if uniq != tags:
        hits.append("まとめる")
    if not any(t in COUNT_TAGS for t in have):
        # 区分の末尾の《U》《C》 (「キャンプ場《C》」) と、先頭の (…) の直後の《U》《C》 (「(またAleutian)《C》…」) は
        # 先頭のタグと重なるので除く。ほかのタグは残す
        noun = any(t in COUNT_TAGS for t in want)
        rest, trail = trailing_tags(body, COUNT_TAGS + LABEL_TAGS)
        m = PAREN.match(body)
        after, n = lead_span(body[m.end():]) if m else ([], 0)
        for rule, found in (("後ろの《U》《C》", trail), ("(…) の後の《U》《C》", after)):
            count = [t for t in found if t in COUNT_TAGS]
            if not count:
                continue
            if not set(count) <= set(want):
                return sense, f"{'末尾' if found is trail else '(…) の後'}の{tag_text(count)}と値 {value} が合わない"
            if noun:
                keep = tag_text(t for t in found if t not in COUNT_TAGS)
                body = (rest + keep if found is trail
                        else body[:m.end()] + keep + body[m.end() + n:])
                hits.append(rule)
                break
    stats.update(hits)
    new = tag_text(front + new_have + others) + body
    return (sense if front + new_have + others == tags and body == sense[end:] else new), None


# 区分を分けない先頭のタグ (名詞でない品詞と、名詞を形容詞的に使う複合語の例)
NO_SPLIT = (POS_TAG_SET - set(COUNT_TAGS) - {"名", "固"}) | {"形容詞的に"}
SPLIT_AFTER = re.compile(r"\s*((?:《[^《》]*》)+)")


def split_uc(sense):
    """区分の途中の、括弧の外の「;」の直後に《U》《C》を含むタグが続くところで分けた区分のリストを返す。"""
    if NO_SPLIT & set(lead_tags(sense)):
        return [sense]
    depth, cuts = 0, []
    for i, ch in enumerate(sense):
        if ch in "(（[〔":
            depth += 1
        elif ch in ")）]〕":
            depth -= 1
        elif ch == ";" and depth == 0:
            m = SPLIT_AFTER.match(sense, i + 1)
            if m and any(t in COUNT_TAGS for t in lead_tags(m.group(1))):
                cuts.append(i)
    if not cuts:
        return [sense]
    bounds = [-1] + cuts + [len(sense)]
    return [sense[a + 1:b].strip() for a, b in zip(bounds, bounds[1:])]


def apply_split(args):
    changed, n_senses, n_lines = {}, 0, 0
    for letter in LETTERS:
        path = os.path.join(args.src, f"{letter}.txt")
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
        for k, line in enumerate(lines):
            if "\t" not in line:
                continue
            word, meaning = line.split("\t", 1)
            senses = split_senses(meaning)
            if SEP.join(senses) != meaning:
                sys.exit(f"区分に分けて戻すと元に戻らない: {word}")
            new = [part for sense in senses for part in split_uc(sense)]
            if new != senses:
                n_senses += sum(len(split_uc(s)) > 1 for s in senses)
                after = f"{word}\t{SEP.join(new)}"
                print(f"- {line}\n+ {after}\n")
                lines[k] = after
                changed[path] = lines
                n_lines += 1
    print(f"分ける区分: {n_senses} (変わる行: {n_lines})")
    if args.write:
        for path, lines in changed.items():
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        print(f"src/ を書き換えた ({len(changed)} ファイル)")


def apply_pos(args):
    pos = dict(read_pos(POS_PATH))
    stats, problems, changed, n_lines = collections.Counter(), [], {}, 0
    for letter in LETTERS:
        path = os.path.join(args.src, f"{letter}.txt")
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
        for k, line in enumerate(lines):
            if "\t" not in line:
                continue
            word, meaning = line.split("\t", 1)
            senses = split_senses(meaning)
            if SEP.join(senses) != meaning:
                sys.exit(f"区分に分けて戻すと元に戻らない: {word}")
            values = pos.pop(word, None)
            if values is None or len(values) != len(senses):
                sys.exit(f"pos.tsv と区分の数が合わない (または見出しがない): {word}")
            new = []
            for i, (sense, value) in enumerate(zip(senses, values), 1):
                result, problem = pos_sense(sense, value, stats)
                if problem:
                    problems.append(f"{word}\t{i}\t{problem}\t{sense}")
                new.append(result)
            if new != senses:
                after = f"{word}\t{SEP.join(new)}"
                if args.diff:
                    print(f"- {line}\n+ {after}\n")
                lines[k] = after
                changed[path] = lines
                n_lines += 1
    if pos:
        sys.exit(f"src/ にない見出し (pos.tsv): {', '.join(list(pos)[:10])}")
    print("変わる区分 (規則ごと):", {r: stats[r] for r in POS_RULES if stats[r]} or "なし")
    print(f"変わる行: {n_lines}")
    print(f"タグを入れなかった区分 (タグと値が合わない): {len(problems)}")
    for p in problems:
        print(f"  {p}")
    if args.write:
        for path, lines in changed.items():
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        print(f"src/ を書き換えた ({len(changed)} ファイル)")


# --tags: 品詞以外のタグ
TAG_RULES = ("組み合わせのラベル", "別の書き方", "法", "後ろのタグ", "略", "tag.tsv", "略の位置", "途中の《名》の重なり",
             "品詞と同じ用法", "大文字の表示", "タグの後の空白")
# 区分の先頭の品詞のタグと同じことを示す用法の注記 (「《形》《形容詞的に》」。PR #86 の作者の指摘)
SAME_USAGE = {"形": "形容詞的に", "副": "副詞的に"}
# 頭文字を大文字 (または小文字) で書くことを示す表示の「C-」「c-」(《the C-》《しばしばc-》の中)
CAPITAL = re.compile(r"(?<![A-Za-z])([A-Za-z])-(?![A-Za-z])")


def expand_capital(word, tag):
    """タグの中の「C-」「c-」を、見出し語の語を前から順に当てて、その大文字・小文字の綴りに書き戻す
    (当てられなければ None)。
    後ろに当たる語がなければ最初の語から当て直す (father「《[the] F-,Our F-》」→「《[the] Father,Our Father》」)。"""
    words, k, out, last = word.split(",")[0].split(), 0, [], 0
    for m in CAPITAL.finditer(tag):
        found = [j for j in range(k, len(words)) if words[j][0].lower() == m[1].lower()] or \
                [j for j in range(len(words)) if words[j][0].lower() == m[1].lower()]
        if not found:
            return None
        k = found[0]
        out += [tag[last:m.start()], m[1] + words[k][1:]]
        last, k = m.end(), k + 1
    return "".join(out) + tag[last:]

# 別の書き方のラベル → 登録されたタグ (書いてある位置のまま直す)
VARIANTS = {
    "〔俗〕": "《俗》", "〔話〕": "《話》", "〔古〕": "《古》", "〔米〕": "《米》", "〔英〕": "《英》",
    "〔米話〕": "《米》《話》", "〔米俗〕": "《米》《俗》",
    "〈米〉": "《米》", "〈米俗〉": "《米》《俗》", "〈話〉": "《話》", "〈略〉": "《略》",
    "(英俗)": "《英》《俗》", "(英話)": "《英》《話》",
    "《英語》": "《英》", "《米語》": "《米》", "《おもに米語》": "《おもに米》",
    "《現在まれ》": "《まれ》", "(まれ)": "《まれ》",
    "《略式》": "《話》", "《英略式》": "《英》《話》", "《略式・古》": "《話》《古》", "《略式・米》": "《話》《米》",
    "(古風)": "《古》", "《古風》": "《古》", "(古語)": "《古》", "(古)": "《古》", "[古]": "《古》",
    "(古語・詩)": "《古》《詩》", "(古風・文語)": "《古》《文》", "《文・古風》": "《文》《古》",
}
LAW = {"(法律用語で)": "《法》", "(法律用語)": "《法》"}
# 日本語の文字
JAPANESE = re.compile(r"[ぁ-んァ-ヴ一-龥]")


def read_combined(path=COMBINED_PATH):
    """tag-combined.tsv を {《元のラベル》: 分けた形} で返す。"""
    table = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            label, tags = line.rstrip("\n").split("\t")
            table[f"《{label}》"] = "".join(f"《{t}》" for t in tags.split(","))
    return table


def read_tag(path=TAG_PATH):
    if not os.path.exists(path):
        return {}
    return {word: [[] if v == "-" else v.split(",") for v in values] for word, values in read_pos(path)}


def pos_end(sense):
    """区分の先頭に並ぶ品詞のタグ (--pos で入れたもの) の終わりの位置。"""
    i = 0
    while (m := LEAD.match(sense, i)) and m[1] in POS_TAG_SET:
        i = m.end()
    return i


def is_expansion(text):
    """区分の先頭のタグの後の文が、略語の元の語を示すか。参照 (「=」で始まる) でなく、日本語を含まないか、
    先頭の (…) を除いて英字で始まるもの (「American Civil Liberties Union 米国自由人権協会」)。"""
    if text.lstrip().startswith("="):
        return False
    body = text
    while (m := PAREN.match(body)):
        body = body[m.end():]
    return not JAPANESE.search(text) or bool(re.match(r"\s*[A-Za-z]", body))


def is_abbr_word(word):
    return all(ABBR_WORD.match(w.strip()) for w in word.split(","))


def fix_sense(word, sense, recorded, combined, stats):
    """規則を当てた区分を返す。stats に規則ごとの数を足す。"""
    for rule, table in (("組み合わせのラベル", combined), ("別の書き方", VARIANTS), ("法", LAW)):
        for old, new in table.items():
            if old in sense:
                stats[rule] += 1
                sense = sense.replace(old, new)
    add = []
    rest, trail = trailing_tags(sense, LABEL_TAGS)
    if trail:
        stats["後ろのタグ"] += 1
        sense, add = rest, trail
    lead, end = lead_span(sense)
    i = pos_end(sense)
    text = sense[i:]  # 品詞のタグ (--pos で入れたもの) の後
    if is_abbr_word(word) and "略" not in lead and "略" not in add and is_expansion(sense[end:]):
        stats["略"] += 1
        add = ["略"] + add
    missing = [t for t in recorded if t not in lead and t not in add]
    if missing:
        stats["tag.tsv"] += 1
        add = missing + add
    abbr = "略" in add or "略" in lead
    add = [t for t in add if t != "略"]
    if add:
        # 品詞のタグの後に入れる
        sense = sense[:i] + tag_text(add) + (text.lstrip() if i == 0 else text)
    if abbr:
        # 《略》は品詞のタグより前の、区分の先頭に置く (人の判断 2026-12-09)
        tags, end = lead_span(sense)
        if tags[:1] != ["略"]:
            if "略" in tags:
                stats["略の位置"] += 1
                sense = sense[:end].replace("《略》", "", 1) + sense[end:]
            sense = "《略》" + sense.lstrip()
    # 区分の途中の「《名》《C》」(「『August heat wave』《名》《C》8月の熱波」) も《名》を除く (PR #86 の作者の判断)
    new = re.sub(r"《名》((?:《[^》]*》)*?《[UC]》)", r"\1", sense)
    if new != sense:
        stats["途中の《名》の重なり"] += 1
        sense = new
    tags, end = lead_span(sense)
    same = [SAME_USAGE[t] for t in tags if t in SAME_USAGE and SAME_USAGE[t] in tags]
    if same:
        # 先頭の品詞のタグと同じことを示す用法の注記を除く (PR #86 の作者の指摘)
        stats["品詞と同じ用法"] += 1
        sense = tag_text(t for t in tags if t not in same) + sense[end:]
    # 頭文字を大文字 (小文字) で書くことを示す表示 (《C-》《the A-》《a-》) を、可算の《C》と紛らわしいので見出し語の
    # 綴りに書き戻す (Curie「《C-》」→「《Curie》」、abbey「《the A-》」→「《the Abbey》」、Alpine「《a-》」→「《alpine》」。
    # PR #86 の作者の指摘)
    def capital(m):
        new = expand_capital(word, m[0])
        if new is None:
            sys.exit(f"大文字の表示を見出し語から書き戻せない: {word}\t{m[0]}")
        return new
    new = re.sub(r"《[^《》]*》", lambda m: capital(m) if CAPITAL.search(m[0]) else m[0], sense)
    if new != sense:
        stats["大文字の表示"] += 1
        sense = new
    tags, end = lead_span(sense)
    new = tag_text(tags) + sense[end:].lstrip()
    if tags and new != sense:
        # 区分の先頭のタグの間と直後の空白を除く (「〔話〕 にせの」から来た「《話》 にせの」。人の判断 2026-12-09)。
        # 《a ~》のようにタグの中にある空白は残す
        stats["タグの後の空白"] += 1
        sense = new
    return sense


def apply_tags(args):
    pos = dict(read_pos(POS_PATH))
    tag = read_tag()
    combined = read_combined()
    stats, lines_by_rule, changed = collections.Counter(), collections.Counter(), {}
    for letter in LETTERS:
        path = os.path.join(args.src, f"{letter}.txt")
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
        for k, line in enumerate(lines):
            if "\t" not in line:
                continue
            word, meaning = line.split("\t", 1)
            senses = split_senses(meaning)
            if SEP.join(senses) != meaning:
                sys.exit(f"区分に分けて戻すと元に戻らない: {word}")
            values = pos.pop(word, None)
            recorded = tag.pop(word, None) or [[] for _ in senses]
            if values is None or not len(values) == len(recorded) == len(senses):
                sys.exit(f"pos.tsv・tag.tsv と区分の数が合わない (または見出しがない): {word}")
            line_stats = collections.Counter()
            new = [fix_sense(word, s, r, combined, line_stats) for s, r in zip(senses, recorded)]
            if new != senses:
                after = f"{word}\t{SEP.join(new)}"
                print(f"- {line}\n+ {after}\n")
                lines[k] = after
                changed[path] = lines
                stats.update(line_stats)
                lines_by_rule[next(r for r in TAG_RULES if line_stats[r])] += 1
    if pos:
        sys.exit(f"src/ にない見出し (pos.tsv): {', '.join(list(pos)[:10])}")
    if tag:
        sys.exit(f"src/ にない見出し (tag.tsv): {', '.join(list(tag)[:10])}")
    print("変わる区分 (規則ごと):", {r: stats[r] for r in TAG_RULES if stats[r]} or "なし")
    print("変わる行 (最初の規則ごと):", {r: lines_by_rule[r] for r in TAG_RULES if lines_by_rule[r]} or "なし")
    if args.write:
        for path, lines in changed.items():
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        print(f"src/ を書き換えた ({len(changed)} ファイル)")



def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fixes", default=FIXES, help="修正の記録 (既定: tools/text-fixes/fixes.txt)")
    ap.add_argument("--src", default=SRC, help="適用先の src/ (既定: リポジトリの src/)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--split", action="store_true",
                      help="修正の記録の代わりに、区分の途中の《U》《C》で区分を分ける")
    mode.add_argument("--pos", action="store_true",
                      help="修正の記録の代わりに、pos.tsv の品詞のタグを区分の先頭に入れる")
    mode.add_argument("--tags", action="store_true",
                      help="修正の記録の代わりに、品詞以外のタグを入れて整える (tag.tsv・tag-combined.tsv)")
    ap.add_argument("--diff", action="store_true", help="--pos で、変わる行の一覧も出す")
    ap.add_argument("--write", action="store_true", help="src/ を書き換える (指定しなければ確認だけ)")
    args = ap.parse_args()
    apply_split(args) if args.split else apply_pos(args) if args.pos else apply_tags(args) if args.tags else apply(args)


if __name__ == "__main__":
    main()
