"""Stack EOL & Deprecation Risk Radar API — FastAPI entry point.

API.market / RapidAPI / Zyla ready: every business endpoint is a plain JSON GET with
query parameters, and the OpenAPI 3.1 schema is served at /openapi.json (a static copy
lives in docs/openapi.json with stable operationIds that become MCP tool names).
"""

from __future__ import annotations

import os
import uuid
from datetime import date, datetime, timezone
from typing import Any, Iterator

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request

from . import API_NAME, __version__
from .radar import (
    DEFAULT_UPCOMING_PRODUCTS,
    DISCLAIMER,
    SCORING_MODEL,
    STATUSES,
    InputError,
    audit_stack_core,
    product_status_core,
    upcoming_eols_core,
)
from .sources import USER_AGENT, SourceClient, SourceError

SOURCES = ["endoflife.date/api/all.json", "endoflife.date/api/{product}.json"]

DESCRIPTION = """
**Audit a technology stack for end-of-life (EOL) and deprecation risk in one call — get a 0–100
`eol_risk_score`, a typed `status`, an upgrade target and a CI/CD gate for AI agents and DevOps/security teams.**

Stack EOL & Deprecation Risk Radar sits on top of the **official, keyless endoflife.date API**
(community-maintained lifecycle data for ~490 products: Python, Node.js, PostgreSQL, Kubernetes, Ubuntu,
nginx, React, Django, …). Instead of dumping a list of dates, it resolves each `product@version` to the
published release cycle, evaluates it against a reference date and returns:

- **`status`** — `END_OF_LIFE` (EOL date passed or eol=true) · `CRITICAL_SOON` (EOL ≤ 90 days) ·
  `WARNING` (EOL ≤ 180 days) · `SUPPORTED` (> 180 days or no EOL announced) · `UNKNOWN` (no data).
- **`eol_risk_score` (0–100)** + `risk_band` (`critical` 80–100 · `high` 60–79 · `medium` 40–59 ·
  `low` 20–39 · `minimal` 0–19 · `unknown`) with an auditable `eol_risk.components` breakdown:
  `score = min(100, eol_proximity + security_support + patch_currency)`
  - `eol_proximity` (0–70): END_OF_LIFE 70 · CRITICAL_SOON 1–30 d 65 / 31–90 d 55 · WARNING 91–180 d 40 ·
    SUPPORTED 181–365 d 25 / 366–730 d 12 / 731+ d 4 · no EOL announced 0
  - `security_support` (0–20): the cycle's `support` date when it ends before its EOL
    (ended 20 · 1–30 d 18 · 31–90 d 14 · 91–180 d 10 · 181–365 d 4)
  - `patch_currency` (0–15): requested version is not the latest patch of the cycle +10 · latest release
    in the cycle older than 365 d +10 / older than 180 d +5 (cap 15)
- **Upgrade target** — `recommended_upgrade_cycle`, `recommended_upgrade` (latest patch, EOL, days left,
  `upgrade_cycles_skipped`, rationale), `latest_patch`, `latest_release_date`, `update_available`.
- **Lifecycle detail** — `eol_date`, `days_until_eol`, `release_date`, `support_end`, `support_status`,
  `is_lts`, `lts_start_date`, `extended_support_end`, `extended_support_active`, `cycles_behind_latest`.
- **CI/CD gate** — `/v1/audit-stack` returns `ci_should_fail`, `ci_exit_code`, `ci_reasons[]` and the echoed
  `ci_gate` thresholds, so a pipeline or AI agent can branch on one boolean.

### Endpoints

| Method | Path | operationId (MCP tool name) | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | `health_check` | Liveness probe |
| GET | `/` | `service_index` | Service metadata, scoring model, endpoint list |
| GET | `/v1/product-status` | `stack_eol_product_status` | EOL risk for one `product[@version]` |
| GET | `/v1/audit-stack` | `stack_eol_audit` | Batch-audit up to 50 stack items + CI/CD gate |
| GET | `/v1/upcoming-eols` | `stack_eol_upcoming` | Cycles whose EOL falls within the next N days |

### Stack item syntax

`product`, `product version`, `product@version`, `product:version` or `product==version` — e.g.
`python`, `python 3.9.18`, `nodejs@20.11.1`, `k8s:1.33.5`, `ubuntu 22.04`, `postgres 15`, `react 18.3.1`.
Common aliases are resolved to endoflife.date slugs (`node` → `nodejs`, `postgres` → `postgresql`,
`k8s` → `kubernetes`, `golang` → `go`, `.net` → `dotnet`, …). When no version is given, the newest
published cycle is assessed and `cycle_assumption` says so.

### Notes and honest limits

- **Informational only — not a security guarantee or vendor notice.** EOL dates are community-maintained
  (endoflife.date aggregates vendor lifecycle pages). Verify against the vendor's official policy before
  procurement or production decisions. Independent tool, not affiliated with endoflife.date.
- A version that matches no published cycle (`version_matches_no_published_cycle`) or a product not in the
  endoflife.date catalog returns **HTTP 200 with `status: UNKNOWN`**, plus `suggestions[]` /
  `available_cycles[]` — never an invented date.
- `/v1/upcoming-eols` scans the `products` you pass (max 60). When omitted it scans a built-in default list
  of 32 popular stack products (Python, Node.js, PostgreSQL, MySQL, Kubernetes, Ubuntu, nginx, React, …).
- Data is fetched live from endoflife.date (public, keyless) and cached in-process for a short TTL.
"""

