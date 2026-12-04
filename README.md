# Public-Domain B2B Contact Discovery

**An agentic research workflow built with OpenCode, MCP, and reusable skills — not another brittle scraper.**

---

## Executive Abstract

Most B2B contact "scrapers" are long chains of CSS selectors and regexes that break the moment a site changes its markup, introduces a CAPTCHA, or renders contact data client-side. They also tend to confuse *finding a page* with *establishing a fact*, which is how unverified guesses end up in a CRM.

This project takes a different approach. **OpenCode** acts as the agentic IDE: it plans the research, chooses tools, reads evidence, and explains its confidence. **MCP (Model Context Protocol)** exposes deterministic capabilities — DNS/MX inspection and Hunter.io enrichment — as typed tools over `stdio`. **Reusable skills** encode the research methodology itself: what to search, which sources count as evidence, when to spend a credit, and how to label a result. A small Python utility handles the one thing an LLM should never do freehand: appending rows to a CSV without corrupting it.

The result is a workflow that is **auditable, portable, and credit-aware**. Every email is either confirmed by a public source, returned by Hunter, or explicitly marked as an unverified pattern — never silently invented.

| Concern | Typical scraping script | This workflow |
| --- | --- | --- |
| Site redesign | Breaks silently | Agent re-plans and reads the new page |
| Evidence | Implicit / lost | Source URL + status on every row |
| Cost control | Unpredictable API calls | Free DNS gate, then minimum Hunter calls |
| Output | Ad-hoc JSON/CSV | Deterministic, deduplicated master CSV |
| Reuse | Copy-paste per target | Skills are versioned instructions |

---

## Key Capabilities

### 1. Anti-hallucination evidence rules
Every contact is classified with an explicit status, never presented as more certain than it is:

- `Confirmed Public` — the email is published alongside the person's name.
- `Hunter Listed` — Hunter returned the address directly.
- `Pattern Candidate (Unverified)` — the person is confirmed at the company, but the address is an inferred pattern and is labelled as such.
- `Corporate General` — a role inbox such as `info@` or `press@` (excluded from person-level CSV rows).

The agent is instructed to distinguish a *confirmed address* from a *pattern inference*, and to surface the catch-all (`accept_all`) risk when a domain accepts every address.

### 2. Free DNS / MX pre-check
Before a single Hunter credit is spent, `check_domain_mail_setup` resolves **MX** and **SPF** records and infers the mail provider (Google Workspace, Microsoft 365, Zoho, and others). If a domain publishes no MX records, it does not receive mail — and enrichment is skipped. This check is free and fast.

### 3. Credit-conscious Hunter enrichment
Hunter is used in escalating order, and only as far as needed:

1. `hunter_domain_search` — one call for the domain pattern, catch-all status, and listed employees.
2. `hunter_email_finder` — only when a named person still has no address.
3. `hunter_email_verifier` — only for a strong candidate on a non-catch-all domain.

### 4. CRM-ready, newest-on-top CSV export
`scripts/add_prospects.py` is the single writer for the master file. It:

- normalises the 11-column schema,
- drops generic/role-based inboxes,
- deduplicates by `(company, email)`,
- caps each batch at five rows,
- prepends new contacts so the newest research is always at the top.

The agent never edits `results/prospects.csv` directly.

---

## Architecture

```text
┌──────────────────────────────────────────────────────────────────────┐
│                         OpenCode (Agentic IDE)                       │
│   Plans the task · selects skills · reads evidence · reports status  │
└───────────────┬──────────────────────────────────┬───────────────────┘
                │ loads                            │ calls (MCP / stdio)
                ▼                                  ▼
┌───────────────────────────────┐   ┌──────────────────────────────────┐
│ Skills (.opencode/skills)     │   │ Tools                            │
│                               │   │                                  │
│ • find-professional-email     │   │ • Firecrawl  → public web, PDFs, │
│   single named person         │   │                contact pages     │
│                               │   │ • hunter_mcp → DNS/MX + SPF      │
│ • company-prospects-to-csv    │   │                (free)            │
│   department discovery,       │   │              → Hunter domain     │
│   batch export                │   │                search / finder   │
└───────────────┬───────────────┘   └────────────────┬─────────────────┘
                │                                    │
                └────────────────┬───────────────────┘
                                 ▼
                 ┌───────────────────────────────┐
                 │ Structured report in chat     │
                 │ (status + source + confidence)│
                 └───────────────┬───────────────┘
                                 ▼
                 ┌───────────────────────────────┐
                 │ scripts/add_prospects.py      │
                 │ → results/prospects.csv       │
                 │   newest rows on top          │
                 └───────────────────────────────┘
```

---

## Project Structure

