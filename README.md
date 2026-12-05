# EB Monitor

Weekly ranking engine for **Economic Bearings**: the top 5 banks and top 5 companies, ranked by the EB Method.
Every Monday at 7:00 am New York it publishes `docs/eb-monitor.json`, which the EB Monitor component on the website reads.

**Data URL for the Framer component:**
`https://raw.githubusercontent.com/Coorify-1/eb-monitor/main/docs/eb-monitor.json`

## The EB Method

Universe: shares listed in New York (NYSE, Nasdaq) worth more than $10bn, including foreign companies that file with the SEC (20-F, 40-F). Every figure comes from the companies' official filings.

Each pillar is scored 0–100 against peers (percentile; companies against their sector). The EB Score is the weighted average.

| Banking Monitor | Weight | Measured by |
|---|---|---|
| Valuation | 25% | Price / tangible book, P/E |
| Momentum | 25% | 12-month return skipping the last month, gap to the 200-day average |
| Capital | 20% | CET1 ratio, tangible equity / assets |
| Asset quality | 15% | Non-performing loans / loans, provisions / loans |
| Profitability | 15% | Return on equity, return on assets |

| Company Monitor (non-financial) | Weight | Measured by |
|---|---|---|
| Valuation | 30% | Free-cash-flow yield, EV / EBIT |
| Momentum | 30% | As above |
| Quality | 20% | Return on invested capital, stability of operating margin |
| Health | 20% | Net debt / EBITDA, Piotroski F-score, Altman Z-score |

Rules: a pick keeps its place while it stays in the top 10; at most 2 picks per country (and per sector for companies); a company needs data for at least 75% of the pillar weight. Settings live in `engine/config.py`.

The *why* and *risks* lines are generated from the numbers, not written by hand.

## Sources

- SEC EDGAR (company filings, public domain)
- Massive, free Stocks Basic plan (end-of-day prices; used to compute scores, raw prices are not published)
- Wikidata (CC0) for leaders, staff numbers and websites; portraits from Wikimedia Commons only under free licences, with credit
- FRED (St. Louis Fed) for the market regime; ECB reference rates (Frankfurter) for currency conversion

## How it runs

`.github/workflows/weekly.yml` runs every Monday and can also be started by hand (Actions → EB Monitor weekly → Run workflow).
Price history is kept on the `cache` branch so each week only fetches a few new days. The first run takes about 2 hours.

Secrets needed: `MASSIVE_API_KEY`, `SEC_CONTACT`.

Files published in `docs/`: `eb-monitor.json` (this week), `history/` (every week, for the track record), `eb-ranking-full.json` (top 30 scores), `CHECK.md` (weekly editorial check list with links to the sources).

Editorial corrections (CEO, chair, website, name, country, city) go in `data/overrides.json`; they win over automatic data.

**CEO photos.** Free portraits from Wikimedia Commons are added automatically, with credit. When none exists, `CHECK.md` links to the company's press / media page. The official portrait published there for the press can be added by hand in `data/overrides.json` (`ceo.photo`, `ceo.photoCredit`), after checking it is the right person and that editorial use is allowed. The engine resizes it, keeps it in `docs/ceo/` and credits it (for example "HSBC, press kit"). This is optional: without a photo the component shows the CEO's initials.

*Educational content ranked by a published method, not investment advice.*

## EB Companies (list of every listed company)

Every day `companies-daily.yml` publishes `docs/eb-companies.json`: every company and fund listed in the
United States, with its ticker, name and exchange (about 10,000 lines). Sources: SEC EDGAR
`company_tickers_exchange.json` and the Nasdaq Trader symbol directories (`nasdaqlisted.txt`, `otherlisted.txt`).
Warrants, rights, units, notes and preferred shares are left out. If a source is down, the old file is kept.

The EB Article Markets component reads it to find any company written by name in an article ("Anthropic", "Rocket Lab").

**Data URL for the Framer component:**
`https://raw.githubusercontent.com/Coorify-1/eb-monitor/main/docs/eb-companies.json`

## EB World Companies

Every company and fund listed in the UK, Europe (Germany, France, Netherlands, Belgium, Italy, Spain,
Switzerland, Nordics, Austria, Portugal, Ireland, Poland), Asia (Tokyo, Hong Kong, India, Shanghai, Shenzhen,
Korea, Taiwan, Singapore), the UAE (Abu Dhabi, Dubai), Russia (Moscow) and Australia.
Rebuilt every day at 21:23 UTC by `.github/workflows/world-daily.yml` (`python -m world.run`).

- Files: `docs/eb-companies-uk.json`, `-europe.json`, `-asia.json`, `-uae.json`, `-russia.json`, `-australia.json`
- Fields: `t` screener symbol (prices), `n` name, `x` exchange, `k` s / e / d,
  `y` Yahoo symbol (charts, empty for Russia and ADX), `mc` market cap (local currency), `c` country,
  `lg` logo id (`https://s3-symbol-logo.tradingview.com/<lg>.svg`)
- `docs/eb-meta-us.json`: screener symbol, logo id, market cap and sector of every US-listed share and fund
- Source: the TradingView stock screener (free, no key, not an official API). When a market
  fails or the list is 20 % smaller than the day before, the previous file is kept.
- Read by the Market Data page: "All stocks" tabs, search and stock card.

## EB Tax rules (gold calculator)

`docs/eb-tax-rules.json` holds the tax rules of the gold calculator (Metals component, "Tax residence"),
one entry per country with its official source. A scheduled task checks them again every quarter (8 January,
April, July and October) and updates the `checked` dates. Details in `tax/README.md`.
