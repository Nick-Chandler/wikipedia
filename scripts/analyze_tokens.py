"""Run with python scripts/analyze_tokens.py after installing
matplotlib, mwparserfromhell and tokenizers.
"""
import csv
import hashlib
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from statistics import fmean, pstdev, quantiles
from tempfile import TemporaryDirectory

import mwparserfromhell as wiki
from tokenizers import Tokenizer

DATA = Path(__file__).resolve().parents[1] / "data"
XML = DATA / "decompressed/enwiki-latest-pages-articles-multistream1.xml-p1p41242.xml"
OUTPUT = DATA / "token-analysis"
SKIP = {"references", "external links", "further reading", "see also", "notes",
        "bibliography", "sources", "citations", "notes and references", "footnotes"}


def tokenizer_data():
  # Reuse the old script's cache if present. Otherwise load into memory only.
  cache = OUTPUT / "bert-base-uncased.json"
  if cache.exists():
    data = cache.read_bytes()
  else:
    url = "https://huggingface.co/bert-base-uncased/resolve/main/tokenizer.json"
    with urllib.request.urlopen(url, timeout=60) as response:
      data = response.read()
  if hashlib.sha256(data).hexdigest() != "ce64fce797c24f68df90b40a3f74f579b336a493db14bd583fd520ea0d8c9a98":
    raise ValueError("Unexpected bert-base-uncased tokenizer file")
  return data.decode("utf-8")


def init_worker(data):
  global tokenizer
  tokenizer = Tokenizer.from_str(data)
  if hasattr(tokenizer, "compile"):  # tokenizers 1.x
    tokenizer = tokenizer.compile()


def articles():
  events = ET.iterparse(XML, events=("start", "end"))
  root = next(events)[1]
  for event, page in events:
    if event != "end" or page.tag.rsplit("}", 1)[-1] != "page":
      continue
    if page.findtext("{*}ns") == "0" and page.find("{*}redirect") is None:
      raw = page.findtext("{*}revision/{*}text") or ""
      if raw.strip() and not re.match(r"(?i)\s*#redirect\b", raw):
        yield page.findtext("{*}title"), raw
    root.clear()


def count_paragraphs(nodes):
  code = wiki.wikicode.Wikicode(nodes)
  for tag in code.filter_tags(recursive=False):
    if str(tag.tag).lower() in {"ref", "references", "gallery", "table", "math", "syntaxhighlight", "timeline"}:
      code.remove(tag)
  for link in code.filter_wikilinks(recursive=False):
    if re.match(r"(?i)^\s*(file|image|category)\s*:", str(link.title)):
      code.remove(link)
  text = code.strip_code(normalize=True, collapse=False)
  return [len(tokenizer.encode(" ".join(p.split()), add_special_tokens=False).ids)
          for p in re.split(r"\n[ \t]*\n+", text) if p.strip()]


def analyze(article):
  # Every heading starts a new section, so nested text is counted only once.
  title, raw = article
  rows, nodes = [], []
  heading, skip = "Introduction", 0
  for node in wiki.parse(raw).nodes:
    if isinstance(node, wiki.nodes.Heading):
      if nodes:
        rows.append((heading, count_paragraphs(nodes)))
        nodes = []
      heading = node.title.strip_code().strip()
      if not skip or node.level <= skip:
        skip = node.level if heading.casefold() in SKIP else 0
    elif not skip:
      nodes.append(node)
  if nodes:
    rows.append((heading, count_paragraphs(nodes)))
  return title, rows


def histogram(path, counts, width):
  import matplotlib
  matplotlib.use("Agg")
  import matplotlib.pyplot as plt
  from matplotlib.ticker import StrMethodFormatter

  # Group the long tail into the last bar without dropping any observations.
  bins = [0] * 17
  for tokens, frequency in counts.items():
    bins[min((tokens - 1) // width, 16)] += frequency
  fig, ax = plt.subplots(figsize=(11, 5), layout="constrained")
  ax.bar(range(17), bins, width=0.94, color="#2364a9")
  labels = [f"{i*width+1}-{(i+1)*width}" for i in range(16)] + [f">{16*width}"]
  ax.set_xticks(range(17), labels, rotation=40, ha="right")
  ax.set(title=f"Tokens per {path.stem[:-1]}  (n = {sum(bins):,})",
         xlabel="Tokens", ylabel=path.stem.capitalize())
  ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
  ax.spines[["top", "right"]].set_visible(False)
  fig.savefig(path, dpi=150)
  plt.close(fig)


def summary(path, counts):
  values = list(counts.elements())
  percentiles = quantiles(values, n=100, method="inclusive")
  with path.open("w", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows([
      ("statistic", "value"),
      ("count", len(values)),
      ("mean", round(fmean(values), 1)),
      ("std_dev", round(pstdev(values), 1)),
      ("min", min(values)),
      *((f"p{p}", round(percentiles[p - 1], 1)) for p in (25, 50, 75, 90, 95, 99)),
      ("max", max(values)),
    ])


def main():
  OUTPUT.mkdir(parents=True, exist_ok=True)
  article_totals, sections, paragraphs = Counter(), Counter(), Counter()
  with TemporaryDirectory(dir=OUTPUT) as tmp:
    folder = Path(tmp)
    with (
      (folder / "articles.csv").open("w", newline="", encoding="utf-8") as a,
      (folder / "sections.csv").open("w", newline="", encoding="utf-8") as s,
      (folder / "paragraphs.csv").open("w", newline="", encoding="utf-8") as p,
      Pool(min(8, os.cpu_count() or 1), init_worker, (tokenizer_data(),)) as pool,
    ):
      aw, sw, pw = csv.writer(a), csv.writer(s), csv.writer(p)
      aw.writerow(["article_title", "tokens"])
      sw.writerow(["article_title", "section_title", "tokens"])
      pw.writerow(["article_title", "paragraph_number", "tokens"])
      for title, rows in pool.imap(analyze, articles(), chunksize=4):
        article_total = sum(sum(lengths) for _, lengths in rows)
        if article_total:
          aw.writerow([title, article_total])
          article_totals[article_total] += 1
        number = 0
        for heading, lengths in rows:
          total = sum(lengths)
          if total:
            sw.writerow([title, heading, total])
            sections[total] += 1
          for tokens in lengths:
            if tokens:
              number += 1
              pw.writerow([title, number, tokens])
              paragraphs[tokens] += 1
    histogram(folder / "articles.png", article_totals, 1000)
    histogram(folder / "sections.png", sections, 64)
    histogram(folder / "paragraphs.png", paragraphs, 32)
    summary(folder / "articles_summary.csv", article_totals)
    summary(folder / "sections_summary.csv", sections)
    summary(folder / "paragraphs_summary.csv", paragraphs)
    for file in folder.iterdir():
      # sections.csv and sections_summary.csv both go in sections/
      target = OUTPUT / file.stem.split("_")[0]
      target.mkdir(exist_ok=True)
      file.replace(target / file.name)
  print(f"Saved token counts, histograms and summaries to {OUTPUT}")


if __name__ == "__main__":
  main()
