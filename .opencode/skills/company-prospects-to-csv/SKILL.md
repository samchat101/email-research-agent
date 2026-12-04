---
name: company-prospects-to-csv
description: Research one company at a time (finding Corporate Communication, Marketing, PR, Brand, or leadership contacts without needing person names upfront) and prepend all discovered contacts to results/prospects.csv with newest entries at the top.
---

# Company Prospects to CSV Skill

When the user gives a company name (and optionally domain, region, or target departments):

## 1. Research Workflow (Credit-Smart)
1. Identify the official domain (if not provided, find it via Firecrawl search) and detect the company's **Region / State** (e.g., West Bengal, Odisha, Maharashtra) from its HQ/corporate office.
2. Run free DNS check from the project root: `uv --directory mcp/hunter_mcp run cli.py dns <domain>`.
3. Use Firecrawl search & scrape to find people in Corporate Communication, Marketing, PR, Brand, Corporate Affairs, or Investor Relations (or whichever department the user asked for).
   - **Select ONLY the top 4 to 5 senior decision-makers.** Prioritize Head / Lead / VP / AVP / Director / GM / DGM / AGM / Chief roles. Avoid junior executives and pure field sales unless no senior comms/marketing person exists.
   - Search `"<Company Name>" "Corporate Communication" OR "Marketing" OR "PR" OR "Brand" site:linkedin.com/in`
   - Search `<domain>` contact, media/press, investor, and leadership pages, plus annual report / press release PDFs.
4. Run ONE Hunter domain search (`uv --directory mcp/hunter_mcp run cli.py domain-search <domain>`) to capture the verified domain email pattern, `accept_all` (catch-all) status, and any listed personal/department emails.
   - Do NOT call `email-finder` or `email-verifier` automatically unless the user explicitly asks.

## 2. Anti-Hallucination Rules
- Never fabricate an email or label an inferred pattern as confirmed.
- **Exclude all generic/role-based emails** (`info@`, `sales@`, `investors@`, `marketing@`, `contact@`, `support@`, `hr@`) — never put them in `_batch.json` or the CSV.
- Set `Status` strictly to one of:
  - `Confirmed Public` (explicitly published alongside person's name)
  - `Hunter Listed` (returned directly by Hunter)
  - `Pattern Candidate (Unverified)` (person confirmed at company via LinkedIn/web + verified domain pattern applied)
  - `Corporate General` (e.g., marketing@, info@, corpcomm@)

## 3. Save to Master CSV (Newest at Top)
- Write the company's discovered contacts to a temporary JSON file `results/_batch.json` using all 11 fields (`Company`, `Region`, `Website`, `Person_Name`, `Designation`, `Department`, `Email`, `Status`, `Catch_All`, `Source_URL` — `Date` is auto-added by the script). Keep the batch to at most 5 rows.
- Run `uv run python scripts/add_prospects.py results/_batch.json` and then delete `results/_batch.json`. The script automatically drops generic/role-based rows and caps each batch at 5 rows.
- Never manually edit or overwrite `results/prospects.csv` directly.
- Show a clean summary table in chat confirming the rows saved to `results/prospects.csv`.