from .openapi_examples import RESPONSE_EXAMPLES


app = FastAPI(
    title="Stack EOL & Deprecation Risk Radar API",
    version=__version__,
    description=DESCRIPTION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    contact={"name": "Stack EOL & Deprecation Risk Radar API"},
    license_info={"name": "Commercial API - API.market listing"},
    servers=[{"url": "/", "description": "Current host (API.market gateway or direct deployment)"}],
    openapi_tags=[
        {"name": "health", "description": "Liveness and service info"},
        {"name": "product-status", "description": "EOL risk assessment for a single product@version"},
        {"name": "audit-stack", "description": "Batch stack audit with CI/CD gate decision"},
        {"name": "upcoming-eols", "description": "Cycles whose EOL falls within the next N days"},
    ],
)

def _install_openapi_examples(application: FastAPI) -> None:
    """Attach media-type-level 200 response examples (trimmed real live responses, 2026-12-25)."""
    base_openapi = application.openapi

    def custom_openapi():
        if application.openapi_schema:
            return application.openapi_schema
        schema = base_openapi()
        paths = schema.get("paths", {})
        for key, example in RESPONSE_EXAMPLES.items():
            method, _, path = key.partition(" ")
            operation = (paths.get(path) or {}).get(method.lower())
            if operation is None:
                continue
            responses = operation.setdefault("responses", {})
            content = responses.setdefault("200", {}).setdefault("content", {}).setdefault("application/json", {})
            content.setdefault("example", example)
        return schema

    application.openapi = custom_openapi


_install_openapi_examples(app)



def verify_proxy_secret(request: Request) -> None:
    """Optional RapidAPI gateway check.

    When ``RAPIDAPI_PROXY_SECRET`` is set in the environment, business endpoints require the
    matching ``X-RapidAPI-Proxy-Secret`` header (RapidAPI sends it automatically).
    When the variable is unset the check is disabled. The header is read from the raw
    request so it does not appear as an input parameter in the public OpenAPI schema.
    """
    expected = os.environ.get("RAPIDAPI_PROXY_SECRET")
    if not expected:
        return
    supplied = request.headers.get("X-RapidAPI-Proxy-Secret")
    if not supplied or supplied != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-RapidAPI-Proxy-Secret header.")


