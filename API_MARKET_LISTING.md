# API.market Listing — Stack EOL & Deprecation Risk Radar API

> Status (2026-12-25): submitted to API.market — **In Review** (re-submitted 2026-12-24). Active plans: **Free trial** $0 · 50 calls / 7 days (HARD) · **Pro** $19/mo · 1,000 · **Ultra** $49/mo · 5,000. Live health: https://stack-eol-risk-radar-api.onrender.com/health · Catalog: https://tehygh-hue.github.io/b2b-api-mcp-hub/#stack-eol-radar

English listing copy for API.market (20% fee, same-day payout, auto-generated MCP endpoint from OpenAPI).

## Listing fields

| Field | Value |
| --- | --- |
| **Name** | Stack EOL & Deprecation Risk Radar API |
| **Tagline** | Audit any tech stack for EOL risk — 0–100 score, typed status, upgrade target, CI/CD gate, MCP-ready |
| **Category** | Developer Tools / DevOps & Security (secondary: Infrastructure, Compliance) |
| **Tags** | end of life, eol, deprecation, tech stack audit, devops, sre, security, compliance, lifecycle, upgrade, kubernetes, python, nodejs, postgresql, ubuntu, nginx, react, ci/cd, sbom, mcp, ai-agent |
| **OpenAPI spec** | `docs/openapi.json` (OpenAPI 3.1, stable operationIds) |
| **Base URL for listing** | `https://stack-eol-risk-radar-api.onrender.com` |
| **Health check** | `GET /health` |
| **Auth** | API.market managed key (the header API.market shows in your dashboard, e.g. `Authorization: Bearer $API_MARKET_KEY`) |

## Short description (≤ 160 chars)

Audit a tech stack for EOL risk: 0–100 score, typed status, upgrade target, CI/CD gate. Python, Node.js, Kubernetes, Ubuntu.

## Long description

**One call tells an AI agent or DevOps team which parts of a stack are about to lose vendor support — and what to upgrade to.**

Stack EOL & Deprecation Risk Radar API sits on top of the **official, keyless endoflife.date API**
(community-maintained lifecycle data for ~490 products). Instead of dumping a list of dates, it resolves each
`product@version` to the published release cycle, evaluates it at a reference date and returns a **decision**:

What you get back:

- **`status`** — `END_OF_LIFE` (EOL date passed or eol=true) · `CRITICAL_SOON` (EOL ≤ 90 days) ·
  `WARNING` (EOL ≤ 180 days) · `SUPPORTED` (> 180 days or no EOL announced) · `UNKNOWN` (no data).
- **`eol_risk_score` (0–100)** + **`risk_band`** (`critical` 80–100 · `high` 60–79 · `medium` 40–59 ·
  `low` 20–39 · `minimal` 0–19 · `unknown`) with an auditable `eol_risk.components` breakdown:
  `score = min(100, eol_proximity + security_support + patch_currency)`
  - `eol_proximity` (0–70): END_OF_LIFE 70 · CRITICAL_SOON 1–30 d 65 / 31–90 d 55 · WARNING 91–180 d 40 ·
    SUPPORTED 181–365 d 25 / 366–730 d 12 / 731+ d 4 · no EOL announced 0
  - `security_support` (0–20): the cycle's `support` date when it ends before its EOL
    (ended 20 · 1–30 d 18 · 31–90 d 14 · 91–180 d 10 · 181–365 d 4)
  - `patch_currency` (0–15): requested version is not the latest patch of the cycle +10 · latest release
    in the cycle older than 365 d +10 / older than 180 d +5 (cap 15)
- **Upgrade target** — `recommended_upgrade_cycle`, `recommended_upgrade` (latest patch, EOL date, days left,
  `upgrade_cycles_skipped`, rationale), `latest_patch`, `latest_release_date`, `update_available`.
