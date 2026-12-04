from world.run import build, rows_for, yahoo_symbol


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
