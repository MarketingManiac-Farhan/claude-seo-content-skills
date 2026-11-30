# claude-seo-content-skills

![Plan, write and report SEO content from real data](assets/hero.png)

**Three Claude skills that run a monthly SEO content cycle: plan topics from real Search Console data, write articles that pass a strict style check, and report the results without a single made-up number.** Works in claude.ai with no terminal, and in Claude Code.

Free and MIT licensed. Built from the process Marketing Maniacs runs for its SEO clients, with client names and data removed.

---

## What's inside

| Skill | What it does | Script it runs |
|---|---|---|
| [`seo-content-strategy`](skills/seo-content-strategy/SKILL.md) | Reads Search Console exports and the sitemap, researches topics in the live results, maps clusters, checks every topic for cannibalization, writes briefs and builds the month's calendar | `cannibalization_check.py`, `build_calendar.py` |
| [`seo-content-writer`](skills/seo-content-writer/SKILL.md) | Researches the live results, verifies every named source, writes in a plain practitioner voice, then fails the draft until it passes the style check | `content_qa.py` |
| [`client-seo-reporting`](skills/client-seo-reporting/SKILL.md) | Compares two months of Search Console exports and turns the result into a plain-English client report with next-month priorities | `gsc_diff.py` |

The skills hand work to each other: strategy writes briefs the writer reads field by field, and reporting feeds next month's strategy.

## What the scripts catch

**`content_qa.py`** on a draft full of AI-style phrasing ([`examples/draft-before.md`](examples/draft-before.md)), excerpt:
```
FAIL line 4: banned (filler): 'delve'
FAIL line 6: banned (openers): 'It's no secret'
FAIL line 6: em dash found
FAIL line 8: H2 has 14 words (limit 12): 'What Are Veneers and Why Are So Many People Choosing Them Over Crowns Today'
FAIL line 12: banned (vague_attribution): 'Studies show'
FAIL draft: average sentence length is 21.1 words (limit 20)
...
11 FAIL finding(s). Fix them and run again.
```
The rewrite ([`examples/draft-after.md`](examples/draft-after.md)) passes, with one passive-voice warning to check by eye. Full output: [`examples/qa-before.txt`](examples/qa-before.txt).

**`gsc_diff.py`** on two months of exports: topline from the Dates file (with per-day rows when the months differ in length), queries that entered or left the top 10, rose or fell 5+ places, appeared or vanished, CTR problems on page one, page risers and droppers, buyer-intent and brand splits. See [`examples/report-summary.md`](examples/report-summary.md).

**`cannibalization_check.py`** on proposed topics against the sitemap and Queries export (excerpt):
```
REFRESH  dental implants cost
         URL covers 100% of the keyword words: https://copperleaf-dental.example/blog/dental-implants-cost-guide/ | URL covers 67% of the keyword words: https://copperleaf-dental.example/dental-implants/ | site already earns 6,200 impressions for this exact query (position 14.2)
CLEAR    first dentist visit checklist
         no overlapping URL or query found
```

**`build_calendar.py`** refuses a plan with a duplicate primary keyword, a missing verdict, or a search volume with no named source.

## Rules the skills follow

- **No invented metrics.** Search volumes appear only with the tool export they came from. Without one, demand is an estimate tier (T1 to T4), labelled as an estimate everywhere.
- **No invented sources or experience.** Every named person, study and number is checked with a search before it goes in. First-person stories come only from the real author.
- **Totals are honest.** Search Console's website export stops at 1,000 rows and leaves out anonymised queries, so `gsc_diff.py` takes totals from the Dates export and says so in its notes when it can't.
- **People decide.** The cannibalization script suggests REFRESH, REVIEW or CLEAR with evidence. A person turns that into a final verdict before the calendar builder will accept it. In the example, the script says CLEAR for "sleep dentistry". A person spots that "sedation dentistry" already earns impressions with no page of its own, so the plan targets "sedation dentistry" and keeps "sleep dentistry" as a secondary keyword.
- **Client rules live in a profile file,** not in the skill, so one install serves every client.

## Install

### claude.ai (no terminal)
1. Turn on code execution: **Create and edit files** in Settings > Capabilities.
2. Download the three zips from [`dist/`](dist/) or the [latest release](../../releases/latest).
3. In Claude, go to **Customize > Skills**, click **+**, then **+ Create skill** > **Upload a skill**, and upload each zip. If you already have skills with the same names, delete or rename the old ones first.
4. On a Team or Enterprise plan, an organisation owner may need to turn on skills and code execution in the organisation settings first.
5. Start a chat: *"Here are my Search Console exports for October and November. Build the monthly report."* or *"Write an article from this brief."*

### Claude Code
```bash
git clone https://github.com/MarketingManiac-Farhan/claude-seo-content-skills.git
mkdir -p ~/.claude/skills
cp -r claude-seo-content-skills/skills/* ~/.claude/skills/
```

### Just the scripts
```bash
pip install -r requirements.txt
python3 skills/seo-content-writer/scripts/content_qa.py examples/draft-before.md
python3 skills/client-seo-reporting/scripts/gsc_diff.py \
  --queries examples/gsc/Queries-2026-11.csv examples/gsc/Queries-2026-10.csv \
  --pages examples/gsc/Pages-2026-11.csv examples/gsc/Pages-2026-10.csv \
  --dates examples/gsc/Dates-2026-11.csv examples/gsc/Dates-2026-10.csv \
  --brand copperleaf --labels "Nov 2026" "Oct 2026" --out-md summary.md
python3 skills/seo-content-strategy/scripts/cannibalization_check.py \
  --topics examples/topics.csv --sitemap examples/sitemap.xml --queries examples/gsc/Queries-2026-11.csv
python3 skills/seo-content-strategy/scripts/build_calendar.py --plan examples/plan.json --out Calendar.xlsx --briefs Briefs.md \
  --queries examples/gsc/Queries-2026-11.csv --brand copperleaf
```
`content_qa.py` and `cannibalization_check.py` need only Python 3.8+. The two workbook outputs need `openpyxl`. Tests: `python3 tests/test_scripts.py`

## Limits

- `content_qa.py` checks English prose. It can't tell whether a claim is true or a heading is really answered; the skill's checklist covers that.
- Passive voice and year-stamp checks are pattern matches, so they warn rather than fail.
- `cannibalization_check.py` matches words, not meaning. Check synonyms yourself.
- `gsc_io.py` reads English Search Console exports and API-style CSVs. Exports in other interface languages need their column names translated first.

## More from the same set

- [claude-authority-stack](https://github.com/MarketingManiac-Farhan/claude-authority-stack): off-page SEO trackers and schema templates
- [claude-job-kit](https://github.com/MarketingManiac-Farhan/claude-job-kit): job posting triage and an ATS-safe CV checker

## Credits

See [NOTICE.md](NOTICE.md). Example data is fictional. Not affiliated with Google.

## Licence

MIT. See [LICENSE](LICENSE).
