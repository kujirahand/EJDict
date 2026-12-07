# English-Japanese Dictionary "ejdict-hand"

- This is the English-Japanese Dictionary data (Public Domain / No Copyright).
- This is public domain English-Japanese dictionary data.

## Download Dictionary Data

You can download the data in text format or SQLite format from the Kujirahand website below:

- [Download Dictionary Data](http://kujirahand.com/web-tools/EJDictFreeDL.php)

## Test the Dictionary Data

You can test the dictionary data on the following website:

- [Test the Dictionary Data](https://kujirahand.com/web-tools/EJDict.php)

## Found a Mistake?

- Feel free to submit a pull request or send corrections via email.

## Data Format

- In the `src` directory, there are text data files organized by alphabet.
- Each file in `src` is sorted by the entire headword column (including comma-separated variants) in case-sensitive UTF-8 byte order.
- The text file in `release` concatenates the source files in filename order.
- `just check` validates the data format, duplicate headwords, brackets, ordering, consecutive duplicate meanings and whitespace. Unspaced `/` characters need contextual review because they also occur in fractions and abbreviations.

Each dictionary entry is formatted as follows:

```plaintext
word1 \t meaning1
word2 \t meaning2
word3 \t meaning3
...
```

If words have the same meaning but slightly different spellings, they are listed separated by commas:

```plaintext
word1, word2, word3 \t meaning
```

## Tools

```sh
# Combine dictionary data split by alphabet into one file
$ php tools/join-files.php

# Convert dictionary data into SQLite format
$ php tools/tosqlite.php
```

## Meaning of Dictionary Symbols

The main symbols are listed below. For all symbols and details, see the following documents (in Japanese):

- [Dictionary tags](docs/dictionary-tags.md): part of speech, countability, region, register, etc. ([tags.tsv](tags.tsv) is the machine-readable list)
- [Dictionary notations](docs/dictionary-notations.md): separators, brackets, cross-references, etc.

### Main Symbols

- `A / B / C` indicates that the word has meanings A, B, and C.
- `A, B, C` indicates that B and C are synonyms or alternative expressions for A.
- `A; B` marks a larger break within one sense, or separates parts of an explanation.
- `A(B)` provides additional information B about A.
- `=A / B` indicates that it has the same meaning as A and also has another meaning B.
- `《C》` stands for "countable noun," meaning a noun that can be counted, e.g., "an apple."
- `《U》` stands for "uncountable noun," meaning a noun that cannot be counted, e.g., "water."
- `《名》` means "noun."
- `《形》` means "adjective."
- `《副》` means "adverb."
- `《動》` means "verb."
- `《米》` indicates American English.
- `《英》` indicates British English.
- `《俗》` indicates slang.
- `《話》` indicates colloquial (spoken) expressions.
- `《文》` indicates literary (written) expressions.
- `《差別表現》` indicates discriminatory expressions. Please avoid using them.
- `《まれ》` indicates rarely used expressions.
- `《法》` indicates legal terms.

## License

- [Public Domain CC0](https://creativecommons.org/publicdomain/zero/1.0/)
- [Public Domain CC0 (Japanese)](https://creativecommons.org/publicdomain/zero/1.0/deed.ja)