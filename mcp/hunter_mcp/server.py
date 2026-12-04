"""Hunter.io research MCP server.

Exposes four tools over stdio:
  - check_domain_mail_setup   : free DNS (MX + SPF) inspection, no credits
  - hunter_domain_search      : Hunter domain-search (organization, pattern, emails)
  - hunter_email_finder       : Hunter email-finder (candidate address + score)
  - hunter_email_verifier     : Hunter email-verifier (status, score, catch-all, SMTP)

Nothing is ever written to stdout: stdio is the MCP transport. All tool
results are returned as readable strings.
"""

from __future__ import annotations

import os
from typing import Any

import dns.exception
import dns.resolver
import httpx
from dotenv import find_dotenv, load_dotenv

# mcp 2.x renamed FastMCP to MCPServer; keep the familiar FastMCP name here.
from mcp.server.mcpserver import MCPServer as FastMCP

load_dotenv(find_dotenv())

HUNTER_BASE_URL = "https://api.hunter.io/v2"
PLACEHOLDER_KEY = "PASTE_YOUR_KEY_HERE"
REQUEST_TIMEOUT = 25.0

server = FastMCP("hunter-research")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _api_key() -> str | None:
    """Return the Hunter API key, or None when unset/placeholder."""
    key = (os.getenv("HUNTER_API_KEY") or "").strip()
    if not key or key == PLACEHOLDER_KEY:
        return None
    return key


def _normalize_domain(domain: str) -> str:
    value = (domain or "").strip().lower()
    for prefix in ("https://", "http://"):
        if value.startswith(prefix):
            value = value[len(prefix) :]
    value = value.split("/", 1)[0].split("?", 1)[0]
    value = value.split("@")[-1]
    value = value.split(":", 1)[0].strip(".")
    if value.startswith("www."):
        value = value[4:]
    return value


def _provider_from_mx(mx_hosts: list[str]) -> str | None:
    hosts = " ".join(mx_hosts).lower()
    mapping = (
        ("google.com", "Google Workspace"),
        ("googlemail.com", "Google Workspace"),
        ("outlook.com", "Microsoft 365"),
        ("office365.com", "Microsoft 365"),
        ("protection.outlook.com", "Microsoft 365 (Exchange Online Protection)"),
        ("zoho.com", "Zoho Mail"),
        ("zoho.in", "Zoho Mail"),
        ("yandex", "Yandex Mail"),
        ("secureserver.net", "GoDaddy"),
        ("titan.email", "Titan Email"),
        ("amazonaws.com", "Amazon WorkMail / SES"),
        ("mimecast.com", "Mimecast (gateway)"),
        ("pphosted.com", "Proofpoint (gateway)"),
        ("barracudanetworks.com", "Barracuda (gateway)"),
        ("qq.com", "Tencent Exmail"),
        ("rediffmail.com", "Rediffmail"),
        ("icewarp", "IceWarp"),
        ("hostinger", "Hostinger"),
        ("registrar-servers.com", "Namecheap Private Email"),
        ("improvmx.com", "ImprovMX (forwarding)"),
    )
    for needle, label in mapping:
        if needle in hosts:
            return label
    return None


def _provider_from_spf(spf_records: list[str]) -> str | None:
    joined = " ".join(spf_records).lower()
    mapping = (
        ("_spf.google.com", "Google Workspace"),
        ("spf.protection.outlook.com", "Microsoft 365"),
        ("zoho", "Zoho Mail"),
        ("_spf.salesforce.com", "Salesforce (sending)"),
        ("amazonses.com", "Amazon SES (sending)"),
        ("sendgrid.net", "SendGrid (sending)"),
        ("mailgun.org", "Mailgun (sending)"),
        ("mandrillapp.com", "Mandrill (sending)"),
        ("mimecast.com", "Mimecast"),
        ("pphosted.com", "Proofpoint"),
    )
    for needle, label in mapping:
        if needle in joined:
            return label
    return None


