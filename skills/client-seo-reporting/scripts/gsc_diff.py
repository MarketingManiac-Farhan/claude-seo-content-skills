#!/usr/bin/env python3
"""gsc_diff.py: month-over-month analysis of Google Search Console exports.

Give it two periods of Queries (and optionally Pages and Dates) exports, either as two
files each or as one "Compare" export each. It computes:

  * topline: clicks, impressions, CTR, impression-weighted position, queries in top 3 and top 10
  * position buckets (1-3, 4-10, 11-20, 21+) for both periods
  * movement segments: Entered top 10, Left top 10, Momentum (up 5+), At risk (down 5+),
    New (only this period), Lost (had clicks last period, gone now). Queries under
    --min-impressions in either period are left out of the movement lists, so tiny
    queries don't flood them.
  * CTR opportunities: many impressions, low CTR, on page one, non-brand
  * page risers and droppers by clicks
  * a buyer-intent segment and a brand vs non-brand split

Every number comes from the files. Nothing is estimated. Outputs: an .xlsx workbook,
a Markdown summary and/or JSON.

Exit codes: 0 = done, 1 = bad arguments or unreadable file.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gsc_io  # noqa: E402

DEFAULT_BUYER = ["price", "pricing", "cost", "costs", "quote", "hire", "buy", "near me", "best",
                 "vs", "versus", "alternative", "alternatives", "compare", "comparison", "review",
                 "reviews", "service", "services", "company", "agency", "book", "appointment"]
EXPORT_CAP = 1000


def load_pair(single, compare, what):
    """Return (current_rows, previous_rows, labels) or (None, None, None)."""
    if compare:
        cur, prev, labels = gsc_io.load_compare(compare)
        return cur, prev, labels
    if single:
        if len(single) == 1 and gsc_io.is_compare(single[0]):
            return gsc_io.load_compare(single[0])
        if len(single) != 2:
            raise gsc_io.GSCFormatError(f"--{what} needs two files (current then previous) or one Compare export")
        cur, _ = gsc_io.load(single[0])
        prev, _ = gsc_io.load(single[1])
        return cur, prev, ("Current", "Previous")
    return None, None, None


def pct_change(new, old):
    if old in (None, 0) or new is None:
        return None
    return (new - old) / old


def buckets(rows):
    b = {"1-3": 0, "4-10": 0, "11-20": 0, "21+": 0}
    for r in rows:
        p = r["position"]
        if p is None:
            continue
        b["1-3" if p <= 3 else "4-10" if p <= 10 else "11-20" if p <= 20 else "21+"] += 1
    return b


def term_rx(terms):
    terms = [t.strip().lower() for t in terms if t.strip()]
    if not terms:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(t).replace(r"\ ", r"\s+") for t in terms) + r")(?!\w)", re.I)


def analyse(cur_q, prev_q, cur_p=None, prev_p=None, cur_d=None, prev_d=None, brand=(), buyer=DEFAULT_BUYER,
            ctr_min_imps=500, ctr_max=0.02, move=5, ctr_max_pos=10, min_imps=10, capped=False):
    res = {"notes": []}
    # Topline: prefer Dates exports (true totals); fall back to query sums with a note.
    if cur_d and prev_d:
        tc, tp = gsc_io.totals(cur_d), gsc_io.totals(prev_d)
        res["notes"].append("Topline clicks, impressions, CTR and position come from the Dates export (true totals).")
    else:
        tc, tp = gsc_io.totals(cur_q), gsc_io.totals(prev_q)
        res["notes"].append("Topline comes from summing the Queries export. Search Console hides anonymised queries "
                            "and website exports stop at 1,000 rows, so these totals are lower than the real ones. "
                            "Add the Dates exports for true totals.")
    if capped or any(len(rows) >= EXPORT_CAP for rows in (cur_q, prev_q)):
        res["notes"].append(f"A Queries export has {EXPORT_CAP:,} or more rows, which looks like the 1,000-row website cap. "
                            "Lost and New lists may include queries that only crossed the cutoff.")
    top = lambda rows, n: sum(1 for r in rows if r["position"] and r["position"] <= n)
    res["topline"] = [
        ("Clicks", tc["clicks"], tp["clicks"], pct_change(tc["clicks"], tp["clicks"])),
        ("Impressions", tc["impressions"], tp["impressions"], pct_change(tc["impressions"], tp["impressions"])),
        ("CTR", tc["ctr"], tp["ctr"], pct_change(tc["ctr"], tp["ctr"])),
        ("Average position (impression-weighted)", tc["position"], tp["position"],
         None if tc["position"] is None or tp["position"] is None else (tp["position"] - tc["position"])),
        ("Queries in top 10", top(cur_q, 10), top(prev_q, 10), pct_change(top(cur_q, 10), top(prev_q, 10))),
        ("Queries in top 3", top(cur_q, 3), top(prev_q, 3), pct_change(top(cur_q, 3), top(prev_q, 3))),
    ]
    res["buckets"] = {"current": buckets(cur_q), "previous": buckets(prev_q)}
    if cur_d and prev_d and len(cur_d) != len(prev_d):
        res["topline"] += [
            ("Days in period", len(cur_d), len(prev_d), None),
            ("Clicks per day", tc["clicks"] / len(cur_d), tp["clicks"] / len(prev_d),
             pct_change(tc["clicks"] / len(cur_d), tp["clicks"] / len(prev_d))),
            ("Impressions per day", tc["impressions"] / len(cur_d), tp["impressions"] / len(prev_d),
             pct_change(tc["impressions"] / len(cur_d), tp["impressions"] / len(prev_d))),
        ]
        res["notes"].append(f"The periods have different lengths ({len(cur_d)} and {len(prev_d)} days), "
                            "so compare the per-day rows.")

    c = {gsc_io.norm_query(r["key"]): r for r in cur_q}
    p = {gsc_io.norm_query(r["key"]): r for r in prev_q}
    entered, left, momentum, risk, new, lost = [], [], [], [], [], []
    for k, r in c.items():
        if k not in p:
            if r["impressions"] >= min_imps:
                new.append(r)
            continue
        pr = p[k]
        if r["position"] is None or pr["position"] is None:
            continue
        if r["impressions"] < min_imps or pr["impressions"] < min_imps:
            continue
        delta = pr["position"] - r["position"]
        row = {"query": r["key"], "prev": pr["position"], "cur": r["position"], "delta": delta,
               "clicks": r["clicks"], "impressions": r["impressions"]}
        if r["position"] <= 10 < pr["position"]:
            entered.append(row)
        elif pr["position"] <= 10 < r["position"]:
            left.append(row)
        elif delta >= move:
            momentum.append(row)
        elif delta <= -move:
            risk.append(row)
    for k, pr in p.items():
        if k not in c and pr["clicks"] > 0:
            lost.append(pr)
    res["entered_top10"] = sorted(entered, key=lambda x: -x["impressions"])
    res["left_top10"] = sorted(left, key=lambda x: -x["impressions"])
    res["movement_rule"] = f"queries with at least {min_imps:g} impressions in both periods; moves of {move:g}+ places"
    res["momentum"] = sorted(momentum, key=lambda x: -x["delta"])
    res["at_risk"] = sorted(risk, key=lambda x: (x["delta"], -x["impressions"]))
    res["new"] = sorted(new, key=lambda x: -x["impressions"])
    res["lost"] = sorted(lost, key=lambda x: -x["clicks"])

    brx, yrx = term_rx(brand), term_rx(buyer)
    opp = [r for r in cur_q if r["impressions"] > ctr_min_imps and r["ctr"] < ctr_max
           and r["position"] is not None and r["position"] <= ctr_max_pos and not (brx and brx.search(r["key"]))]
    res["ctr_opportunities"] = sorted(opp, key=lambda x: -x["impressions"])
    res["ctr_rule"] = (f"non-brand, impressions over {ctr_min_imps:g}, CTR under {ctr_max:.1%} and position {ctr_max_pos:g} "
                       "or better (lower down, low CTR is a ranking problem, not a title problem)")
    if brx:
        split = {}
        for label, rows in (("current", cur_q), ("previous", prev_q)):
            b = [r for r in rows if brx.search(r["key"])]
            nb = [r for r in rows if not brx.search(r["key"])]
            split[label] = {"brand": gsc_io.totals(b), "non_brand": gsc_io.totals(nb)}
        res["brand_split"] = split
        res["notes"].append("The brand split is summed from the Queries export, so it leaves out anonymised queries.")
    else:
        res["notes"].append("No --brand terms given, so brand and non-brand queries are mixed.")
    if yrx:
        buy = []
        for k, r in c.items():
            if yrx.search(r["key"]) and not (brx and brx.search(r["key"])):
                pr = p.get(k)
                buy.append({"query": r["key"], "prev": pr["position"] if pr else None, "cur": r["position"],
                            "delta": (pr["position"] - r["position"]) if pr and pr["position"] and r["position"] else None,
                            "clicks": r["clicks"], "impressions": r["impressions"]})
        res["buyer_intent"] = sorted(buy, key=lambda x: -x["impressions"])

    if cur_p is not None and prev_p is not None:
        cp = {r["key"]: r for r in cur_p}
        pp = {r["key"]: r for r in prev_p}
        moves = []
        for k in set(cp) | set(pp):
            a, b = cp.get(k), pp.get(k)
            moves.append({"page": k, "cur_clicks": a["clicks"] if a else 0, "prev_clicks": b["clicks"] if b else 0,
                          "cur_impressions": a["impressions"] if a else 0, "prev_impressions": b["impressions"] if b else 0,
                          "cur_position": a["position"] if a else None, "prev_position": b["position"] if b else None,
                          "click_change": (a["clicks"] if a else 0) - (b["clicks"] if b else 0)})
        res["top_pages"] = sorted([m for m in moves if m["cur_clicks"] > 0], key=lambda x: -x["cur_clicks"])[:20]
        res["page_risers"] = sorted([m for m in moves if m["click_change"] > 0], key=lambda x: -x["click_change"])[:20]
        res["page_droppers"] = sorted([m for m in moves if m["click_change"] < 0], key=lambda x: x["click_change"])[:20]
    return res


def fmt(v, kind="num"):
    if v is None:
        return "n/a"
    if kind == "pct":
        return f"{v:.2%}"
    if kind == "chg":
        return f"{v:+.1%}"
    if kind == "pos":
        return f"{v:.1f}"
    return f"{v:,.0f}"


def cell(v):
    return str(v).replace("|", "\\|").replace("\n", " ")


def to_markdown(res, labels):
    cl, pl = (cell(x) if x else x for x in labels)
    out = ["# Search Console comparison", "", f"Current period: {cl or 'Current'}. Previous period: {pl or 'Previous'}.", ""]
    out += ["## Topline", "", f"| Metric | {cl or 'Current'} | {pl or 'Previous'} | Change |", "|---|---:|---:|---:|"]
    for name, cur, prev, chg in res["topline"]:
        if name == "CTR":
            out.append(f"| {name} | {fmt(cur, 'pct')} | {fmt(prev, 'pct')} | {fmt(chg, 'chg')} |")
        elif name == "Days in period":
            out.append(f"| {name} | {cur} | {prev} | |")
        elif name.startswith("Average position"):
            ch = "n/a" if chg is None else (f"{chg:+.1f} (better)" if chg > 0 else f"{chg:+.1f} (worse)" if chg < 0 else "0.0")
            out.append(f"| {name} | {fmt(cur, 'pos')} | {fmt(prev, 'pos')} | {ch} |")
        else:
            out.append(f"| {name} | {fmt(cur)} | {fmt(prev)} | {fmt(chg, 'chg')} |")
    b = res["buckets"]
    out += ["", "## Position buckets (number of queries)", "", f"| Bucket | {cl or 'Current'} | {pl or 'Previous'} |", "|---|---:|---:|"]
    out += [f"| {k} | {b['current'][k]} | {b['previous'][k]} |" for k in b["current"]]

    def table(title, rows, n=10):
        lines = ["", f"## {title} ({len(rows)})", ""]
        if not rows:
            return lines + ["None this period."]
        lines += ["| Query | Prev | Now | Change | Clicks | Impressions |", "|---|---:|---:|---:|---:|---:|"]
        for r in rows[:n]:
            lines.append(f"| {cell(r['query'])} | {fmt(r['prev'], 'pos')} | {fmt(r['cur'], 'pos')} | "
                         f"{'n/a' if r['delta'] is None else format(r['delta'], '+.1f')} | {fmt(r['clicks'])} | {fmt(r['impressions'])} |")
        if len(rows) > n:
            lines.append(f"\n{len(rows) - n} more in the workbook.")
        return lines

    out += ["", f"Movement lists count {res['movement_rule']}."]
    out += table("Entered the top 10", res["entered_top10"])
    out += table("Left the top 10", res["left_top10"])
    out += table("Momentum: up 5 or more places", res["momentum"])
    out += table("At risk: down 5 or more places", res["at_risk"])
    out += ["", f"## New queries ({len(res['new'])})", ""]
    out += [f"- {r['key']} (position {fmt(r['position'], 'pos')}, {fmt(r['impressions'])} impressions)" for r in res["new"][:10]] or ["None."]
    out += ["", f"## Lost queries ({len(res['lost'])}): had clicks last period, gone now", ""]
    out += [f"- {r['key']} ({fmt(r['clicks'])} clicks last period)" for r in res["lost"][:10]] or ["None."]
    out += ["", f"## CTR opportunities ({len(res['ctr_opportunities'])}): {res['ctr_rule']}", ""]
    if res["ctr_opportunities"]:
        out += ["| Query | Impressions | CTR | Position |", "|---|---:|---:|---:|"]
        out += [f"| {cell(r['key'])} | {fmt(r['impressions'])} | {fmt(r['ctr'], 'pct')} | {fmt(r['position'], 'pos')} |"
                for r in res["ctr_opportunities"][:10]]
    else:
        out.append("None this period.")
    if "buyer_intent" in res:
        out += table("Buyer-intent queries (non-brand)", res["buyer_intent"])
    if "brand_split" in res:
        s = res["brand_split"]
        out += ["", "## Brand vs non-brand", "", "| Segment | Clicks now | Clicks before | Impressions now | Impressions before |",
                "|---|---:|---:|---:|---:|"]
        for seg in ("brand", "non_brand"):
            out.append(f"| {seg.replace('_', '-')} | {fmt(s['current'][seg]['clicks'])} | {fmt(s['previous'][seg]['clicks'])} | "
                       f"{fmt(s['current'][seg]['impressions'])} | {fmt(s['previous'][seg]['impressions'])} |")
    if "page_risers" in res:
        for title, key in (("Pages gaining clicks", "page_risers"), ("Pages losing clicks", "page_droppers")):
            out += ["", f"## {title}", ""]
            if res[key]:
                out += ["| Page | Clicks now | Clicks before | Change |", "|---|---:|---:|---:|"]
                out += [f"| {cell(m['page'])} | {fmt(m['cur_clicks'])} | {fmt(m['prev_clicks'])} | {m['click_change']:+,.0f} |" for m in res[key][:10]]
            else:
                out.append("None.")
    out += ["", "## Notes", ""] + [f"- {n}" for n in res["notes"]]
    return "\n".join(out) + "\n"


def to_xlsx(res, labels, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)

    def sheet(name, header, rows):
        ws = wb.create_sheet(name[:31])
        ws.append(header)
        for c in ws[1]:
            if isinstance(c.value, str) and c.value[:1] in ("=", "+", "-", "@"):
                c.data_type = "s"
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(list(r))
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, str) and cell.value[:1] in ("=", "+", "-", "@"):
                    cell.data_type = "s"
        ws.freeze_panes = "A2"
        for i, h in enumerate(header, 1):
            width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:200] if i - 1 < len(r)])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 70)
        return ws

    cl, pl = labels
    sheet("Topline", ["Metric", cl or "Current", pl or "Previous", "Change"],
          [(n, c, p, ch) for n, c, p, ch in res["topline"]])
    sheet("Position Buckets", ["Bucket", "Current", "Previous"],
          [(k, res["buckets"]["current"][k], res["buckets"]["previous"][k]) for k in res["buckets"]["current"]])
    mv = ["Query", "Previous position", "Current position", "Change (+ = up)", "Clicks", "Impressions"]
    for name, key in (("Entered Top 10", "entered_top10"), ("Left Top 10", "left_top10"), ("Momentum", "momentum"), ("At Risk", "at_risk"),
                      ("Buyer Intent", "buyer_intent")):
        if key in res:
            sheet(name, mv, [(r["query"], r["prev"], r["cur"], r["delta"], r["clicks"], r["impressions"]) for r in res[key]])
    q = ["Query", "Clicks", "Impressions", "CTR", "Position"]
    sheet("New Queries", q, [(r["key"], r["clicks"], r["impressions"], r["ctr"], r["position"]) for r in res["new"]])
    sheet("Lost Queries", ["Query", "Clicks last period", "Impressions last period", "Position last period"],
          [(r["key"], r["clicks"], r["impressions"], r["position"]) for r in res["lost"]])
    sheet("CTR Opportunities", q + ["Current title (fill in)", "Recommended title (fill in)"],
          [(r["key"], r["clicks"], r["impressions"], r["ctr"], r["position"], "", "") for r in res["ctr_opportunities"]])
    if "brand_split" in res:
        s = res["brand_split"]
        sheet("Brand Split", ["Segment", "Clicks now", "Clicks before", "Impressions now", "Impressions before"],
              [(seg, s["current"][seg]["clicks"], s["previous"][seg]["clicks"],
                s["current"][seg]["impressions"], s["previous"][seg]["impressions"]) for seg in ("brand", "non_brand")])
    if "page_risers" in res:
        ph = ["Page", "Clicks now", "Clicks before", "Click change", "Impressions now", "Impressions before",
              "Position now", "Position before"]
        for name, key in (("Top Pages", "top_pages"), ("Page Risers", "page_risers"), ("Page Droppers", "page_droppers")):
            sheet(name, ph, [(m["page"], m["cur_clicks"], m["prev_clicks"], m["click_change"], m["cur_impressions"],
                              m["prev_impressions"], m["cur_position"], m["prev_position"]) for m in res[key]])
    sheet("Notes", ["Note"], [(n,) for n in res["notes"]])
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                if not isinstance(cell.value, (int, float)) or isinstance(cell.value, bool):
                    continue
                h = str(ws.cell(1, cell.column).value or "")
                if ws.title == "Topline":
                    label = str(ws.cell(cell.row, 1).value)
                    if cell.column == 4:
                        cell.number_format = "+0.0;-0.0;0.0" if "position" in label else "+0.0%;-0.0%;0.0%"
                    elif label == "CTR":
                        cell.number_format = "0.00%"
                    elif "position" in label:
                        cell.number_format = "0.0"
                    else:
                        cell.number_format = "#,##0"
                elif h == "CTR":
                    cell.number_format = "0.00%"
                elif "osition" in h or "Change (+" in h:
                    cell.number_format = "0.0"
                else:
                    cell.number_format = "#,##0"
    wb.save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare two periods of Search Console exports.")
    ap.add_argument("--queries", nargs="+", metavar="CSV", help="current then previous Queries.csv, or one Compare export")
    ap.add_argument("--pages", nargs="+", metavar="CSV", help="current then previous Pages.csv, or one Compare export")
    ap.add_argument("--dates", nargs="+", metavar="CSV", help="current then previous Dates.csv, or one Compare export")
    ap.add_argument("--brand", action="append", default=[], help="brand term (repeatable), splits brand and non-brand")
    ap.add_argument("--buyer", action="append", help="buyer-intent term (repeatable); replaces the default list")
    ap.add_argument("--ctr-min-impressions", type=float, default=500)
    ap.add_argument("--ctr-max", type=float, default=0.02, help="as a fraction: 0.02 = 2%%")
    ap.add_argument("--ctr-max-position", type=float, default=10, help="only flag CTR on queries at or above this position")
    ap.add_argument("--move", type=float, default=5, help="places moved to count as Momentum or At risk")
    ap.add_argument("--min-impressions", type=float, default=10,
                    help="leave queries under this many impressions (in either period) out of the movement lists")
    ap.add_argument("--labels", nargs=2, metavar=("CURRENT", "PREVIOUS"), help="period names for the report, e.g. 'Nov 2026' 'Oct 2026'")
    ap.add_argument("--out-xlsx")
    ap.add_argument("--out-md")
    ap.add_argument("--json", action="store_true", help="print the full result as JSON")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 1 if e.code else 0
    if not a.queries:
        print("error: --queries is required", file=sys.stderr)
        return 1
    try:
        cq, pq, labels = load_pair(a.queries, None, "queries")
        cp, pp, _ = load_pair(a.pages, None, "pages") if a.pages else (None, None, None)
        cd, pd, _ = load_pair(a.dates, None, "dates") if a.dates else (None, None, None)
    except (OSError, ValueError, gsc_io.GSCFormatError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    capped = any(gsc_io.row_count(f) >= EXPORT_CAP for f in a.queries)
    res = analyse(cq, pq, cp, pp, cd, pd, brand=a.brand, buyer=a.buyer if a.buyer else DEFAULT_BUYER,
                  ctr_min_imps=a.ctr_min_impressions, ctr_max=a.ctr_max, move=a.move, ctr_max_pos=a.ctr_max_position,
                  min_imps=a.min_impressions, capped=capped)
    if a.labels:
        labels = tuple(a.labels)
    md = to_markdown(res, labels)
    try:
        if a.out_md:
            with open(a.out_md, "w", encoding="utf-8") as f:
                f.write(md)
        if a.out_xlsx:
            to_xlsx(res, labels, a.out_xlsx)
    except ImportError:
        print("error: --out-xlsx needs openpyxl (pip install openpyxl)", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: can't write output: {e}", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(res, indent=2, default=str))
    elif not a.out_md:
        print(md)
    else:
        print(f"Wrote {a.out_md}" + (f" and {a.out_xlsx}" if a.out_xlsx else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
