# RapidAPI Listing — Stack EOL & Deprecation Risk Radar API

Copy-paste copy for the RapidAPI Hub listing form. Everything below is English (buyer-facing).

## Listing fields

| Field | Value |
| --- | --- |
| **API Name** | Stack EOL & Deprecation Risk Radar API |
| **Title (≤ 50 chars)** | Stack EOL & Deprecation Risk Radar API |
| **One-line summary** | Audit a stack for end-of-life risk — 0–100 score, typed status, upgrade target, CI/CD gate |
| **Category** | Developer Tools → DevOps (secondary: Security, Data) |
| **Tags / keywords** | end of life, eol, deprecation, tech stack audit, devops, sre, security, compliance, lifecycle, upgrade, kubernetes, python, nodejs, postgresql, ubuntu, nginx, react, ci/cd, sbom, mcp |
| **Base URL** | `https://stack-eol-risk-radar-api.onrender.com` |
| **OpenAPI import** | Upload `docs/openapi.json` (RapidAPI → Add API → Import OpenAPI) |
| **Auth** | API Key (RapidAPI managed: `X-RapidAPI-Key` + `X-RapidAPI-Host`) |
| **Proxy secret** | Optional `X-RapidAPI-Proxy-Secret` (set `RAPIDAPI_PROXY_SECRET` on the server and the same value in RapidAPI's Secret Headers) |
| **Health check** | `GET /health` → `{"status":"ok"}` |

## Short description (≤ 160 chars)

Audit a tech stack for EOL risk: 0–100 score, typed status, upgrade target, CI/CD gate. Python, Node.js, Kubernetes, Ubuntu.

## Long description (Markdown for the listing page)

**Know which parts of your stack are about to lose vendor support — and exactly what to upgrade to — in one API call.**

Stack EOL & Deprecation Risk Radar API uses the **official, keyless endoflife.date API** (community-maintained
lifecycle data for ~490 products) and turns it into a **decision layer** for DevOps, SRE, security and compliance
teams — and for AI agents (MCP-ready). Pass a product and version, or a whole stack, and get back a deterministic
**`eol_risk_score` (0–100)**, a typed **`status`**, an **upgrade target** and a **CI/CD gate boolean**.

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
  `is_lts`, `lts_start_date`, `extended_support_end`, `cycles_behind_latest`.
- **Action guidance** — `action_required{code, priority, summary, steps[]}`.
- **CI/CD gate** — `/v1/audit-stack` returns `ci_should_fail`, `ci_exit_code`, `ci_reasons[]` and `ci_gate`
  thresholds for pipelines and AI agents.
- **Upcoming EOL radar** — `/v1/upcoming-eols` lists every cycle reaching EOL inside a window (default 180 days)
  for up to 60 products, sorted by `days_until_eol`.

### Requests

All endpoints are plain `GET` with query parameters, returning JSON. Every response is wrapped in a common envelope:
`api_version`, `service`, `endpoint`, `request_id`, `generated_at`, `query`, `as_of`, result payload, `evidence`, `disclaimer`.

Stack item syntax: `product`, `product version`, `product@version`, `product:version`, `product==version` —
e.g. `python 3.9.18`, `nodejs@20.11.1`, `k8s:1.35.12`, `ubuntu 22.04`, `postgres 15`, `react 18.3.1`.
Aliases are resolved (`node` → `nodejs`, `k8s` → `kubernetes`, `postgres` → `postgresql`, `golang` → `go`, `.net` → `dotnet`, …).
Versions match the most specific published cycle (`3.9.18` → `3.9`, `20.11.1` → `20`, `1.33.5` → `1.33`, `22.04.3` → `22.04`).

### Scoring model (v1.0, auditable)

```
eol_risk_score = min(100, eol_proximity + security_support + patch_currency)

status: END_OF_LIFE (eol passed / eol=true) · CRITICAL_SOON (≤90 d) · WARNING (≤180 d) ·
        SUPPORTED (>180 d or eol=false) · UNKNOWN (no data)

eol_proximity (0-70): 70 / 65 / 55 / 40 / 25 / 12 / 4 / 0
security_support (0-20): 20 / 18 / 14 / 10 / 4 / 0  (only when `support` ends before `eol`)
patch_currency (0-15, cap 15): behind latest patch +10 · latest release >365 d +10 / >180 d +5

risk_band: critical 80-100 · high 60-79 · medium 40-59 · low 20-39 · minimal 0-19 · unknown
```

Upgrade target: the oldest newer cycle whose EOL is at least 180 days away (or eol=false); if none, the newer cycle
with the longest remaining EOL. SUPPORTED items keep their current cycle (no upgrade required).

### What it can and cannot do (be honest with buyers)

- **Can**: EOL/deprecation risk for ~490 products tracked by endoflife.date, version→cycle matching, active-support
  (`support`) pressure, patch currency, upgrade targets, batch audit with CI gate, upcoming-EOL window scan.
- **Cannot**: invent lifecycle dates for untracked products (they return `status: UNKNOWN` with `suggestions[]` and
  `available_cycles[]`); detect CVE vulnerabilities; know your deployed patch level when you pass only the cycle.
- **Informational only** — not a security guarantee, warranty or vendor notice. Verify against the vendor's official
  lifecycle page before procurement or production decisions. Independent tool, not affiliated with endoflife.date.

## Endpoints

| Method | Path | operationId (MCP tool name) | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | `health_check` | Liveness probe |
| GET | `/v1/product-status` | `stack_eol_product_status` | EOL risk + upgrade target for one `product[@version]` |
| GET | `/v1/audit-stack` | `stack_eol_audit` | Batch audit up to 50 items + CI/CD gate |
| GET | `/v1/upcoming-eols` | `stack_eol_upcoming` | Cycles reaching EOL within the next N days |

## Pricing plans (RapidAPI)

| Plan | Price | Quota | Notes |
| --- | --- | --- | --- |
| **Basic (Free)** | $0 / mo | 20 requests / month | Evaluation, single lookups |
| **Pro** | $19 / mo | 1,000 requests / month | Weekly audits, CI jobs, bots |
| **Ultra** | $49 / mo | 5,000 requests / month | Daily agent polling, org-wide audits |

Suggested rate limit: Basic 1 req/s, Pro/Ultra 5 req/s.

## Example requests

### 1) EOL status for one product@version

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/product-status?product=python&version=3.9.18" \
  -H "X-RapidAPI-Key: $RAPIDAPI_KEY" -H "X-RapidAPI-Host: stack-eol-risk-radar-api.p.rapidapi.com"
```

### 2) Alias + include all cycles

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/product-status?product=k8s&version=1.35.12&include_cycles=true" \
  -H "X-RapidAPI-Key: $RAPIDAPI_KEY" -H "X-RapidAPI-Host: stack-eol-risk-radar-api.p.rapidapi.com"
```

### 3) Batch stack audit (CI gate default: END_OF_LIFE + CRITICAL_SOON + score ≥ 80)

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/audit-stack?stack=python%203.9.18,nodejs@20.11.1,postgresql%2015,ubuntu%2022.04,nginx,k8s:1.35.12" \
  -H "X-RapidAPI-Key: $RAPIDAPI_KEY" -H "X-RapidAPI-Host: stack-eol-risk-radar-api.p.rapidapi.com"
```

### 4) Strict CI gate (fail on UNKNOWN too, custom thresholds)

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/audit-stack?stack=python%203.12.4,ubuntu%2024.04,nginx&fail_on_statuses=END_OF_LIFE,CRITICAL_SOON&fail_on_score=85&fail_on_unknown=true" \
  -H "X-RapidAPI-Key: $RAPIDAPI_KEY" -H "X-RapidAPI-Host: stack-eol-risk-radar-api.p.rapidapi.com"
```

### 5) Upcoming EOL radar (default 32 popular stack products, next 180 days)

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/upcoming-eols?days=180" \
  -H "X-RapidAPI-Key: $RAPIDAPI_KEY" -H "X-RapidAPI-Host: stack-eol-risk-radar-api.p.rapidapi.com"
```

## Sample response excerpt (`GET /v1/product-status?product=python&version=3.9.18`, live capture 2026-12-23)

```json
{
  "api_version": "1.0.0",
  "service": "stack-eol-risk-radar",
  "endpoint": "stack_eol_product_status",
  "as_of": "2026-12-23",
  "assessment": {
    "product": "python",
    "cycle": "3.9",
    "requested_version": "3.9.18",
    "latest_patch": "3.9.25",
    "update_available": true,
    "status": "END_OF_LIFE",
    "eol_risk_score": 100,
    "risk_band": "critical",
    "eol_risk": {
      "score": 100,
      "band": "critical",
      "scoring_version": "1.0",
      "components": {
        "eol_proximity": {"points": 70, "days_until_eol": -418, "reason": "EOL date passed 418 days ago (END_OF_LIFE)"},
        "security_support": {"points": 20, "support_end": "2022-05-17", "days_until_support_end": -1681, "reason": "active support ended 1681 days ago (security-only mode)"},
        "patch_currency": {"points": 15, "reasons": ["requested version 3.9.18 is not the latest patch in this cycle (3.9.25)", "latest patch release is 418 days old (>365)"], "latest_release_age_days": 418},
        "raw_total": 105,
        "capped": true
      }
    },
    "eol_date": "2025-10-31",
    "days_until_eol": -418,
    "eol_basis": "date",
    "release_date": "2020-10-05",
    "support_end": "2022-05-17",
    "support_status": "SUPPORT_ENDED",
    "is_lts": false,
    "cycles_behind_latest": 6,
    "latest_cycle": {"cycle": "3.15", "latest_patch": "3.15.3", "eol_date": "2031-10-31", "days_until_eol": 1773, "status": "SUPPORTED"},
    "recommended_upgrade_cycle": "3.11",
    "recommended_upgrade": {
      "cycle": "3.11",
      "latest_patch": "3.11.18",
      "release_date": "2022-10-24",
      "eol_date": "2027-10-31",
      "days_until_eol": 312,
      "support_end": "2024-04-01",
      "is_lts": false,
      "upgrade_cycles_skipped": 1,
      "rationale": "oldest newer cycle whose EOL is at least 180 days away (cycle 3.11: EOL 2027-10-31, 312 days left)"
    },
    "upgrade_required": true,
    "action_required": {
      "code": "UPGRADE_NOW",
      "priority": "P0_CRITICAL",
      "summary": "End-of-life: no further security patches from the vendor. Upgrade off this cycle now.",
      "steps": [
        "Treat 3.9 as end-of-life: schedule an upgrade to cycle 3.11 (latest patch 3.11.18) now.",
        "Pin the target version, run the upgrade in staging, then re-run /v1/audit-stack to confirm the item drops out of END_OF_LIFE.",
        "Check the vendor lifecycle page for extended-support options and security patch availability until the upgrade lands."
      ]
    }
  }
}
```

Batch audit excerpt (`GET /v1/audit-stack`, live capture):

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
    "items_total": 6, "max_risk_score": 100, "mean_risk_score": 61.33, "worst_item": "nodejs@20.11.1",
    "status_counts": {"END_OF_LIFE": 2, "CRITICAL_SOON": 1, "WARNING": 1, "SUPPORTED": 2, "UNKNOWN": 0}
  }
}
```

Full real responses for every endpoint: `docs/SAMPLE_OUTPUT.md`.

## Error codes

| HTTP | Meaning |
| --- | --- |
| 200 | OK (including `status: UNKNOWN` for unknown products/versions) |
| 401 | Missing/invalid `X-RapidAPI-Proxy-Secret` (only when `RAPIDAPI_PROXY_SECRET` is set on the server) |
| 422 | Invalid input: empty `stack`, > 50 stack items, unknown `fail_on_statuses` / `status`, > 60 products, out-of-range `days` / `limit` / `fail_on_score`, missing `product`, or malformed date |
| 503 | endoflife.date unavailable (HTTP 5xx/429 after retries) |

## RapidAPI publish checklist

1. Deploy (Render free blueprint `render.yaml` or Docker) → `GET /health` returns `{"status":"ok"}`.
2. RapidAPI Studio → **Add API → Import OpenAPI** → upload `docs/openapi.json` (or paste the deployed `/openapi.json`).
3. Set the base URL to your Render service URL; add `X-RapidAPI-Proxy-Secret` to Secret Headers if you set `RAPIDAPI_PROXY_SECRET` on the server.
4. Create the plans: Basic (Free) 20/mo · Pro $19 1,000/mo · Ultra $49 5,000/mo.
5. Test each endpoint from the RapidAPI console (e.g. `GET /v1/product-status?product=python&version=3.9.18`, `GET /v1/audit-stack?stack=python%203.9.18,nodejs@20.11.1`, `GET /v1/upcoming-eols?days=180`).

## Notes / FAQ

- **Is there an upstream API key?** No — endoflife.date's public API is free and keyless. You pay only for this normalized
  matching/scoring/decision layer.
- **Is the data real-time?** endoflife.date is updated continuously from vendor lifecycle pages. Responses are cached
  in-process for 5 minutes (`CACHE_TTL_SECONDS`), the product catalog for 6 hours (`CATALOG_TTL_SECONDS`).
- **How big can one call be?** `/v1/audit-stack` takes up to 50 items (distinct products are fetched in parallel, 8 workers).
  `/v1/upcoming-eols` scans up to 60 products; omit `products` to use the built-in 32-product list.
- **Reproducibility:** pass `as_of=YYYY-MM-DD` to pin the reference date for days-until math.
- **Not affiliated** with endoflife.date.