def _error_message(response: httpx.Response) -> str:
    """Best-effort human readable error from a Hunter response."""
    try:
        payload = response.json()
    except Exception:  # noqa: BLE001 - non-JSON error body
        text = (response.text or "").strip()
        return text[:300] if text else response.reason_phrase

    details: list[str] = []
    errors = payload.get("errors") if isinstance(payload, dict) else None
    if isinstance(errors, list):
        for item in errors:
            if isinstance(item, dict):
                parts = [
                    str(item.get(k)).strip()
                    for k in ("id", "code", "details", "message")
                    if item.get(k)
                ]
                if parts:
                    details.append(" - ".join(parts))
            elif item:
                details.append(str(item))
    if details:
        return "; ".join(details)
    return response.reason_phrase


async def _hunter_get(path: str, params: dict[str, Any]) -> dict[str, Any] | None:
    """GET a Hunter endpoint. Returns parsed data, or None after printing nothing.

    Errors are raised as RuntimeError with a readable message so callers can
    format them uniformly.
    """
    key = _api_key()
    if key is None:
        raise RuntimeError(
            "HUNTER_API_KEY is not configured. Set it in the project .env file "
            "(HUNTER_API_KEY=your_key) and restart the MCP server."
        )

    url = f"{HUNTER_BASE_URL}/{path}"
    query = dict(params)
    query["api_key"] = key

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(
                url,
                params=query,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "hunter-research-mcp/1.0",
                },
            )
    except httpx.TimeoutException:
        raise RuntimeError(f"Hunter API timed out after {REQUEST_TIMEOUT:.0f}s ({path}).")
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Could not reach the Hunter API ({path}): {exc}")

    if response.status_code in (401, 403):
        raise RuntimeError(
            f"Hunter rejected the API key (HTTP {response.status_code}): "
            f"{_error_message(response)}"
        )
    if response.status_code == 429:
        raise RuntimeError(
            "Hunter rate limit or account quota reached (HTTP 429): "
            f"{_error_message(response)}"
        )
    if response.status_code >= 400:
        raise RuntimeError(
            f"Hunter API error (HTTP {response.status_code}): {_error_message(response)}"
        )

    try:
        payload = response.json()
    except ValueError:
        raise RuntimeError("Hunter API returned a non-JSON response.")

    if not isinstance(payload, dict):
        raise RuntimeError("Hunter API returned an unexpected payload.")

    data = payload.get("data")
    if not isinstance(data, dict):
        raise RuntimeError(
            "Hunter API returned no data. "
            f"{_error_message(response)}".strip()
        )
    return data


def _format_sources(sources: Any, indent: str = "      ") -> list[str]:
    lines: list[str] = []
    if not isinstance(sources, list):
        return lines
    for src in sources:
        if not isinstance(src, dict):
            continue
        uri = src.get("uri") or src.get("domain") or "(no uri)"
        seen = src.get("last_seen_on") or src.get("extracted_on")
        on_page = src.get("still_on_page")
        suffix = []
        if seen:
            suffix.append(f"seen {seen}")
        if on_page is not None:
            suffix.append("still on page" if on_page else "no longer on page")
        tail = f" ({', '.join(suffix)})" if suffix else ""
        lines.append(f"{indent}- {uri}{tail}")
    return lines