def get_source_client() -> Iterator[SourceClient]:
    """FastAPI dependency: an httpx-backed endoflife.date client scoped to one request.

    Tests override this dependency with an ``httpx.MockTransport`` client.
    """
    timeout = httpx.Timeout(30.0, connect=10.0)
    with httpx.Client(
        timeout=timeout,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
    ) as http:
        yield SourceClient(http)


def _envelope(endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "api_version": __version__,
        "service": API_NAME,
        "endpoint": endpoint,
        "request_id": uuid.uuid4().hex[:12],
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        **payload,
    }


def _handle_errors(fn, *args, **kwargs) -> dict[str, Any]:
    try:
        return fn(*args, **kwargs)
    except InputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SourceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _reference_date(as_of: date | None) -> date:
    """Reference date for days-until math. Default: today in UTC."""
    if as_of is not None:
        return as_of
    return datetime.now(timezone.utc).date()


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.replace("\n", ",").split(",") if part.strip()]


@app.get(
    "/",
    tags=["health"],
    summary="Service index",
    operation_id="service_index",
    description="Service metadata, version, endpoint list, scoring model and usage notes.",
)
def root() -> dict[str, Any]:
    return {
        "service": API_NAME,
        "name": "Stack EOL & Deprecation Risk Radar API",
        "version": __version__,
        "description": (
            "End-of-life and deprecation risk radar for a technology stack on the official keyless "
            "endoflife.date API: per-item status (END_OF_LIFE / CRITICAL_SOON / WARNING / SUPPORTED / UNKNOWN), "
            "0-100 eol_risk_score, upgrade target (recommended_upgrade_cycle, latest_patch), batch stack audit "
            "with a CI/CD gate (ci_should_fail) and upcoming-EOL window scan."
        ),
        "docs": "/docs",
        "openapi": "/openapi.json",
        "endpoints": [
            "GET /health",
            "GET /v1/product-status",
            "GET /v1/audit-stack",
            "GET /v1/upcoming-eols",
        ],
        "sources": SOURCES,
        "statuses": list(STATUSES),
        "scoring": SCORING_MODEL,
        "default_upcoming_products": list(DEFAULT_UPCOMING_PRODUCTS),
        "reference_date_timezone": "UTC (override with `as_of`)",
        "disclaimer": DISCLAIMER,
    }


@app.get(
    "/health",
    tags=["health"],
    summary="Health check",
    operation_id="health_check",
    description="Liveness probe. Returns status, service name, version and the live source list.",
)
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": API_NAME,
        "version": __version__,
        "sources": SOURCES,
    }


