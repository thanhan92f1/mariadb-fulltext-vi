# Vietnamese stopword list

The list in `src/mariadb_fulltext_vi/stopwords.py` (about 70 entries) was
written by hand for this project by its author, from general knowledge of
Vietnamese grammar. It was not copied from any existing stopword collection.
It is licensed under the MIT License together with the rest of the code.

## Selection rules

* Single syllables only — InnoDB indexes one syllable per token.
* Function words only, grouped as: conjunctions (`và`, `hoặc`, `nhưng`),
  prepositions (`của`, `cho`, `trong`), aspect/modality markers (`đã`,
  `đang`, `sẽ`, `rất`), sentence particles (`à`, `nhé`, `này`, `đó`),
  classifiers/quantifiers (`các`, `những`, `mỗi`) and a handful of very
  frequent verbs (`là`, `được`, `có`, `để`).
* Not included on purpose: negation (`không`, `chưa`), pronouns, numerals,
  question words (`gì`, `sao`) and spatial words (`trên`, `dưới`, `ra`,
  `vào`) — they change the meaning of a search.
* Stored in canonical form: NFC, new-style tone placement, lower case.

## Where stopwords are applied

Only to the accent-sensitive `*_norm` index. The folded index cannot use
stopwords safely: `la` is both `là` (stopword) and `lá` (leaf).
