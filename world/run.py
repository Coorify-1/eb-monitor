"""EB World Companies: every company and fund listed in the UK, Asia, the UAE, Russia and Australia.

Read by the Market Data page ("All stocks" tabs and the search) and the stock card.
One file per region, rebuilt every day:
  docs/eb-companies-uk.json         London Stock Exchange (main market and AIM) and Aquis
  docs/eb-companies-europe.json     Germany, France, Netherlands, Belgium, Italy, Spain, Switzerland,
                                    Sweden, Denmark, Finland, Norway, Austria, Portugal, Ireland, Poland
                                    (each company on its main exchange only)
  docs/eb-companies-asia.json       Tokyo, Hong Kong, India (NSE, BSE), Shanghai, Shenzhen,
                                    Korea, Taiwan (TWSE, TPEx), Singapore
  docs/eb-companies-uae.json        Abu Dhabi (ADX), Dubai (DFM), Nasdaq Dubai
  docs/eb-companies-russia.json     Moscow Exchange
  docs/eb-companies-australia.json  ASX

Source: the TradingView stock screener (scanner.tradingview.com), one request per market.
Free and without key; it is not an official API, so the previous file is kept when a market
fails or comes back much smaller.

Format (small on purpose):
  {"updated": "...", "region": "uk", "count": N,
   "fields": ["t", "n", "x", "k", "y", "mc", "c", "lg"],
   "data": [["LSE:BA.", "BAE Systems plc", "LSE", "s", "BA.L", 63000000000, "United Kingdom"], ...]}
  t  = screener symbol (exchange:code), used for prices
  n  = name, x = exchange, k = "s" share, "e" fund / ETF, "d" depositary receipt
  y  = Yahoo Finance symbol, used for charts ("" when Yahoo has no data: Russia, ADX)
  mc = market capitalisation in the local currency (0 when unknown), c = country
  lg = logo id: https://s3-symbol-logo.tradingview.com/<lg>.svg ("" when none)

Also docs/eb-meta-us.json, for the US-listed companies of eb-companies.json:
  {"fields": ["t", "tv", "lg", "mc", "sec"], "data": [["AAPL", "NASDAQ:AAPL", "apple", 5.0e12, "Electronic Technology"], ...]}
  t = ticker (dash form, as in eb-companies.json), tv = screener symbol (prices, key figures),
  lg = logo id, mc = market cap in USD, sec = sector

And docs/eb-names-world.json: the 400 largest shares of each country outside the US
  {"fields": ["n", "y", "x", "c", "mc"]}, so an article can name "BYD Company Limited" or "Toyota".
"""
import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.request

SCAN = "https://scanner.tradingview.com/{market}/scan"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; eb-monitor; +https://github.com/Coorify-1/eb-monitor)",
    "Content-Type": "application/json",
    "Origin": "https://www.tradingview.com",
    "Referer": "https://www.tradingview.com/",
}
COLUMNS = ["name", "description", "exchange", "type", "market_cap_basic", "is_primary", "logoid"]

