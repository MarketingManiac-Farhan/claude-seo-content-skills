#!/usr/bin/env python3
"""Tests for the scripts in this repo. Run: python3 tests/test_scripts.py"""
import filecmp
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "skills")
QA = os.path.join(S, "seo-content-writer", "scripts", "content_qa.py")
DIFF = os.path.join(S, "client-seo-reporting", "scripts", "gsc_diff.py")
CANN = os.path.join(S, "seo-content-strategy", "scripts", "cannibalization_check.py")
CAL = os.path.join(S, "seo-content-strategy", "scripts", "build_calendar.py")
EX = os.path.join(ROOT, "examples")
G = os.path.join(EX, "gsc")
sys.path.insert(0, os.path.join(S, "client-seo-reporting", "scripts"))
import gsc_io  # noqa: E402


def run(*args):
    p = subprocess.run([sys.executable, *args], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def tmp(text, suffix=".md"):
    f = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8")
    f.write(text)
    f.close()
    return f.name


def test_qa_examples():
    code, out = run(QA, os.path.join(EX, "draft-before.md"))
    assert code == 2 and "em dash" in out and "'delve'" in out and "FAIL line 8: H2 has 14 words" in out, out
    code, out = run(QA, os.path.join(EX, "draft-after.md"))
    assert code == 0 and "PASS" in out, out


def test_qa_skips_code_frontmatter_rules_and_tables():
    md = ("---\ntitle: test\n---\n# Short Title\n\nThis line is fine. It has no problems.\n\n---\n\n"
          "| A | B |\n|---|---|\n| x | y |\n\n```\nwe leverage -- delve here\n```\n\nUse `--flag` in the shell.\n")
    code, out = run(QA, tmp(md))
    assert code == 0, out


def test_qa_allow_and_stems():
    md = "# Lawn Care\n\nWe utilised a new mower. The landscape crew helps.\n"
    code, out = run(QA, tmp(md))
    assert code == 2 and "utilised" in out, out
    md2 = "# Lawn Care\n\nWe use a new mower. Our landscape crew helps every week.\n"
    code, out = run(QA, tmp(md2), "--allow", "landscape")
    assert code == 0, out


def test_qa_question_headings_warn_not_fail():
    md = "# Veneers\n\n## What Is the Difference Between Veneers and Crowns?\n\nCrowns cover the whole tooth. Veneers cover the front.\n"
    code, out = run(QA, tmp(md))
    assert code == 0 and "WARN line 3: H2 has 8 words" in out, out
    md2 = "# Veneers\n\nA comprehensive dental exam checks your bite. Holistic dentistry is a real field.\n"
    assert run(QA, tmp(md2))[0] == 0


def test_min_impressions_filter():
    rows = "Top queries,Nov Clicks,Oct Clicks,Nov Impressions,Oct Impressions,Nov CTR,Oct CTR,Nov Position,Oct Position\n" \
           "tiny,0,0,3,4,0%,0%,44,50\nbig,5,1,300,250,1.7%,0.4%,12,30\n"
    code, out = run(DIFF, "--queries", tmp(rows, ".csv"), "--json")
    res = json.loads(out)
    assert [r["query"] for r in res["momentum"]] == ["big"], out


def test_query_page_split_and_weak_page():
    qp = tmp("query,page,impressions\nsame day dental crowns,https://copperleaf-dental.example/,12\n"
             "dental bridge cost,https://copperleaf-dental.example/blog/what-is-a-dental-bridge/,900\n"
             "dental bridge cost,https://copperleaf-dental.example/blog/dental-implants-cost-guide/,700\n", ".csv")
    code, out = run(CANN, "--topics", f"{EX}/topics.csv", "--sitemap", f"{EX}/sitemap.xml", "--query-pages", qp, "--json")
    res = {r["primary_keyword"]: r for r in json.loads(out)}
    assert res["same day dental crowns"]["suggested_verdict"] == "REVIEW", out
    assert "consider MERGE" in res["dental bridge cost"]["evidence"], out


def test_csv_edge_cases():
    q = tmp("Top queries,Clicks,Impressions,CTR,Position\n'best' plumber,1,10,10%,3\n"
            "'s-hertogenbosch dentist,2,20,10%,4\n\"copperleaf \"\"dental\"\"\",3,30,10%,5\n", ".csv")
    rows, _ = gsc_io.load(q)
    assert [r["key"] for r in rows] == ["'best' plumber", "'s-hertogenbosch dentist", 'copperleaf "dental"']
    eu = tmp("Top queries;Clicks;Impressions;CTR;Position\nx;1;1.234;0,97 %;12,5\n", ".csv")
    r = gsc_io.load(eu)[0][0]
    assert r["impressions"] == 1234 and abs(r["ctr"] - 0.0097) < 1e-9 and r["position"] == 12.5
    u16 = tempfile.mktemp(suffix=".csv")
    with open(u16, "wb") as f:
        f.write("query,clicks,impressions,ctr,position\nzürich,1,2,0.5,3\n".encode("utf-16"))
    assert gsc_io.load(u16)[0][0]["key"] == "zürich"


def test_sitemap_without_namespace_and_short_rows():
    sm = tmp("<urlset><url><loc>https://x.example/dental-implants-cost/</loc></url></urlset>", ".xml")
    topics = tmp("title,primary_keyword\nFoo,dental implants cost\nBar\n", ".csv")
    code, out = run(CANN, "--topics", topics, "--sitemap", sm, "--json")
    assert code == 0 and json.loads(out)[0]["suggested_verdict"] == "REFRESH", out
    empty = tmp("<urlset></urlset>", ".xml")
    assert run(CANN, "--topics", topics, "--sitemap", empty)[0] == 1


def test_qa_leading_rule_is_not_front_matter():
    md = "---\n\n# How We Work\n\nWe delve into it. In conclusion, it works.\n\n---\n\nEnd here.\n"
    code, out = run(QA, tmp(md))
    assert code == 2 and "'delve'" in out, out


def test_calendar_marks_planned_quick_wins():
    out = tempfile.mktemp(suffix=".xlsx")
    code, text = run(CAL, "--plan", f"{EX}/plan.json", "--out", out, "--queries", f"{G}/Queries-2026-11.csv")
    from openpyxl import load_workbook
    ws = load_workbook(out)["Quick Wins"]
    why = {r[0].value: r[1].value for r in ws.iter_rows(min_row=2)}
    assert why["sedation dentistry"].startswith("Already planned"), why
    weird = {"topics": [{"title": "X", "primary_keyword": "x", "verdict": "CLEAR", "entities": 5, "volume": {"a": 1}}]}
    code, text = run(CAL, "--plan", tmp(json.dumps(weird), ".json"), "--out", tempfile.mktemp(suffix=".xlsx"))
    assert code == 2 and "volume_source" in text and "Traceback" not in text, text


def test_qa_bad_args():
    assert run(QA, "/no/such/file.md")[0] == 1
    assert run(QA)[0] == 1


def test_gsc_io_formats():
    compare = tmp("Top queries,Last 28 days Clicks,Previous 28 days Clicks,Last 28 days Impressions,"
                  "Previous 28 days Impressions,Last 28 days CTR,Previous 28 days CTR,Last 28 days Position,Previous 28 days Position\n"
                  "a,10,5,100,100,10%,5%,3.2,4.0\nb,0,3,0,50,0%,6%,0,9.5\n", ".csv")
    cur, prev, labels = gsc_io.load_compare(compare)
    assert labels == ("Last 28 days", "Previous 28 days")
    assert [r["key"] for r in cur] == ["a"] and len(prev) == 2
    assert abs(cur[0]["ctr"] - 0.10) < 1e-9
    api = tmp("query,clicks,impressions,ctr,position\nx,\"1,200\",10000,0.12,2.5\n", ".csv")
    rows, _ = gsc_io.load(api)
    assert rows[0]["clicks"] == 1200 and abs(rows[0]["ctr"] - 0.12) < 1e-9


def test_gsc_diff_example():
    code, out = run(DIFF, "--queries", f"{G}/Queries-2026-11.csv", f"{G}/Queries-2026-10.csv",
                    "--brand", "copperleaf", "--json")
    assert code == 0, out
    res = json.loads(out)
    assert {r["query"] for r in res["entered_top10"]} == {"best toothpaste for sensitive teeth", "dental bridge cost"}
    assert "dental implants cost" in {r["query"] for r in res["left_top10"]}
    assert [r["key"] for r in res["new"]] == ["same day dental crowns"]
    assert [r["key"] for r in res["lost"]] == ["free dental checkup"]
    assert all(r["position"] <= 10 and "copperleaf" not in r["key"] for r in res["ctr_opportunities"])
    assert any("anonymised" in n for n in res["notes"])
    assert run(DIFF, "--queries", f"{G}/Queries-2026-11.csv")[0] == 1


def test_gsc_diff_compare_matches_two_files():
    rows = "Top queries,Nov Clicks,Oct Clicks,Nov Impressions,Oct Impressions,Nov CTR,Oct CTR,Nov Position,Oct Position\n" \
           "q one,5,1,100,90,5%,1.1%,8.0,14.0\nq two,0,4,0,80,0%,5%,0,6.0\n"
    code, out = run(DIFF, "--queries", tmp(rows, ".csv"), "--json")
    res = json.loads(out)
    assert code == 0 and res["entered_top10"][0]["query"] == "q one" and res["lost"][0]["key"] == "q two", out


def test_cannibalization_example():
    code, out = run(CANN, "--topics", f"{EX}/topics.csv", "--sitemap", f"{EX}/sitemap.xml",
                    "--queries", f"{G}/Queries-2026-11.csv", "--json")
    assert code == 0, out
    v = {r["primary_keyword"]: r["suggested_verdict"] for r in json.loads(out)}
    assert v["dental implants cost"] == "REFRESH" and v["how long do veneers last"] == "REFRESH"
    assert v["sleep dentistry"] == "CLEAR" and v["same day dental crowns"] == "REVIEW"
    index = tmp('<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                "<sitemap><loc>https://x.example/post-sitemap.xml</loc></sitemap></sitemapindex>", ".xml")
    code, out = run(CANN, "--topics", f"{EX}/topics.csv", "--sitemap", index)
    assert code == 1 and "post-sitemap.xml" in out


def test_calendar_rules():
    with open(f"{EX}/plan.json", encoding="utf-8") as f:
        plan = json.load(f)
    out = tempfile.mktemp(suffix=".xlsx")
    assert run(CAL, "--plan", f"{EX}/plan.json", "--out", out)[0] == 0 and os.path.exists(out)
    bad = json.loads(json.dumps(plan))
    bad["topics"][1]["primary_keyword"] = "Sedation  Dentistry"
    bad["topics"][0]["volume"] = 900
    bad["topics"][2]["verdict"] = "SKIP"
    code, text = run(CAL, "--plan", tmp(json.dumps(bad), ".json"), "--out", tempfile.mktemp(suffix=".xlsx"))
    assert code == 2 and "same primary keyword" in text and "no volume_source" in text and "SKIP" in text, text


def test_shared_module_copies_match():
    a = os.path.join(S, "client-seo-reporting", "scripts", "gsc_io.py")
    b = os.path.join(S, "seo-content-strategy", "scripts", "gsc_io.py")
    assert filecmp.cmp(a, b, shallow=False), "gsc_io.py copies differ"


def test_no_dashes_in_repo_text():
    bad = []
    for d, _, files in os.walk(ROOT):
        if ".git" in d or "__pycache__" in d:
            continue
        for f in files:
            if f.endswith((".md", ".py", ".json")) and f != "draft-before.md" and f != "qa-before.txt":
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    t = fh.read()
                if "\u2014" in t:
                    bad.append(f)
    assert not bad, f"em dash in {bad}"


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok  " + t.__name__)
    print("all tests passed")
