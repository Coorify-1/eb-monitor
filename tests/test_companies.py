from companies.run import build, clean_name, ticker_key

SEC = {
    "fields": ["cik", "name", "ticker", "exchange"],
    "data": [
        [2000001, "Anthropic, PBC", "ANT", "Nasdaq"],
        [320193, "Apple Inc.", "AAPL", "Nasdaq"],
        [1067983, "BERKSHIRE HATHAWAY INC", "BRK-B", "NYSE"],
        [1045810, "NVIDIA CORP", "NVDA", "Nasdaq"],
        [999999, "Some Small Co", "SSCO", "OTC"],
    ],
}
NASDAQ = """Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares
AAPL|Apple Inc. - Common Stock|Q|N|N|100|N|N
ANT|Anthropic, PBC - Class A Common Stock|Q|N|N|100|N|N
QQQ|Invesco QQQ Trust, Series 1|G|N|N|100|Y|N
RKLB|Rocket Lab Corporation - Common Stock|Q|N|N|100|N|N
ABCDW|ABCD Acquisition Corp - Warrants|S|N|N|100|N|N
ZXZZT|NASDAQ TEST STOCK|G|Y|N|100|N|N
File Creation Time: 1204202608:00|||||||"""
OTHER = """ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol
BRK.B|Berkshire Hathaway Inc. Class B Common Stock|N|BRK.B|N|100|N|BRK.B
XOM|Exxon Mobil Corporation Common Stock|N|XOM|N|100|N|XOM
SPY|SPDR S&P 500 ETF Trust|P|SPY|Y|100|N|SPY
JPM$C|JPMorgan Chase & Co. Depositary Shares, each representing a 1/400th interest|N|JPMpC|N|100|N|JPM-C
File Creation Time: 1204202608:00|||||||"""


def rows():
    out = build(SEC, NASDAQ, OTHER)
    return {r[0]: r for r in out["data"]}, out


def test_every_source_merged():
    r, out = rows()
    assert out["fields"] == ["t", "n", "x", "k"]
    assert r["ANT"] == ["ANT", "Anthropic, PBC", "Nasdaq", "s"]
    assert r["AAPL"][1] == "Apple Inc."
    assert r["RKLB"][1] == "Rocket Lab Corporation"
    assert r["XOM"] == ["XOM", "Exxon Mobil Corporation", "NYSE", "s"]
    assert r["SPY"][2:] == ["NYSE Arca", "e"]
    assert r["QQQ"][3] == "e"
    assert r["SSCO"][2] == "OTC"  # only in the SEC list


def test_skipped_and_names():
    r, _ = rows()
    assert "ABCDW" not in r and "ZXZZT" not in r and "JPM-C" not in r
    assert "BRK-B" in r and r["BRK-B"][1] == "Berkshire Hathaway Inc."
    assert clean_name("NVIDIA CORP") == "Nvidia Corp"
    assert ticker_key("brk.b") == "BRK-B"