REGIONS = {
    "uk": [("uk", "United Kingdom")],
    "europe": [
        ("germany", "Germany"),
        ("france", "France"),
        ("netherlands", "Netherlands"),
        ("belgium", "Belgium"),
        ("italy", "Italy"),
        ("spain", "Spain"),
        ("switzerland", "Switzerland"),
        ("sweden", "Sweden"),
        ("denmark", "Denmark"),
        ("finland", "Finland"),
        ("norway", "Norway"),
        ("austria", "Austria"),
        ("portugal", "Portugal"),
        ("ireland", "Ireland"),
        ("poland", "Poland"),
    ],
    "asia": [
        ("japan", "Japan"),
        ("hongkong", "Hong Kong"),
        ("india", "India"),
        ("china", "China"),
        ("korea", "Korea"),
        ("taiwan", "Taiwan"),
        ("singapore", "Singapore"),
    ],
    "uae": [("uae", "UAE")],
    "russia": [("russia", "Russia")],
    "australia": [("australia", "Australia")],
}
# Exchanges kept per market, main one first (a company listed twice keeps the first).
# LSIN (London international order book: foreign shares such as NVIDIA) is left out.
EXCHANGES = {
    "uk": ["LSE", "AQUIS"],
    "japan": ["TSE", "NAG", "FSE", "SAPSE"],
    "hongkong": ["HKEX"],
    "india": ["NSE", "BSE"],
    "china": ["SSE", "SZSE", "BJSE"],
    "korea": ["KRX"],
    "taiwan": ["TWSE", "TPEX"],
    "singapore": ["SGX"],
    "uae": ["ADX", "DFM", "NASDAQDUBAI"],
    "russia": ["RUS"],
    "australia": ["ASX"],
}
# Europe: many exchanges also trade foreign shares (Apple in Frankfurt...): keep the main listing only
PRIMARY_ONLY = {m for m, _ in [
    ("germany", 0), ("france", 0), ("netherlands", 0), ("belgium", 0), ("italy", 0), ("spain", 0),
    ("switzerland", 0), ("sweden", 0), ("denmark", 0), ("finland", 0), ("norway", 0), ("austria", 0),
    ("portugal", 0), ("ireland", 0), ("poland", 0),
]}
# Yahoo suffix of each European market (Euronext symbols do not say the country)
EU_SUFFIX = {
    "germany": ".DE", "france": ".PA", "netherlands": ".AS", "belgium": ".BR", "italy": ".MI",
    "spain": ".MC", "switzerland": ".SW", "sweden": ".ST", "denmark": ".CO", "finland": ".HE",
    "norway": ".OL", "austria": ".VI", "portugal": ".LS", "ireland": ".IR", "poland": ".WA",
}
# Exchanges where the European suffix is right (others, e.g. a small German exchange, get no chart)
EU_YAHOO_EX = {"XETR", "FWB", "EURONEXT", "MIL", "BME", "SIX", "OMXSTO", "OMXCOP", "OMXHEX", "OSL", "EURONEXTOSL", "VIE", "GPW"}
EX_LABEL = {
    "LSE": "London",
    "AQUIS": "Aquis",
    "TSE": "Tokyo",
    "NAG": "Nagoya",
    "FSE": "Fukuoka",
    "SAPSE": "Sapporo",
    "HKEX": "Hong Kong",
    "NSE": "NSE India",
    "BSE": "BSE India",
    "SSE": "Shanghai",
    "SZSE": "Shenzhen",
    "BJSE": "Beijing",
    "KRX": "Korea",
    "TWSE": "Taiwan",
    "TPEX": "Taipei Exchange",
    "SGX": "Singapore",
    "ADX": "Abu Dhabi",
    "DFM": "Dubai",
    "NASDAQDUBAI": "Nasdaq Dubai",
    "RUS": "Moscow",
    "ASX": "ASX",
    "XETR": "Xetra",
    "FWB": "Frankfurt",
    "EURONEXT": "Euronext",
    "MIL": "Milan",
    "BME": "Madrid",
    "SIX": "SIX Swiss",
    "OMXSTO": "Stockholm",
    "OMXCOP": "Copenhagen",
    "OMXHEX": "Helsinki",
    "OSL": "Oslo",
    "EURONEXTOSL": "Oslo",
    "VIE": "Vienna",
    "GPW": "Warsaw",
}
KIND = {"stock": "s", "fund": "e", "dr": "d"}


def yahoo_symbol(exchange, code):
    """Yahoo Finance symbol for the charts ('' when Yahoo has no current data)."""
    c = str(code or "").strip()
    if not c:
        return ""
    if exchange == "LSE":
        return c.rstrip(".").replace(".", "-") + ".L"  # BA. -> BA.L, BT.A -> BT-A.L
    if exchange == "TSE":
        return c + ".T"
    if exchange == "HKEX":
        return c.zfill(4) + ".HK" if c.isdigit() else c + ".HK"
    if exchange == "NSE":
        return c + ".NS"
    if exchange == "BSE":
        return c + ".BO"
    if exchange == "SSE":
        return c + ".SS"
    if exchange == "SZSE":
        return c + ".SZ"
    if exchange == "KRX":
        return c + ".KS"  # KOSDAQ shares are .KQ: the World Worker tries both
    if exchange == "TWSE":
        return c + ".TW"
    if exchange == "TPEX":
        return c + ".TWO"
    if exchange == "SGX":
        return c + ".SI"
    if exchange == "DFM":
        return c + ".AE"
    if exchange == "ASX":
        return c + ".AX"
    return ""  # Russia (Yahoo stopped in 2022), ADX, Nasdaq Dubai, Aquis, small Japanese exchanges


