"""EB COUNTRY RISK: weekly scores for the Country Risk page.

    python -m countries.run --out docs/eb-countries.json            # normal run (once per edition day)
    python -m countries.run --out docs/eb-countries.json --force    # publish a new edition now

Reads the World Bank, the IMF and the US, EU, UN and UK sanctions lists, keeps the
last good copy of each source in countries/data/sources.json (a source that fails is
read again next time, the old values are used meanwhile), and writes the file the
Country Risk component reads ("Data URL").
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib

import pycountry

from . import config as C
from . import measure as M
from . import sources as S
from .sources import log

HERE = pathlib.Path(__file__).parent
CACHE = HERE / "data" / "sources.json"
HISTORY = HERE / "data" / "history.json"


def _load(p: pathlib.Path, default):
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return default


def _save(p: pathlib.Path, obj, pretty=False):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1 if pretty else None,
                            separators=None if pretty else (",", ":")))


def refresh(cache: dict, today: dt.date) -> dict:
    """Download every source; keep the old copy of the ones that fail. Returns a report."""
    data = cache.setdefault("data", {})
    read = cache.setdefault("read", {})
    report = {}

    def take(key, fn):
        try:
            data[key] = fn()
            read[key] = today.isoformat()
            report[key] = f"ok, {len(data[key])} countries"
        except Exception as e:  # noqa: BLE001
            report[key] = f"FAILED ({str(e)[:140]}), using copy of {read.get(key, 'never')}"
        log(f"  {key:10s} {report[key]}")

    for k, codes in C.WGI.items():
        take(k, lambda codes=codes: S.world_bank_any(codes, C.WGI_SOURCE, today))
    for k, code in C.WDI.items():
        take(k, lambda code=code: S.world_bank(code, None, today))
    for k, code in C.IMF.items():
        take(k, lambda code=code: S.imf(code, today))
    sanc = cache.setdefault("sanctions", {})
    detail = cache.setdefault("sanctions_detail", {})
    for a in ("US", "EU", "UN", "UK"):
        try:
            recs = S.sanctions(a)
            sanc[a] = {k: len(v) for k, v in recs.items()}
            detail[a] = {k: S.digest(v, C.SANC_DETAIL_KEEP) for k, v in recs.items()}
            read["sanc_" + a] = today.isoformat()
            report["sanc_" + a] = f"ok, {len(sanc[a])} countries, {sum(sanc[a].values())} listings"
            # one example, to check the reading in the log
            ex = next((d["recent"][0] for d in detail[a].values() if d["recent"]), None)
            log(f"  sanc {a:5s} example: {json.dumps(ex, ensure_ascii=False)[:300]}")
        except Exception as e:  # noqa: BLE001
            report["sanc_" + a] = f"FAILED ({str(e)[:140]}), using copy of {read.get('sanc_' + a, 'never')}"
        log(f"  sanc {a:5s} {report['sanc_' + a]}")
    return report


def all_iso2() -> list[str]:
    return sorted({c.alpha_2 for c in pycountry.countries} | {"XK"})


def build(cache: dict, regimes_file: dict, today: dt.date, prev_scores: dict, sanc_state: dict) -> dict:
    d = cache.get("data", {})
    sanc = cache.get("sanctions", {})
    regimes = regimes_file.get("regimes", {})
    have_lists = any(sanc.get(a) for a in ("US", "EU", "UN", "UK"))
    year = today.year
    countries = {}
    for iso in all_iso2():
        st = M.sanctions_status(sanc, regimes, iso)
        pillars = [
            M.political(d, iso, year),
            M.security(d, iso, year),
            M.economy(d, iso, year),
            M.institutions(d, iso, year),
            M.sanctions_pillar(st, have_lists),
            M.energy(d, iso, year),
        ]
        sc = M.score(pillars)
        if sc is None:
            continue
        status, summ = M.summary(st)
        sig = ",".join(f"{a}:{r['s']}" for a, r in st.items())
        old = sanc_state.get(iso)
        if old and "date" not in old:  # first editions (12 Dec 2026, several runs that day): no change recorded
            old = sanc_state[iso] = {"sig": old.get("sig"), "since": None, "date": today.isoformat()}
        if not old:
            sanc_state[iso] = {"sig": sig, "since": None, "date": today.isoformat()}
        elif old.get("sig") != sig:
            # a change counts only against an earlier edition (re-runs of the same day do not)
            changed = old.get("date") != today.isoformat()
            sanc_state[iso] = {"sig": sig, "since": today.isoformat() if changed else old.get("since"),
                               "date": today.isoformat()}
        since = sanc_state[iso].get("since")
        rec = {
            "score": int(round(sc)),
            "pillars": [None if p is None else int(round(p)) for p in pillars],
            "sanctions": {
                "status": status,
                "summary": summ,
                "checked": today.isoformat(),
                "last": f"status changed {since}" if since else "none recorded",
                "regimes": st,
            },
        }
        if iso in prev_scores:
            rec["prev"] = prev_scores[iso]
        countries[iso] = rec
    return countries


def write_details(cache: dict, countries: dict, today: dt.date) -> None:
    """docs/countries/sanctions/XX.json: what each authority has listed for the country."""
    folder = pathlib.Path(C.SANC_DETAIL_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    detail = cache.get("sanctions_detail", {})
    read = cache.get("read", {})
    for iso, rec in countries.items():
        auths = {}
        for a, r in rec["sanctions"]["regimes"].items():
            d = (detail.get(a) or {}).get(iso)
            auths[a] = {
                "status": r["s"],
                "url": C.SANC_LINKS[a],
                "read": read.get("sanc_" + a),
                **(d or {"n": 0}),
            }
        _save(folder / f"{iso}.json", {"country": iso, "checked": today.isoformat(), "authorities": auths})
    for f in folder.glob("*.json"):  # countries no longer scored
        if f.stem not in countries:
            f.unlink()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/eb-countries.json")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    today = dt.datetime.now(dt.timezone.utc).date()

    published = _load(out, {})
    if not a.force and str(published.get("updated", ""))[:10] == today.isoformat():
        log("Today's edition is already published; nothing to do (use --force).")
        return 0

    log("Reading the sources…")
    cache = _load(CACHE, {})
    report = refresh(cache, today)
    _save(CACHE, cache)

    history = _load(HISTORY, {"editions": {}})
    eds = history.setdefault("editions", {})
    earlier = sorted(k for k in eds if k < today.isoformat())
    prev_scores = eds[earlier[-1]] if earlier else {}

    state = history.setdefault("sanctions_state", {})
    countries = build(cache, _load(HERE / "regimes.json", {}), today, prev_scores, state)
    if len(countries) < 100:
        raise SystemExit(f"Only {len(countries)} countries could be scored: not published. Report: {report}")

    eds[today.isoformat()] = {k: v["score"] for k, v in countries.items()}
    for k in sorted(eds)[:-104]:  # two years of weekly editions
        del eds[k]
    _save(HISTORY, history)

    doc = {
        "updated": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "edition": C.EDITION_FMT.format(d=today.day, m=C.MONTHS[today.month - 1], y=today.year),
        "method": {
            "pillars": C.PILLARS,
            "weights": C.WEIGHTS,
            "scale": "0 = lowest risk, 100 = highest risk",
            "previous_edition": earlier[-1] if earlier else None,
        },
        "sources": {
            "World Bank": "Worldwide Governance Indicators and World Development Indicators",
            "IMF": "World Economic Outlook (DataMapper)",
            "Sanctions": "OFAC SDN list, EU consolidated list, UN Security Council list, UK Sanctions List",
            "read": cache.get("read", {}),
        },
        "countries": countries,
    }
    _save(out, doc)
    write_details(cache, countries, today)
    log(f"Published {len(countries)} countries to {out} ({doc['edition']}).")
    log("Report: " + json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
