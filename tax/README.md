# Gold calculator tax rules

`docs/eb-tax-rules.json` holds the tax rules used by the gold calculator in the
Metals component of Economic Bearings (section "Tax residence").
The component reads it from:

`https://raw.githubusercontent.com/Coorify-1/eb-monitor/main/docs/eb-tax-rules.json`

If the file cannot be read, the component falls back to the rules built into its code.

## What a rule describes

The tax paid by a **private person selling their own gold jewellery** (not a business,
not bullion bought to resell), in the country where they are tax resident.

| Field | Meaning |
|---|---|
| `rate` | Share of the **sale price** deducted automatically (0.065 = 6.5%). |
| `scrapRate` | Same, when the item is sold as scrap or broken gold. |
| `threshold`, `thresholdCur` | Sale price up to which no tax is due. Above it, `rate` applies if set, otherwise only `noteAbove` is shown. |
| `note`, `noteAbove`, `noteScrap` | Text shown to visitors, in `fr` and `en`. |
| `src` | Official source (tax administration, law text). Required for every rule except where none could be found, in which case the note must say "to be confirmed". |
| `checked` | Date of the last check, `YYYY-MM-DD`. The site shows the month and year. |

Taxes on the **gain** (sale price minus purchase price) are never computed, because the
calculator does not know the purchase price: the note explains the rule instead.

## Quarterly check (automatic)

A scheduled task runs on the 8th of January, April, July and October (10:13, Paris time),
after the year-end finance laws and the start of the UK tax year (6 April). For each country in the file it:

1. Searches the official source again (and recent news of a finance law changing it).
2. Changes a rule **only** when an official source confirms the change; otherwise keeps it.
3. Sets `checked` to the day of the check for every country it confirmed, and `updated` at the top.
4. Commits to `main` with a message listing what changed (or "no change").

A change of rate or threshold is listed in the commit message so it can be reviewed.
