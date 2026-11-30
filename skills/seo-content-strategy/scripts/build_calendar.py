#!/usr/bin/env python3
"""build_calendar.py: turn a month's approved topics (JSON) into a content calendar
workbook and a Markdown file of briefs, and check the plan follows the rules.

  python3 build_calendar.py --plan plan.json --out Client_Content_Calendar_2026-12.xlsx \
      --briefs Client_Briefs_2026-12.md [--queries Queries.csv]

Checks (errors stop the build, warnings are printed and written to the Audit sheet):
  ERROR  two topics share a primary keyword
  ERROR  a topic has no cannibalization verdict, or the verdict is SKIP or MERGE (those are
         not new articles; record them in audit_findings instead)
  ERROR  a search volume is given without volume_source (no invented numbers)
  ERROR  a competing URL is not a full http(s) URL
  WARN   a pillar has fewer than 3 supporting articles
  WARN   a topic has neither a volume nor an estimate tier (T1 to T4)

Exit codes: 0 = built, 2 = plan has errors, 1 = bad arguments or unreadable file.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gsc_io  # noqa: E402

VERDICTS = {"CLEAR", "DIFFERENTIATE", "REFRESH"}
TIERS = {"T1": "10K+", "T2": "1K to 10K", "T3": "100 to 1K", "T4": "under 100"}
INTENTS = {"informational", "commercial", "transactional", "navigational"}
TOPIC_COLS = [
    ("title", "Title"), ("primary_keyword", "Primary keyword"), ("volume", "Volume (tool)"),
    ("volume_source", "Volume source"), ("tier", "Est. tier"), ("intent", "Intent"), ("funnel", "Funnel"),
    ("cluster", "Cluster"), ("role", "Role"), ("verdict", "Cannibalization verdict"), ("evidence", "Verdict evidence"),
    ("word_count_target", "Word count target"), ("target_url", "Target URL"), ("status", "Status"),
]


LIST_FIELDS = ("secondary_keywords", "competing_urls", "links_to", "links_from", "entities")
TEXT_FIELDS = ("title", "primary_keyword", "volume_source", "tier", "intent", "funnel", "cluster", "role",
               "verdict", "evidence", "angle", "reader", "author", "cta", "target_url", "status")


def normalise(plan):
    """Accept common shape slips: a list field given as one string, a text field given as a list."""
    for t in plan.get("topics", []) if isinstance(plan, dict) else []:
        if not isinstance(t, dict):
            continue
        for k in LIST_FIELDS:
            v = t.get(k)
            if isinstance(v, str):
                t[k] = [x.strip() for x in v.split(";") if x.strip()] if ";" in v else ([v.strip()] if v.strip() else [])
            elif v is None:
                t[k] = []
            elif isinstance(v, list):
                t[k] = [str(x) for x in v]
        for k in TEXT_FIELDS:
            v = t.get(k)
            if isinstance(v, list):
                t[k] = "; ".join(str(x) for x in v)
            elif isinstance(v, dict):
                t[k] = json.dumps(v)
        for k in LIST_FIELDS:
            if not isinstance(t.get(k), list):
                t[k] = [str(t[k])]
        v = t.get("volume")
        if v not in (None, "") and not isinstance(v, (int, float)):
            if isinstance(v, str) and v.replace(",", "").strip().isdigit():
                t["volume"] = int(v.replace(",", "").strip())
            elif not isinstance(v, str):
                t["volume"] = str(v)
    return plan


def validate(plan):
    errors, warns = [], []
    if not isinstance(plan, dict):
        return ["plan must be a JSON object with a topics list"], warns
    topics = plan.get("topics")
    if not isinstance(topics, list) or not topics:
        return ["plan has no topics list"], warns
    if not all(isinstance(t, dict) for t in topics):
        return ["every topic must be a JSON object"], warns
    seen = {}
    clusters = {}
    for i, t in enumerate(topics, 1):
        name = t.get("title") or t.get("primary_keyword") or f"topic {i}"
        kw = (t.get("primary_keyword") or "").strip()
        if not kw:
            errors.append(f"{name}: primary_keyword is missing")
        else:
            k = gsc_io.norm_query(kw)
            if k in seen:
                errors.append(f"{name}: same primary keyword as '{seen[k]}' ({kw})")
            seen[k] = name
        v = str(t.get("verdict") or "").upper()
        if not v:
            errors.append(f"{name}: no cannibalization verdict (run cannibalization_check.py first)")
        elif v in ("SKIP", "MERGE"):
            errors.append(f"{name}: verdict {v} is not a new article; move it to audit_findings")
        elif v not in VERDICTS:
            errors.append(f"{name}: unknown verdict '{t.get('verdict')}' (use CLEAR, DIFFERENTIATE or REFRESH)")
        if t.get("volume") not in (None, "") and not t.get("volume_source"):
            errors.append(f"{name}: volume {t.get('volume')} has no volume_source (say which tool export it came from)")
        if t.get("volume") in (None, "") and str(t.get("tier", "")).upper() not in TIERS:
            warns.append(f"{name}: no volume and no estimate tier (T1 to T4)")
        for u in t.get("competing_urls", []) or []:
            if not str(u).startswith(("http://", "https://")):
                errors.append(f"{name}: competing URL is not a full URL: {u}")
        intent = str(t.get("intent", "")).lower()
        if intent and intent not in INTENTS:
            warns.append(f"{name}: intent '{t.get('intent')}' is not one of {sorted(INTENTS)}")
        c = t.get("cluster") or "Unclustered"
        clusters.setdefault(c, {"pillar": [], "supporting": []})
        clusters[c]["pillar" if str(t.get("role", "")).lower() == "pillar" else "supporting"].append(name)
    for c, m in clusters.items():
        if m["pillar"] and len(m["supporting"]) < 3:
            warns.append(f"cluster '{c}': pillar has {len(m['supporting'])} supporting articles (aim for 3 or more)")
    return errors, warns


def brief_md(t):
    lines = [f"## {t.get('title') or t['primary_keyword']}", ""]
    vol = (f"{t['volume']:,} ({t['volume_source']})" if isinstance(t.get("volume"), (int, float))
           else f"{t['volume']} ({t.get('volume_source')})" if t.get("volume") not in (None, "")
           else f"Est. {str(t.get('tier', '')).upper()} ({TIERS.get(str(t.get('tier', '')).upper(), 'no estimate')}), not tool data")
    fields = [
        ("Primary keyword", t.get("primary_keyword")), ("Volume", vol),
        ("Secondary keywords", ", ".join(t.get("secondary_keywords", []) or [])),
        ("Intent", t.get("intent")), ("Funnel stage", t.get("funnel")),
        ("Word count target", t.get("word_count_target")),
        ("Competing URLs (seen in the live results)", "; ".join(t.get("competing_urls", []) or [])),
        ("Differentiation angle", t.get("angle")),
        ("Internal links to", "; ".join(t.get("links_to", []) or [])),
        ("Internal links from", "; ".join(t.get("links_from", []) or [])),
        ("Named entities to include (verified)", "; ".join(t.get("entities", []) or [])),
        ("Reader and their problem", t.get("reader")),
        ("Author", t.get("author")),
        ("CTA", t.get("cta")),
        ("Cannibalization verdict", f"{str(t.get('verdict', '')).upper()}: {t.get('evidence', '')}".rstrip(": ")),
    ]
    for k, v in fields:
        lines.append(f"- **{k}:** {v if v not in (None, '') else 'TBC'}")
    return "\n".join(lines) + "\n"


QW_POS = (5, 15)       # refresh band: the query ranks, but not yet on top
CTR_RULE = (500, 0.02, 10)  # impressions over, CTR under, position at or better (same as gsc_diff.py)


def build(plan, out, briefs=None, queries=None, warns=(), brand=()):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)

    def sheet(name, header, rows):
        ws = wb.create_sheet(name[:31])
        ws.append(header)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(["" if v is None else v for v in r])
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, str) and cell.value[:1] in ("=", "+", "-", "@"):
                    cell.data_type = "s"
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"
        for i, h in enumerate(header, 1):
            w = max([len(str(h))] + [min(len(str(r[i - 1])), 60) for r in rows if i - 1 < len(r)])
            ws.column_dimensions[get_column_letter(i)].width = min(max(w + 2, 10), 62)
        return ws

    topics = plan["topics"]
    rows = []
    for t in topics:
        r = []
        for key, _ in TOPIC_COLS:
            v = t.get(key)
            if key == "verdict":
                v = str(v or "").upper()
            if key == "tier":
                v = str(v or "").upper() if t.get("volume") in (None, "") else ""
            if key == "status":
                v = v or "Planned"
            r.append(v)
        rows.append(r)
    sheet("Topics", [h for _, h in TOPIC_COLS], rows)

    qw = []
    brx = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(b.strip()) for b in brand if b.strip()) + r")(?!\w)", re.I) \
        if any(b.strip() for b in brand) else None
    planned = {gsc_io.norm_query(t.get("primary_keyword") or ""): t.get("title") or t.get("primary_keyword") for t in topics}
    if queries:
        mi, mc, mp = CTR_RULE
        for q in sorted(queries, key=lambda r: -r["impressions"]):
            pos = q["position"]
            if not pos or (brx and brx.search(q["key"])):
                continue
            if gsc_io.norm_query(q["key"]) in planned:
                qw.append((q["key"], f"Already planned this month: see Topics ('{planned[gsc_io.norm_query(q['key'])]}')",
                           q["clicks"], q["impressions"], q["ctr"], pos))
                continue
            if q["impressions"] > mi and q["ctr"] < mc and pos <= mp:
                qw.append((q["key"], f"Title and meta rewrite: on page one, CTR under {mc:.0%}", q["clicks"],
                           q["impressions"], q["ctr"], pos))
            elif QW_POS[0] <= pos <= QW_POS[1] and q["impressions"] >= 100:
                qw.append((q["key"], f"Refresh the ranking page: query at position {QW_POS[0]} to {QW_POS[1]}",
                           q["clicks"], q["impressions"], q["ctr"], pos))
    else:
        qw.append(("pending client data", "Add Queries.csv from Search Console", None, None, None, None))
    ws = sheet("Quick Wins", ["Query", "Why", "Clicks", "Impressions", "CTR", "Position"], qw)
    for row in ws.iter_rows(min_row=2):
        if isinstance(row[4].value, float):
            row[4].number_format = "0.00%"
        if isinstance(row[5].value, float):
            row[5].number_format = "0.0"

    cm = []
    clusters = {}
    for t in topics:
        clusters.setdefault(t.get("cluster") or "Unclustered", []).append(t)
    for c, ts in clusters.items():
        ts = sorted(ts, key=lambda t: str(t.get("role", "")).lower() != "pillar")
        for t in ts:
            cm.append((c, (t.get("role") or "supporting").lower(), t.get("title") or t["primary_keyword"],
                       t.get("primary_keyword"), "; ".join(t.get("links_to", []) or [])))
    sheet("Cluster Map", ["Cluster", "Role", "Title", "Primary keyword", "Links to"], cm)

    af = [(f.get("finding"), f.get("evidence"), f.get("action"), f.get("priority")) for f in plan.get("audit_findings", [])]
    af += [(w, "build_calendar.py check", "Review", "Low") for w in warns]
    sheet("Audit Findings", ["Finding", "Evidence", "Action", "Priority"], af or [("None recorded", "", "", "")])

    notes = [
        ("Client", plan.get("client", "")), ("Month", plan.get("month", "")),
        ("Volumes", "Numbers in 'Volume (tool)' come from the named export. 'Est. tier' is a judgment from the live "
                    "results, not tool data: T1 10K+, T2 1K to 10K, T3 100 to 1K, T4 under 100."),
    ]
    sheet("About", ["Field", "Value"], notes)
    wb.save(out)

    if briefs:
        head = f"# Content briefs: {plan.get('client', '')} {plan.get('month', '')}".rstrip() + "\n\n"
        with open(briefs, "w", encoding="utf-8") as f:
            f.write(head + "\n".join(brief_md(t) for t in topics))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build a content calendar workbook and briefs from a plan JSON.")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True, help="output .xlsx")
    ap.add_argument("--briefs", help="output .md with one brief per topic")
    ap.add_argument("--queries", help="Search Console Queries.csv for the Quick Wins sheet")
    ap.add_argument("--brand", action="append", default=[], help="brand term to leave out of Quick Wins (repeatable)")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 1 if e.code else 0
    try:
        with open(a.plan, encoding="utf-8-sig") as f:
            plan = normalise(json.load(f))
        queries = gsc_io.load(a.queries, allow_compare=True)[0] if a.queries else None
    except (OSError, ValueError, gsc_io.GSCFormatError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    errors, warns = validate(plan)
    for e in errors:
        print("ERROR " + e)
    for w in warns:
        print("WARN  " + w)
    if errors:
        print(f"\n{len(errors)} error(s). Nothing was built.")
        return 2
    try:
        build(plan, a.out, a.briefs, queries, warns, a.brand)
    except ImportError:
        print("error: needs openpyxl (pip install openpyxl)", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: can't write output: {e}", file=sys.stderr)
        return 1
    print(f"Built {a.out} with {len(plan['topics'])} topics" + (f" and {a.briefs}" if a.briefs else "") + ".")
    return 0


if __name__ == "__main__":
    sys.exit(main())
