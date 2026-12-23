"""Regenerate docs/openapi.json and docs/SAMPLE_OUTPUT.md from the live app.

Usage (from the project root):
    python3 scripts/build_docs.py

1. Dumps the FastAPI OpenAPI 3.1 schema to docs/openapi.json (static copy shared by
   API.market / RapidAPI / Zyla; operationIds become MCP tool names).
2. Runs the full pytest suite (mocked + live smoke) and records the summary line.
3. Captures real request/response pairs for every endpoint (live endoflife.date API calls)
   into docs/SAMPLE_OUTPUT.md.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.sources import clear_cache  # noqa: E402

DOCS = ROOT / "docs"
AS_OF = "2026-12-23"


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def _run_pytest() -> str:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--no-header"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    lines = [ln for ln in out.strip().splitlines() if ln.strip()]
    summary = lines[-1] if lines else "(no pytest output)"
    if proc.returncode != 0:
        print(out)
        raise SystemExit(f"pytest failed with exit code {proc.returncode}")
    return summary


def _get(client: TestClient, path: str, params: dict | None = None) -> dict:
    r = client.get(path, params=params or {})
    if r.status_code != 200:
        raise SystemExit(f"live call failed: GET {path} -> {r.status_code} {r.text[:300]}")
    return r.json()


def _compact_assessment(a: dict) -> dict:
    """Trim an assessment for the markdown sample (drop noisy cycle rows if any)."""
    out = dict(a)
    if "cycles" in out:
        out["cycles"] = out["cycles"][:8] + [{"...": f"{len(a['cycles']) - 8} more cycle rows omitted in this sample"}]
    return out


def _table(rows: list[dict], header: list[str], keys: list[str]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    for r in rows:
        cells = []
        for k in keys:
            v = r.get(k)
            if isinstance(v, list):
                v = ", ".join(str(x) for x in v)
            cells.append(str(v if v is not None else "—").replace("|", "\\|")[:120])
        out.append("| " + " | ".join(cells) + " |")
    return out


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    clear_cache()
    client = TestClient(app)

    # ---- static OpenAPI (for API.market / RapidAPI / Zyla import)
    spec = client.get("/openapi.json").json()
    (DOCS / "openapi.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---- full pytest (mocked + live)
    pytest_summary = _run_pytest()

    # ---- live request/response pairs
    clear_cache()
    health = client.get("/health").json()

    py39 = _get(client, "/v1/product-status", {"product": "python", "version": "3.9.18", "as_of": AS_OF})
    k8s135 = _get(
        client,
        "/v1/product-status",
        {"product": "k8s", "version": "1.35.12", "include_cycles": "true", "as_of": AS_OF},
    )
    nginx = _get(client, "/v1/product-status", {"product": "nginx", "version": "1.31.11", "as_of": AS_OF})
    unknown = _get(client, "/v1/product-status", {"product": "pythom", "as_of": AS_OF})

    audit = _get(
        client,
        "/v1/audit-stack",
        {
            "stack": "python 3.9.18, nodejs@20.11.1, postgresql 15, ubuntu 22.04, nginx, k8s:1.35.12",
            "as_of": AS_OF,
        },
    )
    audit_pass = _get(
        client,
        "/v1/audit-stack",
        {"stack": "python 3.12.4, ubuntu 24.04, nginx", "as_of": AS_OF},
    )
    upcoming = _get(
        client,
        "/v1/upcoming-eols",
        {"days": 180, "products": "python,nodejs,kubernetes,ubuntu,nginx,react,django,angular", "as_of": AS_OF},
    )

    err_status = client.get("/v1/audit-stack", params={"stack": "nginx", "fail_on_statuses": "BOGUS", "as_of": AS_OF}).json()
    err_limit = client.get(
        "/v1/audit-stack",
        params={"stack": ", ".join(f"python 3.9.{i}" for i in range(1, 52)), "as_of": AS_OF},
    ).json()
    err_days = client.get("/v1/upcoming-eols", params={"days": 0, "as_of": AS_OF}).json()
    err_ver = client.get("/v1/product-status", params={"product": "python", "version": "3.99", "as_of": AS_OF}).json()

    md: list[str] = []
    md.append("# SAMPLE_OUTPUT — Stack EOL & Deprecation Risk Radar API")
    md.append("")
    md.append(f"- Generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    md.append(f"- API version: **{health['version']}** · service: `{health['service']}`")
    md.append(f"- Reference date (`as_of`): **{AS_OF}** (default: today UTC; `as_of` overrides it)")
    md.append(f"- pytest result (mock + live): `{pytest_summary}`")
    md.append("")
    md.append(
        "All responses below were produced live: FastAPI `TestClient` → real endoflife.date API "
        "(captured 2026-12-23 UTC, no API keys). endoflife.date is updated continuously, so counts, "
        "cycles and scores will differ when you re-run; the scoring formula and response shape do not."
    )
    md.append("")

    md.append("## 1. GET /health")
    md.append("")
    md.append("```json")
    md.append(_j(health))
    md.append("```")
    md.append("")

    md.append("## 2. GET /v1/product-status?product=python&version=3.9.18 — END_OF_LIFE")
    md.append("")
    md.append("```bash")
    md.append('curl -s "$BASE_URL/v1/product-status?product=python&version=3.9.18"')
    md.append("```")
    md.append("")
    md.append("Envelope:")
    md.append("")
    md.append("```json")
    md.append(_j({k: v for k, v in py39.items() if k != "assessment"}))
    md.append("```")
    md.append("")
    md.append("Assessment:")
    md.append("")
    md.append("```json")
    md.append(_j(py39["assessment"]))
    md.append("```")
    md.append("")
    md.append("Why the score is 100 (from `assessment.eol_risk.components`):")
    md.append("")
    md.append("- `eol_proximity` **70** — EOL 2025-10-31 passed 418 days ago (END_OF_LIFE)")
    md.append("- `security_support` **20** — `support` ended 2022-05-17 (security-only mode)")
    md.append("- `patch_currency` **15** (cap) — requested 3.9.18 is behind latest patch 3.9.25 (+10) and the latest release is >365 days old (+10)")
    md.append("- `raw_total` 105 → `min(100, 105)` = **100** (`capped: true`)")
    md.append("")

    md.append("## 3. GET /v1/product-status?product=k8s&version=1.35.12&include_cycles=true — CRITICAL_SOON + alias + cycle list")
    md.append("")
    md.append("```bash")
    md.append('curl -s "$BASE_URL/v1/product-status?product=k8s&version=1.35.12&include_cycles=true"')
    md.append("```")
    md.append("")
    md.append("Compact assessment (first 8 cycle rows kept in this markdown sample; the API returns all):")
    md.append("")
    md.append("```json")
    md.append(_j(_compact_assessment(k8s135["assessment"])))
    md.append("```")
    md.append("")
    md.append("All cycles (compact table):")
    md.append("")
    md.extend(
        _table(
            k8s135["assessment"]["cycles"],
            ["cycle", "status", "score", "eol_date", "days_until_eol", "latest_patch", "support_end", "is_lts"],
            ["cycle", "status", "eol_risk_score", "eol_date", "days_until_eol", "latest_patch", "support_end", "is_lts"],
        )
    )
    md.append("")

    md.append("## 4. GET /v1/product-status?product=nginx&version=1.31.11 — eol=false (no EOL announced)")
    md.append("")
    md.append("```bash")
    md.append('curl -s "$BASE_URL/v1/product-status?product=nginx&version=1.31.11"')
    md.append("```")
    md.append("")
    md.append("```json")
    md.append(_j(nginx["assessment"]))
    md.append("```")
    md.append("")

    md.append("## 5. GET /v1/product-status?product=pythom — UNKNOWN with suggestions (HTTP 200)")
    md.append("")
    md.append("```bash")
    md.append('curl -s "$BASE_URL/v1/product-status?product=pythom"')
    md.append("```")
    md.append("")
    md.append("```json")
    md.append(_j(unknown["assessment"]))
    md.append("```")
    md.append("")

    md.append("## 6. GET /v1/audit-stack — mixed stack, CI gate fails")
    md.append("")
    md.append("```bash")
    md.append('curl -s "$BASE_URL/v1/audit-stack?stack=python%203.9.18,%20nodejs@20.11.1,%20postgresql%2015,%20ubuntu%2022.04,%20nginx,%20k8s:1.35.12"')
    md.append("```")
    md.append("")
    md.append("CI decision + summary:")
    md.append("")
    md.append("```json")
    md.append(
        _j(
            {
                "ci_should_fail": audit["ci_should_fail"],
                "ci_exit_code": audit["ci_exit_code"],
                "ci_reasons": audit["ci_reasons"],
                "ci_gate": audit["ci_gate"],
                "summary": audit["summary"],
                "evidence": audit["evidence"],
            }
        )
    )
    md.append("```")
    md.append("")
    md.append("Ranked items (table):")
    md.append("")
    md.extend(
        _table(
            audit["items"],
            ["input", "product", "cycle", "status", "score", "band", "days_to_eol", "latest_patch", "recommended_upgrade"],
            ["input_text", "product", "cycle", "status", "eol_risk_score", "risk_band", "days_until_eol", "latest_patch", "recommended_upgrade_cycle"],
        )
    )
    md.append("")
    md.append("Full top item (nodejs@20.11.1):")
    md.append("")
    md.append("```json")
    md.append(_j(audit["items"][0]))
    md.append("```")
    md.append("")

    md.append("## 7. GET /v1/audit-stack — healthy stack, CI gate passes")
    md.append("")
    md.append("```bash")
    md.append('curl -s "$BASE_URL/v1/audit-stack?stack=python%203.12.4,%20ubuntu%2024.04,%20nginx"')
    md.append("```")
    md.append("")
    md.append("```json")
    md.append(
        _j(
            {
                "ci_should_fail": audit_pass["ci_should_fail"],
                "ci_exit_code": audit_pass["ci_exit_code"],
                "ci_reasons": audit_pass["ci_reasons"],
                "summary": audit_pass["summary"],
            }
        )
    )
    md.append("")
    md.extend(
        _table(
            audit_pass["items"],
            ["input", "cycle", "status", "score", "band", "days_to_eol", "support_status", "recommended_upgrade"],
            ["input_text", "cycle", "status", "eol_risk_score", "risk_band", "days_until_eol", "support_status", "recommended_upgrade_cycle"],
        )
    )
    md.append("")

    md.append("## 8. GET /v1/upcoming-eols?days=180&products=python,nodejs,kubernetes,ubuntu,nginx,react,django,angular")
    md.append("")
    md.append("```bash")
    md.append('curl -s "$BASE_URL/v1/upcoming-eols?days=180&products=python,nodejs,kubernetes,ubuntu,nginx,react,django,angular"')
    md.append("```")
    md.append("")
    md.append("Window + summary + evidence:")
    md.append("")
    md.append("```json")
    md.append(
        _j(
            {
                "window": upcoming["window"],
                "query": upcoming["query"],
                "summary": upcoming["summary"],
                "evidence": upcoming["evidence"],
            }
        )
    )
    md.append("```")
    md.append("")
    md.append("Upcoming EOL cycles (table):")
    md.append("")
    md.extend(
        _table(
            upcoming["upcoming"],
            ["product", "cycle", "eol_date", "days_until_eol", "status", "score", "latest_patch", "is_lts", "recommended_upgrade"],
            ["product", "cycle", "eol_date", "days_until_eol", "status", "eol_risk_score", "latest_patch", "is_lts", "recommended_upgrade_cycle"],
        )
    )
    md.append("")
    md.append("Full first item:")
    md.append("")
    md.append("```json")
    md.append(_j(upcoming["upcoming"][0]) if upcoming["upcoming"] else "null")
    md.append("```")
    md.append("")

    md.append("## 9. Error responses")
    md.append("")
    md.append("`GET /v1/audit-stack?stack=nginx&fail_on_statuses=BOGUS` → HTTP 422:")
    md.append("")
    md.append("```json")
    md.append(_j(err_status))
    md.append("```")
    md.append("")
    md.append("`GET /v1/audit-stack` with 51 items → HTTP 422:")
    md.append("")
    md.append("```json")
    md.append(_j(err_limit))
    md.append("```")
    md.append("")
    md.append("`GET /v1/upcoming-eols?days=0` → HTTP 422:")
    md.append("")
    md.append("```json")
    md.append(_j(err_days))
    md.append("```")
    md.append("")
    md.append("`GET /v1/product-status?product=python&version=3.99` → HTTP 200 with `status: UNKNOWN` + available cycles:")
    md.append("")
    md.append("```json")
    md.append(_j({k: err_ver["assessment"].get(k) for k in ("status", "unknown_reason", "suggestions", "available_cycles", "available_cycles_total", "action_required")}))
    md.append("```")
    md.append("")
    md.append(
        "Validation failures return HTTP **422** (`detail` string or Pydantic error list); when `RAPIDAPI_PROXY_SECRET` is "
        "configured, a missing/invalid `X-RapidAPI-Proxy-Secret` returns **401**; if endoflife.date is unavailable "
        "(HTTP 5xx/429 after retries) the API returns **503** (in `/v1/audit-stack` and `/v1/upcoming-eols`, a single "
        "product fetch failure is isolated per item and reported in `warnings[]` / `errors[]`)."
    )
    md.append("")

    md.append("## 10. Reproduce")
    md.append("")
    md.append("```bash")
    md.append("cd monetization_2500/rapidapi-10-eol-radar")
    md.append("python3 -m pytest -q                  # mocked + live tests")
    md.append("python3 -m pytest -q -m 'not live'    # mocked only (offline)")
    md.append("uvicorn app.main:app --reload --port 8000")
    md.append("curl -s http://127.0.0.1:8000/health")
    md.append('curl -s "http://127.0.0.1:8000/v1/product-status?product=python&version=3.9.18"')
    md.append('curl -s "http://127.0.0.1:8000/v1/audit-stack?stack=python%203.9.18,nodejs@20.11.1"')
    md.append('curl -s "http://127.0.0.1:8000/v1/upcoming-eols?days=180"')
    md.append("python3 scripts/build_docs.py        # docs/openapi.json + docs/SAMPLE_OUTPUT.md 재생성")
    md.append("```")
    md.append("")

    (DOCS / "SAMPLE_OUTPUT.md").write_text("\n".join(md), encoding="utf-8")

    print("wrote docs/openapi.json and docs/SAMPLE_OUTPUT.md")
    print("pytest:", pytest_summary)
    print("audit summary:", json.dumps(audit["summary"]))
    print("upcoming summary:", json.dumps(upcoming["summary"]))


if __name__ == "__main__":
    main()
