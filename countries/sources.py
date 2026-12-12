"""Downloads: World Bank, IMF and the four official sanctions lists.

Every reader returns plain dicts keyed by ISO 3166-1 alpha-2 and raises on failure;
run.py keeps the last good result of a source that fails.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
import sys
import time

import pycountry
import requests

from . import config as C


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ------------------------------------------------------------------ country codes
ISO3_EXTRA = {"XKX": "XK", "UVK": "XK", "KOS": "XK", "WBG": "PS", "PSE": "PS", "TWN": "TW"}
NAME_EXTRA = {
    "russia": "RU", "iran": "IR", "syria": "SY", "north korea": "KP", "dprk": "KP",
    "south korea": "KR", "venezuela": "VE", "bolivia": "BO", "tanzania": "TZ", "vietnam": "VN",
    "laos": "LA", "moldova": "MD", "burma": "MM", "myanmar": "MM", "congo": "CG",
    "democratic republic of the congo": "CD", "drc": "CD", "central african republic": "CF",
    "car": "CF", "ivory coast": "CI", "cote d'ivoire": "CI", "turkey": "TR", "turkiye": "TR",
    "kosovo": "XK", "palestine": "PS", "belarus": "BY", "libya": "LY", "south sudan": "SS",
}


def iso2_of_iso3(code: str) -> str:
    code = (code or "").upper()
    if code in ISO3_EXTRA:
        return ISO3_EXTRA[code]
    c = pycountry.countries.get(alpha_3=code)
    return c.alpha_2 if c else ""


def iso2_of_name(name: str) -> str:
    n = re.sub(r"\s+", " ", (name or "").strip().lower())
    n = re.sub(r"\b(sanctions?|regime|regulations?|the)\b", "", n).strip(" ,-")
    if not n:
        return ""
    if n in NAME_EXTRA:
        return NAME_EXTRA[n]
    try:
        return pycountry.countries.lookup(n).alpha_2
    except LookupError:
        return ""


def _get(url: str, **kw) -> requests.Response:
    last = None
    timeout = kw.pop("timeout", 90)
    for i in range(3):
        try:
            r = requests.get(url, timeout=timeout, headers={"User-Agent": C.UA}, **kw)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
            if r.status_code in (400, 401, 403, 404):
                break
        except requests.RequestException as e:  # noqa: PERF203
            last = str(e)[:160]
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url[:90]}: {last}")


# ------------------------------------------------------------------ World Bank
ISO2_ALL = {c.alpha_2 for c in pycountry.countries} | {"XK"}
WB_NAMES = {"taiwan, china": "TW", "kosovo": "XK", "west bank and gaza": "PS"}


def wb_iso2(row: dict) -> tuple[str, bool]:
    """(iso2, sure). The two-letter id is trusted first: the API has rows whose
    countryiso3code is wrong (e.g. 'Taiwan, China' carried SYR in the 2025 WGI)."""
    c = row.get("country") or {}
    cid = str(c.get("id") or "").upper()
    if cid in ISO2_ALL:
        return cid, True
    if cid:  # an aggregate (region, income group...)
        return "", False
    name = str(c.get("value") or "").strip().lower()
    if name in WB_NAMES:
        return WB_NAMES[name], False
    by_name = iso2_of_name(name)
    if by_name:
        return by_name, False
    return iso2_of_iso3(row.get("countryiso3code") or ""), False


def world_bank(code: str, source: int | None = None, today: dt.date | None = None) -> dict[str, list]:
    """{iso2: [value, year]}, most recent non-empty value of each country over the last 15 years."""
    y = (today or dt.date.today()).year
    best: dict[str, tuple] = {}  # iso2 -> (sure, year, value)
    page, pages = 1, 1
    while page <= pages:
        params = {"format": "json", "date": f"{y - 15}:{y}", "per_page": 20000, "page": page}
        if source:
            params["source"] = source
        j = _get(C.WB_API.format(code=code), params=params).json()
        if not isinstance(j, list) or len(j) < 2 or not isinstance(j[1], list):
            msg = j[0].get("message") if isinstance(j, list) and j and isinstance(j[0], dict) else j
            raise RuntimeError(f"World Bank {code}: {str(msg)[:160]}")
        pages = int(j[0].get("pages") or 1)
        for row in j[1]:
            v = row.get("value")
            if v is None:
                continue
            iso2, sure = wb_iso2(row)
            if not iso2:
                continue
            try:
                rec = (sure, int(str(row.get("date"))[:4]), float(v))
            except (TypeError, ValueError):
                continue
            old = best.get(iso2)
            # a row identified by its own id always beats one guessed from name or ISO3; then the newest year
            if old is None or (rec[0], rec[1]) > (old[0], old[1]):
                best[iso2] = rec
        page += 1
    out = {k: [v[2], v[1]] for k, v in best.items()}
    if len(out) < 30:
        raise RuntimeError(f"World Bank {code}: only {len(out)} countries")
    return out


def world_bank_any(codes: list[str], source: int | None, today: dt.date | None = None) -> dict[str, list]:
    err = None
    for code in codes:
        try:
            return world_bank(code, source, today)
        except Exception as e:  # noqa: BLE001
            err = e
    raise RuntimeError(str(err))


# ------------------------------------------------------------------ IMF World Economic Outlook
def imf(code: str, today: dt.date) -> dict[str, list]:
    j = _get(C.IMF_API.format(code=code)).json()
    series = ((j.get("values") or {}).get(code)) or {}
    out: dict[str, list] = {}
    for iso3, years in series.items():
        iso2 = iso2_of_iso3(iso3)
        if not iso2 or not isinstance(years, dict):
            continue
        for y in (today.year, today.year - 1, today.year - 2):
            v = years.get(str(y))
            if isinstance(v, (int, float)):
                out[iso2] = [float(v), y]
                break
    if len(out) < 30:
        raise RuntimeError(f"IMF {code}: only {len(out)} countries")
    return out


# ------------------------------------------------------------------ sanctions lists
def _program_country(prog: str) -> str:
    p = prog.strip().upper()
    best = ""
    for key in C.OFAC_PROGRAMS:
        if p.startswith(key) and len(key) > len(best):
            best = key
    return C.OFAC_PROGRAMS.get(best, "") if best else ""


BOILERPLATE = [
    r"^\(?date of un designation:?\s*[\d-]+\)?\s*",
    r"^gender:\s*\w+\.?\s*",
    r"^the secretary of state considers that there are reasonable grounds to suspect that\s*",
    r"^\(?date of listing:?\s*[\d/.-]+\)?\s*",
]


def _reason(s, n=240) -> str:
    t = str(s or "").replace("\\n", " ").replace("\\r", " ")  # the EU list has literal \\n in remarks
    t = re.sub(r"\s+", " ", t).strip()
    for _ in range(3):
        for b in BOILERPLATE:
            t = re.sub(b, "", t, flags=re.I).strip()
    t = t.strip("() ")
    return _clip(t[:1].upper() + t[1:], n) if t else ""


def uk_regime_label(reg: str) -> str:
    """'The Iran (Sanctions) (Nuclear) (EU Exit) Regulations 2019' -> 'Iran (Nuclear)'."""
    t = re.sub(r"^the\s+", "", str(reg or "").strip(), flags=re.I)
    t = re.sub(r"\((sanctions|eu exit)\)", "", t, flags=re.I)
    t = re.sub(r"\bregulations\s+\d{4}\b", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" ,")


def _clip(s, n=240) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _date(s) -> str:
    """Any common date spelling -> YYYY-MM-DD, or ''."""
    s = str(s or "").strip()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)  # dd/mm/yyyy (UK, EU)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    return ""


def _type(s) -> str:
    t = str(s or "").strip().lower()
    if t.startswith(("ind", "person")) or t == "p":
        return "person"
    if t.startswith(("vessel", "ship")):
        return "vessel"
    if t.startswith("air"):
        return "aircraft"
    return "entity"


# Each reader returns {iso2: [record, ...]}; record = {id, name, type, date, regime, reason, order}
def ofac_records(text: str) -> dict[str, list]:
    """SDN.CSV (no header): ent_num, name, type, programs, ... The SDN file has no dates:
    ent_num grows with each new entry, so it gives the order of designation."""
    out: dict[str, list] = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 4 or not row[0].strip().isdigit():
            continue
        progs = [p.strip() for p in re.split(r"\]\s*\[|[\[\]]", row[3]) if p.strip() and p.strip() != "-0-"]
        isos = {_program_country(p) for p in progs} - {""}
        if not isos:
            continue
        t = row[2].strip()
        rec = {
            "id": row[0].strip(),
            "name": _clip(row[1], 120),
            "type": "entity" if t in ("-0-", "") else _type(t),
            "date": "",
            "regime": ", ".join(progs),
            "reason": "",
            "order": int(row[0]),
        }
        for iso in isos:
            out.setdefault(iso, []).append(rec)
    return out


def eu_records(text: str) -> dict[str, list]:
    """EU consolidated list CSV (';'), one row per name/address/... of each entity."""
    rd = csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=";")
    keys = {k.lower(): k for k in (rd.fieldnames or [])}

    def col(*parts, avoid=()):
        for k in keys:
            if all(p in k for p in parts) and not any(a in k for a in avoid):
                return keys[k]
        return None

    k_id = col("entity_logicalid")
    k_pr = col("regulation_programme")
    if not k_id or not k_pr:
        raise RuntimeError("EU list: columns not found " + str((rd.fieldnames or [])[:8]))
    k_name = col("namealias_wholename")
    k_type = col("subjecttype", avoid=("classification",)) or col("subjecttype")
    k_ddate = col("entity_designationdate")
    k_rem = col("entity_remark")
    recs: dict[str, dict] = {}
    for row in rd:
        code = (row.get(k_pr) or "").strip().upper()
        iso = C.EU_PROGRAMME_FIX.get(code) or (iso2_of_iso3(code) if len(code) == 3 else "")
        if not iso:
            continue
        lid = row.get(k_id)
        r = recs.get(lid)
        if r is None:
            r = recs[lid] = {"iso": iso, "id": lid, "name": "", "type": "entity", "date": "",
                             "regime": eu_regime_label(code), "reason": "", "order": 0}
        if not r["name"] and k_name and row.get(k_name):
            r["name"] = _clip(row[k_name], 120)
        if k_type and row.get(k_type):
            r["type"] = _type(row[k_type])
        d = _date(row.get(k_ddate))
        if d and (not r["date"] or d < r["date"]):
            r["date"] = d  # first designation
        if not r["reason"] and k_rem and row.get(k_rem):
            r["reason"] = _reason(row[k_rem])
    out: dict[str, list] = {}
    for r in recs.values():
        out.setdefault(r.pop("iso"), []).append(r)
    return out


EU_PROGRAMMES = {"UKR": "Ukraine territorial integrity", "RUS": "Russia (economic)", "BLR": "Belarus",
                 "IRN": "Iran", "PRK": "North Korea", "SYR": "Syria", "VEN": "Venezuela", "MMR": "Myanmar"}


def eu_regime_label(code: str) -> str:
    if code in EU_PROGRAMMES:
        return EU_PROGRAMMES[code]
    c = pycountry.countries.get(alpha_3=code)
    return getattr(c, "common_name", None) or (c.name if c else code)


UN_REF = {"KP": "KP", "IR": "IR", "LY": "LY", "SO": "SO", "CD": "CD", "CF": "CF", "SD": "SD",
          "SS": "SS", "YE": "YE", "IQ": "IQ", "HT": "HT", "GB": "GW", "ML": "ML", "TA": "AF"}


def _x(block: str, tag: str) -> str:
    m = re.search(rf"<{tag}>\s*([\s\S]*?)\s*</{tag}>", block)
    return m.group(1).strip() if m else ""


def un_records(text: str) -> dict[str, list]:
    out: dict[str, list] = {}
    for kind, block in re.findall(r"<(INDIVIDUAL|ENTITY)>([\s\S]*?)</\1>", text):
        lt = _x(block, "UN_LIST_TYPE")
        iso = C.UN_LISTS.get(lt.upper(), "")
        ref = _x(block, "REFERENCE_NUMBER")
        if not iso:
            m = re.match(r"([A-Z]{2})[ie]\.", ref)
            iso = UN_REF.get(m.group(1), "") if m else ""
        if not iso:
            continue
        name = " ".join(x for x in (_x(block, t) for t in ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")) if x)
        out.setdefault(iso, []).append({
            "id": ref or _x(block, "DATAID"),
            "name": _clip(name, 120),
            "type": "person" if kind == "INDIVIDUAL" else "entity",
            "date": _date(_x(block, "LISTED_ON")),
            "regime": lt,
            "reason": _reason(_x(block, "COMMENTS1")),
            "order": 0,
        })
    return out


def uk_records(text: str) -> dict[str, list]:
    """UK Sanctions List CSV: a title line or two, then a header; one row per name of each designation."""
    lines = text.lstrip("﻿").splitlines()
    start = next((i for i, l in enumerate(lines[:20]) if "regime" in l.lower() and "," in l), None)
    if start is None:
        raise RuntimeError("UK list: header not found")
    rd = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    keys = {k.lower().strip(): k for k in (rd.fieldnames or []) if k}

    def col(*names, contains=None):
        for n in names:
            if n in keys:
                return keys[n]
        if contains:
            return next((keys[k] for k in keys if contains in k), None)
        return None

    k_reg = col("regime name", "regime", contains="regime")
    k_id = col("unique id", "uniqueid")
    k_type = col("designation type", "entity type", "group type", "type", contains="type")
    k_date = col("date designated", contains="designated")
    k_why = col("uk statement of reasons", "statement of reasons", contains="reason")
    k_ntype = col("name type", "alias type")
    names = [keys[k] for k in (f"name {i}" for i in (1, 2, 3, 4, 5, 6)) if k in keys]
    k_full = col("name", "full name", "primary name")
    if not k_reg:
        raise RuntimeError("UK list: regime column not found " + str((rd.fieldnames or [])[:10]))
    recs: dict[str, dict] = {}
    regs: dict[str, int] = {}
    for i, row in enumerate(rd):
        reg = (row.get(k_reg) or "").strip()
        regs[reg] = regs.get(reg, 0) + 1
        iso = uk_regime_country(reg)
        if not iso:
            continue
        uid = (row.get(k_id) if k_id else None) or f"row{i}"
        if names:
            nm = " ".join((row.get(c) or "").strip() for c in names if (row.get(c) or "").strip())
        else:
            nm = (row.get(k_full) or "").strip() if k_full else ""
        primary = not k_ntype or "primary" in (row.get(k_ntype) or "").lower()
        r = recs.get(uid)
        if r is None:
            r = recs[uid] = {"iso": iso, "id": uid, "name": "", "type": _type(row.get(k_type)) if k_type else "entity",
                             "date": _date(row.get(k_date)) if k_date else "", "regime": uk_regime_label(reg),
                             "reason": _reason(row.get(k_why)) if k_why else "", "order": 0, "_p": False}
        if nm and (not r["name"] or (primary and not r["_p"])):
            r["name"], r["_p"] = _clip(nm, 120), primary
    if len({r["iso"] for r in recs.values()}) < 3:
        top = sorted(regs, key=lambda r: -regs[r])[:12]
        raise RuntimeError(f"UK list: regimes not recognised, columns={list(keys)[:12]}, regimes={top}")
    out: dict[str, list] = {}
    for r in recs.values():
        r.pop("_p", None)
        out.setdefault(r.pop("iso"), []).append(r)
    return out


def _counts(recs: dict[str, list]) -> dict[str, int]:
    return {k: len(v) for k, v in recs.items()}


def ofac_counts(text: str) -> dict[str, int]:
    return _counts(ofac_records(text))


def eu_counts(text: str) -> dict[str, int]:
    return _counts(eu_records(text))


def un_counts(text: str) -> dict[str, int]:
    return _counts(un_records(text))


def uk_counts(text: str) -> dict[str, int]:
    return _counts(uk_records(text))


_NAMES: list[tuple[str, str]] = []


def _country_names() -> list[tuple[str, str]]:
    if not _NAMES:
        for c in pycountry.countries:
            for n in {c.name, getattr(c, "common_name", None), getattr(c, "official_name", None)} - {None}:
                _NAMES.append((n.lower(), c.alpha_2))
        _NAMES.extend(NAME_EXTRA.items())
        _NAMES.sort(key=lambda t: -len(t[0]))
    return _NAMES


def uk_regime_country(reg: str) -> str:
    """'Russia', 'The Russia (Sanctions) (EU Exit) Regulations 2019', 'Iran (Nuclear)'... -> ISO2."""
    low = re.sub(r"\s+", " ", (reg or "").lower()).strip()
    if not low:
        return ""
    for key, iso in C.UK_REGIME_FIX.items():
        if low == key or low.startswith(key + " "):
            return iso
    if re.search(r"terror|isil|al-qaida|cyber|chemical|human rights|anti-corruption|irregular migration", low):
        return ""
    for name, iso in _country_names():
        if len(name) > 3 and re.search(r"(?<![a-z])" + re.escape(name) + r"(?![a-z])", low):
            return iso
    return ""


def digest(recs: list, keep: int) -> dict:
    """Per country and authority: count, count by type, regimes, and the most recent records."""
    types: dict[str, int] = {}
    regimes: dict[str, int] = {}
    for r in recs:
        types[r["type"]] = types.get(r["type"], 0) + 1
        for g in [x.strip() for x in str(r["regime"]).split(",") if x.strip()][:3]:
            regimes[g] = regimes.get(g, 0) + 1
    recent = sorted(recs, key=lambda r: (r["date"] or "", r["order"], str(r["id"])), reverse=True)[:keep]
    return {
        "n": len(recs),
        "types": dict(sorted(types.items(), key=lambda kv: -kv[1])),
        "regimes": [k for k, _ in sorted(regimes.items(), key=lambda kv: -kv[1])][:4],
        "dated": any(r["date"] for r in recs),
        "recent": [{k: r[k] for k in ("name", "type", "date", "regime", "reason") if r.get(k)} for r in recent],
    }


def _text(raw: bytes) -> str:
    """The lists are UTF-8 (the EU one is served without a charset, which made requests read it as Latin-1)."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def sanctions(authority: str) -> dict[str, list]:
    """{iso2: [records]} of one authority's official list."""
    urls, parse = {
        "US": (C.OFAC_SDN, ofac_records),
        "EU": (C.EU_LIST, eu_records),
        "UN": (C.UN_LIST, un_records),
        "UK": (C.UK_LIST, uk_records),
    }[authority]
    err = None
    for u in urls:
        try:
            r = _get(u, timeout=180)
            out = parse(_text(r.content))
            if len(out) < 3:
                raise RuntimeError(f"{authority}: only {len(out)} countries found")
            return out
        except Exception as e:  # noqa: BLE001
            err = e
    raise RuntimeError(str(err))
