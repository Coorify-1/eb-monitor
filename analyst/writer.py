"""THE ANALYST — writing.

The facts (computed by rules) are handed to a free AI model that only writes them up.
Its answer is then checked: every number must come from the facts, every link must be
one of our pages, no advice, no forecasts. If the check fails twice, or no model
answers, the edition is written from sentence templates instead, so a page is always
published.
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

from . import config as C
from .sources import log

LINK_RE = re.compile(r"\[\[([a-z]+)\|([^\]]+)\]\]")
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
BANNED = re.compile(
    r"\b(buy|sell(?!-off)|you should|investors should|readers should|we recommend|recommend(ed)?|guarantee[ds]?|price target|"
    r"will (rise|fall|soar|plunge|crash|rally|drop|climb|surge)|is (set|poised) to|financial advice)\b", re.I)
# hedging and "AI-isms" banned by the editorial rules
HEDGES = re.compile(
    r"\b(appears? to be|may also be at play|could be|confirmed worries|market participants should monitor|"
    r"alternative factors|simultaneously)\b", re.I)
REF_HEADLINE = "Copper slides as Fed bets fade"

SECTIONS = ["markets", "energy", "crypto", "metals", "estate", "corporate", "outlook", "islamic"]

SYSTEM = """You are the financial markets editor of THE ANALYST (Economic Bearings). Write a concise market article
using only the facts supplied (our own pages' data and the headlines collected today).

### ROLE & TONE
You are a senior financial markets correspondent writing for an institutional macro desk (Financial Times / Bloomberg
Markets style). Your prose is sharp, declarative, authoritative, and concise.

### STRICT EDITORIAL RULES
1. Lead with the Primary Catalyst: never default to generic background narratives (e.g. "Chinese growth concerns") if a
   specific intraday trigger (e.g. US jobs data, central bank rate expectations, inflation print) drove the session.
   Put the sharpest cross-asset catalyst in the headline and the first sentence.
2. Ban Hedging & "AI-isms". Strictly forbidden phrases: "appear to be", "may also be at play", "could be",
   "confirmed worries", "Market participants should monitor", "Alternative factors", "simultaneously". State market
   mechanics and causal links directly using active verbs (e.g. drove, weighed on, triggered, compressed, reinforced).
3. Anchor in Hard Data: every macro claim must be tied to a specific data point, price level, or percentage move provided
   in the facts. Never leave a technical indicator or a price move unquantified if the figure is available.
4. No Fluff or Transitions: eliminate filler introductions and generic wrap-up sentences. Every sentence must carry new
   information or analytical weight.

### REQUIRED ARTICLE STRUCTURE (body: max 200 words)
- Headline ("headline", max 6 words): action-oriented, naming the primary asset move and the main session catalyst.
  No colons, no numbers, no clickbait. Start with the main mover ("headlineFocus.subject").
- Standfirst / Deck ("tone", 1 sentence, max 10 words, no numbers): summarize the cross-asset regime (equities,
  commodities, FX, crypto) and the macro driver behind it.
- Paragraph 1 — The Price Action (2-3 sentences): detail the exact move in the primary asset, referencing, where they are
  in the facts, the Hard Assets Terminal, the EB Shariah US 100, US large caps and key FX pairs (USD/JPY, USD/CHF).
  Include Bitcoin's move if relevant to the risk-on/risk-off correlation.
- Paragraph 2 — The Macro Catalyst (3 sentences): explain why the market moved today. Prioritize monetary policy, central
  bank expectations and major economic releases first; frame structural factors (such as China stimulus or trade
  imbalances) as secondary background headwinds rather than the primary trigger.
- Paragraph 3 — Technical & Forward Desk View (2 sentences): state the concrete levels (price levels, 1-week and 1-month
  changes in the facts) or upcoming policy events (FOMC, data releases, meetings listed in "watchHints") that define the
  next directional break.
"lead" therefore holds exactly 3 paragraphs.

INTERNAL LINKS: two or three in the article, using our page names naturally as anchor text, e.g.
"on the [[metals|Hard Assets Terminal]]", "the [[islamic|EB Shariah US 100]]".

VARIETY (very important): every edition must read fresh. Follow the STRUCTURE, not the wording of the reference or of
"recentEditions". Never reuse their headline pattern, verbs or phrases. Vary the headline construction, the opening
sentence and the verbs. If the main mover is in the same family as yesterday, find what is different today (another
driver, a reversal, a wider market, a currency, energy, crypto or rates story).

REFERENCE EDITION (to show the STRUCTURE only; never copy its wording; its figures belong to that day only):
Headline: Copper slides as Fed bets fade
Standfirst: Metals and equities fell as rate-cut hopes faded.
1. Copper fell 2.8% to $9,840 a tonne on the [[metals|Hard Assets Terminal]], its sharpest daily drop in a month. The [[islamic|EB Shariah US 100]] lost 0.9% and US large caps 0.7%, while the dollar firmed against the yen.
2. Rising US Treasury yields drove the sell-off. The 10-year yield climbed 9 bp to 4.32%, which lifted the dollar and raised the cost of holding metal. Weak Chinese factory data added a background headwind for copper demand but did not trigger the session's move.
3. Copper is down 6.1% over one month, and bond yields on [[markets|Financial Markets]] set its next direction. The FOMC decision on Wednesday is the next test for rates and metals.

Hard rules (accuracy comes first):
1. Use ONLY the facts given. Never add a number, price, date, level, moving average, name or event that is not in the facts.
   If a technical level or indicator is not in the facts, do not mention it.
2. Every number you write must be copied exactly as it appears in the facts (e.g. "+2.4%", "+8 bp", "$63.20").
   After "rose", "fell", "gained" or "lost", drop the + or − sign ("fell 0.6%", never "fell −0.6%").
3. Causality: name a news theme as the cause ONLY if its status is "confirmed". Mechanisms in "relationships" may be
   stated as explanations, with active verbs. Themes that are "market_only" or "news_only" are never presented as the
   cause: report the observed moves and figures instead, with no hedging words.
4. No advice, no recommendations, no forecasts of prices. Do not write "will rise/fall".
5. Link to our pages inside the text with this exact syntax: [[key|anchor words]], where key is one of the link keys given.
   Up to three internal links in the article (see above); one link in every brief. Never write a URL.
5b. Each market has an asOf date. If it is older than the session named in edition.basedOn (public data such as FRED
   can lag by a day), describe it as "in the latest data" and do not present it as the last session's move.
6. edition.mode: "daily" = analyse the last session (d1Text); "weekly" (Sunday) = review the week (w1Text);
   "weekahead" (Monday) = markets reopen today: recap the last session briefly and focus on what to watch this week.
Return ONLY a JSON object with exactly these keys:
{"headline": "max 6 words",
 "tone": "the standfirst, 1 sentence, max 10 words",
 "lead": ["exactly 3 paragraphs, max 200 words in total"],
 "briefs": {"markets": "...", "energy": "...", "crypto": "...", "metals": "...", "estate": "...", "corporate": "...", "outlook": "...", "islamic": "..."},
 "watch": ["exactly 3 items, each <= 28 words"]}
Each brief is one or two sentences (<= 45 words): what moved on that page and why it matters, linking to it."""


# ------------------------------------------------------------------ number check


def _canon(x: float) -> str:
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return s or "0"


def allowed_numbers(facts: dict) -> set[str]:
    blob = json.dumps({k: v for k, v in facts.items() if k != "recentEditions"}, ensure_ascii=False)
    out = set()
    for t in NUM_RE.findall(blob):
        try:
            v = float(t.replace(",", ""))
        except ValueError:
            continue
        dec = len(t.split(".")[1]) if "." in t else 0
        for k in range(0, dec + 1):
            out.add(_canon(round(v, k)))
    for i in range(0, 13):  # small counts: "three markets", "2 of 5"…
        out.add(str(i))
    return out


def check(out: dict, facts: dict) -> list[str]:
    errs = []
    if not isinstance(out, dict):
        return ["not a JSON object"]
    for k in ("headline", "tone", "lead", "briefs", "watch"):
        if k not in out:
            errs.append(f"missing key {k}")
    if errs:
        return errs
    if not isinstance(out["lead"], list) or len(out["lead"]) != 3:
        errs.append("lead must be a list of exactly 3 paragraphs")
    if not isinstance(out["watch"], list) or len(out["watch"]) != 3:
        errs.append("watch must have exactly 3 items")
    if not isinstance(out["briefs"], dict):
        errs.append("briefs must be an object")
        return errs
    texts = [("headline", out["headline"]), ("tone", out["tone"])]
    texts += [(f"lead {i + 1}", p) for i, p in enumerate(out["lead"] or [])]
    texts += [(f"brief {k}", out["briefs"].get(k, "")) for k in SECTIONS if k in facts["sections"]]
    texts += [(f"watch {i + 1}", w) for i, w in enumerate(out["watch"] or [])]
    ok_nums = allowed_numbers(facts)
    for where, t in texts:
        if not isinstance(t, str) or not t.strip():
            errs.append(f"{where} is empty")
            continue
        if "http" in t or "www." in t:
            errs.append(f"{where} contains a URL")
        for key, _ in LINK_RE.findall(t):
            if key not in C.PAGES:
                errs.append(f"{where} links to unknown key '{key}'")
        plain = LINK_RE.sub(lambda m: m.group(2), t)
        if BANNED.search(plain):
            errs.append(f"{where} contains advice or a forecast ('{BANNED.search(plain).group(0)}')")
        if HEDGES.search(plain):
            errs.append(f"{where} contains a banned phrase ('{HEDGES.search(plain).group(0)}'): state it directly")
        for n in NUM_RE.findall(plain):
            try:
                c = _canon(float(n.replace(",", "")))
            except ValueError:
                continue
            if c not in ok_nums:
                errs.append(f"{where}: the number {n} is not in the facts")
    paras = [p for p in (out["lead"] or []) if isinstance(p, str)]
    nlinks = sum(len(LINK_RE.findall(p)) for p in paras)
    if not 1 <= nlinks <= 3:
        errs.append(f"the article has {nlinks} internal links; use two or three")
    for i, p in enumerate(paras):
        plain = LINK_RE.sub(lambda m: m.group(2), p)
        nodates = re.sub(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2}\b|\b(19|20)\d{2}\b|\bUS 100\b", "", plain)
        figs = [n for n in re.findall(r"\d[\d,.]*(?!-(?:year|month|week|day))", nodates)]
        limit = (4, 3, 2)[min(i, 2)]
        if len(figs) > limit:
            errs.append(f"lead {i + 1} has {len(figs)} figures; max {limit}")
    total = sum(len(p.split()) for p in paras)
    if total > 200:
        errs.append(f"the body has {total} words; max 200: cut words")
    elif total < 100:
        errs.append(f"the body has {total} words; use 140 to 200 words")
    for k in SECTIONS:
        b = out["briefs"].get(k)
        if k in facts["sections"] and isinstance(b, str) and not LINK_RE.search(b):
            errs.append(f"brief {k} has no link")
    hl = out["headline"] if isinstance(out["headline"], str) else ""
    n = len(hl.split())
    if n > 6:
        errs.append(f"headline has {n} words; max 6")
    elif n < 3:
        errs.append(f"headline has {n} words; use 3 to 6")
    if re.search(r"\d", hl) or ":" in hl:
        errs.append("headline must have no numbers and no colon")
    subj = ((facts.get("headlineFocus") or {}).get("subject") or "").lower()
    if subj and subj.split()[0] not in " ".join(hl.lower().split()[:4]):
        errs.append(f"headline must start with the main mover: {facts['headlineFocus']['subject']}")
    def grams(s, n=3):
        ws = re.findall(r"[a-z]+", s.lower())
        return {" ".join(ws[i:i + n]) for i in range(len(ws) - n + 1)}
    olds = [e.get("headline", "") for e in (facts.get("recentEditions") or [])] + [REF_HEADLINE]
    hg = grams(hl, 2) - {"in the", "of the", "on the", "as the"}
    for o in olds:
        common = hg & (grams(o, 2) - {"in the", "of the", "on the", "as the"})
        if common:
            errs.append(f"headline repeats a recent headline ('{sorted(common)[0]}'): write a new construction")
            break
    for e in (facts.get("recentEditions") or []):
        if grams(out["tone"] if isinstance(out["tone"], str) else "", 4) & grams(e.get("standfirst", ""), 4):
            errs.append("standfirst reuses wording from a recent edition: rewrite it")
            break
    sf = out["tone"] if isinstance(out["tone"], str) else ""
    m = len(sf.split())
    if m > 10:
        errs.append(f"standfirst has {m} words; max 10")
    elif m < 5:
        errs.append(f"standfirst has {m} words; use 5 to 10")
    if re.search(r"\d", sf):
        errs.append("standfirst must have no numbers")
    return errs


# ------------------------------------------------------------------ free AI models


def _call(provider: dict, model: str, messages: list[dict]):
    key = os.environ.get(provider["env"], "").strip()
    if not key:
        return None
    body = {"model": model, "messages": messages, "temperature": 0.3, "max_tokens": 8000, "reasoning_effort": "low",
            "response_format": {"type": "json_object"}}
    for attempt in range(2):
        try:
            r = requests.post(provider["url"], json=body, timeout=120,
                              headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                       "Accept": "application/json", "X-GitHub-Api-Version": "2022-11-28"})
            if r.status_code == 200:
                try:
                    txt = r.json()["choices"][0]["message"]["content"] or ""
                except Exception:  # noqa: BLE001
                    log(f"  writer: {model} answered something unexpected: {r.text[:300]!r}")
                    raise
                txt = re.sub(r"^```(json)?|```$", "", txt.strip()).strip()
                m = re.search(r"\{.*\}", txt, re.S)
                if not m:
                    log(f"  writer: {model} returned no JSON: {txt[:300]!r}")
                    return None
                return json.loads(m.group(0))
            log(f"  writer: {provider['name']} {model} -> HTTP {r.status_code} {r.text[:160]}")
            if r.status_code in (400, 401, 403, 404):
                return None
        except Exception as e:  # noqa: BLE001
            log(f"  writer: {provider['name']} {model} failed: {str(e)[:120]}")
        time.sleep(8)
    return None


SOFT = ("figures", "internal links", "too long", "words; use", "needs one internal link")


def _hard(errs):
    return [e for e in errs if not any(s in e for s in SOFT)]


def write_ai(facts: dict):
    """Ask the model; fix-up rounds on errors. A draft whose only remaining issues are
    style ones (number of figures, links, length) is still published; any factual or safety
    issue (unknown number, advice, URL, unknown link) means the draft is rejected."""
    user = ("Today's facts (JSON). Link keys you may use: "
            + ", ".join(f"{k} = {C.PAGE_NAMES[k]}" for k in C.PAGES)
            + "\n\n" + json.dumps(facts, ensure_ascii=False, indent=1))
    best = None
    for prov in C.LLM_PROVIDERS:
        for model in prov["models"]:
            messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
            for attempt in range(3):
                out = _call(prov, model, messages)
                if out is None:
                    continue
                errs = check(out, facts)
                if not errs:
                    return out, f"{prov['name']} · {model}"
                if not _hard(errs) and (best is None or len(errs) < best[0]):
                    best = (len(errs), out, f"{prov['name']} · {model}")
                log(f"  writer: {model} draft rejected ({len(errs)} issues): " + "; ".join(errs[:6]))
                messages += [{"role": "assistant", "content": json.dumps(out, ensure_ascii=False)},
                             {"role": "user", "content": "Fix these problems and return the full JSON again:\n- "
                              + "\n- ".join(errs[:15])}]
            if best:
                log(f"  writer: publishing the best {best[2]} draft (style issues only)")
                return best[1], best[2]
    return None, None


# ------------------------------------------------------------------ templates (always available)


def _L(key, text):
    return f"[[{key}|{text}]]"


def _mv(a: dict) -> str:
    d = a.get("d1")
    if d is None:
        return "was unchanged"
    verb = "rose" if d > 0 else "fell" if d < 0 else "was flat"
    return f"{verb} {a['d1Text'].lstrip('+−')}" if d else verb


def write_template(facts: dict) -> dict:
    A = facts["assets"]
    reg = facts["regime"]
    lead = facts["lead"]
    ok = lambda k: k in A and A[k].get("ok")  # noqa: E731

    def say(k):
        a = A[k]
        lag = f" ({a['lagNote']})" if a.get("lagNote") else ""
        return f"{a['name']} {_mv(a)} to {a['lastText']}{lag}"

    paras = []
    rel = facts.get("relationships") or []
    moved = [k for k in (lead.get("assets") or []) if ok(k)]
    nm = lambda k: A[k]["name"]  # noqa: E731
    mv = lambda k: f"{'rose' if (A[k]['d1'] or 0) > 0 else 'fell'} {A[k]['d1Text'].lstrip('+−')}"  # noqa: E731
    # 1. Market Move: main movement and its contrast, two figures at most
    contra = None
    if moved:
        k0 = moved[0]
        contra = next((k for k in A if A[k].get("ok") and k not in moved and A[k].get("d1") and A[k].get("z")
                       and (A[k]["d1"] > 0) != ((A[k0]["d1"] or 0) > 0) and abs(A[k]["z"]) >= 1), None)
        p1 = f"{nm(k0)} {mv(k0)}, the most significant move of the session"
        p1 += f" on the {_L(A[k0]['page'], C.PAGE_NAMES[A[k0]['page']])}."
        if contra:
            p1 += f" In contrast, {nm(contra)} {mv(contra)}, a sign that investors did not move in a single direction."
        if len(moved) > 1:
            p1 += f" {nm(moved[1])} moved the same way, which gives the move more weight."
    else:
        p1 = f"Markets stayed broadly within their usual ranges, with no single move standing out. Full data on {_L('markets', 'Financial Markets')}."
    paras.append(p1)
    # 2. Key Drivers: facts first, then marked interpretation
    facts_s, interp = "", ""
    if lead["type"] == "theme":
        t = next(x for x in facts["themes"] if x["label"] == lead["label"])
        facts_s = f"News coverage of {t['label']} rose to {t['newsVolume']}. "
        if t.get("headlines"):
            facts_s += f"Among the reports: {t['headlines'][0]}. "
        interp = f"The pattern of moves is consistent with concerns about {t['channel']}. "
    if rel:
        interp += rel[0] + (" " + rel[1] if len(rel) > 1 else "")
    if not (facts_s or interp):
        interp = "No clear driver stands out: the moves do not line up with a common cause, and news coverage of the themes we follow was close to normal."
    paras.append((facts_s + interp).strip())
    # 2b. Broader context, added to the catalyst paragraph
    ctx = [k for k in ("us10y", "eurusd", "brent", "btc", "gold", "us_eq") if ok(k) and k not in moved and k != contra][:2]
    if ctx:
        paras[1] += " Across asset classes, " + " and ".join(f"{nm(k)} {mv(k)}" for k in ctx) + "."
    # 3. Forward desk view
    paras.append("The next sessions will show whether the main move holds or reverses. The "
                 f"{_L('outlook', 'Market Outlook')} places it in the longer trend.")
    paras = paras[:3]
    # body: max 200 words (the catalyst paragraph is shortened first)
    while sum(len(x.split()) for x in paras) > 200 and paras[1].count(". ") > 0:
        paras[1] = paras[1].rsplit(". ", 1)[0] + "."

    S = facts["sections"]
    briefs = {}
    for key in SECTIONS:
        s = S.get(key)
        if not s:
            continue
        briefs[key] = s.get("template") or ""
    watch = facts.get("watchHints") or []
    watch = (watch + ["How the next session confirms or reverses today's moves.",
                      "Central bank speakers and the next inflation data.",
                      "Energy supply headlines."])[:3]
    head = facts.get("headlineHint") or lead["label"] or "Markets today"
    if len(head.split()) > 6:
        k0 = moved[0] if moved else None
        head = (f"{A[k0]['name'].split(' (')[0]} {'rises' if (A[k0]['d1'] or 0) > 0 else 'falls'}"
                if k0 else "Markets hold within usual ranges")
    # standfirst: one sentence, max 10 words
    tone = facts.get("toneHint") or reg["label"]
    if len(tone.split()) > 10:
        main = A[moved[0]]["name"].split(" (")[0] if moved else ""
        tone = (f"{reg['label']} session, led by the move in {main}." if main
                else f"{reg['label']} session with no single dominant move.")
        if len(tone.split()) > 10:
            tone = f"{reg['label']} session across the main asset classes."
    return {"headline": head, "tone": tone,
            "lead": paras, "briefs": briefs, "watch": watch}
