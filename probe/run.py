"""Probe: which free sources give the full list of listed companies per market."""
import json, sys, urllib.request, io

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
      "Accept": "*/*"}

def get(url, data=None, headers=None, n=400):
    h = dict(UA); h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            b = r.read()
            print(f"OK {r.status} {len(b)} bytes {r.headers.get('content-type')} <- {url}")
            return b
    except Exception as e:
        print(f"FAIL {url}: {e}")
        return None

def tv(market):
    body = json.dumps({"columns": ["name", "description", "exchange", "close", "change", "currency", "market_cap_basic", "type"],
                       "filter": [{"left": "type", "operation": "in_range", "right": ["stock", "dr", "fund"]}],
                       "range": [0, 5], "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"}}).encode()
    b = get(f"https://scanner.tradingview.com/{market}/scan", data=body, headers={"Content-Type": "application/json", "Origin": "https://www.tradingview.com", "Referer": "https://www.tradingview.com/"})
    if b:
        j = json.loads(b)
        print("   total:", j.get("totalCount"), "sample:", json.dumps(j.get("data", [])[:2])[:400])

for m in ["uk", "japan", "hongkong", "india", "china", "korea", "taiwan", "singapore", "uae", "russia", "australia", "ksa"]:
    print("== TV", m); tv(m)

print("== MOEX ISS")
b = get("https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/securities.json?iss.meta=off&securities.columns=SECID,SHORTNAME,SECNAME&marketdata.columns=SECID,LAST,LASTTOPREVPRICE")
if b:
    j = json.loads(b); print("   rows:", len(j["securities"]["data"]), j["securities"]["data"][:2], j["marketdata"]["data"][:2])

print("== official lists")
for u in [
    "https://www.jpx.co.jp/english/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_e.xls",
    "https://www.jpx.co.jp/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_j.xls",
    "https://www.hkex.com.hk/eng/services/trading/securities/securitieslists/ListOfSecurities.xlsx",
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://asx.api.markitdigital.com/asx-research/1.0/companies/directory/file?access_token=83ff96335c2d45a094df02a206a39ff4",
    "https://www.asx.com.au/asx/research/ASXListedCompanies.csv",
    "https://api.dfm.ae/web/widgets/v1/data",
    "https://www.londonstockexchange.com/reports?tab=instruments",
]:
    b = get(u)
    if b: print("   head:", b[:200])

print("== Yahoo chart from runner (sanity)")
for s in ["RHM.DE", "BA.L", "7203.T", "EMAAR.AE", "EMAAR.DU", "ALDAR.AD", "SBER.ME", "BHP.AX", "0700.HK", "RELIANCE.NS", "005930.KS", "2330.TW", "600519.SS"]:
    b = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s}?range=5d&interval=1d")
    if b:
        try:
            m = json.loads(b)["chart"]["result"][0]["meta"]; print("   ", s, m.get("regularMarketPrice"), m.get("currency"), m.get("exchangeName"))
        except Exception as e:
            print("   ", s, "no data", b[:120])