# --------------------------------------------------------------------------- #
# Tool 1: free DNS inspection
# --------------------------------------------------------------------------- #
@server.tool()
def check_domain_mail_setup(domain: str) -> str:
    """Inspect a domain's public mail setup for free (no Hunter credits).

    Looks up MX records and SPF TXT records and infers the mail provider
    (Google Workspace, Microsoft 365, Zoho, ...). Use this before spending
    credits on Hunter to confirm the domain actually receives mail.

    Args:
        domain: Company domain, e.g. "example.com".
    """
    target = _normalize_domain(domain)
    if not target:
        return "Error: no domain supplied."

    resolver = dns.resolver.Resolver()
    resolver.lifetime = 6.0
    resolver.timeout = 6.0

    mx_hosts: list[str] = []
    spf_records: list[str] = []
    notes: list[str] = []

    try:
        answers = resolver.resolve(target, "MX")
        parsed = sorted(
            ((int(r.preference), str(r.exchange).rstrip(".").lower()) for r in answers),
            key=lambda item: item[0],
        )
        mx_hosts = [host for _, host in parsed]
        mx_lines = [f"  [{pref}] {host}" for pref, host in parsed]
    except dns.resolver.NXDOMAIN:
        return f"Domain not found (NXDOMAIN): {target}"
    except dns.resolver.NoAnswer:
        mx_lines = ["  (none published)"]
        notes.append("No MX records: the domain does not appear to receive email.")
    except dns.resolver.NoNameservers:
        mx_lines = ["  (lookup failed)"]
        notes.append("Authoritative nameservers did not answer the MX query.")
    except (dns.exception.Timeout, dns.resolver.LifetimeTimeout):
        mx_lines = ["  (lookup timed out)"]
        notes.append("DNS lookup timed out; retry or check connectivity.")
    except dns.exception.DNSException as exc:
        mx_lines = ["  (lookup error)"]
        notes.append(f"MX lookup error: {exc}")

    try:
        txt_answers = resolver.resolve(target, "TXT")
        for rdata in txt_answers:
            try:
                text = b"".join(rdata.strings).decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001 - some records are not chunked
                text = str(rdata).strip('"')
            if text.lower().startswith("v=spf1"):
                spf_records.append(text)
    except dns.exception.DNSException:
        pass

    provider = _provider_from_mx(mx_hosts) or _provider_from_spf(spf_records)

    lines = [f"Mail setup for {target}", "", "MX records:"]
    lines.extend(mx_lines)
    lines.append("")
    lines.append("SPF record(s):")
    if spf_records:
        lines.extend(f"  {record}" for record in spf_records)
    else:
        lines.append("  (none found)")

    lines.append("")
    lines.append(f"Inferred mail provider: {provider or 'Unknown (custom or hosted mail)'}")
    if notes:
        lines.append("")
        lines.append("Notes:")
        lines.extend(f"  - {note}" for note in notes)

    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Tool 2: domain search
# --------------------------------------------------------------------------- #
@server.tool()
async def hunter_domain_search(domain: str, limit: int = 10) -> str:
    """Find published emails and the email pattern for a company domain.

    Consumes Hunter credits. Returns the organization, the domain's email
    pattern, and discovered addresses with their public sources.

    Args:
        domain: Company domain, e.g. "example.com".
        limit: Maximum number of emails to return (1-100, default 10).
    """
    target = _normalize_domain(domain)
    if not target:
        return "Error: no domain supplied."
    try:
        capped = max(1, min(int(limit), 100))
    except (TypeError, ValueError):
        return f"Error: limit must be an integer, got {limit!r}."

    try:
        data = await _hunter_get(
            "domain-search",
            {"domain": target, "limit": capped},
        )
    except RuntimeError as exc:
        return f"Error: {exc}"

    assert data is not None
    organization = data.get("organization") or "(unknown)"
    pattern = data.get("pattern") or "(not detected)"
    emails = data.get("emails") if isinstance(data.get("emails"), list) else []

    lines = [
        f"Domain search: {data.get('domain') or target}",
        f"Organization: {organization}",
        f"Email pattern: {pattern}",
        f"Emails returned: {len(emails)}",
    ]
    if data.get("webmail"):
        lines.append("Note: domain appears to be a webmail provider.")
    if data.get("accept_all"):
        lines.append("Note: domain is catch-all (accept_all = true).")

    if not emails:
        lines.append("")
        lines.append("No published emails found for this domain.")
        return "\n".join(lines)

    for index, item in enumerate(emails, start=1):
        if not isinstance(item, dict):
            continue
        name = " ".join(
            part for part in (item.get("first_name"), item.get("last_name")) if part
        )
        header = item.get("value") or "(no address)"
        lines.append("")
        lines.append(f"{index}. {header}")
        if name:
            lines.append(f"   Name: {name}")
        if item.get("position"):
            lines.append(f"   Position: {item['position']}")
        details = []
        if item.get("type"):
            details.append(f"type={item['type']}")
        if item.get("confidence") is not None:
            details.append(f"confidence={item['confidence']}")
        if item.get("department"):
            details.append(f"department={item['department']}")
        if item.get("linkedin"):
            details.append(f"linkedin={item['linkedin']}")
        if details:
            lines.append(f"   {' | '.join(details)}")
        sources = _format_sources(item.get("sources"))
        if sources:
            lines.append("   Sources:")
            lines.extend(sources)

    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Tool 3: email finder