- **Lifecycle detail** — `eol_date`, `days_until_eol`, `release_date`, `support_end`, `support_status`,
  `is_lts`, `lts_start_date`, `extended_support_end`, `extended_support_active`, `cycles_behind_latest`.
- **Action guidance** — `action_required{code, priority, summary, steps[]}` (`UPGRADE_NOW` → `PLAN_UPGRADE_NOW` →
  `SCHEDULE_UPGRADE` → `MONITOR` → `VERIFY_PRODUCT`).
- **CI/CD gate** — `/v1/audit-stack` returns `ci_should_fail`, `ci_exit_code`, `ci_reasons[]` and the echoed
  `ci_gate` thresholds, so a pipeline or AI agent can branch on one boolean.
- **Upcoming EOL radar** — `/v1/upcoming-eols` returns every cycle reaching EOL inside a window (default 180 days)
  for up to 60 products, sorted by `days_until_eol`.
- **Unknown-safe** — a product not in the catalog or a version that matches no cycle returns HTTP 200 with
  `status: UNKNOWN`, `unknown_reason`, `suggestions[]` and `available_cycles[]` — never an invented date.

### Endpoints

| Method | Path | operationId (MCP tool name) | What it does |
| --- | --- | --- | --- |
| GET | `/health` | `health_check` | Liveness probe |
| GET | `/v1/product-status` | `stack_eol_product_status` | EOL risk + upgrade target for one `product[@version]` |
| GET | `/v1/audit-stack` | `stack_eol_audit` | Batch audit up to 50 stack items + CI/CD gate |
| GET | `/v1/upcoming-eols` | `stack_eol_upcoming` | Cycles whose EOL falls within the next N days |

### MCP-ready (AI agents can call and pay per call)

The OpenAPI spec uses stable `operationId`s, complete parameter schemas and rich descriptions, so API.market can
auto-generate an MCP endpoint (Streamable HTTP). The operations become these MCP tools:

| MCP tool | Input (query parameters) |
| --- | --- |
| `stack_eol_product_status` | `{product (required), version?, include_cycles?, as_of?}` |
| `stack_eol_audit` | `{stack (required), fail_on_statuses?, fail_on_score?, fail_on_unknown?, as_of?}` |
| `stack_eol_upcoming` | `{days?, products?, lts_only?, status?, limit?, as_of?}` |
| `health_check` | none |

Suggested MCP tool description overrides (if API.market lets you edit them):

> **stack_eol_product_status** — Assess one technology stack item against endoflife.date at a reference date.
> Accepts a product slug or common alias (`python`, `nodejs`, `k8s`, `postgres`, `ubuntu`, `nginx`, `react`, …) and an
> optional version (`3.9.18` → cycle `3.9`). Returns status (END_OF_LIFE / CRITICAL_SOON / WARNING / SUPPORTED /
> UNKNOWN), eol_risk_score 0–100 with components, eol_date / days_until_eol, support_status, latest_patch,
> recommended_upgrade_cycle + upgrade target details, and action steps.

> **stack_eol_audit** — Audit up to 50 stack items in one call (`stack=python 3.9.18, nodejs@20.11.1, ubuntu 22.04, …`).
> Returns items sorted by risk score plus a CI/CD gate: `ci_should_fail` is true if any status is in
> `fail_on_statuses` (default END_OF_LIFE,CRITICAL_SOON) or score >= `fail_on_score` (default 80) or
> `fail_on_unknown=true` and the item is UNKNOWN. Branch on `ci_should_fail` / `ci_exit_code`.

> **stack_eol_upcoming** — Scan up to 60 products for cycles whose EOL falls within the next `days` (default 180).
> Omit `products` to scan the built-in list of 32 popular stack products. Returns cycles sorted by days_until_eol
> with status, score, latest_patch and a suggested recommended_upgrade_cycle.

## Pricing plans (API.market)

