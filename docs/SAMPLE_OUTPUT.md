# SAMPLE_OUTPUT — Stack EOL & Deprecation Risk Radar API

- Generated: 2026-12-23T00:09:26+00:00
- API version: **1.0.0** · service: `stack-eol-risk-radar`
- Reference date (`as_of`): **2026-12-23** (default: today UTC; `as_of` overrides it)
- pytest result (mock + live): `95 passed in 5.63s`

All responses below were produced live: FastAPI `TestClient` → real endoflife.date API (captured 2026-12-23 UTC, no API keys). endoflife.date is updated continuously, so counts, cycles and scores will differ when you re-run; the scoring formula and response shape do not.

## 1. GET /health

```json
{
  "status": "ok",
  "service": "stack-eol-risk-radar",
  "version": "1.0.0",
  "sources": [
    "endoflife.date/api/all.json",
    "endoflife.date/api/{product}.json"
  ]
}
```

## 2. GET /v1/product-status?product=python&version=3.9.18 — END_OF_LIFE

```bash
curl -s "$BASE_URL/v1/product-status?product=python&version=3.9.18"
```

Envelope:

```json
{
  "api_version": "1.0.0",
  "service": "stack-eol-risk-radar",
  "endpoint": "stack_eol_product_status",
  "request_id": "d2f0149ca755",
  "generated_at": "2026-12-23T00:09:26Z",
  "as_of": "2026-12-23",
  "evidence": {
    "catalog_products": 490,
    "upstream_requests": 2,
    "catalog_requests": 1,
    "cache_hits": 0,
    "upstream_errors": 0
  },
  "query": {
    "product": "python",
    "version": "3.9.18",
    "include_cycles": false,
    "as_of": "2026-12-23"
  },
  "disclaimer": "Informational only — not a security guarantee, warranty or vendor notice. EOL dates come from the community-maintained endoflife.date API, aggregated from vendor lifecycle pages. Verify against the vendor's official support policy before making procurement or production decisions. Independent tool, not affiliated with endoflife.date."
}
```

Assessment:

```json
{
  "input_text": "python 3.9.18",
  "product": "python",
  "product_input": "python",
  "in_catalog": true,
  "product_alias_used": false,
  "cycle": "3.9",
  "cycle_assumption": "explicit_version",
  "matched_cycle": true,
  "requested_version": "3.9.18",
  "latest_patch": "3.9.25",
  "latest_release_date": "2025-10-31",
  "latest_release_age_days": 418,
  "update_available": true,
  "status": "END_OF_LIFE",
  "eol_risk_score": 100,
  "risk_band": "critical",
  "eol_risk": {
    "score": 100,
    "band": "critical",
    "scoring_version": "1.0",
    "components": {
      "eol_proximity": {
        "points": 70,
        "days_until_eol": -418,
        "reason": "EOL date passed 418 days ago (END_OF_LIFE)"
      },
      "security_support": {
        "points": 20,
        "support_end": "2022-05-17",
        "days_until_support_end": -1681,
        "reason": "active support ended 1681 days ago (security-only mode)"
      },
      "patch_currency": {
        "points": 15,
        "reasons": [
          "requested version 3.9.18 is not the latest patch in this cycle (3.9.25)",
          "latest patch release is 418 days old (>365)",
          "patch_currency capped at 15"
        ],
        "latest_release_age_days": 418
      },
      "raw_total": 105,
      "capped": true
    },
    "reasons": [
      "EOL date passed 418 days ago (END_OF_LIFE)",
      "active support ended 1681 days ago (security-only mode)",
      "requested version 3.9.18 is not the latest patch in this cycle (3.9.25)",
      "latest patch release is 418 days old (>365)",
      "patch_currency capped at 15"
    ]
  },
  "eol_date": "2025-10-31",
  "days_until_eol": -418,
  "eol_basis": "date",
  "release_date": "2020-10-05",
  "is_lts": false,
  "lts_start_date": null,
  "support_end": "2022-05-17",
  "days_until_support_end": -1681,
  "support_status": "SUPPORT_ENDED",
  "extended_support_end": null,
  "extended_support_active": null,
  "codename": null,
  "link": null,
  "cycles_behind_latest": 6,
  "latest_cycle": {
    "cycle": "3.15",
    "latest_patch": "3.15.3",
    "release_date": "2026-10-09",
    "eol_date": "2031-10-31",
    "days_until_eol": 1773,
    "status": "SUPPORTED",
    "is_lts": false
  },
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
  "upgrade_rationale": "oldest newer cycle whose EOL is at least 180 days away (cycle 3.11: EOL 2027-10-31, 312 days left)",
  "action_required": {
    "code": "UPGRADE_NOW",
    "priority": "P0_CRITICAL",
    "summary": "End-of-life: no further security patches from the vendor. Upgrade off this cycle now.",
    "steps": [
      "Treat 3.9 as end-of-life: schedule an upgrade to cycle 3.11 (latest patch 3.11.18) now.",
      "Pin the target version, run the upgrade in staging, then re-run /v1/audit-stack to confirm the item drops out of END_OF_LIFE.",
      "Check the vendor lifecycle page for extended-support options and security patch availability until the upgrade lands."
    ]
  },
  "unknown_reason": null,
  "suggestions": [],
  "available_cycles": [],
  "available_cycles_total": 23,
  "source_urls": {
    "api": "https://endoflife.date/api/python.json",
    "page": "https://endoflife.date/python",
    "catalog": "https://endoflife.date/api/all.json"
  }
}
```

