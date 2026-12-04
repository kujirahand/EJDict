"""修正の記録 fixes.txt を src/ に適用する (標準ライブラリのみ、ほかのファイルに依存しない)。

fixes.txt の形式:
  「## <誤りの種類>」の行は種類の見出し。それ以外の「#」で始まる行は注記。
  1 つの修正は次の 2 行 (理由があれば 3 行) で、修正ごとに空行で区切る。
    [<理由>]
    - <修正前の行>
    + <修正後の行>
  行は src/ と同じ「見出し語<TAB>訳語」。1 つの見出し語は 1 回だけ現れる。
「+」の行が src/ にすでにあるものは適用済みとして扱う (再実行しても失敗にしない)。
「-」の行とも「+」の行とも一致しないものは適用せずに報告する。
適用した後、各行を見出し語の頭文字のファイルに置き、ファイルの中を見出し語の UTF-8 のバイト順に並べる
(tools/check_quality.py の検査に合わせる。見出し語の綴りを直した行の位置が変わる)。
fixes.txt は check.py decide が書き出す (このファイルの write_fixes を使う)。

使い方 (リポジトリの最上位で):
  python3 tools/text-fixes/scripts/apply.py           # 適用できるかの確認だけ
  python3 tools/text-fixes/scripts/apply.py --write   # src/ を書き換える
"""

import argparse
import os
import re
import sys

# このスクリプトは tools/text-fixes/scripts/ にあり、データは tools/text-fixes/ に置く
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXES = os.path.join(HERE, "fixes.txt")
SRC = os.path.join(os.path.dirname(os.path.dirname(HERE)), "src")

FIXES_HEADER = "# 本文の誤り。check.py decide が書き出し、人が確認して直す。形式は README.md を参照"
# fixes.txt の節の順。関係する種類を並べる (どの節に入れるかは check.KINDS の順で決める)
SECTIONS = ("区切りの不足", "区切りの過剰", "括弧の巻き込み", "括弧", "重複",
            "訳語と見出し語の不一致", "取り違え", "欠落", "注釈の混入",
            "誤字", "文法", "書式", "見出し語の綴りの誤り")



class FormatError(Exception):
    pass


def parse_fixes(path=FIXES):
    """修正の記録を読み、[{"kind": 種類, "reason": 理由 (なければ ""), "before": 修正前の行,
    "after": 修正後の行}] を返す。ファイルがなければ空。形式が崩れていれば FormatError。"""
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
            if len(rec) not in (2, 3):
                raise FormatError(f"{rec[0][0]}: 修正が「[理由]」「- 修正前」「+ 修正後」の行でない")
            reason = rec.pop(0)[1] if len(rec) == 3 else ""
            if reason.startswith(("- ", "+ ")):
                raise FormatError(f"{rec[0][0]}: 「-」「+」の行が多い")
            (w1, before), (w2, after) = rec
            for w, text, mark in ((w1, before, "- "), (w2, after, "+ ")):
                if not text.startswith(mark) or "\t" not in text:
                    raise FormatError(f"{w}: 「{mark.strip()} 見出し語<TAB>訳語」の行でない")
            if kind is None:
                raise FormatError(f"{w1}: 種類の見出しの前に修正がある")
            word = before[2:].split("\t", 1)[0]
            if word in seen:
                raise FormatError(f"{w1}: {word} が重複している")
            seen.add(word)
            entries.append({"kind": kind, "reason": reason, "before": before[2:], "after": after[2:]})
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
    # 適用し、見出し語の頭文字のファイルに振り分ける
    new = {name: [] for name in names}
    # 適用済みの判定用 (修正後の行 -> todo のキー。見出し語の綴りを直した行も引けるように行全体で引く)
    done = {e["after"]: word for word, e in todo.items()}
    applied = already = 0
    for name in names:
        for line in old[name]:
            e = todo.get(head(line))
            if e is not None and line == e["before"]:
                del todo[head(line)]
                line = e["after"]
                applied += 1
            elif line in done and done[line] in todo:
                del todo[done[line]]
                already += 1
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
    for word in todo:
        print(f"  適用できない (src/ の行が修正前とも修正後とも違う、または見出し語がない): {word}", file=sys.stderr)
    sys.exit(0 if not todo else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fixes", default=FIXES, help="修正の記録 (既定: tools/text-fixes/fixes.txt)")
    ap.add_argument("--src", default=SRC, help="適用先の src/ (既定: リポジトリの src/)")
    ap.add_argument("--write", action="store_true", help="src/ を書き換える (指定しなければ確認だけ)")
    apply(ap.parse_args())


if __name__ == "__main__":
    main()