| Plan | Price | Quota | Notes |
| --- | --- | --- | --- |
| **Free trial** | $0 | 50 calls / 7 days (HARD) | Evaluation, single product lookups |
| **Pro** | $19 / mo | 1,000 requests / month | Weekly stack audits, CI jobs, Slack bots |
| **Ultra** | $49 / mo | 5,000 requests / month | Daily agent polling, multi-repo/org stack audits |

Suggested rate limit: Free 1 req/s, Pro/Ultra 5 req/s. Responses are cached in-process for 5 minutes
(`CACHE_TTL_SECONDS`) so repeated lookups and audit calls over the same products are cheap.

## Example requests

### EOL status for one product@version

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/product-status?product=python&version=3.9.18" \
  -H "Authorization: Bearer $API_MARKET_KEY"
```

### Alias + version + full cycle list

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/product-status?product=k8s&version=1.35.12&include_cycles=true" \
  -H "Authorization: Bearer $API_MARKET_KEY"
```

### Stack audit with CI gate (fail on END_OF_LIFE / CRITICAL_SOON / score ≥ 80)

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/audit-stack?stack=python%203.9.18,nodejs@20.11.1,postgresql%2015,ubuntu%2022.04,nginx,k8s:1.35.12" \
  -H "Authorization: Bearer $API_MARKET_KEY"
```

### Strict CI gate (also fail on UNKNOWN; only END_OF_LIFE fails by status)

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/audit-stack?stack=python%203.12.4,ubuntu%2024.04,nginx&fail_on_statuses=END_OF_LIFE&fail_on_score=85&fail_on_unknown=true" \
  -H "Authorization: Bearer $API_MARKET_KEY"
```

### Upcoming EOL radar (next 180 days, default 32-product list)

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/upcoming-eols?days=180" \
  -H "Authorization: Bearer $API_MARKET_KEY"
```

### Upcoming EOL radar for chosen products, LTS only

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/upcoming-eols?days=365&products=python,nodejs,kubernetes,ubuntu,nginx,react,django&lts_only=true" \
  -H "Authorization: Bearer $API_MARKET_KEY"
```

> The auth header name above is an example — use the exact header API.market shows for your listing. The service itself
> only checks the optional `X-RapidAPI-Proxy-Secret` header when `RAPIDAPI_PROXY_SECRET` is set, so the same deployment
> works behind both marketplaces.

## Sample response excerpt (`GET /v1/audit-stack` top item `nodejs@20.11.1`, live capture 2026-12-23, `as_of=2026-12-23`)

```json
{
  "input_text": "nodejs@20.11.1",
  "product": "nodejs",
  "cycle": "20",
  "cycle_assumption": "explicit_version",
  "requested_version": "20.11.1",
  "latest_patch": "20.20.2",
  "latest_release_date": "2026-03-24",
  "update_available": true,
  "status": "END_OF_LIFE",
  "eol_risk_score": 100,
  "risk_band": "critical",
  "eol_risk": {
    "score": 100,
    "band": "critical",
    "scoring_version": "1.0",
    "components": {
      "eol_proximity": {"points": 70, "days_until_eol": -237, "reason": "EOL date passed 237 days ago (END_OF_LIFE)"},
      "security_support": {"points": 20, "support_end": "2024-10-22", "days_until_support_end": -792, "reason": "active support ended 792 days ago (security-only mode)"},
      "patch_currency": {"points": 15, "reasons": ["requested version 20.11.1 is not the latest patch in this cycle (20.20.2)", "latest patch release is 274 days old (>180)"], "latest_release_age_days": 274},
      "raw_total": 105,
      "capped": true
    }
  },
  "eol_date": "2026-04-30",
  "days_until_eol": -237,
  "eol_basis": "date",
  "release_date": "2023-04-18",
  "is_lts": true,
  "lts_start_date": "2023-10-24",
  "support_end": "2024-10-22",
  "support_status": "SUPPORT_ENDED",
  "cycles_behind_latest": 6,
  "latest_cycle": {"cycle": "26", "latest_patch": "26.15.1", "eol_date": "2029-04-30", "days_until_eol": 859, "status": "SUPPORTED", "is_lts": true},
  "recommended_upgrade_cycle": "24",
  "recommended_upgrade": {
    "cycle": "24",
    "latest_patch": "24.24.0",
    "release_date": "2025-05-06",
    "eol_date": "2028-04-30",
    "days_until_eol": 494,
    "support_end": "2026-10-20",
    "is_lts": true,
    "upgrade_cycles_skipped": 3,
    "rationale": "oldest newer cycle whose EOL is at least 180 days away (cycle 24: EOL 2028-04-30, 494 days left)"
  },
  "upgrade_required": true,
  "action_required": {
    "code": "UPGRADE_NOW",
    "priority": "P0_CRITICAL",
    "summary": "End-of-life: no further security patches from the vendor. Upgrade off this cycle now.",
    "steps": [
      "Treat 20 as end-of-life: schedule an upgrade to cycle 24 (latest patch 24.24.0) now.",
      "Pin the target version, run the upgrade in staging, then re-run /v1/audit-stack to confirm the item drops out of END_OF_LIFE.",
      "Check the vendor lifecycle page for extended-support options and security patch availability until the upgrade lands."
    ]
  },
  "unknown_reason": null,
  "source_urls": {"api": "https://endoflife.date/api/nodejs.json", "page": "https://endoflife.date/nodejs", "catalog": "https://endoflife.date/api/all.json"}
}
```