Why the score is 100 (from `assessment.eol_risk.components`):

- `eol_proximity` **70** — EOL 2025-10-31 passed 418 days ago (END_OF_LIFE)
- `security_support` **20** — `support` ended 2022-05-17 (security-only mode)
- `patch_currency` **15** (cap) — requested 3.9.18 is behind latest patch 3.9.25 (+10) and the latest release is >365 days old (+10)
- `raw_total` 105 → `min(100, 105)` = **100** (`capped: true`)

## 3. GET /v1/product-status?product=k8s&version=1.35.12&include_cycles=true — CRITICAL_SOON + alias + cycle list

```bash
curl -s "$BASE_URL/v1/product-status?product=k8s&version=1.35.12&include_cycles=true"
```

Compact assessment (first 8 cycle rows kept in this markdown sample; the API returns all):

```json
{
  "input_text": "k8s 1.35.12",
  "product": "kubernetes",
  "product_input": "k8s",
  "in_catalog": true,
  "product_alias_used": true,
  "cycle": "1.35",
  "cycle_assumption": "explicit_version",
  "matched_cycle": true,
  "requested_version": "1.35.12",
  "latest_patch": "1.35.12",
  "latest_release_date": "2026-12-08",
  "latest_release_age_days": 15,
  "update_available": false,
  "status": "CRITICAL_SOON",
  "eol_risk_score": 73,
  "risk_band": "high",
  "eol_risk": {
    "score": 73,
    "band": "high",
    "scoring_version": "1.0",
    "components": {
      "eol_proximity": {
        "points": 55,
        "days_until_eol": 67,
        "reason": "EOL in 67 days (31-90 day critical window)"
      },
      "security_support": {
        "points": 18,
        "support_end": "2026-12-28",
        "days_until_support_end": 5,
        "reason": "active support ends in 5 days (1-30)"
      },
      "patch_currency": {
        "points": 0,
        "reasons": [
          "up to date with the latest patch in this cycle"
        ],
        "latest_release_age_days": 15
      },
      "raw_total": 73,
      "capped": false
    },
    "reasons": [
      "EOL in 67 days (31-90 day critical window)",
      "active support ends in 5 days (1-30)",
      "up to date with the latest patch in this cycle"
    ]
  },
  "eol_date": "2027-02-28",
  "days_until_eol": 67,
  "eol_basis": "date",
  "release_date": "2025-12-17",
  "is_lts": false,
  "lts_start_date": null,
  "support_end": "2026-12-28",
  "days_until_support_end": 5,
  "support_status": "SUPPORT_ENDING_SOON",
  "extended_support_end": null,
  "extended_support_active": null,
  "codename": null,
  "link": null,
  "cycles_behind_latest": 3,
  "latest_cycle": {
    "cycle": "1.38",
    "latest_patch": "1.38.0",
    "release_date": "2026-12-16",
    "eol_date": "2028-02-28",
    "days_until_eol": 432,
    "status": "SUPPORTED",
    "is_lts": false
  },
  "recommended_upgrade_cycle": "1.36",
  "recommended_upgrade": {
    "cycle": "1.36",
    "latest_patch": "1.36.8",
    "release_date": "2026-04-22",
    "eol_date": "2027-06-28",
    "days_until_eol": 187,
    "support_end": "2027-04-28",
    "is_lts": false,
    "upgrade_cycles_skipped": 0,
    "rationale": "oldest newer cycle whose EOL is at least 180 days away (cycle 1.36: EOL 2027-06-28, 187 days left)"
  },
  "upgrade_required": true,
  "upgrade_rationale": "oldest newer cycle whose EOL is at least 180 days away (cycle 1.36: EOL 2027-06-28, 187 days left)",
  "action_required": {
    "code": "PLAN_UPGRADE_NOW",
    "priority": "P1_HIGH",
    "summary": "EOL within 90 days: plan and schedule the upgrade in the current sprint.",
    "steps": [
      "EOL is 67 days away: open an upgrade ticket to cycle 1.36 (latest patch 1.36.8) in the current sprint.",
      "Test the upgrade in staging and roll it out before the EOL date.",
      "Add this item to the CI gate so the build fails once EOL is reached."
    ]
  },
  "unknown_reason": null,
  "suggestions": [],
  "available_cycles": [],
  "available_cycles_total": 37,
  "source_urls": {
    "api": "https://endoflife.date/api/kubernetes.json",
    "page": "https://endoflife.date/kubernetes",
    "catalog": "https://endoflife.date/api/all.json"
  },
  "cycles": [
    {
      "cycle": "1.38",
      "release_date": "2026-12-16",
      "eol_date": "2028-02-28",
      "days_until_eol": 432,
      "status": "SUPPORTED",
      "eol_risk_score": 12,
      "risk_band": "minimal",
      "latest_patch": "1.38.0",
      "latest_release_date": "2026-12-16",
      "support_end": "2027-12-28",
      "is_lts": false,
      "eol_basis": "date"
    },
    {
      "cycle": "1.37",
      "release_date": "2026-08-26",
      "eol_date": "2027-10-28",
      "days_until_eol": 309,
      "status": "SUPPORTED",
      "eol_risk_score": 29,
      "risk_band": "low",
      "latest_patch": "1.37.4",
      "latest_release_date": "2026-12-08",
      "support_end": "2027-08-28",
      "is_lts": false,
      "eol_basis": "date"
    },
    {
      "cycle": "1.36",
      "release_date": "2026-04-22",
      "eol_date": "2027-06-28",
      "days_until_eol": 187,
      "status": "SUPPORTED",
      "eol_risk_score": 35,
      "risk_band": "low",
      "latest_patch": "1.36.8",
      "latest_release_date": "2026-12-08",
      "support_end": "2027-04-28",
      "is_lts": false,
      "eol_basis": "date"
    },
    {
      "cycle": "1.35",
      "release_date": "2025-12-17",
      "eol_date": "2027-02-28",
      "days_until_eol": 67,
      "status": "CRITICAL_SOON",
      "eol_risk_score": 73,
      "risk_band": "high",
      "latest_patch": "1.35.12",
      "latest_release_date": "2026-12-08",
      "support_end": "2026-12-28",
      "is_lts": false,
      "eol_basis": "date"
    },
    {
      "cycle": "1.34",
      "release_date": "2025-08-27",
      "eol_date": "2026-10-27",
      "days_until_eol": -57,
      "status": "END_OF_LIFE",
      "eol_risk_score": 90,
      "risk_band": "critical",
      "latest_patch": "1.34.13",
      "latest_release_date": "2026-10-27",
      "support_end": "2026-08-27",
      "is_lts": false,
      "eol_basis": "date"
    },
    {
      "cycle": "1.33",
      "release_date": "2025-04-23",
      "eol_date": "2026-06-28",
      "days_until_eol": -178,
      "status": "END_OF_LIFE",
      "eol_risk_score": 95,
      "risk_band": "critical",
      "latest_patch": "1.33.13",
      "latest_release_date": "2026-06-11",
      "support_end": "2026-04-28",
      "is_lts": false,
      "eol_basis": "date"
    },
    {
      "cycle": "1.32",
      "release_date": "2024-12-11",
      "eol_date": "2026-02-28",
      "days_until_eol": -298,
      "status": "END_OF_LIFE",
      "eol_risk_score": 95,
      "risk_band": "critical",
      "latest_patch": "1.32.13",
      "latest_release_date": "2026-02-26",
      "support_end": "2025-12-28",
      "is_lts": false,
      "eol_basis": "date"
    },
    {
      "cycle": "1.31",
      "release_date": "2024-08-13",
      "eol_date": "2025-11-11",
      "days_until_eol": -407,
      "status": "END_OF_LIFE",
      "eol_risk_score": 100,
      "risk_band": "critical",
      "latest_patch": "1.31.14",
      "latest_release_date": "2025-11-11",
      "support_end": "2025-08-28",
      "is_lts": false,
      "eol_basis": "date"
    },
    {
      "...": "29 more cycle rows omitted in this sample"
    }
  ],
  "cycles_total": 37,
  "cycles_truncated": false
}
```

