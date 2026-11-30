#!/usr/bin/env python3
"""cannibalization_check.py: check proposed topics against a site's existing URLs and
Search Console queries before anything goes on the content calendar.

Inputs (local files; save sitemaps with web_fetch or a browser first):
  --topics    CSV or JSON with a primary_keyword column (title optional), or a .txt list
  --sitemap   sitemap.xml files (repeatable; .xml or .xml.gz; urlset or sitemap index)
  --urls      plain text file of URLs, one per line (alternative or extra to sitemaps)
  --queries   Search Console Queries.csv for the site (optional)
  --query-pages  CSV with query and page columns, from the API or Looker Studio (optional)

For each topic it suggests a verdict and shows the evidence:
  REFRESH        an existing URL already targets this keyword: update it instead
  REVIEW         a URL partly overlaps, the site already earns impressions for the query,
                 or the query is split across several URLs (a possible MERGE): read the pages and decide
  CLEAR          no overlapping URL or query found
It never decides SKIP or MERGE on its own; a person reads the pages and records the final verdict.

Exit codes: 0 = done, 1 = bad arguments or unreadable file.
"""
import argparse
import csv
import gzip
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gsc_io  # noqa: E402

STOP = set("a an and are as at be by can do does for from how i in is it its my of on or our should "
           "the their this to vs what when where which who why will with you your near me best guide".split())
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def stem(w):
    for suf in ("ies", "es", "s"):
        if w.endswith(suf) and len(w) > len(suf) + 2:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def tokens(text):
    return {stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


def url_tokens(url):
    path = unquote(urlparse(url).path).lower()
    path = re.sub(r"\.(html?|php|aspx?)$", "", path)
    return tokens(re.sub(r"[-_/]", " ", path))


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def read_sitemap(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        root = ET.fromstring(f.read())
    tag = _local(root.tag)
    locs = [e.text.strip() for e in root.iter() if _local(e.tag) == "loc" and e.text and e.text.strip()]
    if tag == "sitemapindex":
        return [], locs
    return locs, []


def read_topics(path):
    if path.endswith(".json"):
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        items = data.get("topics", data) if isinstance(data, dict) else data
        out = []
        for t in items:
            if isinstance(t, str):
                t = {"primary_keyword": t}
            kw = str(t.get("primary_keyword") or "").strip()
            if kw:
                out.append({"title": str(t.get("title") or ""), "primary_keyword": kw})
        return out
    if path.endswith(".txt"):
        with open(path, encoding="utf-8-sig") as f:
            return [{"title": "", "primary_keyword": ln.strip()} for ln in f if ln.strip()]
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return []
    key = next((k for k in rows[0] if k and k.strip().lower() in ("primary_keyword", "primary keyword", "keyword")), None)
    if not key:
        raise ValueError(f"{path}: needs a primary_keyword column")
    tkey = next((k for k in rows[0] if k and k.strip().lower() == "title"), None)
    return [{"title": (r.get(tkey) or "") if tkey else "", "primary_keyword": (r.get(key) or "").strip()}
            for r in rows if (r.get(key) or "").strip()]


def check(topics, urls, queries=None, query_pages=None):
    url_tok = [(u, url_tokens(u)) for u in urls]
    # Words found in most of the site's URLs (the brand, "blog", the main service) say little
    # about a match, so they are left out of the overlap score when other words remain.
    df = {}
    for _, ut in url_tok:
        for w in ut:
            df[w] = df.get(w, 0) + 1
    common = {w for w, n in df.items() if len(url_tok) >= 4 and n / len(url_tok) > 0.5}
    q_rows = {gsc_io.norm_query(r["key"]): r for r in (queries or [])}
    qp = {}
    for q, page, imps in (query_pages or []):
        qp.setdefault(gsc_io.norm_query(q), []).append((page, imps))
    seen = {}
    out = []
    for t in topics:
        kw = t["primary_keyword"]
        kt = tokens(kw)
        kt_eff = (kt - common) or kt
        evidence, verdict = [], "CLEAR"
        dup = seen.get(gsc_io.norm_query(kw))
        if dup:
            evidence.append(f"same primary keyword as topic '{dup}' in this plan")
            verdict = "REVIEW"
        seen.setdefault(gsc_io.norm_query(kw), t["title"] or kw)
        best = []
        if kt_eff:
            for u, ut in url_tok:
                if not ut:
                    continue
                cover = len(kt_eff & ut) / len(kt_eff)
                if cover >= 0.5:
                    best.append((cover, u))
        best.sort(key=lambda x: (-x[0], len(x[1])))
        for cover, u in best[:3]:
            evidence.append(f"URL covers {cover:.0%} of the keyword words: {u}")
        if best and best[0][0] >= 0.99:
            verdict = "REFRESH"
        elif best and verdict == "CLEAR":
            verdict = "REVIEW"
        nq = gsc_io.norm_query(kw)
        match = q_rows.get(nq)
        if match:
            evidence.append(f"site already earns {match['impressions']:,.0f} impressions for this exact query "
                            f"(position {match['position']:.1f})" if match["position"] else
                            f"site already earns {match['impressions']:,.0f} impressions for this exact query")
            if verdict == "CLEAR":
                verdict = "REVIEW"
        else:
            near = [r for k, r in q_rows.items() if len(kt) >= 2 and len(kt & tokens(k)) == len(kt)]
            if near:
                near.sort(key=lambda r: -r["impressions"])
                evidence.append("queries containing all the keyword words already show impressions: " +
                                "; ".join(f"'{r['key']}' ({r['impressions']:,.0f})" for r in near[:3]))
                if verdict == "CLEAR":
                    verdict = "REVIEW"
        if nq in qp:
            pages = sorted(qp[nq], key=lambda x: -x[1])
            total = sum(i for _, i in pages) or 1.0
            evidence.append("Search Console shows this query landing on: " +
                            "; ".join(f"{p} ({i:,.0f} impressions)" for p, i in pages[:3]))
            big = [p for p, i in pages if i / total >= 0.2]
            top_page_cover = len(kt_eff & url_tokens(pages[0][0])) / len(kt_eff) if kt_eff else 0
            if len(big) >= 2:
                evidence.append(f"impressions are split across {len(big)} URLs: consider MERGE")
                if verdict != "REFRESH":
                    verdict = "REVIEW"
            elif top_page_cover >= 0.5 and pages[0][1] > 0:
                verdict = "REFRESH"
            elif verdict == "CLEAR":
                verdict = "REVIEW"
        out.append({"title": t["title"], "primary_keyword": kw, "suggested_verdict": verdict,
                    "evidence": " | ".join(evidence) or "no overlapping URL or query found"})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Suggest cannibalization verdicts for proposed topics.")
    ap.add_argument("--topics", required=True)
    ap.add_argument("--sitemap", action="append", default=[])
    ap.add_argument("--urls")
    ap.add_argument("--queries")
    ap.add_argument("--query-pages")
    ap.add_argument("--out", help="write results to this CSV")
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 1 if e.code else 0
    if not a.sitemap and not a.urls:
        print("error: give at least one --sitemap or --urls file", file=sys.stderr)
        return 1
    try:
        topics = read_topics(a.topics)
        urls, children = [], []
        for s in a.sitemap:
            u, c = read_sitemap(s)
            urls += u
            children += c
        if a.urls:
            with open(a.urls, encoding="utf-8") as f:
                urls += [ln.strip() for ln in f if ln.strip().startswith("http")]
        queries = gsc_io.load(a.queries, allow_compare=True)[0] if a.queries else None
        qp = None
        if a.query_pages:
            with open(a.query_pages, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            low = {k.lower().strip(): k for k in (rows[0] if rows else {})}
            if "query" not in low or "page" not in low:
                raise ValueError(f"{a.query_pages}: needs query and page columns")
            ik = low.get("impressions")
            qp = [(r[low["query"]], r[low["page"]], gsc_io._num(r[ik]) if ik else 1.0) for r in rows]
    except (OSError, ValueError, KeyError, csv.Error, ET.ParseError, gsc_io.GSCFormatError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if children and not urls:
        print("That is a sitemap index. Save these child sitemaps and pass them with --sitemap:", file=sys.stderr)
        for c in children:
            print("  " + c, file=sys.stderr)
        return 1
    if children:
        print(f"note: {len(children)} child sitemaps listed in an index were not read; pass them with --sitemap.",
              file=sys.stderr)
    if not urls:
        print("error: no URLs found in the sitemap or URL files; check you saved the right file", file=sys.stderr)
        return 1
    res = check(topics, sorted(set(urls)), queries, qp)
    if a.out:
        safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v
        try:
            with open(a.out, "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(res[0].keys()) if res else ["primary_keyword"])
                w.writeheader()
                w.writerows({k: safe(v) for k, v in row.items()} for row in res)
        except OSError as e:
            print(f"error: can't write {a.out}: {e}", file=sys.stderr)
            return 1
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"{len(set(urls))} URLs checked against {len(topics)} topics.\n")
        for r in res:
            print(f"{r['suggested_verdict']:8} {r['primary_keyword']}\n         {r['evidence']}")
        counts = {}
        for r in res:
            counts[r["suggested_verdict"]] = counts.get(r["suggested_verdict"], 0) + 1
        print("\n" + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