```text
email-research-agent/
├── .env.example                     # HUNTER_API_KEY placeholder
├── .gitignore                       # secrets, results, caches
├── opencode.json                    # project MCP registration
├── README.md
├── docs/
│   └── opencode-setup-reference.json  # sanitized plugins + MCP reference
├── .opencode/
│   └── skills/
│       ├── find-professional-email/
│       │   └── SKILL.md             # single-person lookup methodology
│       └── company-prospects-to-csv/
│           └── SKILL.md             # department discovery + batch export
├── mcp/
│   └── hunter_mcp/
│       ├── pyproject.toml
│       ├── uv.lock
│       ├── server.py                # MCP server (stdio)
│       ├── cli.py                   # same tools from the shell
│       └── src/hunter_mcp/
│           └── __init__.py
├── scripts/
│   └── add_prospects.py             # deterministic CSV writer
└── results/                         # git-ignored, local only
    └── prospects.csv
```

---

## Quickstart Setup

### Prerequisites

- **Python 3.12+**
- **[uv](https://docs.astral.sh/uv/)** — Python package and project manager
- **[OpenCode](https://opencode.ai)** — agentic IDE
- A **Hunter.io API key** (free tier is sufficient for evaluation)
- A **Firecrawl** integration configured in OpenCode for public-web research

### 1. Clone and install the MCP server

```bash
git clone https://github.com/<your-username>/email-research-agent.git
cd email-research-agent

cd mcp/hunter_mcp
uv sync
cd ../..
```

### 2. Configure the API key

```bash
cp .env.example .env
```

Edit `.env` and set:

```dotenv
HUNTER_API_KEY=your_hunter_api_key_here
```

`.env` is git-ignored. Never commit it.

### 3. Register the MCP server

The project-level `opencode.json` registers the `hunter-research` server with a path relative to the project root, so it works after cloning without edits:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "hunter-research": {
      "type": "local",
      "command": [
        "uv",
        "--directory",
        "mcp/hunter_mcp",
        "run",
        "server.py"
      ],
      "enabled": true
    }
  }
}
```

If your OpenCode build does not launch local MCP servers from the project root, replace `mcp/hunter_mcp` with the absolute path to your clone (on Windows, use forward slashes such as `D:/tools/email-research-agent/mcp/hunter_mcp`).

A sanitized reference containing the plugin list and MCP structure is available at [`docs/opencode-setup-reference.json`](docs/opencode-setup-reference.json).

### 4. Load the skills

Skills live in `.opencode/skills/` and are discovered automatically when OpenCode opens the project. No global install is required.

### 5. Verify

Restart OpenCode, then run a free check:

```bash
cd mcp/hunter_mcp
uv run cli.py dns example.com
```

You should see MX records, SPF records, and an inferred mail provider — no Hunter credits consumed.

---

## Usage Examples

### Single-person lookup

> Find the public email for **Jane Doe**, Head of Procurement at **Acme Industrial** (`acme-industrial.example.com`).

The `find-professional-email` skill will:

1. run the free DNS/MX check,
2. search public pages, press releases, and PDFs for the name and domain,
3. use Hunter only if the address is still unconfirmed,
4. return a report like:

```text
Target:        Jane Doe | Head of Procurement | Acme Industrial | acme-industrial.example.com
Best Email:    jane.doe@acme-industrial.example.com
Status:        Confirmed Public
Mail Setup:    Google Workspace · not catch-all
Source:        https://acme-industrial.example.com/leadership
Next Step:     Verify role on LinkedIn before outreach.
```

If only a pattern is available, the status becomes `Pattern Candidate (Unverified)` and the report says so explicitly.

### Company department discovery

> Research **Acme Industrial** (`acme-industrial.example.com`), region: West Bengal. Find corporate communication and marketing leaders and add them to the master CSV.

The `company-prospects-to-csv` skill will:

1. confirm the official domain and region,
2. run the free DNS check,
3. find the top 4–5 senior contacts in the requested departments,
4. run one Hunter domain search for pattern and catch-all context,
5. write a temporary batch file and invoke the CSV writer:

```bash
uv run python scripts/add_prospects.py results/_batch.json
```

Resulting row (illustrative only):

```csv
Company,Date,Region,Website,Person_Name,Designation,Department,Email,Status,Catch_All,Source_URL
Acme Industrial,2026-01-15,West Bengal,acme-industrial.example.com,Jane Doe,Head of Corporate Communications,Corporate Communication,jane.doe@acme-industrial.example.com,Confirmed Public,false,https://acme-industrial.example.com/leadership
```

New rows are prepended, generic inboxes are dropped, and duplicates are removed automatically.

---

## Responsible Use

This project is intended **strictly for researching publicly available B2B corporate contact information** — details that organisations publish on their own websites, in press releases, regulatory filings, or professional profiles.

- Use it only for legitimate business research and outreach.
- Respect GDPR, CAN-SPAM, PECR, and any local privacy or anti-spam law that applies to you.
- Do not use it to harvest private individuals, bypass authentication, or scrape data behind a login.
- Honour Hunter.io's terms of service and your plan's rate limits.
- Verify a contact's current role before outreach; published data goes stale.
- Never commit `.env`, `results/`, or any real prospect data to version control.

The maintainers do not condone unsolicited bulk email or any use that violates applicable law or the terms of the data providers involved.