All cycles (compact table):

| cycle | status | score | eol_date | days_until_eol | latest_patch | support_end | is_lts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1.38 | SUPPORTED | 12 | 2028-02-28 | 432 | 1.38.0 | 2027-12-28 | False |
| 1.37 | SUPPORTED | 29 | 2027-10-28 | 309 | 1.37.4 | 2027-08-28 | False |
| 1.36 | SUPPORTED | 35 | 2027-06-28 | 187 | 1.36.8 | 2027-04-28 | False |
| 1.35 | CRITICAL_SOON | 73 | 2027-02-28 | 67 | 1.35.12 | 2026-12-28 | False |
| 1.34 | END_OF_LIFE | 90 | 2026-10-27 | -57 | 1.34.13 | 2026-08-27 | False |
| 1.33 | END_OF_LIFE | 95 | 2026-06-28 | -178 | 1.33.13 | 2026-04-28 | False |
| 1.32 | END_OF_LIFE | 95 | 2026-02-28 | -298 | 1.32.13 | 2025-12-28 | False |
| 1.31 | END_OF_LIFE | 100 | 2025-11-11 | -407 | 1.31.14 | 2025-08-28 | False |
| 1.30 | END_OF_LIFE | 100 | 2025-07-15 | -526 | 1.30.14 | 2025-04-28 | False |
| 1.29 | END_OF_LIFE | 100 | 2025-02-28 | -663 | 1.29.15 | 2024-12-28 | False |
| 1.28 | END_OF_LIFE | 100 | 2024-10-22 | -792 | 1.28.15 | 2024-08-28 | False |
| 1.27 | END_OF_LIFE | 100 | 2024-07-16 | -890 | 1.27.16 | 2024-04-28 | False |
| 1.26 | END_OF_LIFE | 100 | 2024-02-28 | -1029 | 1.26.15 | 2023-12-28 | False |
| 1.25 | END_OF_LIFE | 100 | 2023-10-28 | -1152 | 1.25.16 | 2023-08-27 | False |
| 1.24 | END_OF_LIFE | 100 | 2023-07-28 | -1244 | 1.24.17 | 2023-05-28 | False |
| 1.23 | END_OF_LIFE | 100 | 2023-02-28 | -1394 | 1.23.17 | 2022-12-28 | False |
| 1.22 | END_OF_LIFE | 100 | 2022-12-08 | -1476 | 1.22.17 | 2022-08-28 | False |
| 1.21 | END_OF_LIFE | 100 | 2022-06-28 | -1639 | 1.21.14 | 2022-04-28 | False |
| 1.20 | END_OF_LIFE | 100 | 2022-02-28 | -1759 | 1.20.15 | 2021-12-28 | False |
| 1.19 | END_OF_LIFE | 100 | 2021-10-28 | -1882 | 1.19.16 | 2021-08-28 | False |
| 1.18 | END_OF_LIFE | 100 | 2021-06-18 | -2014 | 1.18.20 | 2021-04-28 | False |
| 1.17 | END_OF_LIFE | 80 | 2021-01-13 | -2170 | 1.17.17 | — | False |
| 1.16 | END_OF_LIFE | 80 | 2020-09-02 | -2303 | 1.16.15 | — | False |
| 1.15 | END_OF_LIFE | 80 | 2020-05-06 | -2422 | 1.15.12 | — | False |
| 1.14 | END_OF_LIFE | 80 | 2019-12-11 | -2569 | 1.14.10 | — | False |
| 1.13 | END_OF_LIFE | 80 | 2019-10-15 | -2626 | 1.13.12 | — | False |
| 1.12 | END_OF_LIFE | 80 | 2019-07-08 | -2725 | 1.12.10 | — | False |
| 1.11 | END_OF_LIFE | 80 | 2019-05-01 | -2793 | 1.11.10 | — | False |
| 1.10 | END_OF_LIFE | 80 | 2019-02-13 | -2870 | 1.10.13 | — | False |
| 1.9 | END_OF_LIFE | 80 | 2018-09-29 | -3007 | 1.9.11 | — | False |
| 1.8 | END_OF_LIFE | 80 | 2018-07-12 | -3086 | 1.8.15 | — | False |
| 1.7 | END_OF_LIFE | 80 | 2018-04-04 | -3185 | 1.7.16 | — | False |
| 1.6 | END_OF_LIFE | 80 | 2017-11-23 | -3317 | 1.6.13 | — | False |
| 1.5 | END_OF_LIFE | 80 | 2017-10-01 | -3370 | 1.5.8 | — | False |
| 1.4 | END_OF_LIFE | 80 | 2017-04-21 | -3533 | 1.4.12 | — | False |
| 1.3 | END_OF_LIFE | 80 | 2016-11-01 | -3704 | 1.3.10 | — | False |
| 1.2 | END_OF_LIFE | 80 | 2016-10-23 | -3713 | 1.2.7 | — | False |

