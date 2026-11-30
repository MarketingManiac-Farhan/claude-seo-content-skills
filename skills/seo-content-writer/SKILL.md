---
name: seo-content-writer
description: Writes SEO articles, blog posts, service pages and landing page copy for any niche. It researches the live search results first, verifies every named source, writes in a practitioner's plain voice, and runs a script that fails the draft on AI-style phrasing, dashes, long sentences and long headings before delivery. Use for "write an article", "blog post", "SEO article", "rewrite this", "service page copy", "landing page copy", or any long-form web content. Pairs with seo-content-strategy, whose briefs it reads directly.
license: MIT
---

# SEO Content Writer

A production method for web content that reads like an expert wrote it and holds up to a fact check. Works in any niche. The script `scripts/content_qa.py` enforces the mechanical rules; this file covers the judgment.

## Step 0: The brief

Before writing, confirm these eight things. A brief from **seo-content-strategy** already has them, so look for one first.

1. Target keyword
2. Secondary keywords (3 to 5)
3. Niche, and who the named author is
4. The reader and their problem, in one sentence
5. Intent: informational, commercial or transactional
6. CTA destination URL
7. Internal links available
8. Named sources to include

If there is no brief, ask for the gaps in one short round, then go ahead on stated assumptions.

## Step 1: Research before writing (required)

1. **Read the live results.** Search the target keyword. Note the top 3 ranking URLs, their angle and depth, and what they all miss. Aim for the depth of the top 3, not a word count for its own sake. Write down the angle this piece will take that they don't.
2. **Verify every named source.** Every person, study, statistic, organisation and tool that appears in the article is checked with a search before it goes in the draft. Keep the source URL. If it can't be verified, use a different real source or drop the claim. Never invent an expert, study, journal, quote or number. Only use quotation marks when you have the exact source text.
3. **Find internal links.** If the site is known, fetch its sitemap or blog index for related pages beyond the ones you were given.

## Rule 1: Practitioner voice, honestly

Write as someone who does the work, not someone who writes about it. Sound like the most helpful person in the room giving advice to a friend.

- Match the voice to the author: a lawyer for a law firm, a working tradesperson for a trades site, a founder for a SaaS product, a clinician for health content.
- **Never invent experience.** First-person stories ("When I fit a boiler...") come only from the named author's own notes, an interview, or material they supplied. Without that, write in direct second person ("Your biggest risk is...") and let the facts carry the authority.
- Health, legal and money content needs a qualified named author or reviewer. Flag it if the client hasn't named one.

## Rule 2: Named, verified sources

Use real, specific nouns, not placeholders.
- **People:** real experts with title and organisation, verified.
- **Places:** real cities, neighbourhoods and landmarks, never "a major city".
- **Brands and tools:** name the actual tool or product, never "a popular tool". Name the client naturally on first mention.
- **Organisations and studies:** real institutions and publications, never "studies show".
- **How many:** roughly 3 to 5 per 1,000 words where the topic supports it. Every attributable claim is attributed.

## Rule 3: Answer the heading in the first sentence

Each section's first sentence answers or restates its heading. Heading "How Google Ranks Local Businesses": right is "Google ranks local results on three signals: relevance, distance and prominence." Wrong is "Many factors affect where you appear." Answer first, explain after.

## Rule 4: Plain style

1. **Short sentences.** Average under 20 words. After a long sentence, land a short one.
2. **Simple words.** Use, not utilise. Help, not facilitate. End, not terminate.
3. **Active voice.** "The team filed the report," not "The report was filed by the team." Keep passive under about 10%.
4. **Cut weak adverbs.** Very, really, extremely, basically: delete, or use a stronger verb. Keep honest hedges: "recovery usually takes three days" is accurate; turning it into an absolute claim is not, especially in health, legal and money content.
5. **No dead weight.** "Due to the fact that" becomes "Because". "In order to" becomes "To".
6. **Show, don't tell.** Not "saw great results" but "went from 3 calls a week to 30", when the client can back the number.
7. **Vary rhythm.** Long sentences carry detail; short ones land the point.
8. **Open strong.** Start with a fact, a problem or a direct question. Never "In today's world" or "As we all know".

