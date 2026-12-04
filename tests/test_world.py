from world.run import build, build_us_meta, rows_for, yahoo_symbol


def test_yahoo_symbols():
    assert yahoo_symbol("LSE", "BA.") == "BA.L"
    assert yahoo_symbol("LSE", "BT.A") == "BT-A.L"
    assert yahoo_symbol("HKEX", "700") == "0700.HK"
    assert yahoo_symbol("TPEX", "6488") == "6488.TWO"
    assert yahoo_symbol("RUS", "SBER") == ""
    assert yahoo_symbol("ADX", "IHC") == ""
    assert yahoo_symbol("DFM", "EMAAR") == "EMAAR.AE"


def test_main_exchange_first_and_no_duplicates():
    data = [
        {"s": "BSE:RELIANCE", "d": ["RELIANCE", "Reliance Industries Limited", "BSE", "stock", 18e12]},
        {"s": "NSE:RELIANCE", "d": ["RELIANCE", "Reliance Industries Limited", "NSE", "stock", 18e12]},
        {"s": "BSE:SMALLCO", "d": ["SMALLCO", "Small Co Ltd", "BSE", "stock", None]},
        {"s": "NSE:X", "d": ["X", "Some bond", "NSE", "bond", 1]},
    ]
    rows = rows_for("india", "India", data)
    assert [r[0] for r in rows] == ["NSE:RELIANCE", "BSE:SMALLCO"]
    assert rows[0][4] == "RELIANCE.NS" and rows[1][5] == 0


def test_build_reports_failed_market():
    def fake(m):
        return None if m == "korea" else [{"s": "TSE:7203", "d": ["7203", "Toyota", "TSE", "stock", 1]}]
    rows, failed = build("asia", fake)
    assert failed == ["korea"] and rows
    rows, failed = build("uk", lambda m: [{"s": "LSIN:0R1I", "d": ["0R1I", "NVIDIA", "LSIN", "stock", 1]}])
    assert rows == [] and failed == []


def test_europe_main_listing_only():
    data = [
        {"s": "XETR:BMW", "d": ["BMW", "Bayerische Motoren Werke AG", "XETR", "stock", 5e10, True]},
        {"s": "FWB:APC", "d": ["APC", "Apple Inc.", "FWB", "stock", 3e12, False]},
        {"s": "XETR:P911", "d": ["P911", "Dr. Ing. h.c. F. Porsche AG", "XETR", "stock", 4e10, True]},
        {"s": "XETR:BMW3", "d": ["BMW3", "Bayerische Motoren Werke AG Pref", "XETR", "stock", 5e10, False]},
    ]
    rows = rows_for("germany", "Germany", data)
    assert [r[0] for r in rows] == ["XETR:BMW", "XETR:P911", "XETR:BMW3"]
    assert rows[0][4] == "BMW.DE" and rows[0][2] == "Xetra"
    assert rows_for("sweden", "Sweden", [{"s": "OMXSTO:VOLV_B", "d": ["VOLV_B", "Volvo B", "OMXSTO", "stock", 1, True]}])[0][4] == "VOLV-B.ST"


def test_primary_line_wins():
    data = [
        {"s": "FWB:BMW", "d": ["BMW", "Bayerische Motoren Werke AG", "FWB", "stock", 5e10, False]},
        {"s": "XETR:BMW", "d": ["BMW", "Bayerische Motoren Werke AG", "XETR", "stock", 5e10, True]},
    ]
    assert [r[0] for r in rows_for("germany", "Germany", data)] == ["XETR:BMW"]


def test_logo_and_us_meta():
    rows = rows_for("japan", "Japan", [{"s": "TSE:7203", "d": ["7203", "Toyota", "TSE", "stock", 1, True, "toyota"]}])
    assert rows[0][7] == "toyota"
    meta = build_us_meta(lambda m: [
        {"s": "NYSE:BRK.B", "d": ["BRK.B", "NYSE", "stock", "berkshire-hathaway", 1e12, "Finance"]},
        {"s": "NASDAQ:AAPL", "d": ["AAPL", "NASDAQ", "stock", "apple", 5e12, "Electronic Technology"]},
        {"s": "NASDAQ:X1", "d": ["X1", "NASDAQ", "bond", "", 0, ""]},
    ])
    assert meta == [["BRK-B", "NYSE:BRK.B", "berkshire-hathaway", 1000000000000, "Finance"],
                    ["AAPL", "NASDAQ:AAPL", "apple", 5000000000000, "Electronic Technology"]]


def test_names_index_keeps_largest_shares():
    from world.run import names_index
    rows = {"asia": [
        ["HKEX:1211", "BYD Company Limited", "Hong Kong", "s", "1211.HK", 900, "Hong Kong", "byd"],
        ["HKEX:9", "Tiny", "Hong Kong", "s", "0009.HK", 0, "Hong Kong", ""],
        ["HKEX:2800", "Tracker Fund", "Hong Kong", "e", "2800.HK", 500, "Hong Kong", ""],
    ]}
    assert names_index(rows) == [["BYD Company Limited", "1211.HK", "Hong Kong", "Hong Kong", 900]]