## 4. GET /v1/product-status?product=nginx&version=1.31.11 — eol=false (no EOL announced)

```bash
curl -s "$BASE_URL/v1/product-status?product=nginx&version=1.31.11"
```

```json
{
  "input_text": "nginx 1.31.11",
  "product": "nginx",
  "product_input": "nginx",
  "in_catalog": true,
  "product_alias_used": false,
  "cycle": "1.31",
  "cycle_assumption": "explicit_version",
  "matched_cycle": true,
  "requested_version": "1.31.11",
  "latest_patch": "1.31.11",
  "latest_release_date": "2026-12-09",
  "latest_release_age_days": 14,
  "update_available": false,
  "status": "SUPPORTED",
  "eol_risk_score": 0,
  "risk_band": "minimal",
  "eol_risk": {
    "score": 0,
    "band": "minimal",
    "scoring_version": "1.0",
    "components": {
      "eol_proximity": {
        "points": 0,
        "days_until_eol": null,
        "reason": "no EOL date announced (eol=false)"
      },
      "security_support": {
        "points": 0,
        "support_end": null,
        "days_until_support_end": null,
        "reason": "no active-support end date published"
      },
      "patch_currency": {
        "points": 0,
        "reasons": [
          "up to date with the latest patch in this cycle"
        ],
        "latest_release_age_days": 14
      },
      "raw_total": 0,
      "capped": false
    },
    "reasons": [
      "no EOL date announced (eol=false)",
      "no active-support end date published",
      "up to date with the latest patch in this cycle"
    ]
  },
  "eol_date": null,
  "days_until_eol": null,
  "eol_basis": "no_eol_announced",
  "release_date": "2026-05-13",
  "is_lts": false,
  "lts_start_date": null,
  "support_end": null,
  "days_until_support_end": null,
  "support_status": "NO_DATA",
  "extended_support_end": null,
  "extended_support_active": null,
  "codename": null,
  "link": "https://nginx.org/en/CHANGES",
  "cycles_behind_latest": 0,
  "latest_cycle": {
    "cycle": "1.31",
    "latest_patch": "1.31.11",
    "release_date": "2026-05-13",
    "eol_date": null,
    "days_until_eol": null,
    "status": "SUPPORTED",
    "is_lts": false
  },
  "recommended_upgrade_cycle": "1.31",
  "recommended_upgrade": {
    "cycle": "1.31",
    "latest_patch": "1.31.11",
    "release_date": "2026-05-13",
    "eol_date": null,
    "days_until_eol": null,
    "support_end": null,
    "is_lts": false,
    "upgrade_cycles_skipped": 0,
    "rationale": "current cycle is supported (EOL is more than 180 days away or no EOL is announced) — no upgrade required now"
  },
  "upgrade_required": false,
  "upgrade_rationale": "current cycle is supported (EOL is more than 180 days away or no EOL is announced) — no upgrade required now",
  "action_required": {
    "code": "MONITOR",
    "priority": "P3_LOW",
    "summary": "Supported: EOL is more than 180 days away or no EOL has been announced.",
    "steps": [
      "No EOL action required now — keep the cycle on the latest patch and re-check before your next planning cycle.",
      "Call /v1/audit-stack in CI to catch when this cycle enters the 180-day warning window."
    ]
  },
  "unknown_reason": null,
  "suggestions": [],
  "available_cycles": [],
  "available_cycles_total": 32,
  "source_urls": {
    "api": "https://endoflife.date/api/nginx.json",
    "page": "https://endoflife.date/nginx",
    "catalog": "https://endoflife.date/api/all.json"
  }
}
```

