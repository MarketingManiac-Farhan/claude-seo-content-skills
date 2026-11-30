#!/usr/bin/env python3
"""content_qa.py: deterministic quality checks for an SEO draft written in Markdown.

It checks what a script can check reliably and leaves judgment (voice, accuracy,
whether a heading is really answered) to a person:

  FAIL  banned AI-style words and phrases (list in ../references/banned_words.json)
  FAIL  em dashes, double hyphens and spaced en dashes used as dashes
  FAIL  average sentence length over the limit (default 20 words)
  FAIL  H2/H3 headings over 12 words (WARN over 7; question headings often need 8 to 10)
  FAIL  title tag over 65 characters or meta description over 155, when a meta block is present
  WARN  soft words used too often, weak adverbs, likely passive voice, very long sentences,
        year-stamped statistics

English only. Code blocks, front matter, table separators and horizontal rules are skipped.

Exit codes: 0 = no FAIL findings, 2 = FAIL findings, 1 = bad arguments or unreadable file.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_LIST = os.path.join(HERE, "..", "references", "banned_words.json")

IRREGULAR_PP = (
    "been begun bitten blown broken brought built bought caught chosen come done drawn driven "
    "eaten fallen felt found forgotten forgiven frozen given gone grown heard held hidden hit "
    "hurt kept known laid led left lent let lost made meant met paid put read ridden run said "
    "seen sold sent set shown shut sung sat slept spent spoken spun stood stolen struck sworn "
    "taken taught thrown told thought understood won worn written"
).split()
PASSIVE_RE = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?(?:\w+ed|" + "|".join(IRREGULAR_PP) + r")\b",
    re.I,
)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
STAT_RE = re.compile(r"\d+(?:\.\d+)?\s?%|\b\d{2,}\b")
TITLE_RE = re.compile(r"^\W*(?:seo\s+)?title(?:\s+tag)?\W*:\s*(.+?)\s*$", re.I)
META_RE = re.compile(r"^\W*meta\s+description\W*:\s*(.+?)\s*$", re.I)


def compile_terms(terms, allow):
    out = []
    for t in terms:
        base = t.lower().rstrip("*")
        if base in allow or (t.endswith("*") and any(w.startswith(base) for w in allow)):
            continue
        stem = t.endswith("*")
        body = re.escape(t.rstrip("*")).replace(r"\ ", r"\s+").replace("'", "['\u2019]")
        pat = r"(?<![\w-])" + body + (r"[\w-]*" if stem else r"(?![\w-])")
        out.append((t, re.compile(pat, re.I)))
    return out


def load_lists(path, allow):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    hard = []
    for cat, terms in data.get("hard", {}).items():
        hard += [(cat, t, rx) for t, rx in compile_terms(terms, allow)]
    soft = compile_terms(data.get("soft", []), allow)
    adverbs = compile_terms(data.get("adverbs", []), allow)
    return hard, soft, adverbs


def fm_end(lines):
    """Index of the line after the YAML front matter, or 0 if there is none. A file that opens
    with --- is front matter only when the next line is key: value and a closing --- exists."""
    if len(lines) > 1 and lines[0].strip() == "---" and re.match(r"^\s*[A-Za-z_][\w-]*\s*:", lines[1]):
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                return j + 1
    return 0


def front_matter(text):
    """Return {key: (line_no, value)} from YAML front matter (simple key: value lines only)."""
    lines = text.splitlines()
    out = {}
    if fm_end(lines):
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                break
            m = re.match(r"^\s*([A-Za-z_][\w-]*)\s*:\s*(.*?)\s*$", lines[j])
            if m:
                val = m.group(2).strip()
                if val in (">", "|", ">-", "|-"):  # folded or block scalar: gather the indented lines
                    parts = []
                    for k in range(j + 1, len(lines)):
                        if lines[k].startswith((" ", "\t")) and lines[k].strip():
                            parts.append(lines[k].strip())
                        else:
                            break
                    val = " ".join(parts)
                out[m.group(1).lower()] = (j + 1, val.strip("'\""))
    return out


LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def prose_lines(text):
    """Return [(line_no, kind, text)] for lines that carry prose. kind: heading/table/text/blank."""
    lines = text.splitlines()
    i = fm_end(lines)
    out = []
    in_code = False
    in_comment = False
    in_list = False
    prev_blank = True
    for n in range(i, len(lines)):
        raw = lines[n].rstrip("\n")
        s = raw.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_code = not in_code
            prev_blank = False
            continue
        if in_code:
            continue
        if in_comment:
            if "-->" in s:
                in_comment = False
                s = s.split("-->", 1)[1].strip()
                if not s:
                    continue
            else:
                continue
        s = re.sub(r"<!--.*?-->", " ", s).strip()
        if "<!--" in s:
            s = s.split("<!--", 1)[0].strip()
            in_comment = True
        if not s:
            out.append((n + 1, "blank", ""))
            prev_blank = True
            continue
        # Indented code block: 4 spaces or a tab after a blank line, outside a list.
        if raw.startswith(("    ", "\t")) and not in_list and (prev_blank or (out and out[-1][1] == "code")):
            out.append((n + 1, "code", ""))
            continue
        # Setext headings: a line of === or --- under a line of text.
        if re.fullmatch(r"=+|-+", s) and out and out[-1][1] == "text" and not prev_blank \
                and not LIST_ITEM.match(out[-1][2]):
            ln, _, t = out[-1]
            out[-1] = (ln, "heading", ("# " if s[0] == "=" else "## ") + t)
            prev_blank = False
            continue
        if re.fullmatch(r"[-*_\s]{3,}", s) or (re.fullmatch(r"\|?[\s:|-]+\|?", s) and "-" in s):
            prev_blank = False
            continue  # horizontal rule or table separator
        while s.startswith(">"):
            s = s[1:].strip()  # blockquote: check the quoted text
        if not s:
            out.append((n + 1, "blank", ""))
            prev_blank = True
            continue
        s = re.sub(r"(`+)(.+?)\1", " ", s)  # inline code, single or double backticks
        s = re.sub(r"\]\([^)]*\)", "]", s)  # link targets
        s = re.sub(r"https?://\S+", " ", s)
        if s.startswith("#"):
            out.append((n + 1, "heading", s.rstrip("#").strip() if re.search(r"\s#+$", s) else s))
        elif s.startswith("|"):
            out.append((n + 1, "table", s))
        else:
            out.append((n + 1, "text", s))
            if LIST_ITEM.match(raw):
                in_list = True
        if not LIST_ITEM.match(raw) and not raw.startswith((" ", "\t")):
            in_list = False
        prev_blank = False
    return out


def split_sentences(paragraph):
    paragraph = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", paragraph)
    paragraph = re.sub(r"\b(e\.g|i\.e|etc|vs|Dr|Mr|Mrs|Ms|St|No)\.", r"\1", paragraph)
    parts = re.split(r"(?<=[.!?])[\"'\u201d)]?\s+(?=[A-Z0-9\"'\u201c(])", paragraph)
    return [p for p in (x.strip() for x in parts) if len(p.split()) >= 1]


def words(s):
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9'\u2019-]*", s)


def check(text, hard, soft, adverbs, max_avg=20.0, max_heading=7, long_sentence=35, soft_per_k=3.0, fail_heading=12):
    fails, warns = [], []
    body = list(prose_lines(text))

    fm = front_matter(text)
    for key, limit, label in (("title", 65, "title tag"), ("meta_description", 155, "meta description"),
                              ("description", 155, "meta description")):
        if key in fm and len(fm[key][1]) > limit:
            fails.append((fm[key][0], f"{label} is {len(fm[key][1])} characters (limit {limit})"))
    for ln, kind, s in body:
        if kind in ("blank", "code"):
            continue
        for cat, term, rx in hard:
            for m in rx.finditer(s):
                fails.append((ln, f"banned ({cat}): '{m.group(0)}'"))
        if "\u2014" in s:
            fails.append((ln, "em dash found"))
        if re.search(r"(?<![-|])--(?![-|])", s):
            fails.append((ln, "double hyphen found"))
        if re.search(r"\s\u2013\s", s):
            fails.append((ln, "spaced en dash used as a dash"))
        if kind == "heading":
            level = len(s) - len(s.lstrip("#"))
            htext = s.lstrip("#").strip()
            n = len(words(htext))
            if level in (2, 3) and fail_heading and n > fail_heading:
                fails.append((ln, f"H{level} has {n} words (limit {fail_heading}): '{htext}'"))
            elif level in (2, 3) and max_heading and n > max_heading:
                warns.append((ln, f"H{level} has {n} words (aim for {max_heading} or fewer): '{htext}'"))
        m = TITLE_RE.match(s)
        if m and len(m.group(1).strip("*_ ")) > 65:
            fails.append((ln, f"title tag is {len(m.group(1).strip('*_ '))} characters (limit 65)"))
        m = META_RE.match(s)
        if m and len(m.group(1).strip("*_ ")) > 155:
            fails.append((ln, f"meta description is {len(m.group(1).strip('*_ '))} characters (limit 155)"))

    # Paragraphs: join consecutive text lines (list items stand alone).
    paragraphs, cur, cur_ln = [], [], None
    for ln, kind, s in body:
        is_item = kind == "text" and re.match(r"^(?:[-*+]|\d+[.)])\s+", s)
        if kind not in ("text",) or is_item:
            if cur:
                paragraphs.append((cur_ln, " ".join(cur)))
                cur = []
            if is_item:
                paragraphs.append((ln, s))
            continue
        if not cur:
            cur_ln = ln
        cur.append(s)
    if cur:
        paragraphs.append((cur_ln, " ".join(cur)))

    sentences = []
    for ln, p in paragraphs:
        if TITLE_RE.match(p) or META_RE.match(p):
            continue
        for sent in split_sentences(p):
            sentences.append((ln, sent))

    total_words = sum(len(words(s)) for _, s in sentences)
    counted = [(ln, s, len(words(s))) for ln, s in sentences if len(words(s)) >= 3]
    avg = (sum(c for _, _, c in counted) / len(counted)) if counted else 0.0
    if counted and avg > max_avg:
        fails.append((0, f"average sentence length is {avg:.1f} words (limit {max_avg:g})"))
    for ln, s, c in counted:
        if c > long_sentence:
            warns.append((ln, f"long sentence ({c} words): '{s[:70]}...'"))

    passive = [(ln, s) for ln, s, _ in counted if PASSIVE_RE.search(s)]
    if counted and len(passive) / len(counted) > 0.10:
        warns.append((0, f"likely passive voice in {len(passive)} of {len(counted)} sentences "
                         f"({100 * len(passive) / len(counted):.0f}%, aim under 10%; this is a pattern match, check by eye)"))

    for ln, s, _ in counted:
        if YEAR_RE.search(s) and STAT_RE.search(YEAR_RE.sub(" ", s)):
            warns.append((ln, f"year-stamped statistic, will date the page: '{s[:70]}...'"))

    k = max(total_words / 1000.0, 1.0)
    for name, items, limit in (("soft word", soft, soft_per_k), ("weak adverb", adverbs, soft_per_k)):
        hits = {}
        for _, s in sentences:
            for term, rx in items:
                for m in rx.findall(s):
                    hits[m.lower()] = hits.get(m.lower(), 0) + 1
        total = sum(hits.values())
        if total / k > limit:
            listed = ", ".join(f"{t} x{n}" for t, n in sorted(hits.items(), key=lambda x: -x[1]))
            warns.append((0, f"{total} {name}s ({total / k:.1f} per 1,000 words, limit {limit:g}): {listed}"))

    stats = {"words": total_words, "sentences": len(counted), "avg_sentence_words": round(avg, 1),
             "passive_estimate_pct": round(100 * len(passive) / len(counted), 1) if counted else 0.0}
    return fails, warns, stats


def main(argv=None):
    ap = argparse.ArgumentParser(description="Deterministic QA for a Markdown SEO draft.")
    ap.add_argument("draft", help="Markdown file to check")
    ap.add_argument("--words", default=DEFAULT_LIST, help="path to banned_words.json")
    ap.add_argument("--allow", action="append", default=[], help="allow a listed word for this draft (repeatable)")
    ap.add_argument("--max-avg-sentence", type=float, default=20.0)
    ap.add_argument("--max-heading-words", type=int, default=7, help="warn above this; 0 turns the warning off")
    ap.add_argument("--fail-heading-words", type=int, default=12, help="fail above this; 0 turns the failure off")
    ap.add_argument("--json", action="store_true", help="print results as JSON")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 1 if e.code else 0
    try:
        with open(a.draft, encoding="utf-8-sig") as f:
            text = f.read()
        hard, soft, adverbs = load_lists(a.words, {w.lower().rstrip("*") for w in a.allow})
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    fails, warns, stats = check(text, hard, soft, adverbs, a.max_avg_sentence, a.max_heading_words,
                               fail_heading=a.fail_heading_words)
    if a.json:
        print(json.dumps({"pass": not fails, "stats": stats,
                          "fail": [{"line": l, "msg": m} for l, m in fails],
                          "warn": [{"line": l, "msg": m} for l, m in warns]}, indent=2))
    else:
        for l, m in fails:
            print(f"FAIL {'line ' + str(l) if l else 'draft'}: {m}")
        for l, m in warns:
            print(f"WARN {'line ' + str(l) if l else 'draft'}: {m}")
        print(f"\n{stats['words']} words, {stats['sentences']} sentences, "
              f"average {stats['avg_sentence_words']} words per sentence.")
        print("PASS: no FAIL findings." if not fails else f"{len(fails)} FAIL finding(s). Fix them and run again.")
    return 0 if not fails else 2


if __name__ == "__main__":
    sys.exit(main())
