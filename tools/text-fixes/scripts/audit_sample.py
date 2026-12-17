#!/usr/bin/env python3
"""不自然な読みの点検 (Issue #92) 用に、未チェックの見出し語をランダム抽出する。

AI で全件を監査するとトークンを大量に消費するため、1 回 100 語ずつ
ランダムに (重複なく) 抽出して点検する。点検済みの見出し語は
tools/text-fixes/checked.json に保存し、次回以降の抽出から除外する。

使い方:
  # 未チェックから 100 語を抽出し、その読み (pronunciation.tsv の行) を表示する。
  # 抽出した見出し語の一覧は /tmp/ejdict-audit-sample.txt にも書く (点検後に使う)。
  python3 tools/text-fixes/scripts/audit_sample.py [--count 100] [--seed N]

  # 点検が終わったら、抽出した見出し語を checked.json に記録する。
  python3 tools/text-fixes/scripts/audit_sample.py --record /tmp/ejdict-audit-sample.txt

  # 進捗 (チェック済み / 全体) を表示する。
  python3 tools/text-fixes/scripts/audit_sample.py --status

抽出対象は pronunciation.tsv で発音が決まっている見出し語 (未定の行は除く)。
見出し語単位で数えるため、複数区分に分かれる語も 1 語として扱う。
"""

import argparse
import json
import random
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[3]
TSV = BASE / "tools" / "text-fixes" / "pronunciation.tsv"
CHECKED = BASE / "tools" / "text-fixes" / "checked.json"
DEFAULT_SAMPLE_OUT = Path("/tmp/ejdict-audit-sample.txt")


def load_rows():
    """pronunciation.tsv を {見出し語: [行の列リスト]} で返す (発音のある行のみ)。"""
    rows = {}
    for line in TSV.read_text(encoding="utf-8").splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        hw, us, uk = parts[0], parts[2], parts[3]
        if not us and not uk:
            continue  # 未定
        rows.setdefault(hw, []).append(parts)
    return rows


def load_checked():
    if not CHECKED.exists():
        return []
    data = json.loads(CHECKED.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
        raise SystemExit(f"{CHECKED} は文字列の JSON 配列でなければなりません")
    return data


def save_checked(checked):
    body = "[\n" + ",\n".join(f"  {json.dumps(x, ensure_ascii=False)}" for x in checked) + "\n]\n"
    CHECKED.write_text(body, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=100, help="抽出する語数 (既定 100)")
    ap.add_argument("--seed", type=int, default=None, help="再現用シード (通常は指定しない)")
    ap.add_argument("--record", metavar="FILE", help="FILE の見出し語を checked.json に記録する")
    ap.add_argument("--status", action="store_true", help="進捗を表示する")
    args = ap.parse_args()

    rows = load_rows()
    checked = load_checked()

    if args.status:
        print(f"チェック済み {len(set(checked))} / 全 {len(rows)} 語 (残り {len(rows) - len(set(checked))} 語)")
        return

    if args.record:
        wanted = [ln.strip() for ln in Path(args.record).read_text(encoding="utf-8").splitlines() if ln.strip()]
        unknown = [w for w in wanted if w not in rows]
        if unknown:
            raise SystemExit(f"pronunciation.tsv にない見出し語があります: {unknown}")
        merged = list(dict.fromkeys(checked + wanted))
        save_checked(merged)
        print(f"記録しました: 今回 {len(wanted)} 語、累計 {len(merged)} / {len(rows)} 語")
        return

    if DEFAULT_SAMPLE_OUT.exists():
        prev = [ln.strip() for ln in DEFAULT_SAMPLE_OUT.read_text(encoding="utf-8").splitlines() if ln.strip()]
        unrecorded = [w for w in prev if w not in set(checked)]
        if unrecorded:
            raise SystemExit(
                f"{DEFAULT_SAMPLE_OUT} に未記録の抽出が {len(unrecorded)} 語あります。"
                "先に --record で記録するか、不要なら同ファイルを削除してから抽出してください")

    pool = [hw for hw in rows if hw not in set(checked)]
    if len(pool) < args.count:
        print(f"未チェックは {len(pool)} 語しかありません", file=sys.stderr)
    rng = random.Random(args.seed) if args.seed is not None else random.SystemRandom()
    sample = rng.sample(pool, min(args.count, len(pool)))

    DEFAULT_SAMPLE_OUT.write_text("\n".join(sample) + "\n", encoding="utf-8")
    for hw in sample:
        for parts in rows[hw]:
            print("\t".join(parts[:5]))
    print(f"# 抽出 {len(sample)} 語 (未チェック {len(pool)} 語中) -> {DEFAULT_SAMPLE_OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