## 5. GET /v1/product-status?product=pythom — UNKNOWN with suggestions (HTTP 200)

```bash
curl -s "$BASE_URL/v1/product-status?product=pythom"
```

```json
{
  "input_text": "pythom",
  "product": null,
  "product_input": "pythom",
  "in_catalog": false,
  "cycle": null,
  "cycle_assumption": null,
  "matched_cycle": false,
  "requested_version": null,
  "latest_patch": null,
  "latest_release_date": null,
  "latest_release_age_days": null,
  "update_available": null,
  "status": "UNKNOWN",
  "eol_risk_score": 0,
  "risk_band": "unknown",
  "eol_risk": {
    "score": 0,
    "band": "unknown",
    "scoring_version": "1.0",
    "components": {
      "eol_proximity": {
        "points": 0,
        "days_until_eol": null,
        "reason": "status UNKNOWN — not scored"
      },
      "security_support": {
        "points": 0,
        "support_end": null,
        "days_until_support_end": null,
        "reason": "not scored"
      },
      "patch_currency": {
        "points": 0,
        "reasons": [
          "not scored"
        ],
        "latest_release_age_days": null
      },
      "raw_total": 0,
      "capped": false
    },
    "reasons": [
      "assessment UNKNOWN: product_not_in_endoflife_date_catalog"
    ]
  },
  "eol_date": null,
  "days_until_eol": null,
  "eol_basis": "unknown",
  "release_date": null,
  "is_lts": null,
  "lts_start_date": null,
  "support_end": null,
  "days_until_support_end": null,
  "support_status": "UNKNOWN",
  "extended_support_end": null,
  "extended_support_active": null,
  "codename": null,
  "link": null,
  "cycles_behind_latest": null,
  "latest_cycle": null,
  "recommended_upgrade_cycle": null,
  "recommended_upgrade": null,
  "upgrade_required": false,
  "action_required": {
    "code": "VERIFY_PRODUCT",
    "priority": "P4_UNKNOWN",
    "summary": "Unknown product or cycle: endoflife.date has no lifecycle data to score.",
    "steps": [
      "Check the product/version spelling against the endoflife.date catalog (/v1/upcoming-eols shows valid slugs).",
      "If the product is tracked under another name, retry with that slug; otherwise verify the vendor lifecycle page manually."
    ]
  },
  "unknown_reason": "product_not_in_endoflife_date_catalog",
  "suggestions": [
    "python"
  ],
  "available_cycles": [],
  "available_cycles_total": null,
  "source_urls": {
    "api": null,
    "page": null,
    "catalog": "https://endoflife.date/api/all.json"
  }
}
```

