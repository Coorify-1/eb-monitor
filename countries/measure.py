"""The method: raw values -> six pillars -> score. Pure functions, no downloads."""
from __future__ import annotations

import math

from . import config as C


def scale(v, key):
    """Linear map of a value to risk 0..100, clipped. None stays None."""
    if v is None:
        return None
    a, b = C.SCALE[key]
    return max(0.0, min(100.0, (v - a) / (b - a) * 100.0))


def mean(xs, ws=None):
    pairs = [(x, (ws[i] if ws else 1.0)) for i, x in enumerate(xs) if x is not None]
    if not pairs:
        return None
    tw = sum(w for _, w in pairs)
    return sum(x * w for x, w in pairs) / tw


def val(d: dict, key: str, iso: str, year: int, max_age: int = C.MAX_AGE_YEARS):
    """Value of a source for a country, or None when missing or too old."""
    rec = (d.get(key) or {}).get(iso)
    if not rec:
        return None
    v, y = rec
    return v if year - int(y) <= max_age else None


# ------------------------------------------------------------------ pillars
def political(d, iso, year):
    pv = scale(val(d, "pv", iso, year), "wgi")
    va = scale(val(d, "va", iso, year), "wgi")
    return mean([pv, va], [0.75, 0.25])


def security(d, iso, year):
    pv = scale(val(d, "pv", iso, year), "wgi")
    hom = val(d, "homicide", iso, year)
    hom_r = scale(math.log10(max(hom, 1.0)), "homicide_log") if hom is not None else None
    conflict = None
    pop = val(d, "pop", iso, year)
    if d.get("battle") and pop:
        deaths = val(d, "battle", iso, year, C.BATTLE_MAX_AGE)
        if deaths is None and iso in C.CONFLICT_ALSO:
            deaths = val(d, "battle", C.CONFLICT_ALSO[iso], year, C.BATTLE_MAX_AGE)
        deaths = deaths or 0.0  # no recent record = no battle deaths
        conflict = scale(math.log10(1 + deaths / pop * 1e6), "battle_log")
    return mean([conflict, hom_r, pv], [0.5, 0.3, 0.2])


def economy(d, iso, year):
    def pick(imf_key, wb_key):
        v = val(d, imf_key, iso, year, 2)
        return v if v is not None else val(d, wb_key, iso, year)

    infl = pick("infl", "wb_infl")
    infl_r = None if infl is None else (20.0 if infl < 0 else scale(infl, "infl"))
    return mean([
        scale(pick("debt", "wb_debt"), "debt"),
        infl_r,
        scale(pick("growth", "wb_growth"), "growth"),
        scale(pick("ca", "wb_ca"), "ca"),
        scale(val(d, "reserves", iso, year), "reserves"),
    ])


def institutions(d, iso, year):
    return mean([scale(val(d, k, iso, year), "wgi") for k in ("ge", "rq", "rl", "cc")])


def sanctions_status(sanc: dict, regimes: dict, iso: str) -> dict:
    """{authority: {"s": status, "n": listings}} for the four authorities."""
    fixed = regimes.get(iso, {})
    out = {}
    for a in ("US", "EU", "UN", "UK"):
        n = (sanc.get(a) or {}).get(iso)
        s = fixed.get(a) or ("targeted" if n else "none")
        out[a] = {"s": s, **({"n": int(n)} if n else {})}
    return out


def sanctions_pillar(st: dict, have_lists: bool):
    if not have_lists:
        return None
    top = max((C.STATUS_ORDER.index(r["s"]) for r in st.values()), default=0)
    pts = C.STATUS_POINTS[C.STATUS_ORDER[top]]
    n = sum(r.get("n", 0) for r in st.values())
    if top > 0 and n:
        pts += min(C.LISTINGS_BONUS_MAX, C.LISTINGS_BONUS_MAX * math.log10(1 + n) / 4)
    # each further authority with measures adds a little
    k = sum(1 for r in st.values() if r["s"] != "none")
    pts += 2 * max(0, k - 1)
    return min(100.0, pts)


def energy(d, iso, year):
    imp = scale(val(d, "fuel_imp", iso, year), "fuel_imp")
    exp = scale(val(d, "fuel_exp", iso, year), "fuel_exp")
    dep = max([x for x in (imp, exp) if x is not None], default=None)
    return mean([dep, scale(val(d, "elec", iso, year), "elec")], [0.7, 0.3])


def score(pillars: list):
    if sum(1 for p in pillars if p is not None) < C.MIN_PILLARS:
        return None
    return mean(pillars, C.WEIGHTS)


def summary(st: dict) -> tuple[str, str]:
    """(overall status, one-line summary) for the panel."""
    top = max((C.STATUS_ORDER.index(r["s"]) for r in st.values()), default=0)
    status = C.STATUS_ORDER[top]
    if status == "none":
        return status, "No country regime in force (US, EU, UN, UK)"
    by = [a for a, r in st.items() if r["s"] == status]
    n = sum(r.get("n", 0) for r in st.values())
    label = {"targeted": "Targeted measures", "sectoral": "Sectoral measures", "comprehensive": "Comprehensive sanctions"}[status]
    tail = f"; {n:,} listings" if n else ""
    return status, f"{label} ({', '.join(by)}){tail}"