# --------------------------------------------------------------------------- #
@server.tool()
async def hunter_email_finder(domain: str, first_name: str, last_name: str) -> str:
    """Find the most likely email for a named person at a domain.

    Consumes Hunter credits. Returns the candidate address, confidence score,
    verification summary, and the public sources it was derived from.

    Args:
        domain: Company domain, e.g. "example.com".
        first_name: Person's first name.
        last_name: Person's last name.
    """
    target = _normalize_domain(domain)
    first = (first_name or "").strip()
    last = (last_name or "").strip()
    if not target:
        return "Error: no domain supplied."
    if not first or not last:
        return "Error: both first_name and last_name are required."

    try:
        data = await _hunter_get(
            "email-finder",
            {"domain": target, "first_name": first, "last_name": last},
        )
    except RuntimeError as exc:
        return f"Error: {exc}"

    assert data is not None
    email = data.get("email")
    score = data.get("score")

    lines = [
        f"Email finder: {first} {last} @ {data.get('domain') or target}",
        f"Candidate email: {email or '(none found)'}",
        f"Confidence score: {score if score is not None else '(n/a)'}",
    ]
    if data.get("accept_all") is not None:
        lines.append(f"Catch-all domain (accept_all): {str(data.get('accept_all')).lower()}")
    if data.get("position"):
        lines.append(f"Position: {data['position']}")
    if data.get("company"):
        lines.append(f"Company: {data['company']}")
    if data.get("linkedin_url"):
        lines.append(f"LinkedIn: {data['linkedin_url']}")
    if data.get("phone_number"):
        lines.append(f"Phone: {data['phone_number']}")

    verification = data.get("verification")
    if isinstance(verification, dict):
        status = verification.get("status") or "(unknown)"
        date = verification.get("date")
        lines.append(
            f"Verification: {status}" + (f" (checked {date})" if date else "")
        )

    sources = _format_sources(data.get("sources"))
    if sources:
        lines.append("Sources:")
        lines.extend(sources)
    elif not email:
        lines.append("No sources returned.")

    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Tool 4: email verifier
# --------------------------------------------------------------------------- #
@server.tool()
async def hunter_email_verifier(email: str) -> str:
    """Verify deliverability of a specific email address.

    Consumes Hunter credits. Returns the status, score, catch-all flag and the
    DNS/SMTP checks Hunter performed.

    Args:
        email: Full address to verify, e.g. "jane.doe@example.com".
    """
    address = (email or "").strip()
    if not address or "@" not in address:
        return f"Error: '{email}' is not a valid email address."

    try:
        data = await _hunter_get("email-verifier", {"email": address})
    except RuntimeError as exc:
        return f"Error: {exc}"

    assert data is not None
    lines = [
        f"Verification: {data.get('email') or address}",
        f"Status: {data.get('status') or '(unknown)'}",
        f"Score: {data.get('score') if data.get('score') is not None else '(n/a)'}",
    ]

    flags = (
        ("accept_all", "Catch-all domain"),
        ("mx_records", "MX records found"),
        ("smtp_check", "SMTP check passed"),
        ("disposable", "Disposable address"),
        ("webmail", "Webmail address"),
        ("gibberish", "Gibberish local part"),
    )
    flag_lines = []
    for key, label in flags:
        if data.get(key) is not None:
            flag_lines.append(f"  {label}: {str(data.get(key)).lower()}")
    if flag_lines:
        lines.append("Checks:")
        lines.extend(flag_lines)

    if data.get("smtp_server"):
        lines.append(f"SMTP server: {data['smtp_server']}")
    if data.get("block"):
        lines.append("Block: true (Hunter recommends not sending)")

    sources = _format_sources(data.get("sources"))
    if sources:
        lines.append("Sources:")
        lines.extend(sources)

    return "\n".join(lines)


if __name__ == "__main__":
    server.run()