def logo(d):
    return str(d[6]) if len(d) > 6 and d[6] else ""


def norm(s):
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in str(s or "")).split())


# Markets too big for one answer (Germany lists every foreign share on ten exchanges):
# only their home exchanges are asked for
SCAN_FILTER = {"germany": ["XETR", "FWB"]}


def scan(market, tries=3):
    q = {"columns": COLUMNS, "range": [0, 40000]}
    if market in SCAN_FILTER:
        q["filter"] = [{"left": "exchange", "operation": "in_range", "right": SCAN_FILTER[market]}]
    body = json.dumps(q).encode()
    for i in range(tries):
        try:
            req = urllib.request.Request(SCAN.format(market=market), data=body, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read()).get("data") or []
        except Exception as e:  # network or screener error: try again, then give up for this market
            print(f"  {market}: attempt {i + 1} failed: {e}", file=sys.stderr)
            time.sleep(5 * (i + 1))
    return None


def eu_yahoo(market, exchange, code):
    if exchange not in EU_YAHOO_EX or not code:
        return ""
    c = str(code).strip()
    if market == "sweden" or market == "denmark" or market == "finland":
        c = c.replace("_", "-").replace(".", "-")  # VOLV_B -> VOLV-B.ST
    return c + EU_SUFFIX[market]


def rows_for(market, country, data):
    """Keep the main exchanges, one line per company (main exchange first)."""
    if market in PRIMARY_ONLY:
        # the screener marks one line per company as primary; its other share classes
        # (Volvo B, BMW preferred…) have exactly the same market capitalisation
        caps = {r["d"][4] for r in data if len(r.get("d") or []) >= 6 and r["d"][5] and r["d"][4]}
        out, seen = [], set()
        # the primary line first (XETR:BMW before FWB:BMW), then the other classes
        for r in sorted(data, key=lambda r: not ((r.get("d") or [0] * 6)[5:6] or [False])[0]):
            d = r.get("d") or []
            if len(d) < 6 or d[3] not in KIND:
                continue
            if not d[5] and not (d[4] and d[4] in caps):
                continue
            code, name, ex, typ, mc = d[:5]
            name = str(name or code).strip()
            if (norm(name), KIND[typ]) in seen:
                continue
            seen.add((norm(name), KIND[typ]))
            out.append([r["s"], name, EX_LABEL.get(ex, ex), KIND[typ], eu_yahoo(market, ex, code),
                        int(mc) if isinstance(mc, (int, float)) and mc > 0 else 0, country, logo(d)])
        return out
    order = EXCHANGES[market]
    keep = [r for r in data if r.get("d") and r["d"][2] in order and r["d"][3] in KIND]
    keep.sort(key=lambda r: order.index(r["d"][2]))
    seen = set()
    out = []
    for r in keep:
        code, name, ex, typ, mc = r["d"][:5]
        name = str(name or code).strip()
        k = (norm(name), KIND[typ]) if ex != order[0] else None
        if k and k in seen:  # same company already listed on the main exchange
            continue
        seen.add((norm(name), KIND[typ]))
        out.append([r["s"], name, EX_LABEL.get(ex, ex), KIND[typ], yahoo_symbol(ex, code),
                    int(mc) if isinstance(mc, (int, float)) and mc > 0 else 0, country, logo(r["d"])])
    return out


def build(region, scan_fn=scan):
    rows, failed, seen = [], [], set()
    for market, country in REGIONS[region]:
        data = scan_fn(market)
        if data is None:
            failed.append(market)
            continue
        part = [r for r in rows_for(market, country, data) if r[0] not in seen]  # Euronext: one country only
        seen.update(r[0] for r in part)
        print(f"  {market}: {len(part)} rows")
        rows += part
    rows.sort(key=lambda r: (r[6], r[1].lower()))
    return rows, failed


NAMES_PER_COUNTRY = 300


