---
name: client-seo-reporting
description: Builds monthly SEO reports from real Google Search Console exports. A script computes the month-over-month changes (topline, position buckets, keywords that entered the top 10, rose, fell, appeared or vanished, CTR opportunities, page risers and droppers, buyer-intent and brand splits), then Claude writes a plain-English client report with next-month priorities. Nothing is estimated. Use for "monthly SEO report", "GSC data", "Search Console export", "performance summary", "keyword rankings update", "client update", or when someone uploads Search Console CSVs. To plan next month's content, use seo-content-strategy.
license: MIT
---

# Client SEO Reporting

## Rule 1: Real data only

Every number in a client report comes from data the client or user provided. Never fill in "typical" metrics. A report with one invented number is worthless, because the client can't tell which one.

**Collect first:**
1. Search Console Performance exports for two comparable periods, exported at least 3 days after the period ends (Search Console data arrives late). Month on month by default; for seasonal businesses also compare with the same month last year: Queries and Pages tabs, plus the Dates tab for true totals. Either two exports per tab, or one export per tab with Compare turned on. If a Search Console connector is available, pull the same data through it.
2. Useful extras: GA4 export, a crawl report, the list of URLs published this month.
3. Last month's report, if there is one: its baselines and its "next steps", which this report must score.
4. The client profile (`references/client-profile-template.md`): audience, tone, white-label rules, segments they care about.

If only part of the data arrives, build only the sections it supports. Every other section says "needs [X] export". Never pad.

## Rule 2: Compute, don't eyeball

Run the script on the exports:
```bash
python3 <this skill's folder>/scripts/gsc_diff.py \
    --queries Queries-current.csv Queries-previous.csv \
    --pages Pages-current.csv Pages-previous.csv \
    --dates Dates-current.csv Dates-previous.csv \
    --brand "brandname" --labels "Nov 2026" "Oct 2026" \
    --out-xlsx "[Client]_GSC_Comparison_[Month].xlsx" --out-md summary.md
```
A Compare export can be passed alone: `--queries Queries.csv`. Add `--buyer` terms to replace the default buyer-intent list (price, cost, hire, near me, vs, best...) with the client's own.

What it computes:
- **Topline:** clicks, impressions, CTR, impression-weighted average position, queries in the top 10 and top 3. Taken from the Dates export when given, because the Queries export leaves out anonymised queries and stops at 1,000 rows. When the two periods have different lengths, per-day rows are added; compare those.
- **Position buckets:** how many queries sit in 1 to 3, 4 to 10, 11 to 20 and 21+. An average position alone hides this.
- **Movement:** Entered top 10, Left top 10, Momentum (up 5+ places), At risk (down 5+), New, and Lost (had clicks last period, gone now). Queries under 10 impressions in either period are left out so tiny queries don't flood the lists (`--min-impressions`).
- **CTR opportunities:** non-brand, over 500 impressions, CTR under 2%, and on page one. Below page one, low CTR is a ranking problem, not a title problem. All three thresholds can be changed.
- **Pages:** top pages, risers and droppers by clicks.
- **Segments:** buyer-intent queries (non-brand) and a brand vs non-brand split.

The script writes its caveats into a Notes section: when totals come from the Queries file, and when an export looks capped at 1,000 rows (so New and Lost may include queries that only crossed the cutoff). Carry those caveats into the report.

Before anything goes in the report, spot-check 2 or 3 rows against the raw CSV. For each CTR opportunity, fetch the page to record its current title, then write a recommended title.

## Report structure

1. **Summary:** 3 to 5 bullets a founder can read in 30 seconds. Wins, then problems, then the plan. No jargon.
2. **Traffic and visibility:** the topline table with change.
3. **Pages:** top performers, risers, and droppers with a reason where known.
4. **Keyword movement:** Entered top 10, Left top 10, Momentum, At risk, New, Lost. Each as Keyword | Before | Now | Change | Page.
5. **CTR opportunities:** current title against recommended title for the top 5.
6. **Technical findings:** new 404s, redirect chains, indexing problems, Core Web Vitals changes, broken internal links. Only from a crawl or checks you actually ran.
7. **Content published this month:** Title | URL | Date | Impressions | Indexed? A page with no impressions after 30+ days gets flagged.
8. **Next month:** the top 3 priorities with reasons, topic candidates (or the seo-content-strategy calendar), technical tasks, and a scorecard of last month's promised actions: done or not done.

## Reading the data
- **Many impressions, very low CTR, page one:** weak title or meta, or the page answers a different intent. Check the actual queries (non-brand) before rewriting.
- **Position jumping around by 5+ places week to week:** often a sign Google is still testing the page. Add internal links from strong pages and deepen the content.
- **Published pages with no impressions:** orphaned, blocked by robots, or not discovered. Add internal links and request indexing in Search Console.
- **Impressions up, clicks flat:** check for new SERP features (AI Overviews, People Also Ask, maps) taking the clicks before blaming the page.

## Client profiles

Each client's reporting rules go in a profile from `references/client-profile-template.md`: who reads the report, how technical to be, what they judge success by (calls, leads, sales, buyer-intent rankings), segments to track, and whether the report is white-label.

**White-label reports** carry zero agency branding: check headers, footers, file names and document properties (author, company). File names use the end client's name.

## Delivery

1. Use the right document skill for the format: Word, slides or PDF.
2. Page 1 is a one-page summary: key numbers, a month-over-month chart built from the computed data, and the top 3 wins.
3. File name: `[Client]_SEO_Report_[Month_Year].[ext]`.
4. Offer the comparison workbook as a companion file to clients who like data.

## Handoffs
- Next month's topics and briefs: **seo-content-strategy** (pass it the comparison workbook)
- At-risk pages that need rewriting: **seo-content-writer**
- Local or schema findings: the `local-seo-schema` skill in [claude-authority-stack](https://github.com/MarketingManiac-Farhan/claude-authority-stack)
