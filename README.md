# Corporate FD Rate Intelligence - MVP (Sberbank India)

A focused, presentation-ready version of the Corporate FD Rate Analytics application: three screens, one Raw / Live switch,
GigaChat-powered answers. Every number comes from tested calculations on official bank rates; the AI explains, it never invents.

## The three screens
| Tab | What it gives you |
|---|---|
| **Overview** | Headline answer for the selected amount and deposit period (Sberbank rate, rank, gap to the market median, increase needed to be #1, position), key findings, Sberbank's competitive position, and the data in use |
| **Analytics** | 10 charts in 4 tabs - **Market position**: Sberbank vs the market by period, gap to the market median for every amount and period. **Bank comparison**: all banks by period (including 60/75/89/90/91/120 days), rates by bank, each bank's published rates across the range. **Sberbank pricing**: rate by deposit size, rate by period for each size (the reference workbook's Sheet1 charts). **Pricing what-if**: increase needed to be #1, rank and cost after a rate change (slider) |
| **AI Assistant** | Plain-English questions, verified answers with charts, and suggested follow-up questions |

Every chart has hover tooltips with exact values, zoom in / out / reset, drill-down (click a period, heatmap cell, deposit size or bank), a **Download** menu (PNG, SVG, and an interactive HTML file that keeps hover and zoom and works offline), **Ask AI** (answers from that chart's own data and the current filters) and a **Help (?)** button explaining what it
shows, how it is calculated, which filters apply and how to read it. Everyone has the same access - there are no admin roles.

**Raw / Live switch (top right)** applies to every screen, chart, filter and AI answer:
- **Raw** - the reference workbook shared by the business (`samples/raw_standard.csv`).
- **Live** - the latest published refresh from the official bank websites. Live data is collected by the scheduled job
  (`run_refresh_silent.bat`, Windows Task Scheduler) - there is no operations screen in the MVP. A run with flags waits for review and can
  be approved from the command line: `python -m src.main approve RUN_ID`.

**Filters** (shared by Overview and Analytics): deposit amount, deposit period, deposit type (callable / non-callable / best rate of each bank),
banks to compare (multi-select with Select all / Deselect all) and "Include rates from".

**Amount buckets** (`config/amount_buckets.yaml`): < 3, 3-5, 5-10, 10-25, 25-50, 50-100 and 100+ Rs crore, each valued at a representative
deposit amount. A bank's value is its exact published rate for that deposit - never averaged; if its rate changes inside the bucket the
range is shown ("varies"). The rate ladder shows every original slab.

## Run it (Windows)
```
cd C:\Users\<you>\OneDrive\FD_Rate_Analysis_MVP
pip install -r requirements.txt
copy .env.example .env          (add the GigaChat URL and certificate paths; keys stay in .env only)
run_ui.bat                      -> opens http://localhost:8000
```
Without GigaChat settings the app runs with built-in rules (answers built directly from the computed facts). Node.js is not needed: the
built front end is in `web/dist` (to change the UI: `cd web && npm install && npm run build`). Tests: `run_tests.bat`.

## Folder map
```
config/       banks.yaml (banks and sources), amount_buckets.yaml (dashboard buckets), semantic_layer.yaml (assistant queries)
src/api/      routes.py (server), web.py (app state + AI Assistant), market_api.py (every chart + Ask AI), security.py
src/domain/   market.py (comparisons), market_charts.py, buckets.py, analytics.py, charts.py, raw_workbook.py, validation.py
src/agent/    analyst (AI Assistant), market_qa (Ask AI), supervisor + collector (scheduled live refresh)
src/llm/      GigaChat client (mutual TLS) + offline rules      src/nl2sql/  checked, read-only queries used by the assistant
src/scrapers/ one scraper per bank (used by the scheduled refresh)
web/src/      App.jsx, pages/Overview.jsx, pages/Analytics.jsx, pages/Assistant.jsx, components/ (charts, filters, Help, Ask AI)
tests/        automated tests (python -m pytest)
```

## What was removed from the full application
Admin screens (banks & users), duplicate charts, sign-in and roles, Data operations, Bank health, Standard data, Excel / CSV export, the separate
"Ask the data" page (the AI Assistant uses the same checked query engine) and the other pages. The live refresh pipeline and scrapers
are unchanged and run on schedule.

## Optional add-on: check connection
"Check connection" (Overview, Data in this view) runs the same check as the main project's Operations > Check connection (`src/tools/preflight.py`, an identical file). It opens every enabled bank page in config/banks.yaml once and reports it as OK (Reachable) or Blocked, with the reason. TLS verification stays on; behind a corporate proxy the check uses the Windows certificate store. Switch off with `LINK_CHECK=false` in .env; remove by deleting src/api/links_api.py and web/src/components/LinkCheck.jsx.
