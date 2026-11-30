---
name: seo-content-strategy
description: Plans a month of SEO content for a site from real data. It reads Search Console exports and the sitemap, researches topics and competitors in the live results, maps topic clusters, checks every topic for keyword cannibalization with a script, writes briefs, and builds a content calendar workbook. It never invents search volumes. Use for "content strategy", "topic clusters", "keyword plan", "content calendar", "content brief", "monthly SEO plan", "what should we write next", or a cannibalization audit. Briefs feed seo-content-writer; last month's results come from client-seo-reporting.
license: MIT
---

# SEO Content Strategy

## Data honesty (non-negotiable)

Claude has no built-in access to Search Console, Semrush or Ahrefs. So:
- **Never invent metrics.** No made-up search volumes, impressions, clicks, CTR or positions.
- A search volume appears only when it comes from a tool export, and the export is named in `volume_source`. The calendar builder refuses a volume without a source.
- Without tool data, label demand as an **estimate tier** judged from the live results: T1 10K+, T2 1K to 10K, T3 100 to 1K, T4 under 100. Every deliverable says these are estimates.
- If no data is provided at all, run the research workflow and mark every metric "pending client data".

## Step 0: Collect the data (start of every cycle)

Ask for, or find, in this order:
1. **Search Console exports:** Performance report, Queries and Pages tabs, for this period and the one before (or one export with Compare turned on). If a Search Console connector is available, use it.
2. **Keyword tool export** (Semrush, Ahrefs or similar), if the client has one. This is the only source of real volumes.
3. **Sitemap:** fetch `https://domain/sitemap.xml` and any child sitemaps and save them as files. This is the list of existing URLs for the cannibalization check.
4. **This month's priorities:** commercial focus, launches, seasonal pushes.
5. **The client profile**, if one exists (see `references/client-profile-template.md`): standing rules, tone, topics to avoid, what they rejected before. If your Claude has memory or past chats, check them before asking questions already answered.

## Phase 1: Audit what exists

From the Search Console data:
- Many impressions, low CTR, on page one (non-brand): title and meta rewrite candidates. Off page one, low CTR is a ranking problem
- Queries at positions 5 to 15: refresh the page that ranks for them (use query positions; a page's average position blends every query it ranks for)
- URLs in the sitemap with no Search Console impressions after 30+ days: indexing or orphan problems
- Last month's new content: indexed? earning impressions?

Fix broken internal links and indexing problems before proposing new content when the site has a backlog of them.

## Phase 2: Research topics live

Search, don't recall. Never propose topics from memory alone.
- Search each pillar topic and read the results: who ranks, how deep, which features appear (People Also Ask, snippets, video)
- Fetch 2 or 3 competitor blogs or sitemaps; list topics they cover that the client doesn't
- Mine the Queries export for searches the site already earns impressions on but has no dedicated page for
- Expand with modifiers: how to, best, vs, cost, price, alternatives, reviews, for [industry], near me, checklist
- Collect the questions real searchers ask (People Also Ask, forums the client's customers use)

## Phase 3: Map clusters

```
Pillar topic (broad)
├── Supporting article (subtopic)
├── Supporting article (subtopic)
├── Supporting article (commercial intent)
└── Supporting article (long tail)
```
Every pillar gets at least 3 supporting articles over time. Commercial articles link to the pillar and to a conversion page. No two articles share a primary keyword.

## Phase 4: Cannibalization check (before any topic is approved)

Run the script with the topics list, the saved sitemaps and the Queries export:
```bash
python3 <this skill's folder>/scripts/cannibalization_check.py --topics topics.csv \
    --sitemap sitemap.xml [--sitemap post-sitemap.xml] --queries Queries.csv [--query-pages query_page.csv] --out check.csv
```
It suggests a verdict per topic with its evidence:
- **REFRESH:** an existing URL already targets the keyword, or Search Console shows the query landing on a page
- **REVIEW:** partial overlap, impressions the site already earns for the query, or the query split across several URLs; a person decides
- **CLEAR:** no overlapping URL or query found

The script matches words, not meaning, and ignores words that appear in most of the site's URLs. Also check synonyms yourself ("sleep dentistry" and "sedation dentistry" compete) and search the keyword to see whether the client already ranks. Then record the final verdict for each topic:
- **SKIP:** a page already does this job. Drop the topic.
- **MERGE:** two pages split the topic. Combine them and redirect. Goes in audit findings, not the calendar.
- **DIFFERENTIATE:** a new page is safe with a clearly different angle or intent.
- **REFRESH:** update the existing page instead of writing a new one.
- **CLEAR:** nothing competes.

## Phase 5: Briefs

One brief per approved topic. These fields map one to one onto the seo-content-writer checklist:
```
TITLE
PRIMARY KEYWORD | Volume: number with its tool source, or "Est. T2"
SECONDARY KEYWORDS (3 to 5)
INTENT: informational / commercial / transactional / navigational
FUNNEL STAGE: top / mid / bottom
WORD COUNT TARGET: matched to the depth of the top 3 results
COMPETING URLS: the top 3 actually seen in the results
DIFFERENTIATION ANGLE: what the top 3 all miss
INTERNAL LINKS TO / FROM: from the sitemap list
NAMED SOURCES TO INCLUDE: verified during research
READER AND THEIR PROBLEM
AUTHOR: a real named person; required for health, legal and money topics
CTA: action plus destination URL
CANNIBALIZATION VERDICT plus evidence
```

## Phase 6: Deliverables (files, not chat dumps)

Write the approved topics into a plan file. `references/plan-example.json` in this skill shows every field (list fields take a JSON list; a single string with `;` between items also works), then:
```bash
python3 <this skill's folder>/scripts/build_calendar.py --plan plan.json \
    --out "[Client]_Content_Calendar_[YYYY-MM].xlsx" --briefs "[Client]_Briefs_[YYYY-MM].md" \
    --queries Queries.csv --brand "brandname"
```
The builder stops on a duplicate primary keyword, a missing or SKIP/MERGE verdict, a volume without a source, or a competing URL that isn't a full URL. It warns when a pillar has fewer than 3 supporting articles. The workbook has Topics, Quick Wins (from query-level data: page-one CTR problems and queries at positions 5 to 15), Cluster Map, Audit Findings and About sheets.

In chat, give: a short performance summary (only with real data), the top 5 quick wins against the top 5 long-term plays, and a review of last month's plan.

## Client profiles

Standing rules for a client (what they reject, tone, priority topics, technical debt to clear first) live in a profile file built from `references/client-profile-template.md`. Read it at the start of every cycle and update it when the client gives feedback.

## Quick reference
- **Intent:** informational (how, what, why, guide) · commercial (best, top, vs, alternatives, review) · transactional (buy, hire, price, cost, near me) · navigational (brand names)
- **Opportunity signs:** ranking sites of similar authority; thin top results; People Also Ask or snippets showing
- **Funnel:** top = how-tos and explainers · mid = comparisons and case studies · bottom = pricing, alternatives, "hire a..."

## Handoffs
- Approved brief: **seo-content-writer**
- Month-end results: **client-seo-reporting**
- Schema or local SEO work found in the audit: the `local-seo-schema` skill in [claude-authority-stack](https://github.com/MarketingManiac-Farhan/claude-authority-stack)
