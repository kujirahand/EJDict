#!/usr/bin/env python3
"""pronunciation.tsv の発音を src/ の各区分へ書き戻す (Issue #95)。

形式は #94 の決定に従う:
- 置き場所: 区分の先頭、品詞タグ (《...》) の後ろ
- 米英が異なる場合: 【米音 | 英英音】、同じ場合: 【米音】
- 連続する区分で読みが同じなら最初の区分にだけ付け、読みが戻ったらまた付ける
- 綴りで読みが違う複合見出しは、最初の区分に綴り別併記で付ける
  例: 【afterward ǽftərwərd | 英ɑ́ːftəwəd; afterwards ǽftərwərdz | 英ɑ́ːftəwədz】
- 発音データのない見出し・区分、未定行には付けない
- 参照のみの見出し (本文が =... のもの) には付けない。発音は参照先に付く

使い方:
  python3 apply_pronunciation.py            # ドライラン (統計だけ表示)
  python3 apply_pronunciation.py --apply    # src/ に書き込む
  python3 apply_pronunciation.py --strip    # 挿入した【...】を除去して元に戻す
  python3 apply_pronunciation.py --verify   # 挿入→除去で元に戻るかメモリ上で検証

【...】は書き戻し前の src/ には存在しないため、--strip で完全に元へ戻せる。
"""

import argparse
import re
import sys
from collections import OrderedDict
from pathlib import Path

BASE = Path(__file__).resolve().parents[3]
TSV = BASE / "tools" / "text-fixes" / "pronunciation.tsv"
SRC = BASE / "src"

SENSE_SEP = " / "
LEAD_TAGS = re.compile(r"^(《[^》]*》)+")
LBR = "【"
RBR = "】"


def format_pron(us, uk):
    if uk and uk != us:
        return f"{us} | 英{uk}"
    return us or uk


def load_pronunciation():
    data = {}
    for line in TSV.read_text(encoding="utf-8").splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        hw, us, uk, attr = parts[0], parts[2], parts[3], parts[4]
        if not us and not uk:
            continue
        m = re.search(r"#(\d+)", attr)
        sense = int(m.group(1)) if m else None
        sp = re.search(r"綴り:([^,]+)", attr)
        data.setdefault(hw, []).append(
            {"us": us, "uk": uk, "sense": sense,
             "spell": sp.group(1) if sp else None}
        )
    return data


def head_bracket(rows):
    spell_rows = [r for r in rows if r["spell"]]
    if not spell_rows:
        return None
    groups = OrderedDict()
    for r in spell_rows:
        groups.setdefault((r["us"], r["uk"]), []).append(r["spell"])
    if len(groups) == 1:
        (us, uk), _ = next(iter(groups.items()))
        return LBR + format_pron(us, uk) + RBR
    parts = []
    for (us, uk), spells in groups.items():
        parts.append(f"{','.join(spells)} {format_pron(us, uk)}")
    return LBR + "; ".join(parts) + RBR


def insert_after_tags(sense, bracket):
    m = LEAD_TAGS.match(sense)
    if m:
        return sense[: m.end()] + bracket + sense[m.end():]
    return bracket + sense


def apply_to_entry(body, rows):
    senses = body.split(SENSE_SEP)
    by_sense = {}
    entry_level = None
    for r in rows:
        if r["spell"]:
            continue
        if r["sense"] is None:
            entry_level = r
        elif r["sense"] not in by_sense:
            by_sense[r["sense"]] = r
    if entry_level is not None and 1 not in by_sense:
        by_sense[1] = entry_level

    head = head_bracket(rows)
    inserted = 0
    last_key = None
    new_senses = []
    for i, sense in enumerate(senses, 1):
        bracket = None
        key = None
        if i == 1 and head is not None:
            bracket = head
            key = ("head", head)
        elif i in by_sense:
            r = by_sense[i]
            key = (r["us"], r["uk"])
            if key != last_key:
                bracket = LBR + format_pron(r["us"], r["uk"]) + RBR
        if bracket is not None and not sense.startswith("="):
            sense = insert_after_tags(sense, bracket)
            inserted += 1
            last_key = key
        new_senses.append(sense)
    return SENSE_SEP.join(new_senses), inserted


def strip_entry(body):
    senses = body.split(SENSE_SEP)
    out = []
    for sense in senses:
        m = LEAD_TAGS.match(sense)
        pos = m.end() if m else 0
        if sense[pos:pos + 1] == LBR:
            end = sense.find(RBR, pos)
            if end != -1:
                sense = sense[:pos] + sense[end + 1:]
        out.append(sense)
    return SENSE_SEP.join(out)


def iter_entries():
    for path in sorted(SRC.glob("*.txt")):
        lines = path.read_text(encoding="utf-8").splitlines()
        yield path, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--strip", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()

    if args.strip:
        changed = 0
        for path, lines in iter_entries():
            new_lines = []
            file_changed = False
            for line in lines:
                if "\t" in line:
                    hw, body = line.split("\t", 1)
                    new_body = strip_entry(body)
                    if new_body != body:
                        changed += 1
                        file_changed = True
                    new_lines.append(f"{hw}\t{new_body}")
                else:
                    new_lines.append(line)
            if args.apply and file_changed:
                path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        print(f"除去対象の見出し: {changed}")
        if not args.apply:
            print("ドライランです。除去するには --strip --apply を付けてください。")
        return

    data = load_pronunciation()
    changed_entries = 0
    total_brackets = 0
    verify_errors = 0
    for path, lines in iter_entries():
        new_lines = []
        file_changed = False
        for line in lines:
            if "\t" in line:
                hw, body = line.split("\t", 1)
                rows = data.get(hw)
                if rows:
                    new_body, n = apply_to_entry(body, rows)
                    if n:
                        changed_entries += 1
                        total_brackets += n
                        file_changed = True
                        if args.verify and strip_entry(new_body) != body:
                            verify_errors += 1
                            if verify_errors <= 3:
                                print(f"検証失敗: {hw}", file=sys.stderr)
                        line = f"{hw}\t{new_body}"
            new_lines.append(line)
        if args.apply and file_changed:
            path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    print(f"対象見出し: {changed_entries}、挿入する【】: {total_brackets}")
    if args.verify:
        print(f"検証 (挿入→除去で元に戻るか): エラー {verify_errors}")
    if not args.apply and not args.verify:
        print("ドライランです。書き込むには --apply を付けてください。")


if __name__ == "__main__":
    main()
