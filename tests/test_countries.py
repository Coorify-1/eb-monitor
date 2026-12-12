"""Country risk method on simulated data (no downloads)."""
import datetime as dt

from countries import measure as M
from countries import run as R
from countries import sources as S

TODAY = dt.date(2026, 12, 14)


def test_scale_and_clip():
    assert M.scale(2.5, "wgi") == 0
    assert M.scale(-2.5, "wgi") == 100
    assert M.scale(-9, "wgi") == 100
    assert M.scale(None, "wgi") is None
    assert abs(M.scale(0, "wgi") - 50) < 1e-9


def test_ofac_parser():
    text = (
        '36,"AEROCARIBBEAN AIRLINES","-0- ","CUBA","-0- "\n'
        '173,"ANGLO-CARIBBEAN CO., LTD.","-0- ","CUBA] [IRAN","-0- "\n'
        '200,"X","individual","SDGT] [IFSR","-0- "\n'
        '201,"Y","individual","RUSSIA-EO14024","-0- "\n'
        '202,"Z","individual","SDNTK","-0- "\n'
    )
    c = S.ofac_counts(text)
    assert c == {"CU": 2, "IR": 2, "RU": 1}


def test_eu_parser():
    text = (
        "Entity_LogicalId;Entity_Regulation_Programme;NameAlias_WholeName\n"
        "1;IRN;A\n1;IRN;A bis\n2;RUS;B\n3;UKR;C\n4;TERR;D\n"
    )
    assert S.eu_counts(text) == {"IR": 1, "RU": 2}


def test_un_parser():
    text = (
        "<CONSOLIDATED_LIST><INDIVIDUALS>"
        "<INDIVIDUAL><REFERENCE_NUMBER>KPi.001</REFERENCE_NUMBER><UN_LIST_TYPE>DPRK</UN_LIST_TYPE></INDIVIDUAL>"
        "<INDIVIDUAL><REFERENCE_NUMBER>QDi.001</REFERENCE_NUMBER><UN_LIST_TYPE>Al-Qaida</UN_LIST_TYPE></INDIVIDUAL>"
        "</INDIVIDUALS><ENTITIES>"
        "<ENTITY><REFERENCE_NUMBER>LYe.001</REFERENCE_NUMBER><UN_LIST_TYPE>Libya</UN_LIST_TYPE></ENTITY>"
        "</ENTITIES></CONSOLIDATED_LIST>"
    )
    assert S.un_counts(text) == {"KP": 1, "LY": 1}


def test_uk_parser():
    text = (
        "Report Date: 12-Dec-2026\n"
        "Last Updated,Unique ID,Regime Name,Name 6\n"
        "x,RUS0001,Russia,A\nx,RUS0001,Russia,A alias\nx,IRN0001,Iran (Nuclear),B\n"
        "x,CTE0001,Counter-Terrorism (International),C\nx,MLI0001,Mali,D\n"
    )
    c = S.uk_counts(text)
    assert c["RU"] == 1 and c["IR"] == 1 and c["ML"] == 1
    assert len(c) == 3


def _cache():
    d = {}
    good, bad = "DK", "YE"
    for k in ("pv", "va", "ge", "rq", "rl", "cc"):
        d[k] = {good: [1.8, 2024], bad: [-2.4, 2024], "FR": [0.4, 2024]}
    d["pop"] = {good: [5.9e6, 2025], bad: [3.4e7, 2025], "FR": [6.8e7, 2025]}
    d["battle"] = {bad: [3000, 2024], "FR": [5, 1962]}  # old record must count as none
    d["homicide"] = {good: [1.0, 2023], bad: [6.0, 2018], "FR": [1.1, 2023]}
    d["debt"] = {good: [30, 2026], bad: [70, 2026], "FR": [116, 2026]}
    d["infl"] = {good: [2, 2026], bad: [25, 2026], "FR": [1.5, 2026]}
    d["growth"] = {good: [2, 2026], bad: [-1, 2026], "FR": [0.8, 2026]}
    d["ca"] = {good: [10, 2026], bad: [-15, 2026], "FR": [-0.5, 2026]}
    d["fuel_imp"] = {good: [8, 2024], bad: [30, 2024], "FR": [12, 2024]}
    d["elec"] = {good: [100, 2023], bad: [75, 2023], "FR": [100, 2023]}
    sanc = {"US": {"YE": 40, "IR": 900}, "EU": {"IR": 300}, "UN": {"YE": 10}, "UK": {"IR": 400}}
    return {"data": d, "sanctions": sanc}