@app.get(
    "/v1/product-status",
    tags=["product-status"],
    summary="EOL risk and upgrade target for one product@version",
    operation_id="stack_eol_product_status",
    description=(
        "Assess one technology stack item against endoflife.date lifecycle data at the reference date `as_of`. "
        "Pass `product` (slug or common alias: python, nodejs, postgresql, kubernetes, ubuntu, nginx, react, "
        "django, …) and optionally `version` (e.g. `3.9.18`, `20.11.1`, `1.33.5`, `22.04`; matched to the most "
        "specific published cycle). Returns `status` (END_OF_LIFE / CRITICAL_SOON / WARNING / SUPPORTED / "
        "UNKNOWN), `eol_risk_score` (0-100) with an auditable breakdown, `eol_date` / `days_until_eol`, "
        "`support_end` / `support_status`, `latest_patch`, `update_available`, `recommended_upgrade_cycle` + "
        "`recommended_upgrade` target details, `action_required` steps and `source_urls`. Unknown products or "
        "versions return HTTP 200 with `status: UNKNOWN` plus `suggestions` / `available_cycles`."
    ),
    dependencies=[Depends(verify_proxy_secret)],
    response_description="Full EOL risk assessment for one product/version (or UNKNOWN with suggestions).",
)
def product_status(
    product: str = Query(
        ...,
        min_length=1,
        max_length=80,
        description="Product name or alias: endoflife.date slug (`python`, `nodejs`, `postgresql`, `kubernetes`, `ubuntu`, `nginx`, `react`) or common alias (`node`, `k8s`, `postgres`, `golang`, `.net`).",
        examples=["python"],
    ),
    version: str | None = Query(
        None,
        max_length=40,
        description="Optional version to match to a cycle: `3.9.18` → cycle `3.9`; `20.11.1` → `20`; `1.33.5` → `1.33`; `22.04` → `22.04`. When omitted, the newest published cycle is assessed.",
        examples=["3.9.18"],
    ),
    include_cycles: bool = Query(
        False,
        description="When true, include a `cycles[]` list (newest first, up to 100) scoring every published cycle of the product.",
    ),
    as_of: date | None = Query(
        None,
        description="Reference date for days-until math (YYYY-MM-DD). Default: today (UTC). Pass a date to reproduce or project a snapshot.",
        examples=["2026-12-23"],
    ),
    sc: SourceClient = Depends(get_source_client),
) -> dict[str, Any]:
    today = _reference_date(as_of)
    payload = _handle_errors(
        product_status_core,
        sc,
        today,
        product,
        version=version,
        include_cycles=include_cycles,
    )
    payload["query"] = {
        "product": product,
        "version": version,
        "include_cycles": include_cycles,
        "as_of": today.isoformat(),
    }
    payload["disclaimer"] = DISCLAIMER
    return _envelope("stack_eol_product_status", payload)


@app.get(
    "/v1/audit-stack",
    tags=["audit-stack"],
    summary="Batch stack EOL audit with CI/CD gate",
    operation_id="stack_eol_audit",
    description=(
        "Audit up to 50 stack items in one call. Pass `stack` as a comma- or newline-separated list of "
        "`product[@version]` items (e.g. `python 3.9.18, nodejs@20.11.1, postgresql 15, ubuntu 22.04, nginx`). "
        "Every item gets the full `/v1/product-status` assessment, sorted by risk score (highest first). "
        "The response carries a CI/CD gate decision: `ci_should_fail` is true when any item's `status` is in "
        "`fail_on_statuses` (default `END_OF_LIFE,CRITICAL_SOON`), or its `eol_risk_score` is >= `fail_on_score` "
        "(default 80), or `fail_on_unknown=true` and the item is UNKNOWN. `ci_exit_code` (0/1) and `ci_reasons[]` "
        "make branching trivial for pipelines and AI agents."
    ),
    dependencies=[Depends(verify_proxy_secret)],
    response_description="Risk-ranked stack items, summary counts, ci_should_fail / ci_exit_code / ci_reasons and evidence.",
)
def audit_stack(
    stack: str = Query(
        ...,
        min_length=1,
        max_length=6000,
        description=(
            "Comma- or newline-separated stack items, format `product[@version]` (also accepts `product version`, "
            "`product:version`, `product==version`). Up to 50 items; exact duplicates are removed and counted in "
            "`summary.duplicates_removed`."
        ),
        examples=["python 3.9.18, nodejs@20.11.1, postgresql 15, ubuntu 22.04, nginx, k8s:1.33.5"],
    ),
    fail_on_statuses: str = Query(
        "END_OF_LIFE,CRITICAL_SOON",
        max_length=200,
        description="Comma-separated statuses that fail the gate: END_OF_LIFE, CRITICAL_SOON, WARNING, SUPPORTED, UNKNOWN. An empty string disables the status check.",
        examples=["END_OF_LIFE,CRITICAL_SOON"],
    ),
    fail_on_score: int = Query(
        80,
        ge=0,
        le=100,
        description="Fail the gate when any scored item's eol_risk_score is >= this value (default 80).",
    ),
    fail_on_unknown: bool = Query(
        False,
        description="When true, any UNKNOWN item (product not in endoflife.date or version not matched) also fails the gate.",
    ),
    as_of: date | None = Query(
        None,
        description="Reference date for days-until math (YYYY-MM-DD). Default: today (UTC).",
        examples=["2026-12-23"],
    ),
    sc: SourceClient = Depends(get_source_client),
) -> dict[str, Any]:
    today = _reference_date(as_of)
    payload = _handle_errors(
        audit_stack_core,
        sc,
        today,
        stack,
        fail_on_statuses=_split_csv(fail_on_statuses),
        fail_on_score=fail_on_score,
        fail_on_unknown=fail_on_unknown,
    )
    payload["query"] = {
        "stack": stack,
        "fail_on_statuses": payload["ci_gate"]["fail_on_statuses"],
        "fail_on_score": fail_on_score,
        "fail_on_unknown": fail_on_unknown,
        "as_of": today.isoformat(),
    }
    payload["disclaimer"] = DISCLAIMER
    return _envelope("stack_eol_audit", payload)