## 6. GET /v1/audit-stack — mixed stack, CI gate fails

```bash
curl -s "$BASE_URL/v1/audit-stack?stack=python%203.9.18,%20nodejs@20.11.1,%20postgresql%2015,%20ubuntu%2022.04,%20nginx,%20k8s:1.35.12"
```

CI decision + summary:

```json
{
  "ci_should_fail": true,
  "ci_exit_code": 1,
  "ci_reasons": [
    "nodejs@20.11.1: status END_OF_LIFE, risk 100 >= 80",
    "python 3.9.18: status END_OF_LIFE, risk 100 >= 80",
    "k8s:1.35.12: status CRITICAL_SOON"
  ],
  "ci_gate": {
    "fail_on_statuses": [
      "END_OF_LIFE",
      "CRITICAL_SOON"
    ],
    "fail_on_score": 80,
    "fail_on_unknown": false
  },
  "summary": {
    "items_total": 6,
    "items_scored": 6,
    "items_unknown": 0,
    "duplicates_removed": 0,
    "max_risk_score": 100,
    "mean_risk_score": 61.33,
    "worst_item": "nodejs@20.11.1",
    "status_counts": {
      "END_OF_LIFE": 2,
      "CRITICAL_SOON": 1,
      "WARNING": 1,
      "SUPPORTED": 2,
      "UNKNOWN": 0
    },
    "risk_band_counts": {
      "critical": 2,
      "high": 2,
      "medium": 0,
      "low": 1,
      "minimal": 1,
      "unknown": 0
    },
    "upgrade_required_count": 4,
    "ci_failed_item_count": 3
  },
  "evidence": {
    "catalog_products": 490,
    "upstream_requests": 3,
    "catalog_requests": 0,
    "cache_hits": 4,
    "upstream_errors": 0,
    "item_upstream_errors": 0
  }
}
```

Ranked items (table):

| input | product | cycle | status | score | band | days_to_eol | latest_patch | recommended_upgrade |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nodejs@20.11.1 | nodejs | 20 | END_OF_LIFE | 100 | critical | -237 | 20.20.2 | 24 |
| python 3.9.18 | python | 3.9 | END_OF_LIFE | 100 | critical | -418 | 3.9.25 | 3.11 |
| k8s:1.35.12 | kubernetes | 1.35 | CRITICAL_SOON | 73 | high | 67 | 1.35.12 | 1.36 |
| ubuntu 22.04 | ubuntu | 22.04 | WARNING | 70 | high | 160 | 22.04.5 | 24.04 |
| postgresql 15 | postgresql | 15 | SUPPORTED | 25 | low | 323 | 15.20 | 15 |
| nginx | nginx | 1.31 | SUPPORTED | 0 | minimal | — | 1.31.11 | 1.31 |

Full top item (nodejs@20.11.1):

