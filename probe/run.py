import json, urllib.request
H = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json", "Origin": "https://www.tradingview.com", "Referer": "https://www.tradingview.com/"}
def scan(m, body):
    req = urllib.request.Request(f"https://scanner.tradingview.com/{m}/scan", data=json.dumps(body).encode(), headers=H)
    try:
        with urllib.request.urlopen(req, timeout=90) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e: return {"err": e.code, "body": e.read()[:300].decode()}
cols = ["open", "high", "low", "close", "change", "change_abs", "currency", "description", "market_cap_basic", "price_earnings_ttm",
        "dividend_yield_recent", "price_52_week_high", "price_52_week_low", "sector", "industry", "logoid", "country", "exchange", "volume"]
j = scan("global", {"symbols": {"tickers": ["XETR:BMW", "NASDAQ:AAPL", "OMXSTO:SAAB_B", "RUS:SBER"]}, "columns": cols})
print("COLS", json.dumps(j)[:1500])
for c in ["dividends_yield_current", "High.All", "price_52_week_high", "earnings_per_share_diluted_ttm", "total_revenue_ttm", "market"]:
    j = scan("global", {"symbols": {"tickers": ["XETR:BMW"]}, "columns": [c]}); print("COL", c, json.dumps(j)[:200])
j = scan("global", {"columns": ["description", "close", "change", "currency", "logoid", "exchange"], "filter": [{"left": "industry", "operation": "equal", "right": "Motor Vehicles"}, {"left": "is_primary", "operation": "equal", "right": True}], "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"}, "range": [0, 6]})
print("SIM", json.dumps(j)[:900])
j = scan("america", {"columns": ["name", "exchange", "type", "logoid", "market_cap_basic", "sector"], "range": [0, 3]})
print("US", j.get("totalCount"), json.dumps(j)[:600])
j = scan("america", {"columns": ["name", "exchange", "type", "logoid", "market_cap_basic", "sector"], "filter": [{"left": "exchange", "operation": "in_range", "right": ["NASDAQ", "NYSE", "AMEX", "CBOE", "OTC"]}], "range": [0, 1]})
print("US filtered", j.get("totalCount"))
for u in ["https://s3-symbol-logo.tradingview.com/bmw.svg"]:
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r: print("LOGO", r.status, r.headers.get("content-type"), r.headers.get("access-control-allow-origin"))
    except Exception as e: print("LOGO FAIL", e)
with urllib.request.urlopen(urllib.request.Request("https://query1.finance.yahoo.com/v8/finance/chart/BMW.DE?range=1d&interval=5m", headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
    m = json.loads(r.read())["chart"]["result"][0]["meta"]; print("YH META", {k: m.get(k) for k in ["regularMarketPrice", "chartPreviousClose", "previousClose", "regularMarketDayHigh", "regularMarketDayLow", "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "longName", "currentTradingPeriod"]})
