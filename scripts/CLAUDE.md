# Scripts

## analyze_tokens.py

Measures how long Wikipedia articles, sections, and paragraphs are in tokens, using the `bert-base-uncased` tokenizer.

- **Input:** the decompressed XML dump in `data/decompressed/`
- **Output:** `articles.csv`, `sections.csv`, `paragraphs.csv`, plus a histogram PNG and a summary statistics CSV (`*_summary.csv`) for each, in `articles/`, `sections/`, and `paragraphs/` under `data/token-analysis/`
- **Skips:** redirects, non-article pages, non-prose content (tables, refs, images, etc.), and sections like References and See also
- **Run:** `python scripts/analyze_tokens.py` (requires `matplotlib`, `mwparserfromhell`, and `tokenizers`)
