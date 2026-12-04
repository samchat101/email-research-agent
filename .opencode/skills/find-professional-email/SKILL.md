---
name: find-professional-email
description: Research and find publicly disclosed or verified corporate email addresses for a named person using company name, domain, person name, and optional designation.
---

# Find Professional Email Skill

## 1. Inputs
Extract from the user prompt:
- Person's name (split into first name/initial and last name if possible)
- Designation / department (optional)
- Company name
- Company domain (e.g., sail.co.in)

## 2. Research Workflow (Free First, Credit-Smart)
1. **Free DNS Check:**
   Run `check_domain_mail_setup` (via MCP tool if attached, otherwise directly from the project root via `uv --directory mcp/hunter_mcp run cli.py dns <domain>`).
2. **Public Web & Document Discovery (Firecrawl):**
   Search and scrape public sources:
   - `"<Person Name>" "<domain>"`
   - `"<Person Name>" "<Company Name>" email OR contact OR "@<domain>"`
   - `site:<domain> "@<domain>"`
   - `"<Company Name>" "@<domain>" pdf` (for brochures, tenders, regulatory/govt filings)
   - Inspect official `/contact`, `/contact-us`, `/about`, `/team`, `/leadership`, `/management` pages.
3. **Hunter Enrichment (Conserve Credits — Only Run What Is Needed):**
   - If Step 2 did NOT already confirm the person's direct public email, run `hunter_domain_search` (via MCP or `uv --directory mcp/hunter_mcp run cli.py domain-search <domain>`) to get the verified domain email pattern, catch-all (`accept_all`) status, and named employee emails.
   - If the person's email is still not directly returned and we have both first and last name, run `hunter_email_finder` (`cli.py email-finder <domain> <first_name> <last_name>`).
   - Only run `hunter_email_verifier` if you have a strong candidate email and the domain is NOT already known to be catch-all.

## 3. Anti-Hallucination & Verification Rules
- NEVER invent or present an unverified guess as confirmed.
- Clearly distinguish between:
  1. **Confirmed Public Email** (explicitly published alongside the person's name)
  2. **Hunter / Enrichment Match** (returned by Hunter with confidence score and/or pattern evidence)
  3. **Pattern Inference Only (Unverified)** (e.g., domain uses `{f}.{last}`, so candidate is `s.saxena@domain` — explicitly warn if `accept_all = true`)
  4. **Alternative Corporate Contacts** (official general emails, phone numbers, or other executives' emails showing the pattern)

## 4. Output Report Format
- **Target:** Name | Designation (or "Not specified") | Company | Domain
- **Best Email Candidate / Found Email:** Exact email OR "Not publicly found"
- **Status / Confidence:** `Confirmed Public` | `Hunter Match` | `Pattern Inferred (Unverified)` | `Corporate Contact Only` | `Not Found`
- **Mail Server & Catch-all Check:** Provider from MX records + whether domain is catch-all
- **Source Evidence:** Exact URLs and tool outputs
- **Alternative Corporate Contacts:** General company emails / phones / sample pattern emails
- **Recommended Next Step:** Practical outreach advice