def test_build_orders_risk_and_keeps_prev():
    regimes = {"regimes": {"IR": {"US": "comprehensive"}}}
    state = {}
    c = R.build(_cache(), regimes, TODAY, {"DK": 20}, state)
    assert set(c) == {"DK", "YE", "FR"}  # IR has sanctions only: not enough pillars
    assert c["DK"]["score"] < c["FR"]["score"] < c["YE"]["score"]
    assert c["DK"]["prev"] == 20 and "prev" not in c["YE"]
    assert len(c["DK"]["pillars"]) == 6
    assert all(0 <= p <= 100 for p in c["YE"]["pillars"] if p is not None)
    ye = c["YE"]["sanctions"]
    assert ye["status"] == "targeted" and ye["regimes"]["US"] == {"s": "targeted", "n": 40}
    assert c["DK"]["sanctions"]["status"] == "none"
    # France's 1962 battle deaths are too old: security comes from homicides and stability only
    assert c["FR"]["pillars"][1] < 30


def test_sanctions_change_is_dated():
    regimes = {"regimes": {}}
    state = {}
    R.build(_cache(), regimes, TODAY, {}, state)
    assert state["YE"]["since"] is None  # first sight: no change recorded
    cache0 = _cache()
    cache0["sanctions"]["UK"]["YE"] = 3
    R.build(cache0, regimes, TODAY, {}, state)  # same-day re-run: not a change
    assert state["YE"]["since"] is None
    cache = _cache()
    cache["sanctions"]["EU"]["YE"] = 5
    c = R.build(cache, regimes, TODAY + dt.timedelta(days=7), {}, state)
    assert c["YE"]["sanctions"]["last"] == "status changed 2026-12-21"


def test_comprehensive_beats_targeted():
    st_c = M.sanctions_status({"US": {"CU": 300}}, {"CU": {"US": "comprehensive"}}, "CU")
    st_t = M.sanctions_status({"US": {"ML": 30}}, {}, "ML")
    st_n = M.sanctions_status({"US": {}}, {}, "DK")
    pc, pt, pn = (M.sanctions_pillar(s, True) for s in (st_c, st_t, st_n))
    assert pn == 0 < pt < pc <= 100


def test_world_bank_row_identity():
    # the 2025 WGI had 'Taiwan, China' with countryiso3code SYR: the two-letter id must win
    syria = {"country": {"id": "SY", "value": "Syrian Arab Republic"}, "countryiso3code": "SYR"}
    taiwan = {"country": {"id": "", "value": "Taiwan, China"}, "countryiso3code": "SYR"}
    region = {"country": {"id": "1A", "value": "Arab World"}, "countryiso3code": "ARB"}
    assert S.wb_iso2(syria) == ("SY", True)
    assert S.wb_iso2(taiwan) == ("TW", False)
    assert S.wb_iso2(region)[0] == ""


def test_uk_regime_names():
    assert S.uk_regime_country("The Russia (Sanctions) (EU Exit) Regulations 2019") == "RU"
    assert S.uk_regime_country("Iran (Nuclear)") == "IR"
    assert S.uk_regime_country("Democratic People's Republic of Korea") == "KP"
    assert S.uk_regime_country("Counter-Terrorism (International)") == ""
    assert S.uk_regime_country("Global Human Rights") == ""
    assert S.uk_regime_country("Republic of Guinea") == "GN"
    assert S.uk_regime_country("Guinea-Bissau") == "GW"


def test_conflict_recorded_elsewhere():
    d = {"battle": {"IL": [20000.0, 2024]}, "pop": {"PS": [5.4e6, 2025], "IL": [1.0e7, 2025]}}
    assert M.security(d, "PS", 2026) == 100


