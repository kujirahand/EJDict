# 訳語の修正と品詞のタグ

`src/` の訳語について、次の作業の記録とスクリプト。

- 訳語に見付かった誤り 376 語の修正 (`fixes.txt`。#79)
- 訳語の区分ごとの品詞と、`tags.tsv` の記法のタグの付与 (`fixes-pos.txt`・`pos.tsv`・`tag.tsv`・`tag-combined.tsv`。詳細は [POS.md](POS.md))
- 見出し語の発音 (米音・英音) のデータ (`pronunciation.tsv`。詳細は [PRONUNCIATION.md](PRONUNCIATION.md))

| ファイル | 内容 |
| :-- | :-- |
| `fixes.txt` | 修正の記録 (修正前と修正後の行、必要なものには理由) |
| `fixes-pos.txt` | 品詞付けのための区分の修正の記録 (形式は `fixes.txt` と同じ) |
| `fixes-pron.txt` | 発音を付けるための見出し語の綴りの修正の記録 (形式は `fixes.txt` と同じ) |
| `tag.tsv` | LLM の調査や人の判断で区分に付けると決めた品詞以外のタグ (形式は `pos.tsv` と同じ) |
| `tag-combined.tsv` | 組み合わせのラベル (《米話》など) と分けた形 (置き換えの記録) |
| `pos.tsv` | 訳語の区分ごとの品詞 |
| `pronunciation.tsv` | 見出し語の発音 (ARPAbet と、そこから作った米音・英音の IPA) |
| `scripts/apply.py` | `fixes.txt` (`fixes-pos.txt`) を `src/` に適用する。`--split` で区分の途中の《U》《C》で区分を分け、`--pos` で `pos.tsv` の品詞のタグを入れ、`--tags` で品詞以外のタグを機械的な規則と `tag.tsv` で入れて整える |
| `scripts/check.py` | `fixes.txt` を作る。誤りの検出 (機械的な検査と LLM)、LLM の修正案、2 つのモデルの突き合わせ、採否の記録 |
| `scripts/pos.py` | 訳語の区分ごとに品詞を付ける。品詞と同時に区分の誤りと修正案を LLM に出させ、2 つのモデルを突き合わせ、採否を記録し、`fixes-pos.txt` と `pos.tsv` を書き出す |
| `scripts/scan.py` | 区分の一部を 2 つのローカル LLM に調べさせ、突き合わせる (品詞の付け直し、名詞の《U》《C》・固有名詞、品詞以外のタグの付け漏れ) |
| `checked.json` | 不自然な読みの点検 (#92) で点検済みの見出し語の一覧。1 回 100 語ずつランダムに点検し、済んだ語をここに記録して重複を避ける |
| `scripts/audit_sample.py` | #92 の点検用に、未チェックの見出し語をランダムに抽出する (既定 100 語)。`--record FILE` で点検済みを `checked.json` に記録し、`--status` で進捗を表示する |
| `scripts/pronunciation.py` | `pronunciation.tsv` を扱う。`check` で `src/` と照合し、`convert` で ARPAbet から発音の列を作り直す。初期データを作った手順 (Moby の変換、LLM による生成と判定、区分への割り当て) のサブコマンドも持つ |
| `scripts/arpabet.py` | ARPAbet と発音の表記の変換 (米音・英音の IPA、Moby と IPA からの変換)。直接実行して変換を試せる |
| `scripts/common.py` | スクリプトに共通の定義 (`src/` の読み込み、区分への分割、誤りの種類、`pos.tsv` の読み込み、区分のタグの読み取りなど) |
| `scripts/llm.py` | ローカル LLM を呼び出すモジュール |
| `PROMPT.md` | `check.py`・`pos.py`・`scan.py`・`pronunciation.py` が LLM に送るプロンプト (サブコマンドごとの節) |
| `POS.md` | 品詞とタグの説明 (データの形式、作り方、`src/` にタグを入れる規則、確認が必要な点) |
| `PRONUNCIATION.md` | 発音のデータの説明 (出典、データの形式、表記の規則、作り方、スクリプトの使い方) |

スクリプトはすべて Python の標準ライブラリだけで動く。作業中のデータ (誤りの一覧 `issues.tsv`、採否の記録 `decisions.tsv`、モデルの出力 `work/`) はリポジトリには含めない。

## 作り方

品詞付けの作業 (訳語の区分ごとに品詞を付ける試み) の途中で見付かった誤りを直したもの。Claude Opus 5.5 が全体の進行 (orchestrator) を担った。ライセンスへの配慮から、修正の文面は Claude Opus 5.5 ではなく、次の 2 つのローカル LLM に書かせた。

- Qwen3.8-Flash-Next (Strata、ISTA-DASLab GSQ-RCO GGUF の IQ3_S)
- Gemma 4 31B (Ollama、`gemma4:31b-it-qat`)

1. **誤りの検出：** `check.py` の検出と、品詞付けの際に 2 つの LLM が示した問題を、Claude Opus 5.5 がすべて確認し、誤りと判定したものを一覧にした。品詞付けの作業は [POS.md](POS.md) にまとめた。
2. **修正案：** 誤りの箇所と種類を示して、2 つの LLM にそれぞれ修正後の行を出させた。
3. **採否：** 2 つの案を突き合わせた一覧で Claude Opus 5.5 が案を比べ、適切な方を採った。どちらも採らなかったものは、採らなかった理由を添えて出させ直した (最大 5 周)。
4. **確認：** 書き出した `fixes.txt` を人が確認し、必要なものは直した。

Claude Opus 5.5 が書いたのは、誤りの判定、案の採否、`fixes.txt` の理由の行だけで、訳語の文面は書いていない。訳語の文面は、2 つの LLM の案か、確認の際に人が直したもの。

## 誤りの種類

| 種類 | 意味 |
| :-- | :-- |
| 訳語と見出し語の不一致 | 訳語の品詞や内容が見出し語と合わない |
| 取り違え | 別の語 (綴りの似た語など) の訳語が入っている |
| 区切りの不足 | 別の語義が「・」や空白などでつながり、` / ` で区切られていない |
| 区切りの過剰 | 用法の注記 (〈C〉、《名詞の前にのみ用いて》など) や訳語の一部だけが、` / ` で切り離されて 1 つの区分になっている |
| 括弧の巻き込み | 閉じていない括弧が、後の区分を巻き込んでいる |
| 括弧 | 括弧の対応の崩れ (後の区分を巻き込まないもの) |
| 重複 | 同じ訳語の区分が重複している |
| 欠落 | 訳語が抜けている、または途中で切れている (注記や構文の表示だけが残り、対応する訳語がない区分を含む) |
| 注釈の混入 | 辞書の訳語でない説明文や感想が入っている |
| 誤字 | 誤字・脱字 |
| 文法 | 「…を～を」のような助詞の誤りなど |
| 書式 | 先頭・末尾の「・」、末尾のピリオド、『』の中の読点、「…を」の「…」の抜け、括弧の中の ` / ` など |
| 見出し語の綴りの誤り | 見出し語の綴りが誤っている |

## `fixes.txt` の形式

- `## <誤りの種類>` の行は種類の見出し。それ以外の `#` で始まる行は注記。
- 1 つの修正は、`- ` に続く修正前の行と `+ ` に続く修正後の行の 2 行で、修正ごとに空行で区切る。行は `src/` と同じ「見出し語<TAB>訳語」。
- 無関係な語が 1 つの見出しになっているものは、`+` の行を複数にして見出しを分ける (`fixes-pos.txt` の prise,prize など)。分けた行は見出し語の順の位置に入る。
- 1 つの見出し語に複数の種類の誤りがあるものは、主な種類の節に置く。
- 区分の削除や訳語の書き換えなど、修正前後の行と種類だけでは意図が分からない修正には、`-` の行の前に理由を 1 行置く。節の中は理由のある修正を先に置き、すべての修正に理由がある節はファイルの先頭に置く。

例:

```
## 訳語と見出し語の不一致

名詞の形で、形容詞の見出し語に合わない。形容詞の形にすると他の区分と同じになるので削除
- fissile	分裂しやすい / 核分裂性の / 分裂性 / 核分裂性
+ fissile	分裂しやすい / 核分裂性の
```

## 手順

リポジトリの最上位で実行する。LLM の接続先は環境変数 `STRATA_HOST`、`OLLAMA_HOST` で指定する。

1. 誤りの候補を検出し、確認して誤りを `issues.tsv` (見出し語<TAB>区分<TAB>種類、1 行目は見出し) に加える。候補は、機械的な検査と、2 つのモデルの検出の両方から集める。括弧の対応は機械的に検出できるので、モデルには探させない。

   ```
   python3 tools/text-fixes/scripts/check.py scan -o 候補.tsv
   python3 tools/text-fixes/scripts/check.py detect --provider strata --words 語.txt
   python3 tools/text-fixes/scripts/check.py detect --provider ollama --words 語.txt
   python3 tools/text-fixes/scripts/check.py compare --detect --words 語.txt   # work/detect.txt
   ```

2. 2 つのモデルで修正案を出させる。1 周目は、`issues.tsv` にあって `fixes.txt` にまだない見出し語が対象。

   ```
   python3 tools/text-fixes/scripts/check.py propose --provider strata -r 1
   python3 tools/text-fixes/scripts/check.py propose --provider ollama -r 1
   ```

3. `python3 tools/text-fixes/scripts/check.py compare -r 1` で `work/fixes-round1.txt` を作り、案を比べる。
4. 判定を「見出し語<TAB>採用<TAB>理由<TAB>説明」の TSV に書き、`python3 tools/text-fixes/scripts/check.py decide -r 1 判定.tsv` で記録する。採用した修正が `fixes.txt` に入る。採用は `一致`、`qwen`、`gemma`、`却下`。
5. 却下したものは、2 周目 (`-r 2`) として 2 から繰り返す。
6. `fixes.txt` を確認し、必要なら直接直す。人が直した修正は、その見出し語を判定し直さない限り、`decide` で書き出し直しても残る。

## 適用

リポジトリの最上位で実行する。`+` の行が `src/` にすでにあるものは適用済みとして扱う。`-` の行とも `+` の行とも一致しないものは適用せずに報告する。適用した後、各行を見出し語の頭文字のファイルに置き、見出し語の UTF-8 のバイト順に並べ直す (`tools/check_quality.py` の検査に合わせるため。見出し語の綴りを直した行は位置が変わる)。

```
python3 tools/text-fixes/scripts/apply.py           # 確認だけ
python3 tools/text-fixes/scripts/apply.py --write   # src/ を書き換える
```

## 品詞とタグ

`src/` の訳語の区分 (` / ` で区切られた部分) ごとに品詞を調べ (`pos.tsv`)、`tags.tsv` の記法の品詞のタグと品詞以外のタグを区分の先頭に入れる。データの形式、作り方、タグを入れる規則は [POS.md](POS.md) にまとめた。`src/` には次の順に当てる (どれも何度当てても同じ。`--write` を付けなければ確かめるだけ)。

```
python3 tools/text-fixes/scripts/apply.py --fixes tools/text-fixes/fixes-pos.txt --write   # 区切りの修正
python3 tools/text-fixes/scripts/apply.py --split --write  # 区分を分ける
python3 tools/text-fixes/scripts/apply.py --pos --write    # 品詞のタグ
python3 tools/text-fixes/scripts/apply.py --tags --write   # 品詞以外のタグ
```