def names_index(regions):
    """The largest shares of each country, one line per company: [name, yahoo, exchange, country, market cap]."""
    out = []
    for region, rows in regions.items():
        by_c = {}
        for r in rows:
            if r[3] != "s" or not r[5] or not r[4]:
                continue
            # London international order book (0R1O = Amazon in London): not a company of that country
            if r[0].startswith("LSE:0"):
                continue
            by_c.setdefault(r[6], []).append(r)
        for c, lst in by_c.items():
            lst.sort(key=lambda r: -r[5])
            seen = set()
            for r in lst:
                key = norm(r[1].replace("Class A", "").replace("Class B", "").replace("Class H", ""))
                if key in seen:
                    continue
                seen.add(key)
                out.append([r[1], r[4], r[2], r[6], r[5]])
                if len(seen) >= NAMES_PER_COUNTRY:
                    break
    out.sort(key=lambda r: r[0].lower())
    return out


def write_names(out_dir):
    regions = {}
    for region in REGIONS:
        path = os.path.join(out_dir, f"eb-companies-{region}.json")
        if os.path.exists(path):
            try:
                regions[region] = json.load(open(path, encoding="utf-8"))["data"]
            except Exception:
                pass
    rows = names_index(regions)
    if not rows:
        return
    path = os.path.join(out_dir, "eb-names-world.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "about": f"Largest {NAMES_PER_COUNTRY} shares of each country outside the US, to find a company by name",
                   "count": len(rows), "fields": ["n", "y", "x", "c", "mc"], "data": rows},
                  f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {path}: {len(rows)}")


def build_us_meta(scan_fn=None):
    """Screener symbol, logo, market cap and sector of every US-listed share and fund."""
    data = (scan_fn or (lambda m: scan_columns(m, ["name", "exchange", "type", "logoid", "market_cap_basic", "sector"])))("america")
    if data is None:
        return None
    out, seen = [], set()
    for r in data:
        d = r.get("d") or []
        if len(d) < 6 or d[2] not in KIND:
            continue
        t = str(d[0]).replace(".", "-").replace("/", "-").upper()
        if t in seen:
            continue
        seen.add(t)
        mc = d[4]
        out.append([t, r["s"], d[3] or "", int(mc) if isinstance(mc, (int, float)) and mc > 0 else 0, d[5] or ""])
    return out


def scan_columns(market, columns, tries=3):
    body = json.dumps({"columns": columns, "range": [0, 40000]}).encode()
    for i in range(tries):
        try:
            req = urllib.request.Request(SCAN.format(market=market), data=body, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read()).get("data") or []
        except Exception as e:
            print(f"  {market}: attempt {i + 1} failed: {e}", file=sys.stderr)
            time.sleep(5 * (i + 1))
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="docs")
    ap.add_argument("--regions", default=",".join(REGIONS))
    a = ap.parse_args(argv)
    bad = 0
    for region in a.regions.split(","):
        path = os.path.join(a.out_dir, f"eb-companies-{region}.json")
        print(region)
        rows, failed = build(region)
        old = None
        if os.path.exists(path):
            try:
                old = json.load(open(path, encoding="utf-8"))
            except Exception:
                old = None
        # a market that failed, or a list much smaller than yesterday: keep yesterday's file
        if failed or not rows or (old and rows and len(rows) < 0.8 * old.get("count", 0)):
            print(f"  kept the previous file (failed: {failed}, rows: {len(rows)})", file=sys.stderr)
            bad += 1
            continue
        out = {
            "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "region": region,
            "source": "TradingView stock screener",
            "count": len(rows),
            "fields": ["t", "n", "x", "k", "y", "mc", "c", "lg"],
            "data": rows,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        print(f"  wrote {path}: {len(rows)}")
    # Name index of the largest companies outside the US, small enough for an article page
    write_names(a.out_dir)

    # US: logos, market cap and sector of the US-listed companies
    path = os.path.join(a.out_dir, "eb-meta-us.json")
    rows = build_us_meta()
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None
    if rows and not (old and len(rows) < 0.8 * old.get("count", 0)):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "source": "TradingView stock screener", "count": len(rows),
                       "fields": ["t", "tv", "lg", "mc", "sec"], "data": rows}, f, ensure_ascii=False, separators=(",", ":"))
        print(f"wrote {path}: {len(rows)}")
    else:
        print("kept the previous US meta file", file=sys.stderr)
    return 0 if bad < len(a.regions.split(",")) else 1


if __name__ == "__main__":
    sys.exit(main())