def test_records_and_digest():
    ofac = (
        '100,"OLD CO","-0- ","IRAN","-0- "\n'
        '900,"NEW SHIP","vessel","IRAN] [SDGT","-0- "\n'
        '500,"DOE, John","individual","IRAN","-0- "\n'
    )
    r = S.ofac_records(ofac)["IR"]
    d = S.digest(r, 2)
    assert d["n"] == 3 and d["types"] == {"entity": 1, "vessel": 1, "person": 1}
    assert [x["name"] for x in d["recent"]] == ["NEW SHIP", "DOE, John"]  # newest ent_num first
    assert d["dated"] is False

    un = (
        "<INDIVIDUAL><DATAID>1</DATAID><FIRST_NAME>KIM</FIRST_NAME><SECOND_NAME>A</SECOND_NAME>"
        "<UN_LIST_TYPE>DPRK</UN_LIST_TYPE><REFERENCE_NUMBER>KPi.001</REFERENCE_NUMBER>"
        "<LISTED_ON>2016-11-30</LISTED_ON><COMMENTS1>Reason one</COMMENTS1></INDIVIDUAL>"
        "<ENTITY><DATAID>2</DATAID><FIRST_NAME>BANK X</FIRST_NAME><UN_LIST_TYPE>DPRK</UN_LIST_TYPE>"
        "<REFERENCE_NUMBER>KPe.002</REFERENCE_NUMBER><LISTED_ON>2017-08-05</LISTED_ON></ENTITY>"
    )
    d = S.digest(S.un_records(un)["KP"], 10)
    assert d["recent"][0] == {"name": "BANK X", "type": "entity", "date": "2017-08-05", "regime": "DPRK"}
    assert d["recent"][1]["reason"] == "Reason one" and d["recent"][1]["type"] == "person"


def test_eu_and_uk_records():
    eu = (
        "Entity_LogicalId;Entity_DesignationDate;Entity_SubjectType;Entity_Regulation_Programme;NameAlias_WholeName\n"
        "7;2022-02-25;person;RUS;Ivan Petrov\n7;2022-02-25;person;RUS;Ivan P.\n8;;enterprise;RUS;Some Bank\n"
    )
    r = {x["id"]: x for x in S.eu_records(eu)["RU"]}
    assert r["7"]["name"] == "Ivan Petrov" and r["7"]["type"] == "person" and r["7"]["date"] == "2022-02-25"
    assert r["8"]["type"] == "entity"
    uk = (
        "Report Date: 12-Dec-2026\n"
        "Unique ID,Name type,Name 1,Name 6,Regime Name,Designation Type,Date Designated,UK Statement of Reasons\n"
        "RUS1,Alias,,Petrov I,Russia,Individual,15/03/2022,Involved\n"
        "RUS1,Primary name,Ivan,Petrov,Russia,Individual,15/03/2022,Involved\n"
        "IRN1,Primary name,,Bank Y,Iran,Entity,01/02/2020,\n"
        "MLI1,Primary name,,Z,Mali,Entity,01/02/2021,\n"
    )
    u = S.uk_records(uk)
    assert u["RU"][0]["name"] == "Ivan Petrov" and u["RU"][0]["date"] == "2022-03-15"
    assert u["RU"][0]["type"] == "person" and u["IR"][0]["type"] == "entity"


def test_labels_and_reasons():
    assert S.uk_regime_label("The Iran (Sanctions) (Nuclear) (EU Exit) Regulations 2019") == "Iran (Nuclear)"
    assert S.uk_regime_label("The Russia (Sanctions) (EU Exit) Regulations 2019") == "Russia"
    assert S.eu_regime_label("UKR") == "Ukraine territorial integrity"
    assert S.eu_regime_label("MLI") == "Mali"
    assert S._reason("Gender: Male. As one of the main commanders") == "As one of the main commanders"
    assert S._reason("(Date of UN designation: 2026-10-12)\n(Nikolai was a candidate)") == "Nikolai was a candidate"
    assert S._reason("(Date of UN designation: 2026-10-12)\\n(Nikolai was a candidate)") == "Nikolai was a candidate"
    assert S._reason("The Secretary of State considers that there are reasonable grounds to suspect that X is involved") == "X is involved"
    assert S._text("MAÏGA".encode("utf-8")) == "MAÏGA"
