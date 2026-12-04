"""EB Companies: every company and fund listed in the United States, by name and ticker.

Read by the EB Article Markets component on the website, so an article can name any
listed company ("Anthropic", "Palantir", "NASDAQ: RKLB") without filling a list by hand.

Sources, both official and free:
- SEC EDGAR company_tickers_exchange.json: every company that files with the SEC and has a
  ticker (Nasdaq, NYSE, Cboe and OTC), new listings included.
- Nasdaq Trader symbol directories (nasdaqlisted.txt, otherlisted.txt): every security listed on
  Nasdaq, NYSE, NYSE American, NYSE Arca, Cboe and IEX, ETFs and foreign shares included.

Output (docs/eb-companies.json), kept small on purpose:
  {"updated": "...", "count": N, "fields": ["t", "n", "x", "k"], "data": [["ANT", "Anthropic", "Nasdaq", "s"], ...]}
  t = ticker (class shares with a dash: BRK-B), n = name, x = exchange, k = "s" share, "e" ETF / fund
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

from engine.sources import get

SEC_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
NASDAQ_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
OTHER_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"

OTHER_EXCHANGES = {"A": "NYSE American", "N": "NYSE", "P": "NYSE Arca", "Z": "Cboe", "V": "IEX"}
SEC_EXCHANGES = {"nasdaq": "Nasdaq", "nyse": "NYSE", "cboe": "Cboe", "otc": "OTC"}

# Not companies: warrants, rights, units, notes, preferred shares
SKIP_NAME = re.compile(
    r"\b(warrants?|rights?|units?|notes? due|debentures?|preferred|depositary shares,? each representing|"
    r"subordinated|% (fixed|senior|series)|test (issue|stock))\b",
    re.I,
)
# Words that only describe the share, removed from the name
SHARE_TAIL = re.compile(
    r"\s*[-–,]?\s*(class [a-z]\s+)?(common stock|common shares|ordinary shares|class [a-z] ordinary shares|"
    r"american depositary shares?|american depositary receipts?|ads|adr|shares of beneficial interest|"
    r"common units|subordinate voting shares|voting shares|class [a-z] shares?|new)\b.*$",
    re.I,
)


def ticker_key(t):
    """BRK.B, BRK/B and BRK-B are the same share: keep the dash form."""
    return re.sub(r"[./]", "-", str(t or "").strip().upper())


def clean_name(name):
    n = str(name or "").strip()
    if " - " in n:
        n = n.split(" - ")[0]
    n = SHARE_TAIL.sub("", n).strip(" ,-")
    if n.isupper() and len(n) > 4:  # SEC names are sometimes in capitals: "NVIDIA CORP"
        n = " ".join(w if len(w) <= 3 and w.isalpha() and w not in ("INC", "CO", "THE") else w.capitalize() for w in n.split())
    return re.sub(r"\s+", " ", n)


def parse_pipe(text):
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("File Creation Time")]
    if not lines:
        return []
    head = lines[0].split("|")
    return [dict(zip(head, l.split("|"))) for l in lines[1:]]


def from_nasdaq(text):
    out = {}
    for r in parse_pipe(text):
        if r.get("Test Issue") == "Y":
            continue
        name = r.get("Security Name", "")
        if SKIP_NAME.search(name):
            continue
        t = ticker_key(r.get("Symbol"))
        if not t or "$" in t:
            continue
        out[t] = {"t": t, "n": clean_name(name), "x": "Nasdaq", "k": "e" if r.get("ETF") == "Y" else "s"}
    return out


def from_other(text):
    out = {}
    for r in parse_pipe(text):
        if r.get("Test Issue") == "Y":
            continue
        name = r.get("Security Name", "")
        if SKIP_NAME.search(name):
            continue
        t = ticker_key(r.get("ACT Symbol") or r.get("NASDAQ Symbol"))
        if not t or "$" in t:
            continue
        out[t] = {
            "t": t,
            "n": clean_name(name),
            "x": OTHER_EXCHANGES.get(r.get("Exchange", ""), ""),
            "k": "e" if r.get("ETF") == "Y" else "s",
        }
    return out


def from_sec(j):
    out = {}
    fields = j.get("fields") or []
    for row in j.get("data") or []:
        r = dict(zip(fields, row))
        t = ticker_key(r.get("ticker"))
        if not t or not r.get("name"):
            continue
        out[t] = {
            "t": t,
            "n": clean_name(r["name"]),
            "x": SEC_EXCHANGES.get(str(r.get("exchange") or "").lower(), ""),
            "k": "s",
        }
    return out


def merge(sec, nasdaq, other):
    """Exchange lists first (cleaner names, ETFs); the SEC list adds OTC shares and anything missing."""
    rows = {}
    for src in (sec, other, nasdaq):  # later sources win
        for t, r in src.items():
            old = rows.get(t)
            if old:
                r = {**old, **{k: v for k, v in r.items() if v}}
            rows[t] = r
    # keep the SEC company name when the exchange gave an empty one
    for t, r in rows.items():
        if not r.get("n") and t in sec:
            r["n"] = sec[t]["n"]
    return sorted((r for r in rows.values() if r.get("n")), key=lambda r: r["t"])


def build(sec_json, nasdaq_text, other_text):
    rows = merge(from_sec(sec_json or {}), from_nasdaq(nasdaq_text or ""), from_other(other_text or ""))
    return {
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "SEC EDGAR company tickers; Nasdaq Trader symbol directories",
        "count": len(rows),
        "fields": ["t", "n", "x", "k"],
        "data": [[r["t"], r["n"], r.get("x", ""), r.get("k", "s")] for r in rows],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/eb-companies.json")
    a = ap.parse_args()

    def fetch(url, kind):
        try:
            r = get(url, timeout=120)
            return r.json() if kind == "json" else r.text
        except Exception as e:  # one source down: publish with the others
            print(f"Could not read {url}: {e}", file=sys.stderr)
            return None

    sec = fetch(SEC_URL, "json")
    nas = fetch(NASDAQ_URL, "text")
    oth = fetch(OTHER_URL, "text")
    if not (sec or nas or oth):
        sys.exit("No source could be read: nothing published.")
    out = build(sec, nas, oth)

    # Never replace a good file with a much smaller one (a source was down)
    if os.path.exists(a.out):
        try:
            old = json.load(open(a.out)).get("count", 0)
            if out["count"] < old * 0.8:
                sys.exit(f"Only {out['count']} companies against {old} before: kept the old file.")
        except (ValueError, OSError):
            pass
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{out['count']} companies and funds written to {a.out}")


if __name__ == "__main__":
    main()
