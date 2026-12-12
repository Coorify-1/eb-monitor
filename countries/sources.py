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
    for key, iso in C.OFAC_PROGRAMS.items():
        if p.startswith(key) and len(key) > len(best):
            best = key
    return C.OFAC_PROGRAMS.get(best, "") if best else ""


def ofac_counts(text: str) -> dict[str, int]:
    """SDN.CSV (no header): ent_num, name, type, programs, ..."""
    out: dict[str, int] = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 4 or not row[0].strip().isdigit():
            continue
        progs = [p for p in re.split(r"\]\s*\[|[\[\]]", row[3]) if p.strip() and p.strip() != "-0-"]
        for iso in {_program_country(p) for p in progs} - {""}:
            out[iso] = out.get(iso, 0) + 1
    return out


def eu_counts(text: str) -> dict[str, int]:
    """EU consolidated list CSV (';'): one row per name/address, Entity_LogicalId + Entity_Regulation_Programme."""
    rd = csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=";")
    keys = {k.lower(): k for k in (rd.fieldnames or [])}
    k_id = next((keys[k] for k in keys if k.endswith("entity_logicalid")), None)
    k_pr = next((keys[k] for k in keys if "regulation_programme" in k), None)
    if not k_id or not k_pr:
        raise RuntimeError("EU list: columns not found " + str((rd.fieldnames or [])[:8]))
    seen: dict[str, set] = {}
    for row in rd:
        code = (row.get(k_pr) or "").strip().upper()
        iso = C.EU_PROGRAMME_FIX.get(code) or (iso2_of_iso3(code) if len(code) == 3 else "")
        if iso:
            seen.setdefault(iso, set()).add(row.get(k_id))
    return {k: len(v) for k, v in seen.items()}


UN_REF = {"KP": "KP", "IR": "IR", "LY": "LY", "SO": "SO", "CD": "CD", "CF": "CF", "SD": "SD",
          "SS": "SS", "YE": "YE", "IQ": "IQ", "HT": "HT", "GB": "GW", "ML": "ML", "TA": "AF"}


def un_counts(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for block in re.findall(r"<(?:INDIVIDUAL|ENTITY)>([\s\S]*?)</(?:INDIVIDUAL|ENTITY)>", text):
        lt = re.search(r"<UN_LIST_TYPE>\s*([^<]+?)\s*</UN_LIST_TYPE>", block)
        iso = C.UN_LISTS.get(lt.group(1).upper(), "") if lt else ""
        if not iso:
            ref = re.search(r"<REFERENCE_NUMBER>\s*([A-Z]{2})[ie]\.", block)
            iso = UN_REF.get(ref.group(1), "") if ref else ""
        if iso:
            out[iso] = out.get(iso, 0) + 1
    return out


def uk_counts(text: str) -> dict[str, int]:
    """UK Sanctions List CSV: a title line or two, then a header with a regime column and a unique id."""
    lines = text.lstrip("﻿").splitlines()
    start = next((i for i, l in enumerate(lines[:20]) if "regime" in l.lower() and "," in l), None)
    if start is None:
        raise RuntimeError("UK list: header not found")
    rd = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    keys = {k.lower().strip(): k for k in (rd.fieldnames or []) if k}
    k_reg = next((keys[k] for k in keys if k in ("regime name", "regime")), None) or next(
        (keys[k] for k in keys if "regime" in k), None)
    k_id = next((keys[k] for k in keys if k in ("unique id", "uniqueid")), None) or next(
        (keys[k] for k in keys if "unique" in k or k.endswith(" id")), None)
    if not k_reg:
        raise RuntimeError("UK list: regime column not found " + str((rd.fieldnames or [])[:10]))
    seen: dict[str, set] = {}
    regs: dict[str, int] = {}
    for i, row in enumerate(rd):
        reg = (row.get(k_reg) or "").strip()
        regs[reg] = regs.get(reg, 0) + 1
        iso = uk_regime_country(reg)
        if iso:
            seen.setdefault(iso, set()).add(row.get(k_id) if k_id else i)
    if len(seen) < 3:
        top = sorted(regs, key=lambda r: -regs[r])[:12]
        raise RuntimeError(f"UK list: regimes not recognised, columns={list(keys)[:12]}, regimes={top}")
    return {k: len(v) for k, v in seen.items()}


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


def sanctions(authority: str) -> dict[str, int]:
    urls, parse = {
        "US": (C.OFAC_SDN, ofac_counts),
        "EU": (C.EU_LIST, eu_counts),
        "UN": (C.UN_LIST, un_counts),
        "UK": (C.UK_LIST, uk_counts),
    }[authority]
    err = None
    for u in urls:
        try:
            r = _get(u, timeout=180)
            r.encoding = r.encoding or "utf-8"
            out = parse(r.text)
            if len(out) < 3:
                raise RuntimeError(f"{authority}: only {len(out)} countries found")
            return out
        except Exception as e:  # noqa: BLE001
            err = e
    raise RuntimeError(str(err))