```json
{
  "input_text": "nodejs@20.11.1",
  "product": "nodejs",
  "product_input": "nodejs",
  "in_catalog": true,
  "product_alias_used": false,
  "cycle": "20",
  "cycle_assumption": "explicit_version",
  "matched_cycle": true,
  "requested_version": "20.11.1",
  "latest_patch": "20.20.2",
  "latest_release_date": "2026-03-24",
  "latest_release_age_days": 274,
  "update_available": true,
  "status": "END_OF_LIFE",
  "eol_risk_score": 100,
  "risk_band": "critical",
  "eol_risk": {
    "score": 100,
    "band": "critical",
    "scoring_version": "1.0",
    "components": {
      "eol_proximity": {
        "points": 70,
        "days_until_eol": -237,
        "reason": "EOL date passed 237 days ago (END_OF_LIFE)"
      },
      "security_support": {
        "points": 20,
        "support_end": "2024-10-22",
        "days_until_support_end": -792,
        "reason": "active support ended 792 days ago (security-only mode)"
      },
      "patch_currency": {
        "points": 15,
        "reasons": [
          "requested version 20.11.1 is not the latest patch in this cycle (20.20.2)",
          "latest patch release is 274 days old (>180)"
        ],
        "latest_release_age_days": 274
      },
      "raw_total": 105,
      "capped": true
    },
    "reasons": [
      "EOL date passed 237 days ago (END_OF_LIFE)",
      "active support ended 792 days ago (security-only mode)",
      "requested version 20.11.1 is not the latest patch in this cycle (20.20.2)",
      "latest patch release is 274 days old (>180)"
    ]
  },
  "eol_date": "2026-04-30",
  "days_until_eol": -237,
  "eol_basis": "date",
  "release_date": "2023-04-18",
  "is_lts": true,
  "lts_start_date": "2023-10-24",
  "support_end": "2024-10-22",
  "days_until_support_end": -792,
  "support_status": "SUPPORT_ENDED",
  "extended_support_end": null,
  "extended_support_active": null,
  "codename": null,
  "link": null,
  "cycles_behind_latest": 6,
  "latest_cycle": {
    "cycle": "26",
    "latest_patch": "26.15.1",
    "release_date": "2026-05-05",
    "eol_date": "2029-04-30",
    "days_until_eol": 859,
    "status": "SUPPORTED",
    "is_lts": true
  },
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
  "upgrade_rationale": "oldest newer cycle whose EOL is at least 180 days away (cycle 24: EOL 2028-04-30, 494 days left)",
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
  "suggestions": [],
  "available_cycles": [],
  "available_cycles_total": 26,
  "source_urls": {
    "api": "https://endoflife.date/api/nodejs.json",
    "page": "https://endoflife.date/nodejs",
    "catalog": "https://endoflife.date/api/all.json"
  }
}
```

## 7. GET /v1/audit-stack — healthy stack, CI gate passes

```bash
curl -s "$BASE_URL/v1/audit-stack?stack=python%203.12.4,%20ubuntu%2024.04,%20nginx"
```