The full audit response also carries the gate decision:

```json
{
  "ci_should_fail": true,
  "ci_exit_code": 1,
  "ci_reasons": [
    "nodejs@20.11.1: status END_OF_LIFE, risk 100 >= 80",
    "python 3.9.18: status END_OF_LIFE, risk 100 >= 80",
    "k8s:1.35.12: status CRITICAL_SOON"
  ],
  "ci_gate": {"fail_on_statuses": ["END_OF_LIFE", "CRITICAL_SOON"], "fail_on_score": 80, "fail_on_unknown": false},
  "summary": {
    "items_total": 6, "items_scored": 6, "items_unknown": 0, "duplicates_removed": 0,
    "max_risk_score": 100, "mean_risk_score": 61.33, "worst_item": "nodejs@20.11.1",
    "status_counts": {"END_OF_LIFE": 2, "CRITICAL_SOON": 1, "WARNING": 1, "SUPPORTED": 2, "UNKNOWN": 0},
    "risk_band_counts": {"critical": 2, "high": 2, "medium": 0, "low": 1, "minimal": 1, "unknown": 0},
    "upgrade_required_count": 4, "ci_failed_item_count": 3
  }
}
```

Full real responses for every endpoint: `docs/SAMPLE_OUTPUT.md`.

## Scoring model (v1.0, auditable)

```
eol_risk_score = min(100, eol_proximity + security_support + patch_currency)

status (cycle `eol` field vs reference date as_of)
  END_OF_LIFE    eol date passed (days_until_eol <= 0) or eol=true (no date)
  CRITICAL_SOON  EOL in 1-90 days
  WARNING        EOL in 91-180 days
  SUPPORTED      EOL in 181+ days, or eol=false (no EOL announced)
  UNKNOWN        product not in catalog, version matches no cycle, or eol field missing

eol_proximity (0-70): END_OF_LIFE 70 · CRITICAL_SOON 1-30 d 65 / 31-90 d 55 · WARNING 91-180 d 40 ·
  SUPPORTED 181-365 d 25 / 366-730 d 12 / 731+ d 4 · no EOL announced 0
security_support (0-20): cycle `support` date ends before `eol` -> ended 20 · 1-30 d 18 · 31-90 d 14 ·
  91-180 d 10 · 181-365 d 4 (0 when support >= eol or no support date)
patch_currency (0-15, cap 15): requested version not latest patch in cycle +10 ·
  latest release older than 365 d +10 / older than 180 d +5 (cycle-level input: 0)

risk_band: critical 80-100 · high 60-79 · medium 40-59 · low 20-39 · minimal 0-19 · unknown (status UNKNOWN)
action: END_OF_LIFE UPGRADE_NOW · CRITICAL_SOON PLAN_UPGRADE_NOW · WARNING SCHEDULE_UPGRADE ·
  SUPPORTED MONITOR · UNKNOWN VERIFY_PRODUCT
```

