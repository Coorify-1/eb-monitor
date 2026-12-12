# EB Country Risk

Weekly country scores for the Country Risk page. Output: `docs/eb-countries.json`
(the component's **Data URL**: `https://raw.githubusercontent.com/Coorify-1/eb-monitor/main/docs/eb-countries.json`).

Runs every Monday morning (workflow `EB Country Risk weekly`), or by hand from the Actions tab
(“Run workflow”). A change to `countries/regimes.json`, `config.py` or `measure.py` republishes at once.

## Method

Each pillar goes from 0 (lowest risk) to 100 (highest risk). All numbers are in `config.py`.

| Pillar | Weight | Data |
|---|---|---|
| Political stability | 20% | World Bank WGI: political stability (75%), voice and accountability (25%) |
| Security | 20% | Battle-related deaths per million, last 3 years (UCDP via World Bank, 50%), homicide rate (30%), WGI political stability (20%) |
| Economy and debt | 20% | IMF WEO, current year: government debt, inflation, growth, current account; World Bank: reserves in months of imports |
| Institutions | 15% | WGI: government effectiveness, regulatory quality, rule of law, control of corruption |
| Sanctions and trade | 15% | Level of the US, EU, UN and UK regimes + number of listings under each country regime |
| Energy and supply | 10% | Dependence on fuel (larger of fuel imports and fuel exports share, 70%), lack of electricity access (30%) |

Score = weighted mean of the pillars that have data (at least 4 of 6).
`prev` = score of the previous edition. Values older than 6 years are not used.

## Sanctions

- **Listings** are counted automatically from the official lists (OFAC SDN, EU consolidated list,
  UN Security Council list, UK Sanctions List), under country-named regimes only
  (terrorism, narcotics, cyber or human-rights lists are not counted for a country).
- **targeted** = a country regime with listings; **none** = no country regime.
- **sectoral** and **comprehensive** are set by hand in `countries/regimes.json`
  (checked 12 Dec 2026). Edit it when a regime changes.

## Files

- `countries/data/sources.json`: last good copy of every source (a source that fails is read again next week).
- `countries/data/history.json`: scores of past editions (two years) and the date of each sanctions change.

Information only. Not investment advice, not legal advice.
