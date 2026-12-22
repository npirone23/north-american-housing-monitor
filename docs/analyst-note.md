# Daily analyst note: instructions for the scheduled review

A scheduled Claude task runs each night at 11:17 PM (Toronto). GitHub often starts the 6 AM data
refresh many hours late, so the task runs late enough to follow it. It
reads the day's data and writes a short analyst note that appears at the top of the Daily Market
Brief page.

## Inputs (read these, nothing else is needed)
- `site/data/briefs/index.json`: newest entry first. Use its `date` as TODAY.
- `site/data/briefs/<TODAY>.json`: the rule-based brief (lede, key numbers, sections, watch list,
  `changes.items` = new releases and revisions since the previous edition).
- `site/data/dashboard.json`: full data. `series[key].stats` holds latest, latest_date, previous,
  yoy_chg, percentile; `risk.CA` / `risk.US` hold the index, categories and indicator scores;
  `breadth`, `compare`, `policies.items` as used on the site.
- The previous note, if any: `site/data/briefs/<previous date>.note.json`, to avoid repeating it.

## Output
Write `site/data/briefs/<TODAY>.note.json`:
```json
{"date": "<TODAY>", "written_at": "<UTC ISO time>", "author": "Claude (scheduled review)",
 "headline": "<one sentence, the single most important thing today>",
 "paragraphs": ["<2 to 5 short paragraphs>"],
 "watch": ["<0 to 4 items to watch next, each tied to a named indicator or dated event>"]}
```
Then run `python pipeline/check_note.py <TODAY>`; it must print OK.

## Rules
- Real data only. Every number you write must come from the files above, with its period
  (e.g. "October 2026", "Q2 2026"). Never invent, estimate or recall numbers from memory.
- Lead with what is new: if `changes.items` lists new releases, interpret those first. If nothing
  new was released, say so in one sentence and focus on the most decision-relevant standing signal.
- Interpret, don't just restate: say what moved, whether it confirms or contradicts the housing
  risk picture, and which indicators disagree.
- Correlation is not causation. Say "coincides with" unless an official source states a cause.
- No forecasts, price targets or investment advice. No language like "crash" or "bubble will burst".
- Canada first; mention the U.S. only when its data changed or the comparison matters today.
- Do not describe GTA or any single metro as national. Name the geography.
- Plain English, 120 to 260 words in total for headline plus paragraphs.
- Only change files under `site/data/briefs/`. Do not edit code, data CSVs or the rule-based brief.