## Rule 5: Sounds human

Contractions where natural. A point of view: the writer may recommend, prefer and disagree. Read it aloud; if a sentence belongs in a corporate report, rewrite it.

## Rule 6: Banned words and dashes

The full list is in `references/banned_words.json` and the script enforces it. In short:
- **Fail on sight:** words that almost always have a plainer alternative: delve, tapestry, embark, cutting-edge, game-changing, utilise, synergy; empty qualifiers ("it's worth noting", "at the end of the day"); stock openers ("it's no secret"); vague attribution ("studies show", "experts say"); AI conclusions ("in conclusion", "in summary").
- **Use sparingly:** words with real technical uses, flagged when they pile up: comprehensive (a comprehensive dental exam), holistic, leverage (financial leverage), robust, ecosystem, unpack, journey, landscape, crucial, essential and similar.
- **No em dashes, double hyphens or spaced en dashes.** Use a full stop, comma, colon or brackets.

When a listed word is the plain right word in a niche (a landscaping company says "landscape"), allow it with `--allow landscape` and say so in the delivery note. Keep a standing allowlist in the client profile.

## Article structure

```
TITLE: primary keyword plus a reason to click, 65 characters or fewer
INTRO (100 to 150 words): hook, what the piece covers, why the author is worth reading
CTA 1 (commercial and transactional pages; informational guides may hold CTAs until after the main answer)
H2 Core idea: answers the main question; sources introduced
H2 Supporting points (2 or 3)
CTA 2, after the most useful section
H2 How to do it: numbered steps with real specifics
H2 Common mistakes: what the author sees go wrong
CTA 3
H2 Key takeaways: 5 to 7 bullets, each useful alone
CTA 4
Recommended reading: at most one link
```
This is the default for informational guides. Shape it to the intent: a service page leads with the offer, proof and booking; a comparison leads with the verdict and a table. Drop sections that add nothing, so every page doesn't look the same.

- Headings 7 words or fewer where possible. Question headings that mirror real searches can run longer; the script warns above 7 and fails above 12.
- CTAs say action plus outcome ("Book a consultation", "See how it works"). Follow the client's own rule on words like "free"; by default avoid it in CTAs.
- Don't date the page in the prose ("in 2026..."). When a statistic depends on its year, name the study and its year in the source list.

## Internal links

Use every link the client provided and suggest more from the site's related pages. Descriptive anchor text only: no "click here", no bare URLs. Deliver a table: | Anchor text | Target URL | Where in the article | Provided or suggested |

## Delivery

- Default file: `[slug]-article.md` with the article, the internal link table and a meta block: title tag (65 characters max), meta description (155 max), primary and secondary keywords, and the verified source list with URLs.
- Make a Word file or HTML only when the client or CMS needs it.
- Give a 2 to 3 sentence summary in chat. Don't paste the whole article when a file was made.

## Final QA

**1. Run the script (required).**
```bash
python3 <this skill's folder>/scripts/content_qa.py draft.md
```
It fails on banned words, dashes, average sentence length over 20, headings over 12 words, and an over-long title tag or meta description. It warns on soft words, weak adverbs, likely passive voice, very long sentences, headings over 7 words and year-stamped statistics. Fix every FAIL and run again until it prints PASS. Read the warnings and fix the ones that are real. Exit code 0 means pass, 2 means fix, 1 means a bad path or argument.

**2. Then check by eye:**
- [ ] Practitioner voice with a point of view; no invented first-person experience
- [ ] Every section's first sentence answers its heading
- [ ] Every named source verified, with its URL in the source list; no invented quotes or numbers
- [ ] Specifics instead of adjectives
- [ ] CTAs placed and worded as above; one recommended reading at most
- [ ] Depth matches what the live results showed in Step 1
- [ ] If the brief came from seo-content-strategy, its cannibalization verdict allowed a new article
- [ ] Internal link table present

## Handoffs
- Needs schema markup: the `local-seo-schema` skill in [claude-authority-stack](https://github.com/MarketingManiac-Farhan/claude-authority-stack)
- No brief and more articles planned: run **seo-content-strategy** first
- Updating a page that is losing rankings: get the numbers from **client-seo-reporting** first
