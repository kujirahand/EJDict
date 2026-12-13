# 見出し語の発音

ejdict-hand の見出し語に付ける発音 (米音・英音) のデータと、その作り方・スクリプトの説明。

- データは `pronunciation.tsv` (37,338 見出し語、37,820 行)。読みの本体は ARPAbet で持ち、米音・英音の IPA はスクリプトで ARPAbet から作る
- 読みの元は、パブリックドメインの発音辞書 Moby Pronunciator II。2 つのローカル LLM (Qwen と Gemma 4) の回答を参考にし、すべて ARPAbet に揃えて比べ、検討して決めた
- IPA は日本の学習辞書の書き方 (日本式) にしている。表記はスクリプトで ARPAbet から一律に作るので、表記の細部はスクリプトを直せば変えられる
- `src/` への書き戻し (訳語欄の区分の先頭に `【...】` で入れる。#83) は、この作業の範囲外とする。発音を決めるために直した見出し語の綴り (`fixes-pron.txt`) だけを `src/` に当てた

```
record	【rékərd】《C》(…の)『記録』,… / 《形》記録的な / 【rikɔ́ːrd】《他》(文書・写真などに)…を『記録する』 / …
```

## 1. 出典とライセンス

成果物は本体と同じく CC0。

| 出典 | 使い方 | ライセンス |
| :--- | :--- | :--- |
| Moby Pronunciator II (Grady Ward) | 読みの元データ | パブリックドメイン |
| Qwen3.8-Flash-Next | 読みの参考 (生成と判定) | Qwen Community License 1.0 |
| Gemma 4 31B | 読みの参考 (生成と判定) | Apache 2.0 |

- **Moby Pronunciator II:** Project Gutenberg の [eBook #3205](https://www.gutenberg.org/ebooks/3205) で配布されている。説明文 ([3205-0.txt](https://www.gutenberg.org/files/3205/3205-0.txt)) に "Public Domain material by grant from the author, January, 2001." とある。データ本体 (`mpron.txt`) には Gutenberg のヘッダーやライセンス条項は含まれない
- **Qwen:** [LICENSE](https://huggingface.co/Qwen/Qwen3.8-Flash-Next/blob/main/LICENSE) は MIT 型の許諾に条件 2 つ (大規模な製品でのモデル名の表示、MaaS 事業者の別途ライセンス) を付けたもの。生成物の権利・利用制限・帰属表示の条項はない。実行は Strata が既定で使う [ISTA-DASLab の GSQ-RCO GGUF](https://huggingface.co/ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF) の IQ3_S で、同じく生成物の制限はない。条件が及ぶのは生成した者で、辞書の利用者には及ばない
- **Gemma 4:** [google/gemma-4-31B-it](https://huggingface.co/google/gemma-4-31B-it) は Apache 2.0 で、追加の条項はない。実行は Ollama の `gemma4:31b-it-qat` (ライセンス層は Apache License 2.0 の本文)
- 発音の表記は事実的な情報で、著作物性も乏しい。以上から、成果物を CC0 とすることに支障はないと判断した

## 2. データの形式 (`pronunciation.tsv`)

1 行 1 読みの TSV で、列は `見出し語・ARPAbet・アメリカ発音・イギリス発音・属性・備考`。

```
見出し語	ARPAbet	アメリカ発音	イギリス発音	属性	備考
record	R EH1 K ER0 D	rékərd	rékəd	#1,C
record	R IH0 K AO1 R D	rikɔ́ːrd	rikɔ́ːd	#7,他
tune	T {|Y} UW1 N	túːn	tjúːn
```

| 列 | 内容 |
| :--- | :--- |
| 見出し語 | `src/` の行のキーのまま (`color,colour` のようなカンマ区切りも分けない) |
| ARPAbet | 読みの本体。読みを直すときはこの列を直し、`convert` で発音の列を作り直す。英米で違う音は `{米|英}` と書く (4.1) |
| アメリカ発音 | 米音。ARPAbet から作る。空なら未定 |
| イギリス発音 | 英音。ARPAbet から作る。空なら英米共通、`?` なら英音が分からない |
| 属性 | コンマ区切り (下の表) |
| 備考 | 自由記述。読みを決められなかった行は、発音を空にして「未定」と書く |

| 属性 | 意味 |
| :--- | :--- |
| `#N` | 区分番号。訳語欄を ` / ` で区切った 1 始まりの番号 (#87 の `drink#5` と同じ数え方)。省略時は 1 |
| `綴り:X` | カンマ区切りの見出し語のうち、綴り X だけの読み (`Bircher,Birchite`) |
| 品詞のタグ (`他`・`名` など) | その区分の品詞。`src/` が直されて区分がずれたときに `check` で見付ける |
| `英音不明` | 規則で誤る英音を作らずに `?` にする。今のデータにはない (新しく入る語のためのもの) |

- 読みが 1 つの見出し語は 1 行で、属性は空。品詞・語義で読みが変わる見出し語は、読みが変わる区分ごとに行を分け、区分番号と品詞を書く (453 見出し語)
- 略語 (すべての語義の先頭に《略》) と、空白を含む見出し語 (成句) は載せていない

| 区分 | 行数 |
| :--- | ---: |
| 英米共通 (イギリス発音が空) | 20,886 |
| 英音あり | 16,826 |
| 未定 (発音が空) | 108 |

未定の 108 行は、候補にふつうの読みがなかった外来語・外国の固有名や、候補がどれも誤っていた語。

## 3. 表記 (米音)

ARPAbet から `arpabet.to_ipa` で IPA にし、`arpabet.to_jp` で日本の学習辞書の書き方にする。

- 強勢は母音字の上に付ける。第 1 強勢はアキュート、第 2 強勢はグレーブ (`rékərd`)。二重母音は最初の字に付ける。合成済みの文字があるものは NFC
- 強勢のある i・u・ɔ と、r の前の ɑ には ː を付ける (seat síːt、law lɔ́ː、car kɑ́ːr)。hot と father の ɑ は米音では区別できないので、ː を付けない
- ɪ・ʊ・ɛ は i・u・e と書く (sit sít と seat síːt は ː で分ける)。二重母音の中も同じ (time táim、go ɡóu)
- ɚ は ər、強勢のある ɝ は əːr と書く (bird bə́ːrd、teacher tíːtʃər)
- r の前の i・e・u (二重母音の後半を含む) は iər・eər・uər と書く (here híər、care kéər、fire fáiər)。r の後に母音が続くものは、ARPAbet の EA・IA で書き分ける (Mary méəri と very véri、serious síəriəs と mirror mírər)。強勢のある ʊ の後に r と母音が続くものも uər と書く (during dúəriŋ)

| ARPAbet | IPA | ARPAbet | IPA |
| :--- | :--- | :--- | :--- |
| IY | i | AY | aɪ (ai) |
| IH | ɪ (i) | AW | aʊ (au) |
| EY | eɪ (ei) | OY | ɔɪ (ɔi) |
| EH | ɛ (e) | ER | ɝ (əːr) / ɚ (ər) |
| AE | æ | AH | ʌ (強勢あり) / ə (強勢なし) |
| AA | ɑ | EA・IA | ɛə・ɪə (R と母音の前だけ) |
| AO | ɔ | CH・JH | tʃ・dʒ |
| OW | oʊ (ou) | SH・ZH・TH・DH・NG・HH・Y | ʃ・ʒ・θ・ð・ŋ・h・j |
| UH・UW | ʊ (u)・u | ほかの子音 | 小文字 (G は ɡ) |

括弧の中は `to_jp` の後の形。

## 4. 英音

英音も ARPAbet から作る (`arpabet.to_ipa_uk` の後に `arpabet.jp_letters`)。日本の辞書の英音にならい、iː・uː・ɑː・ɔː・ɜː、əu と書き、後に母音のない r を落とす。英国の ɒ は ɔ と書く。

### 4.1 `{米|英}` の書き方

規則で作れない英音は、ARPAbet の列の中で英米の違うところだけを `{米|英}` と書く (1,747 行)。

- 米は `{}` の外と米の側をつないだもの、英は `{}` の外と英の側をつないだもの (`arpabet.split_dual`)
- 片方を空にすれば、片方にだけある音になる (newly `N {|Y} UW1 L IY0`、英音 njúːli)
- 英の側の母音は規則を使わず、書いたとおりにする: AA は ɑː、AO は ɔː、OH は短い ɔ、EA・IA・UA は eə・ɪə・ʊə。OH・UA は英の側だけで使う
- 英が米と同じ `{AA1|AA1}` は、規則で決まらない英音を米音と同じに決める

例

| 見出し語 | ARPAbet | 米音 | 英音 |
| :--- | :--- | :--- | :--- |
| bath | `B {AE1\|AA1} TH` | bǽθ | bɑ́ːθ |
| tune | `T {\|Y} UW1 N` | túːn | tjúːn |
| because | `B IH0 K {AO1\|OH1} Z` | bikɔ́ːz | bikɔ́z |
| hurry | `HH {ER1\|AH1 R} IY0` | hə́ːri | hʌ́ri |
| schedule | `{S K\|SH} EH1 {JH\|D Y} UW0 L` | skédʒul | ʃédjul |
| fertile | `F ER1 T {AH0\|AY2} L` | fə́ːrtəl | fɜ́ːtàil |

### 4.2 規則

`{}` の外の音は、次の規則で英音にする。英米で違う語は、規則を変えずに `{米|英}` を書く。

- 強勢のある OW は əu、IY・UW は iː・uː
- 後に母音のない R は落とし、前の母音を ɪə・eə・ʊə・ɔː・ɑː・aɪə・aʊə・ɜː などにする (car kɑ́ː、here híə)
- AA・AO は、綴りの母音字を ARPAbet の母音に当てて決める (`arpabet.spell_vowels`・`uk_lot`)
  - AA: o は ɔ (hot hɔ́t)。w の後の a は ɔ (want wɔ́nt)。au は ɔː。ほかの a は ɑː (father fɑ́ːðə、drama)
  - AO: a・au・oa は ɔː (all、caught、broad)。ough は ɔː (後が F なら ɔ)。o は ɔ (dog dɔ́ɡ)
  - 母音字と母音の数が合わず決まらない語は、`{}` で書く
- 後に R と母音が続くものは、米音と同じに r を残す (story ɔ́ːri、during dúəriŋ)。ただし語末の -ory の AO2 と、-ary・-ery の弱い EH は ə にする (category kǽtəɡəri、dictionary díkʃənəri)
- AE は英音も æ、UW は英音も u とする。bath 型の ɑː と tune 型の juː は `{}` で書く
- 綴りが -ile で米音が -əl の語 (fertile、missile) は、英音が -aɪl なので規則では作らない (`?`)。今のデータでは、すべて `{AH0|AY2}` で書いてある

英音は、英国の辞書の第一の読みに合わせた。英国でも揺れる語 (Ramadan・pecan・nonchalant など) は、米音に近いほうにした。

## 5. 作り方

`pronunciation.tsv` の初期データは、次の手順で作った。各段階は `scripts/pronunciation.py` のサブコマンド (moby・gen・compare・review・derive・settle・senses・rejudge・output) で、中間のデータ・Moby の原本・LLM の記録は `work/pron/` に置いた (リポジトリには含めない)。初期データを作った後は `pronunciation.tsv` を直接直している。

### 5.1 3 つの読みを ARPAbet に揃える

元データは書き方がそれぞれ違うので、まずすべてを ARPAbet に変換し、検討は ARPAbet の上で行った。

- **Moby:** 元の表記 (`/@/`、`/-/` などの記号。強勢は母音の前の `'`・`,`) を `arpabet.from_moby` で変換した。`src/` の綴りの約 84% が Moby にあり、品詞で読みが変わる語には `record/n`・`record/v` のような行がある
- **LLM:** 全綴り (40,594) について、2 つのモデルに米音を IPA で書かせた (`gen`。プロンプトは `PROMPT.md` の gen)。複数の読みはすべて挙げさせ、品詞との対応は書かせなかった。IPA は `arpabet.from_ipa` で変換した。米音と英音の形の混在 (`ɔːr` と `ɔr`)、記号の揺れ (`ɡ` と `g`)、IPA の外の文字を、ここで吸収する
- LLM の記録は凍結し、表記の揃え方の修正は記録を書き換えずに変換の規則で行った

Moby の記号と ARPAbet (Moby の説明文の凡例による)

| Moby | 例 | ARPAbet | | Moby | 例 | ARPAbet |
| :--- | :--- | :--- | --- | :--- | :--- | :--- |
| `/&/` | dab | AE | | `/tS/` `/dZ/` | ouch | CH JH |
| `/(@)/` | air | EH | | `/N/` | bang | NG |
| `/A/` | far | AA | | `/S/` `/Z/` | she | SH ZH |
| `/eI/` | day | EY | | `/T/` `/D/` | bath | TH DH |
| `/@/` `/-/` | ado, cup | AH | | `/hw/` | white | HH W |
| `/E/` | red | EH | | `/j/` | you | Y |
| `/i/` `/I/` | see, hid | IY IH | | `/[@]/r` | bird | ER |
| `/aI/` `/Oi/` `/AU/` | ice, oil, how | AY OY AW | | `/x/` | Bach | K |
| `/O/` `/oU/` | dog, boat | AO OW | | `R` `A` `N` `Y` (外来の音) | | R AA N UW |
| `/u/` `/U/` | too, book | UW UH | | | | |

変換では R の前の母音を揃える (IY R は IH R など)。Mary と very、serious と mirror のように Moby が R と母音の前で書き分けている母音は、後から `pronunciation.tsv` の ARPAbet の列で EA・IA に直した。

### 5.2 比べて確定する

読みは次の段階で比べた (`arpabet.key`・`level_of`): 1 完全一致、2 第 2 強勢を無視、3 ゆれ (AA と AO、HH W と W など) を無視、4 強勢を無視、5 弱母音を無視。

| 決め方 | 内容 |
| :--- | :--- |
| 確定 | Moby の読みを、2 つのモデルがともに段階 3 までで挙げている綴り。Moby の読みを採る |
| 確定 (組み立て) | Moby にない綴り。別の綴り・語幹・ハイフンの各部分の Moby から読みを組み立て (`derive`)、2 つのモデルが裏付けたもの |
| 確定 (判定) | 残りの綴り。候補 (Moby または組み立て、2 つのモデル) から、正しい欄を選んだもの |
| 確定 (再判定) | 選べなかった綴り。2 つのモデルに候補から選ばせ (`rejudge`)、その結果を見直したもの |
| 略語 | すべての語義の先頭に《略》がある綴り。発音を付けない |

LLM の知識はそのまま信用できない (2 つのモデルが一致して誤ることもある) ので、Moby を基本とし、LLM の読みは手がかりにとどめた。判定と見直しは Claude と人が行った。

### 5.3 区分に割り当てる

確定した読みを `src/` の区分に割り当てた (`senses`)。

- 品詞で読みが変わる語は、Moby の品詞付きの読みを区分の品詞のタグで選んだ (名詞は n、動詞は v など)
- 同じ品詞の中で読みが変わる同綴異音語 (bow、tear、lead、row など) と、読みが複数ある語は、区分を見て読みを選んだ
- 綴りで読みが違う見出し語 (`pretence,pretense` など) は、綴りごとに分けた

### 5.4 `pronunciation.tsv` に移して直す

ここまでの結果を初期データとして `pronunciation.tsv` を作り、以後はこれを直接直した。

- 残った未定の語のうち、派生元の語から合成できるもの (`affix`) と、フランス語の綴りから作った読み (`french`) が辞書の米音と合うものを採った
- 英音は 4 の規則で作り、規則で作れない語を一語ずつ見て `{米|英}` を書いた。英音が分からない `?` は 0 行になった
- 見直しの中で見付かった Moby の読みの誤りは、ARPAbet の列を直した (gerbil の JH、lied のリート、複合語の後ろの要素の強勢など)

## 6. 見出し語の綴りの修正 (`fixes-pron.txt`)

綴りに誤りがあって発音を決められない見出し語を直し、`src/` に当てた (15 綴り、16 行)。形式は `fixes.txt` と同じで、`scripts/apply.py --fixes tools/text-fixes/fixes-pron.txt --write` で当てる。

- 2 語を詰めたもの (11): aqua regia、aqua vitae、beau geste、cecropia moth、cinema verite、finger bowl、hip bath、lobster pot、May beetle、steering committee、one's self
- ハイフンの落ちたもの (4): self-wrong、hawk-eyed、fleur-de-lis,fleur-de-lys
- `Archeozoic,Archae` は Archae (Archaeozoic の切れたもの) を外し、参照先も直した

直す形は Webster 1913 (Gutenberg #29765。パブリックドメイン) と Moby に載っている形に合わせた。

## 7. スクリプト

どれも Python の標準ライブラリだけで動く。

### 7.1 `scripts/pronunciation.py`

```sh
python3 tools/text-fixes/scripts/pronunciation.py check            # src/ と照合する
python3 tools/text-fixes/scripts/pronunciation.py convert          # 発音の列を ARPAbet から作り直す
python3 tools/text-fixes/scripts/pronunciation.py convert colour   # 指定した語の行だけ
python3 tools/text-fixes/scripts/pronunciation.py affix urbanity urbane
python3 tools/text-fixes/scripts/pronunciation.py french --first pince-nez
```

- `check` は、見出し語・区分番号・品詞・綴りが `src/` と合うか、発音の文字、ARPAbet の記号と `{}` の書き方、発音の列が ARPAbet から作った形と一致するかを確かめる
- `convert` は、アメリカ発音とイギリス発音を ARPAbet から作り直して上書きする (ARPAbet からの一方向の変換)。表記の規則を変えたら、これですべての行を作り直す
- `affix 派生語 派生元` は、派生元の読み (`pronunciation.tsv`、なければ Moby) から語尾の規則 (-ity、-ic、-ist など) で派生語の読みを作る
- `french` は、フランス語の綴りから英語化した読みを作る (鼻母音は母音と n、語末の子音字は読まないなど)。強勢は最後の音節、`--first` で最初の音節
- 初期データを作った手順のサブコマンド (5) は `work/pron/` のデータを使うので、リポジトリだけでは動かない

### 7.2 `scripts/arpabet.py`

ARPAbet と表記の変換をまとめたモジュール。直接実行すると、変換を試せる。

```sh
$ python3 tools/text-fixes/scripts/arpabet.py arpa "K {AA1|OH1} S T {|Y} UW0 M"
ARPAbet	K {AA1|OH1} S T {|Y} UW0 M
米音 IPA	kɑ́stum
米音	kɑ́stum
英音	kɔ́stjum

$ python3 tools/text-fixes/scripts/arpabet.py arpa "HH AA1 T"
...
英音	? (決まらない音: AA)
$ python3 tools/text-fixes/scripts/arpabet.py arpa "HH AA1 T" --spell hot
...
英音	hɔ́t

$ python3 tools/text-fixes/scripts/arpabet.py moby "r/I/'k/O/rd"
ARPAbet	R IH0 K AO1 R D
米音 IPA	rɪkɔ́rd
米音	rikɔ́ːrd
英音	rikɔ́ːd

$ python3 tools/text-fixes/scripts/arpabet.py ipa "ˈrɛkɚd"
ARPAbet	R EH1 K ER0 D
米音 IPA	rɛ́kɚd
米音	rékərd
英音	rékəd
```

- `arpa`: ARPAbet (`{米|英}` を含んでよい) を米音・英音にする。`--spell` で綴りを渡すと、英音の AA・AO を綴りで決める (`pronunciation.tsv` では見出し語の綴りを渡している)。-ile の規則と属性は `pronunciation.py` の側にあるので、ここでは当てない
- `moby`: Moby の表記を ARPAbet にしてから表示する
- `ipa`: IPA を ARPAbet にしてから表示する。r の落ちた英音の形などは米音に揃える
- `moby`・`ipa` は、読みを比べるために ARPAbet に揃える変換で、情報を落とすことがある (長音記号、音節の区切り、英音の形など)。ARPAbet → IPA → ARPAbet のような往復で元に戻ること (可逆性) は保証しない

表記を変えたいとき (例えば ɪ・ʊ を残す、ː を付けない) は、`arpabet.py` の `to_jp`・`long_marks`・`jp_letters`・`to_ipa_uk` などを直し、`arpabet.py arpa` で確かめてから `pronunciation.py convert` を流す。データ (ARPAbet の列) は変わらない。

## 8. 残っている課題

- 未定の 108 行 (外来語・外国の固有名など) は発音がない
- Moby は 1990 年代のデータで、現代の発音と違う語や誤りが残りうる。見付けたものは ARPAbet の列を直す
- 異形 (either の aɪ、often の t など) は並べず、ふつうの読みを 1 つにしている
- 強形・弱形などの属性は書けるが、今は使っていない