Upgrade target: the **oldest newer cycle whose EOL is at least 180 days away (or eol=false)**; if none, the newer
cycle with the longest remaining EOL; SUPPORTED items keep their current cycle.

### What it can and cannot do (be honest with buyers)

- **Can**: EOL/deprecation risk for ~490 products tracked by endoflife.date (Python, Node.js, PostgreSQL, MySQL,
  Kubernetes, Ubuntu, Debian, nginx, React, Angular, Vue, Django, Laravel, PHP, Ruby, Go, .NET, Java, Docker Engine,
  Terraform, Redis, MongoDB, Kafka, …), version→cycle matching, active-support (`support`) pressure, patch currency,
  upgrade target selection, batch audit with CI gate, upcoming-EOL window scan.
- **Cannot**: invent lifecycle dates for products endoflife.date does not track (returns `UNKNOWN` + suggestions);
  detect CVE vulnerabilities (use a vulnerability API for that); know your actual deployment version if you only pass
  the cycle (patch-level penalty is skipped for cycle-level inputs); guarantee vendor support — always verify against
  the vendor's official lifecycle page before procurement or production decisions.
- **Informational only** — not a security guarantee, warranty or vendor notice. Independent tool, not affiliated with
  endoflife.date.

## Error codes

| HTTP | Meaning |
| --- | --- |
| 200 | OK (including `status: UNKNOWN` for unknown products/versions) |
| 401 | Missing/invalid `X-RapidAPI-Proxy-Secret` (only when `RAPIDAPI_PROXY_SECRET` is set on the server) |
| 422 | Invalid input: empty `stack`, more than 50 stack items, unknown `fail_on_statuses` / `status` token, more than 60 products, out-of-range `days` / `limit` / `fail_on_score`, missing `product`, or malformed date |
| 503 | endoflife.date unavailable (HTTP 5xx/429 after retries) or returned an unusable response |

## API.market publish checklist

1. Deploy the service (Render free — `render.yaml` included — or Docker) and confirm `GET /health` → `{"status":"ok"}`.
2. In API.market dashboard: **Create API → Import from OpenAPI** and upload `docs/openapi.json` (or paste the deployed `/openapi.json`).
3. Set base URL to `https://stack-eol-risk-radar-api.onrender.com` and configure auth as API.market requires.
4. Check that API.market auto-generated the MCP endpoint and exposes the 4 tools (`health_check`, `stack_eol_product_status`, `stack_eol_audit`, `stack_eol_upcoming`).
5. Create the plans (Free trial $0 · 50 calls / 7 days HARD limit · Pro $19 1,000/mo · Ultra $49 5,000/mo).
6. Test an end-to-end call through the marketplace and through the MCP endpoint.

## Notes

- **Stateless / no retention:** requests are processed in memory only. endoflife.date responses are cached in-process
  for 5 minutes (`CACHE_TTL_SECONDS`, 0 disables) and the product catalog for 6 hours (`CATALOG_TTL_SECONDS`).
- **Render free tier:** sleeps after ~15 min idle; first call can take ~30–60 s to wake.
- **Latency:** `/v1/product-status` is one product fetch (~0.2 s live, cached afterward). `/v1/audit-stack` prefetches
  distinct products with 8 parallel workers. `/v1/upcoming-eols` with the default 32 products takes a few seconds cold
  and is fast from cache.
- **Pin the reference date** with `as_of=YYYY-MM-DD` to reproduce a past calculation exactly.
- **Not affiliated** with endoflife.date.