@app.get(
    "/v1/upcoming-eols",
    tags=["upcoming-eols"],
    summary="Cycles reaching end-of-life within the next N days",
    operation_id="stack_eol_upcoming",
    description=(
        "EOL radar for the next `days` days (default 180): scans each requested product's published cycles "
        "and returns every cycle whose `eol` date falls in `[as_of, as_of + days]`, sorted by "
        "`days_until_eol` ascending. Each item carries `status` (CRITICAL_SOON / WARNING / SUPPORTED, or "
        "END_OF_LIFE when EOL is today), `eol_risk_score`, `risk_band`, `support_end`, `latest_patch` and a "
        "suggested `recommended_upgrade_cycle`. Pass `products` as comma-separated slugs (max 60). When omitted, "
        "the built-in default list of 32 popular stack products is scanned (Python, Node.js, PostgreSQL, MySQL, "
        "Kubernetes, Ubuntu, nginx, React, Django, …)."
    ),
    dependencies=[Depends(verify_proxy_secret)],
    response_description="Upcoming EOL cycles in the window with summary counts, unknown products and evidence.",
)
def upcoming_eols(
    days: int = Query(180, ge=1, le=3650, description="How many days ahead to scan for EOL dates (default 180)."),
    products: str | None = Query(
        None,
        max_length=1500,
        description=(
            "Comma-separated endoflife.date product slugs to scan (max 60). Omit to scan the built-in default "
            "list of 32 popular stack products. Unknown slugs are listed in `unknown_products[]` with suggestions."
        ),
        examples=["python, nodejs, kubernetes, ubuntu, nginx, react"],
    ),
    lts_only: bool = Query(False, description="Only include cycles whose `lts` field is truthy (LTS release line)."),
    status: str | None = Query(
        None,
        max_length=120,
        description="Optional comma-separated status filter: END_OF_LIFE, CRITICAL_SOON, WARNING, SUPPORTED.",
        examples=["CRITICAL_SOON,WARNING"],
    ),
    limit: int = Query(100, ge=1, le=200, description="Maximum upcoming cycles returned (default 100; full count in summary.upcoming_count)."),
    as_of: date | None = Query(
        None,
        description="Reference date for the window start and days-until math (YYYY-MM-DD). Default: today (UTC).",
        examples=["2026-12-23"],
    ),
    sc: SourceClient = Depends(get_source_client),
) -> dict[str, Any]:
    today = _reference_date(as_of)
    payload = _handle_errors(
        upcoming_eols_core,
        sc,
        today,
        days,
        products_raw=_split_csv(products) if products else None,
        lts_only=lts_only,
        status_filter=_split_csv(status),
        limit=limit,
    )
    payload["query"]["as_of"] = today.isoformat()
    payload["disclaimer"] = DISCLAIMER
    return _envelope("stack_eol_upcoming", payload)
