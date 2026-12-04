import json, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
def post(url, body):
    h = dict(UA); h.update({"Content-Type": "application/json", "Origin": "https://www.tradingview.com", "Referer": "https://www.tradingview.com/"})
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h)
    with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())
def get(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=40) as r: return r.status, r.read()
    except Exception as e: return str(e), b""
# 1. symbols query across markets
for ep in ["global", "uk"]:
    try:
        j = post(f"https://scanner.tradingview.com/{ep}/scan", {"symbols": {"tickers": ["LSE:BA.", "TSE:7203", "RUS:SBER", "ADX:IHC", "DFM:EMAAR", "ASX:BHP", "HKEX:700"]}, "columns": ["close", "change", "currency", "description", "update_mode"]})
        print("SYMBOLS", ep, json.dumps(j)[:900])
    except Exception as e: print("SYMBOLS FAIL", ep, e)
# 2. full pull: count and exchanges per market
for m in ["uk", "japan", "hongkong", "india", "china", "korea", "taiwan", "singapore", "uae", "russia", "australia"]:
    try:
        j = post(f"https://scanner.tradingview.com/{m}/scan", {"columns": ["name", "description", "exchange", "type", "subtype", "market_cap_basic", "currency", "is_primary"], "range": [0, 30000]})
        from collections import Counter
        rows = j.get("data", [])
        ex = Counter((r["d"][2], r["d"][3]) for r in rows)
        prim = sum(1 for r in rows if r["d"][7])
        print("FULL", m, j.get("totalCount"), len(rows), "primary", prim, ex.most_common(12))
        print("   eg", [r["s"] for r in rows[:3]], [r["d"][:4] for r in rows if r["d"][3] == "fund"][:2])
    except Exception as e: print("FULL FAIL", m, e)
# 3. Yahoo symbols for UAE / Russia
for s in ["IHC.AD", "ALDAR.AE", "ADNOCGAS.AE", "EMAAR.AE", "SBER.ME", "GAZP.ME", "BA.L", "BT-A.L"]:
    st, b = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s}?range=5d&interval=1d")
    try:
        m = json.loads(b)["chart"]["result"][0]["meta"]; print("YH", s, m.get("regularMarketPrice"), m.get("currency"), m.get("exchangeName"), m.get("regularMarketTime"))
    except Exception: print("YH", s, st)
# 4. TV symbol search
st, b = get("https://symbol-search.tradingview.com/symbol_search/v3/?text=rheinmetall&hl=0&exchange=&lang=en&search_type=stocks&domain=production")
print("SEARCH", st, b[:300])