```json
{
  "ci_should_fail": false,
  "ci_exit_code": 0,
  "ci_reasons": [],
  "summary": {
    "items_total": 3,
    "items_scored": 3,
    "items_unknown": 0,
    "duplicates_removed": 0,
    "max_risk_score": 42,
    "mean_risk_score": 15.33,
    "worst_item": "python 3.12.4",
    "status_counts": {
      "END_OF_LIFE": 0,
      "CRITICAL_SOON": 0,
      "WARNING": 0,
      "SUPPORTED": 3,
      "UNKNOWN": 0
    },
    "risk_band_counts": {
      "critical": 0,
      "high": 0,
      "medium": 1,
      "low": 0,
      "minimal": 2,
      "unknown": 0
    },
    "upgrade_required_count": 0,
    "ci_failed_item_count": 0
  }
}

| input | cycle | status | score | band | days_to_eol | support_status | recommended_upgrade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| python 3.12.4 | 3.12 | SUPPORTED | 42 | medium | 678 | SUPPORT_ENDED | 3.12 |
| ubuntu 24.04 | 24.04 | SUPPORTED | 4 | minimal | 890 | SUPPORTED | 24.04 |
| nginx | 1.31 | SUPPORTED | 0 | minimal | — | NO_DATA | 1.31 |

## 8. GET /v1/upcoming-eols?days=180&products=python,nodejs,kubernetes,ubuntu,nginx,react,django,angular

```bash
curl -s "$BASE_URL/v1/upcoming-eols?days=180&products=python,nodejs,kubernetes,ubuntu,nginx,react,django,angular"
```

Window + summary + evidence:

```json
{
  "window": {
    "as_of": "2026-12-23",
    "until": "2027-06-21",
    "days": 180
  },
  "query": {
    "products": [
      "python",
      "nodejs",
      "kubernetes",
      "ubuntu",
      "nginx",
      "react",
      "django",
      "angular"
    ],
    "used_default_products": false,
    "lts_only": false,
    "status": [],
    "limit": 100,
    "as_of": "2026-12-23"
  },
  "summary": {
    "products_requested": 8,
    "products_scanned": 8,
    "products_failed": 0,
    "unknown_products": 0,
    "cycles_scanned": 205,
    "upcoming_count": 4,
    "returned": 4,
    "within_30_days": 0,
    "within_90_days": 1,
    "within_180_days": 4,
    "by_status": {
      "END_OF_LIFE": 0,
      "CRITICAL_SOON": 1,
      "WARNING": 3,
      "SUPPORTED": 0,
      "UNKNOWN": 0
    }
  },
  "evidence": {
    "catalog_products": 490,
    "upstream_requests": 3,
    "catalog_requests": 0,
    "cache_hits": 6,
    "upstream_errors": 0
  }
}
```

Upcoming EOL cycles (table):

| product | cycle | eol_date | days_until_eol | status | score | latest_patch | is_lts | recommended_upgrade |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| kubernetes | 1.35 | 2027-02-28 | 67 | CRITICAL_SOON | 73 | 1.35.12 | False | 1.36 |
| django | 6.0 | 2027-04-30 | 128 | WARNING | 60 | 6.0.11 | False | 6.1 |
| nodejs | 22 | 2027-04-30 | 128 | WARNING | 60 | 22.24.0 | True | 24 |
| ubuntu | 22.04 | 2027-06-01 | 160 | WARNING | 70 | 22.04.5 | True | 24.04 |

Full first item:

```json
{
  "product": "kubernetes",
  "cycle": "1.35",
  "release_date": "2025-12-17",
  "eol_date": "2027-02-28",
  "days_until_eol": 67,
  "status": "CRITICAL_SOON",
  "eol_risk_score": 73,
  "risk_band": "high",
  "support_end": "2026-12-28",
  "support_status": "SUPPORT_ENDING_SOON",
  "latest_patch": "1.35.12",
  "latest_release_date": "2026-12-08",
  "is_lts": false,
  "recommended_upgrade_cycle": "1.36",
  "recommended_upgrade_latest_patch": "1.36.8"
}
```

## 9. Error responses

`GET /v1/audit-stack?stack=nginx&fail_on_statuses=BOGUS` → HTTP 422:

```json
{
  "detail": "Invalid fail_on_statuses value 'BOGUS'. Valid statuses: END_OF_LIFE, CRITICAL_SOON, WARNING, SUPPORTED, UNKNOWN."
}
```

`GET /v1/audit-stack` with 51 items → HTTP 422:

```json
{
  "detail": "`stack` supports at most 50 items per call (got 51)."
}
```

`GET /v1/upcoming-eols?days=0` → HTTP 422:

```json
{
  "detail": [
    {
      "type": "greater_than_equal",
      "loc": [
        "query",
        "days"
      ],
      "msg": "Input should be greater than or equal to 1",
      "input": "0",
      "ctx": {
        "ge": 1
      }
    }
  ]
}
```

`GET /v1/product-status?product=python&version=3.99` → HTTP 200 with `status: UNKNOWN` + available cycles:

```json
{
  "status": "UNKNOWN",
  "unknown_reason": "version_matches_no_published_cycle",
  "suggestions": [
    "3.9",
    "3.8",
    "3.7"
  ],
  "available_cycles": [
    "3.15",
    "3.14",
    "3.13",
    "3.12",
    "3.11",
    "3.10",
    "3.9",
    "3.8",
    "3.7",
    "3.6",
    "3.5",
    "3.4"
  ],
  "available_cycles_total": 23,
  "action_required": {
    "code": "VERIFY_PRODUCT",
    "priority": "P4_UNKNOWN",
    "summary": "Unknown product or cycle: endoflife.date has no lifecycle data to score.",
    "steps": [
      "Check the product/version spelling against the endoflife.date catalog (/v1/upcoming-eols shows valid slugs).",
      "If the product is tracked under another name, retry with that slug; otherwise verify the vendor lifecycle page manually."
    ]
  }
}
```

Validation failures return HTTP **422** (`detail` string or Pydantic error list); when `RAPIDAPI_PROXY_SECRET` is configured, a missing/invalid `X-RapidAPI-Proxy-Secret` returns **401**; if endoflife.date is unavailable (HTTP 5xx/429 after retries) the API returns **503** (in `/v1/audit-stack` and `/v1/upcoming-eols`, a single product fetch failure is isolated per item and reported in `warnings[]` / `errors[]`).

## 10. Reproduce

```bash
cd monetization_2500/rapidapi-10-eol-radar
python3 -m pytest -q                  # mocked + live tests
python3 -m pytest -q -m 'not live'    # mocked only (offline)
uvicorn app.main:app --reload --port 8000
curl -s http://127.0.0.1:8000/health
curl -s "http://127.0.0.1:8000/v1/product-status?product=python&version=3.9.18"
curl -s "http://127.0.0.1:8000/v1/audit-stack?stack=python%203.9.18,nodejs@20.11.1"
curl -s "http://127.0.0.1:8000/v1/upcoming-eols?days=180"
python3 scripts/build_docs.py        # docs/openapi.json + docs/SAMPLE_OUTPUT.md 재생성
```
