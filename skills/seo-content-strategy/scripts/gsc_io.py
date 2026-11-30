"""gsc_io.py: read Google Search Console exports into plain Python rows.

Accepts:
  * Performance report exports from the Search Console website (English): Queries.csv,
    Pages.csv, Dates.csv, with columns like "Top queries, Clicks, Impressions, CTR, Position".
  * The same exports made with "Compare" turned on, where each metric appears twice,
    for example "Last 28 days Clicks" and "Previous 28 days Clicks". The first period
    listed is treated as current.
  * API, Looker Studio or BigQuery style CSVs with lowercase columns
    (query or page, clicks, impressions, ctr, position). CTR may be "3.4%" or 0.034.

Rows are dicts: {"key": str, "clicks": float, "impressions": float, "ctr": float (0 to 1),
"position": float or None}. Website exports cap at 1,000 rows and leave out anonymised
queries, so totals summed from a queries file are lower than the real totals. Use the
Dates file (or the chart totals) for topline numbers.
"""
import csv
import io
import re

KEY_NAMES = ("top queries", "query", "queries", "top pages", "page", "pages", "url", "landing page",
             "date", "dates", "country", "device", "search appearance")
METRICS = ("clicks", "impressions", "ctr", "position")


class GSCFormatError(ValueError):
    pass


THOUSANDS_DOT = re.compile(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$")
THOUSANDS_COMMA = re.compile(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$")


def _num(v, decimal_comma=False):
    """Parse a number. decimal_comma=True for European files (12,5 = twelve and a half)."""
    if v is None:
        return 0.0
    s = str(v).strip().replace("\u00a0", "").replace(" ", "")
    if s in ("", "-", "~", "\u2014"):  # Search Console shows ~ or - for values it hides
        return 0.0
    pct = s.endswith("%")
    s = s.rstrip("%")
    if decimal_comma:
        if "," in s or THOUSANDS_DOT.match(s):
            s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        if not THOUSANDS_COMMA.match(s):
            raise GSCFormatError(f"can't read {v!r}: a comma here could be a decimal or a thousands separator")
        s = s.replace(",", "")
    try:
        x = float(s)
    except ValueError:
        raise GSCFormatError(f"not a number: {v!r}")
    return x / 100.0 if pct else x


def _decode(raw, path):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise GSCFormatError(f"{path}: can't read the file's text encoding; save it as UTF-8 CSV")


def _read(path):
    """Return (header, rows, delimiter). The delimiter comes from the header line only;
    quoting always follows the standard CSV rules Search Console uses."""
    with open(path, "rb") as f:
        text = _decode(f.read(), path)
    first = text.lstrip("\ufeff").split("\n", 1)[0]
    delim = max((",", ";", "\t"), key=first.count)
    if first.count(delim) == 0:
        delim = ","
    try:
        rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), delimiter=delim))
    except csv.Error as e:
        raise GSCFormatError(f"{path}: not a readable CSV ({e})")
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        raise GSCFormatError(f"{path}: file is empty")
    return [h.strip() for h in rows[0]], rows[1:], delim


def _key_col(header):
    low = [h.lower() for h in header]
    for name in KEY_NAMES:
        if name in low:
            return low.index(name)
    return 0


def _metric_cols(header):
    """Return {period_label: {metric: index}} keeping the order periods appear in."""
    periods = {}
    for i, h in enumerate(header):
        low = h.lower().strip()
        for m in METRICS:
            if low == m:
                periods.setdefault("", {})[m] = i
            elif low.endswith(" " + m):
                label = h[: -len(m)].strip()
                periods.setdefault(label, {})[m] = i
    return periods


def _rows(header, body, key_i, cols, path, delim=","):
    if not {"clicks", "impressions"} <= set(cols):
        raise GSCFormatError(f"{path}: needs Clicks and Impressions columns, found {header}")
    dc = delim == ";"
    # Decide once per file whether CTR is a percentage or a fraction.
    ctr_vals = [r[cols["ctr"]].strip() for r in body if "ctr" in cols and cols["ctr"] < len(r) and r[cols["ctr"]].strip()]
    ctr_pct = any(v.endswith("%") for v in ctr_vals)
    ctr_scale = 1.0
    if ctr_vals and not ctr_pct:
        try:
            ctr_scale = 100.0 if max(_num(v, dc) for v in ctr_vals) > 1.0 else 1.0
        except GSCFormatError:
            ctr_scale = 1.0
    out = []
    for r in body:
        if key_i >= len(r):
            continue
        key = r[key_i].strip()
        if not key:
            continue
        get = lambda m: r[cols[m]] if m in cols and cols[m] < len(r) else None
        try:
            clicks, imps = _num(get("clicks"), dc), _num(get("impressions"), dc)
            ctr = _num(get("ctr"), dc) / ctr_scale if "ctr" in cols else (clicks / imps if imps else 0.0)
            pos_raw = get("position")
            pos = _num(pos_raw, dc) if pos_raw not in (None, "") else None
        except GSCFormatError as e:
            raise GSCFormatError(f"{path}, row '{key}': {e}")
        out.append({"key": key, "clicks": clicks, "impressions": imps, "ctr": ctr,
                    "position": pos if pos else None})
    return out


def load(path, allow_compare=False):
    """Load a single-period export. Returns (rows, key_column_name). With allow_compare=True,
    a Compare export is accepted and its current (first) period is used."""
    header, body, delim = _read(path)
    periods = _metric_cols(header)
    if not periods:
        raise GSCFormatError(f"{path}: no Clicks/Impressions columns found in {header}")
    if len(periods) > 1:
        if not allow_compare:
            raise GSCFormatError(f"{path}: this export compares two periods; export one period, "
                                 "or give it to gsc_diff.py, which reads Compare exports")
        cur, _, _ = load_compare(path)
        return cur, header[_key_col(header)]
    key_i = _key_col(header)
    return _rows(header, body, key_i, next(iter(periods.values())), path, delim), header[key_i]


def load_compare(path):
    """Load a Compare export. Returns (current_rows, previous_rows, (current_label, previous_label))."""
    header, body, delim = _read(path)
    periods = _metric_cols(header)
    labels = [p for p in periods if p]
    if len(labels) != 2:
        raise GSCFormatError(f"{path}: expected two periods in a Compare export, found {labels or 'one'}")
    key_i = _key_col(header)
    cur = _rows(header, body, key_i, periods[labels[0]], path, delim)
    prev = _rows(header, body, key_i, periods[labels[1]], path, delim)
    prev = [r for r in prev if r["impressions"] > 0]
    cur = [r for r in cur if r["impressions"] > 0]
    return cur, prev, (labels[0], labels[1])


def is_compare(path):
    header, _, _ = _read(path)
    return len([p for p in _metric_cols(header) if p]) == 2


def row_count(path):
    """Number of data rows in a file, before any filtering."""
    return len(_read(path)[1])


def totals(rows):
    clicks = sum(r["clicks"] for r in rows)
    imps = sum(r["impressions"] for r in rows)
    weighted = [(r["position"], r["impressions"]) for r in rows if r["position"]]
    wimps = sum(i for _, i in weighted)
    return {
        "clicks": clicks,
        "impressions": imps,
        "ctr": clicks / imps if imps else 0.0,
        "position": sum(p * i for p, i in weighted) / wimps if wimps else None,
    }


def norm_query(q):
    return re.sub(r"\s+", " ", q.strip().lower())
