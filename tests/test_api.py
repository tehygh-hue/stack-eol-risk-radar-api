"""pytest suite for the Stack EOL & Deprecation Risk Radar API.

- Mocked tests replay real endoflife.date API responses captured in tests/fixtures/
  (no network needed; run with ``-m 'not live'``).
- Live tests (marked ``live``) hit the real endoflife.date API.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest
from fastapi.testclient import TestClient

from app import radar as R
from app.main import API_NAME, app, get_source_client
from app.sources import SourceClient, TTLCache, clear_cache

FIX = Path(__file__).parent / "fixtures"
AS_OF = "2026-12-23"
TODAY = date(2026, 12, 23)
PRODUCT_FIXTURES = (
    "python",
    "nodejs",
    "postgresql",
    "kubernetes",
    "ubuntu",
    "nginx",
    "react",
    "django",
    "angular",
)


def fixture(name: str) -> Any:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- #
# mock endoflife.date router
# --------------------------------------------------------------------------- #
class Recorder:
    """httpx.MockTransport handler that replays fixtures and records request URLs."""

    def __init__(self, overrides: list[tuple[Callable[[httpx.Request], bool], Any]] | None = None) -> None:
        self.urls: list[str] = []
        self.overrides = overrides or []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.urls.append(url)
        for pred, resp in self.overrides:
            if pred(request):
                return resp() if callable(resp) else resp

        path = request.url.path
        if path == "/api/all.json":
            return httpx.Response(200, json=fixture("all_products"))
        if path.startswith("/api/") and path.endswith(".json"):
            slug = path[len("/api/") : -len(".json")]
            if slug in PRODUCT_FIXTURES:
                return httpx.Response(200, json=fixture(slug))
            return httpx.Response(404, text="<!DOCTYPE html><html><title>Page not Found</title></html>")
        return httpx.Response(404, text="not found")


@pytest.fixture
def client_factory():
    """Build a TestClient whose SourceClient talks to an httpx.MockTransport."""
    clients: list[TestClient] = []

    def _make(handler: Callable[[httpx.Request], httpx.Response]) -> TestClient:
        def override():
            http = httpx.Client(transport=httpx.MockTransport(handler), timeout=10.0)
            try:
                yield SourceClient(http, cache=TTLCache())
            finally:
                http.close()

        app.dependency_overrides[get_source_client] = override
        client = TestClient(app)
        clients.append(client)
        return client

    yield _make
    app.dependency_overrides.clear()


@pytest.fixture
def api(client_factory) -> TestClient:
    return client_factory(Recorder())


def _get_assessment(client: TestClient, **params) -> dict[str, Any]:
    r = client.get("/v1/product-status", params={"as_of": AS_OF, **params})
    assert r.status_code == 200, r.text
    return r.json()["assessment"]


# --------------------------------------------------------------------------- #
# unit tests — status / scoring primitives
# --------------------------------------------------------------------------- #
def test_band_boundaries():
    assert R.band_for(100, R.STATUS_SUPPORTED) == "critical"
    assert R.band_for(80, R.STATUS_WARNING) == "critical"
    assert R.band_for(79, R.STATUS_WARNING) == "high"
    assert R.band_for(60, R.STATUS_WARNING) == "high"
    assert R.band_for(59, R.STATUS_SUPPORTED) == "medium"
    assert R.band_for(40, R.STATUS_WARNING) == "medium"
    assert R.band_for(39, R.STATUS_SUPPORTED) == "low"
    assert R.band_for(20, R.STATUS_SUPPORTED) == "low"
    assert R.band_for(19, R.STATUS_SUPPORTED) == "minimal"
    assert R.band_for(0, R.STATUS_SUPPORTED) == "minimal"
    assert R.band_for(100, R.STATUS_UNKNOWN) == "unknown"


@pytest.mark.parametrize(
    "kind,days,expected",
    [
        ("date", -1, R.STATUS_END_OF_LIFE),
        ("date", 0, R.STATUS_END_OF_LIFE),
        ("date", 1, R.STATUS_CRITICAL_SOON),
        ("date", 30, R.STATUS_CRITICAL_SOON),
        ("date", 90, R.STATUS_CRITICAL_SOON),
        ("date", 91, R.STATUS_WARNING),
        ("date", 180, R.STATUS_WARNING),
        ("date", 181, R.STATUS_SUPPORTED),
        ("date", 5000, R.STATUS_SUPPORTED),
        ("no_eol_announced", None, R.STATUS_SUPPORTED),
        ("eol_flag_true", None, R.STATUS_END_OF_LIFE),
        ("missing", None, R.STATUS_UNKNOWN),
    ],
)
def test_status_for_days_table(kind, days, expected):
    assert R.status_for_days(kind, days) == expected


def test_eol_kind_classification():
    assert R.eol_kind("2025-10-31") == "date"
    assert R.eol_kind(False) == "no_eol_announced"
    assert R.eol_kind(True) == "eol_flag_true"
    assert R.eol_kind(None) == "missing"
    assert R.eol_kind("") == "missing"
    assert R.eol_kind("someday") == "missing"


@pytest.mark.parametrize(
    "status,days,points",
    [
        (R.STATUS_END_OF_LIFE, -5, 70),
        (R.STATUS_END_OF_LIFE, None, 70),
        (R.STATUS_CRITICAL_SOON, 1, 65),
        (R.STATUS_CRITICAL_SOON, 30, 65),
        (R.STATUS_CRITICAL_SOON, 31, 55),
        (R.STATUS_CRITICAL_SOON, 90, 55),
        (R.STATUS_WARNING, 91, 40),
        (R.STATUS_WARNING, 180, 40),
        (R.STATUS_SUPPORTED, 181, 25),
        (R.STATUS_SUPPORTED, 365, 25),
        (R.STATUS_SUPPORTED, 366, 12),
        (R.STATUS_SUPPORTED, 730, 12),
        (R.STATUS_SUPPORTED, 731, 4),
        (R.STATUS_SUPPORTED, None, 0),
        (R.STATUS_UNKNOWN, None, 0),
    ],
)
def test_eol_proximity_table(status, days, points):
    assert R.eol_proximity(status, days)[0] == points


def test_support_points_table():
    eol = date(2030, 1, 1)
    # ended
    assert R.support_points(date(2026, 12, 22), eol, TODAY)["points"] == 20
    assert R.support_points(TODAY, eol, TODAY)["points"] == 20
    # 1-30
    assert R.support_points(date(2026, 12, 24), eol, TODAY)["points"] == 18
    assert R.support_points(date(2027, 1, 22), eol, TODAY)["points"] == 18
    # 31-90
    assert R.support_points(date(2027, 2, 1), eol, TODAY)["points"] == 14
    # 91-180
    assert R.support_points(date(2027, 5, 1), eol, TODAY)["points"] == 10
    # 181-365
    assert R.support_points(date(2027, 12, 1), eol, TODAY)["points"] == 4
    # 365+
    assert R.support_points(date(2029, 1, 1), eol, TODAY)["points"] == 0
    # no support date
    assert R.support_points(None, eol, TODAY)["points"] == 0
    # support ends at or after EOL -> no separate active-support phase
    assert R.support_points(date(2031, 1, 1), eol, TODAY)["points"] == 0
    assert R.support_points(eol, eol, TODAY)["points"] == 0
    # no EOL date (eol=false): support date still counts
    assert R.support_points(date(2024, 12, 5), None, TODAY)["points"] == 20


def test_currency_points_and_cap():
    # behind latest patch in cycle -> +10
    cur = R.currency_points("3.9.18", "3.9.25", date(2026, 12, 8), TODAY)
    assert cur["points"] == 10
    assert cur["update_available"] is True
    # up to date + fresh release -> 0
    cur = R.currency_points("3.9.25", "3.9.25", date(2026, 12, 8), TODAY)
    assert cur["points"] == 0
    assert cur["update_available"] is False
    # old latest release > 365 days -> +10
    cur = R.currency_points(None, "1.0.0", date(2025, 12, 1), TODAY)
    assert cur["points"] == 10
    assert cur["latest_release_age_days"] == 387
    # 181-365 days -> +5
    cur = R.currency_points(None, "1.0.0", date(2026, 6, 1), TODAY)
    assert cur["points"] == 5
    # 180 days exactly -> 0
    cur = R.currency_points(None, "1.0.0", date(2026, 6, 26), TODAY)
    assert cur["points"] == 0
    # behind + old -> capped at 15
    cur = R.currency_points("3.9.18", "3.9.25", date(2024, 1, 1), TODAY)
    assert cur["points"] == 15
    assert any("capped" in r for r in cur["reasons"])
    # cycle-level input: no "behind latest patch" penalty
    cur = R.currency_points("22", "22.24.0", date(2026, 12, 1), TODAY, cycle_level=True)
    assert cur["points"] == 0
    assert cur["update_available"] is None
    assert "cycle-level" in cur["reasons"][0]


def test_version_helpers():
    assert R._clean_version("v1.33.5-eks-123") == "1.33.5"
    assert R._clean_version(" 3.9.18 ") == "3.9.18"
    assert R._clean_version("") is None
    assert R._clean_version(None) is None
    assert R._same_version("19", "19.0") is True
    assert R._same_version("3.9.1", "3.9.1") is True
    assert R._same_version("3.9.1", "3.9.2") is False
    assert R._same_version("3.9", "3.9.25") is False
    # numeric comparison must not be lexicographic
    assert R._cycle_sort_key({"cycle": "3.10"}) > R._cycle_sort_key({"cycle": "3.9"})


def test_match_cycle_specificity():
    py = fixture("python")
    assert R.match_cycle(py, "3.9.18")["cycle"] == "3.9"
    assert R.match_cycle(py, "3.9")["cycle"] == "3.9"
    assert R.match_cycle(py, "v3.12.4")["cycle"] == "3.12"
    assert R.match_cycle(py, "3.10")["cycle"] == "3.10"
    assert R.match_cycle(py, "3.15.3")["cycle"] == "3.15"
    assert R.match_cycle(py, "3.99") is None
    assert R.match_cycle(py, "lts") is None
    k8s = fixture("kubernetes")
    assert R.match_cycle(k8s, "1.33.5")["cycle"] == "1.33"
    assert R.match_cycle(k8s, "1.33")["cycle"] == "1.33"
    assert R.match_cycle(k8s, "1.30.2")["cycle"] == "1.30"  # not the shorter "1.3" cycle
    assert R.match_cycle(k8s, "1.3.5")["cycle"] == "1.3"
    assert R.match_cycle(k8s, "1.35.12")["cycle"] == "1.35"
    assert R.match_cycle(fixture("ubuntu"), "22.04.3")["cycle"] == "22.04"
    assert R.match_cycle(fixture("nodejs"), "20.11.1")["cycle"] == "20"
    assert R.match_cycle(fixture("nodejs"), "20")["cycle"] == "20"


def test_parse_stack_item_variants():
    assert R.parse_stack_item("python 3.9.18") == {
        "input": "python 3.9.18",
        "product_input": "python",
        "version_input": "3.9.18",
    }
    assert R.parse_stack_item("nodejs@20.11")["version_input"] == "20.11"
    assert R.parse_stack_item("ubuntu:22.04")["version_input"] == "22.04"
    assert R.parse_stack_item("python==3.12.4")["version_input"] == "3.12.4"
    assert R.parse_stack_item("python=3.12")["version_input"] == "3.12"
    assert R.parse_stack_item("nginx")["version_input"] is None
    assert R.parse_stack_item("  k8s:1.33.5  ")["product_input"] == "k8s"
    assert R.parse_stack_item("Python 3.9")["product_input"] == "Python"


def test_resolve_product_aliases():
    catalog = fixture("all_products")
    assert R.resolve_product("python", catalog) == ("python", False)
    assert R.resolve_product("Python", catalog) == ("python", False)
    assert R.resolve_product("K8S", catalog) == ("kubernetes", True)
    assert R.resolve_product("node.js", catalog) == ("nodejs", True)
    assert R.resolve_product("node", catalog) == ("nodejs", True)
    assert R.resolve_product("k8s", catalog) == ("kubernetes", True)
    assert R.resolve_product("postgres", catalog) == ("postgresql", True)
    assert R.resolve_product("golang", catalog) == ("go", True)
    assert R.resolve_product(".net", catalog) == ("dotnet", True)
    assert R.resolve_product("docker", catalog) == ("docker-engine", True)
    assert R.resolve_product("pythom", catalog) == (None, False)


def test_default_upcoming_products_are_in_catalog():
    catalog = set(fixture("all_products"))
    assert len(R.DEFAULT_UPCOMING_PRODUCTS) == 32
    assert set(R.DEFAULT_UPCOMING_PRODUCTS) <= catalog


def test_score_cycle_python_39_caps_at_100():
    py = fixture("python")
    c39 = R.match_cycle(py, "3.9")
    out = R.score_cycle(c39, TODAY, requested_version="3.9.18")
    assert out["status"] == R.STATUS_END_OF_LIFE
    assert out["days_until_eol"] == -418
    assert out["eol_risk_score"] == 100
    assert out["risk_band"] == "critical"
    comp = out["eol_risk"]["components"]
    assert comp["eol_proximity"]["points"] == 70
    assert comp["security_support"]["points"] == 20
    assert comp["patch_currency"]["points"] == 15
    assert comp["raw_total"] == 105
    assert comp["capped"] is True


def test_score_cycle_eol_true_flag_unsupported_missing():
    # eol=true boolean without a date -> END_OF_LIFE, 70 points
    out = R.score_cycle({"cycle": "1", "eol": True, "latest": "1.0.1"}, TODAY)
    assert out["status"] == R.STATUS_END_OF_LIFE
    assert out["eol_date"] is None
    assert out["eol_risk_score"] == 70
    assert out["eol_basis"] == "eol_flag_true"
    # eol=false -> SUPPORTED with 0 proximity points
    out = R.score_cycle({"cycle": "1", "eol": False, "latest": "1.0.1"}, TODAY)
    assert out["status"] == R.STATUS_SUPPORTED
    assert out["eol_risk_score"] == 0
    assert out["eol_basis"] == "no_eol_announced"
    # eol missing -> UNKNOWN, not scored
    out = R.score_cycle({"cycle": "1", "latest": "1.0.1"}, TODAY)
    assert out["status"] == R.STATUS_UNKNOWN
    assert out["eol_risk_score"] == 0
    assert out["risk_band"] == "unknown"


def test_score_cycle_boundaries():
    # exact threshold dates from as_of 2026-12-23
    for eol, status in [
        ("2026-12-23", R.STATUS_END_OF_LIFE),
        ("2026-12-24", R.STATUS_CRITICAL_SOON),
        ("2027-03-23", R.STATUS_CRITICAL_SOON),  # +90
        ("2027-03-24", R.STATUS_WARNING),  # +91
        ("2027-06-21", R.STATUS_WARNING),  # +180
        ("2027-06-22", R.STATUS_SUPPORTED),  # +181
    ]:
        out = R.score_cycle({"cycle": "x", "eol": eol}, TODAY)
        assert out["status"] == status, (eol, out["status"])


def test_recommend_upgrade_rules():
    # python 3.9 (EOL) -> oldest newer cycle with >=180 days of EOL = 3.11
    py = sorted(fixture("python"), key=R._cycle_sort_key, reverse=True)
    cur = R.match_cycle(py, "3.9")
    rec = R.recommend_upgrade(py, cur, TODAY, R.STATUS_END_OF_LIFE)
    assert rec["required"] is True
    assert rec["target"]["cycle"] == "3.11"
    assert rec["target"]["upgrade_cycles_skipped"] == 1
    assert rec["cycles_behind_latest"] == 6

    # nodejs 20 -> 24 (21, 22, 23 are too close or already EOL)
    nj = sorted(fixture("nodejs"), key=R._cycle_sort_key, reverse=True)
    cur = R.match_cycle(nj, "20")
    rec = R.recommend_upgrade(nj, cur, TODAY, R.STATUS_END_OF_LIFE)
    assert rec["target"]["cycle"] == "24"
    assert rec["target"]["upgrade_cycles_skipped"] == 3

    # nginx 1.27 -> 1.30 (first newer cycle with eol=false)
    nx = sorted(fixture("nginx"), key=R._cycle_sort_key, reverse=True)
    cur = R.match_cycle(nx, "1.27")
    rec = R.recommend_upgrade(nx, cur, TODAY, R.STATUS_END_OF_LIFE)
    assert rec["target"]["cycle"] == "1.30"
    assert rec["target"]["eol_date"] is None

    # SUPPORTED keeps current cycle, no upgrade required
    cur = R.match_cycle(py, "3.12")
    rec = R.recommend_upgrade(py, cur, TODAY, R.STATUS_SUPPORTED)
    assert rec["required"] is False
    assert rec["target"]["cycle"] == "3.12"

    # newest cycle already EOL -> no target, required True
    single = [{"cycle": "1.0", "eol": "2020-01-01", "latest": "1.0.1"}]
    rec = R.recommend_upgrade(single, single[0], TODAY, R.STATUS_END_OF_LIFE)
    assert rec["required"] is True
    assert rec["target"] is None
    assert "no newer cycle" in rec["rationale"]


# --------------------------------------------------------------------------- #
# API tests — health, root, OpenAPI
# --------------------------------------------------------------------------- #
def test_health(api):
    r = api.get("/health")
    assert r.status_code == 200
    assert r.json() == {
        "status": "ok",
        "service": "stack-eol-risk-radar",
        "version": "1.0.0",
        "sources": ["endoflife.date/api/all.json", "endoflife.date/api/{product}.json"],
    }


def test_service_index(api):
    r = api.get("/")
    assert r.status_code == 200
    body = r.json()
    assert body["service"] == API_NAME
    assert body["endpoints"] == [
        "GET /health",
        "GET /v1/product-status",
        "GET /v1/audit-stack",
        "GET /v1/upcoming-eols",
    ]
    assert body["statuses"] == list(R.STATUSES)
    assert "formula" in body["scoring"]
    assert body["default_upcoming_products"] == list(R.DEFAULT_UPCOMING_PRODUCTS)
    assert "endoflife.date" in body["disclaimer"]


def test_openapi_operation_ids(api):
    spec = api.get("/openapi.json").json()
    ops = {}
    for path, methods in spec["paths"].items():
        for method, info in methods.items():
            ops[info.get("operationId")] = (method, path)
    assert ops["health_check"] == ("get", "/health")
    assert ops["service_index"] == ("get", "/")
    assert ops["stack_eol_product_status"] == ("get", "/v1/product-status")
    assert ops["stack_eol_audit"] == ("get", "/v1/audit-stack")
    assert ops["stack_eol_upcoming"] == ("get", "/v1/upcoming-eols")
    assert spec.get("openapi", "").startswith("3.1")


def test_static_openapi_doc_matches_app():
    static = FIX.parent.parent / "docs" / "openapi.json"
    if not static.exists():
        pytest.skip("docs/openapi.json not generated yet (run scripts/build_docs.py)")
    spec = json.loads(static.read_text(encoding="utf-8"))
    ids = {info.get("operationId") for methods in spec["paths"].values() for info in methods.values()}
    assert {
        "health_check",
        "service_index",
        "stack_eol_product_status",
        "stack_eol_audit",
        "stack_eol_upcoming",
    } <= ids


# --------------------------------------------------------------------------- #
# API tests — /v1/product-status (mocked)
# --------------------------------------------------------------------------- #
def test_product_status_envelope_and_evidence(api):
    r = api.get("/v1/product-status", params={"product": "python", "version": "3.9.18", "as_of": AS_OF})
    assert r.status_code == 200
    body = r.json()
    assert body["api_version"] == "1.0.0"
    assert body["service"] == "stack-eol-risk-radar"
    assert body["endpoint"] == "stack_eol_product_status"
    assert len(body["request_id"]) == 12
    assert body["generated_at"].endswith("Z")
    assert body["as_of"] == AS_OF
    assert body["query"] == {"product": "python", "version": "3.9.18", "include_cycles": False, "as_of": AS_OF}
    assert "endoflife.date" in body["disclaimer"]
    assert body["evidence"] == {
        "catalog_products": len(fixture("all_products")),
        "upstream_requests": 2,
        "catalog_requests": 1,
        "cache_hits": 0,
        "upstream_errors": 0,
    }


def test_product_status_python_39_end_of_life(api):
    a = _get_assessment(api, product="python", version="3.9.18")
    assert a["status"] == "END_OF_LIFE"
    assert a["eol_risk_score"] == 100
    assert a["risk_band"] == "critical"
    assert a["cycle"] == "3.9"
    assert a["cycle_assumption"] == "explicit_version"
    assert a["requested_version"] == "3.9.18"
    assert a["latest_patch"] == "3.9.25"
    assert a["update_available"] is True
    assert a["eol_date"] == "2025-10-31"
    assert a["days_until_eol"] == -418
    assert a["eol_basis"] == "date"
    assert a["release_date"] == "2020-10-05"
    assert a["support_end"] == "2022-05-17"
    assert a["support_status"] == "SUPPORT_ENDED"
    assert a["is_lts"] is False
    assert a["cycles_behind_latest"] == 6
    assert a["latest_cycle"]["cycle"] == "3.15"
    assert a["recommended_upgrade_cycle"] == "3.11"
    up = a["recommended_upgrade"]
    assert up["cycle"] == "3.11"
    assert up["latest_patch"] == "3.11.18"
    assert up["eol_date"] == "2027-10-31"
    assert up["days_until_eol"] == 312
    assert up["support_end"] == "2024-04-01"
    assert up["upgrade_cycles_skipped"] == 1
    assert a["upgrade_required"] is True
    assert a["action_required"]["code"] == "UPGRADE_NOW"
    assert a["action_required"]["priority"] == "P0_CRITICAL"
    assert any("3.11" in s for s in a["action_required"]["steps"])
    assert a["unknown_reason"] is None
    assert a["suggestions"] == []
    assert a["source_urls"]["api"] == "https://endoflife.date/api/python.json"
    comp = a["eol_risk"]["components"]
    assert comp["eol_proximity"]["points"] == 70
    assert comp["security_support"]["points"] == 20
    assert comp["patch_currency"]["points"] == 15
    assert comp["raw_total"] == 105
    assert comp["capped"] is True


def test_product_status_latest_cycle_when_no_version(api):
    a = _get_assessment(api, product="python")
    assert a["cycle"] == "3.15"
    assert a["cycle_assumption"] == "latest_cycle_no_version_supplied"
    assert a["requested_version"] is None
    assert a["status"] == "SUPPORTED"
    assert a["days_until_eol"] == 1773
    assert a["eol_risk_score"] == 4
    assert a["risk_band"] == "minimal"
    assert a["recommended_upgrade_cycle"] == "3.15"
    assert a["upgrade_required"] is False
    assert a["action_required"]["code"] == "MONITOR"
    assert a["update_available"] is None


def test_product_status_python_312_security_only(api):
    a = _get_assessment(api, product="python", version="3.12.4")
    assert a["status"] == "SUPPORTED"
    assert a["cycle"] == "3.12"
    assert a["days_until_eol"] == 678
    assert a["eol_risk_score"] == 42
    assert a["risk_band"] == "medium"
    assert a["support_status"] == "SUPPORT_ENDED"
    comp = a["eol_risk"]["components"]
    assert comp["eol_proximity"]["points"] == 12
    assert comp["security_support"]["points"] == 20
    assert comp["patch_currency"]["points"] == 10
    assert a["cycles_behind_latest"] == 3
    assert a["recommended_upgrade_cycle"] == "3.12"
    assert a["upgrade_required"] is False


def test_product_status_nodejs_22_warning_and_cycle_level_version(api):
    a = _get_assessment(api, product="nodejs", version="22")
    assert a["status"] == "WARNING"
    assert a["days_until_eol"] == 128
    assert a["eol_risk_score"] == 60
    assert a["risk_band"] == "high"
    assert a["update_available"] is None
    assert a["eol_risk"]["components"]["patch_currency"]["points"] == 0
    assert a["recommended_upgrade_cycle"] == "24"
    assert a["recommended_upgrade"]["upgrade_cycles_skipped"] == 1
    assert a["action_required"]["code"] == "SCHEDULE_UPGRADE"
    assert a["is_lts"] is True
    assert a["lts_start_date"] == "2024-10-29"


def test_product_status_kubernetes_135_critical_soon(api):
    a = _get_assessment(api, product="k8s", version="1.35.12")
    assert a["product"] == "kubernetes"
    assert a["product_alias_used"] is True
    assert a["status"] == "CRITICAL_SOON"
    assert a["days_until_eol"] == 67
    assert a["eol_risk_score"] == 73
    assert a["risk_band"] == "high"
    assert a["support_end"] == "2026-12-28"
    assert a["days_until_support_end"] == 5
    assert a["support_status"] == "SUPPORT_ENDING_SOON"
    comp = a["eol_risk"]["components"]
    assert comp["eol_proximity"]["points"] == 55
    assert comp["security_support"]["points"] == 18
    assert comp["patch_currency"]["points"] == 0
    assert a["recommended_upgrade_cycle"] == "1.36"
    assert a["recommended_upgrade"]["upgrade_cycles_skipped"] == 0
    assert a["action_required"]["code"] == "PLAN_UPGRADE_NOW"


def test_product_status_nginx_no_eol_announced(api):
    a = _get_assessment(api, product="nginx", version="1.31.11")
    assert a["status"] == "SUPPORTED"
    assert a["eol_basis"] == "no_eol_announced"
    assert a["eol_date"] is None
    assert a["days_until_eol"] is None
    assert a["eol_risk_score"] == 0
    assert a["risk_band"] == "minimal"
    assert a["support_status"] == "NO_DATA"
    assert a["update_available"] is False
    assert a["recommended_upgrade_cycle"] == "1.31"
    assert a["upgrade_required"] is False


def test_product_status_react_18_supported_but_active_support_ended(api):
    a = _get_assessment(api, product="react", version="18.3.1")
    assert a["status"] == "SUPPORTED"
    assert a["eol_basis"] == "no_eol_announced"
    assert a["support_end"] == "2024-12-05"
    assert a["support_status"] == "SUPPORT_ENDED"
    comp = a["eol_risk"]["components"]
    assert comp["eol_proximity"]["points"] == 0
    assert comp["security_support"]["points"] == 20
    assert comp["patch_currency"]["points"] == 10
    assert a["eol_risk_score"] == 30
    assert a["risk_band"] == "low"


def test_product_status_ubuntu_22_04_and_24_04(api):
    a = _get_assessment(api, product="ubuntu", version="22.04")
    assert a["status"] == "WARNING"
    assert a["days_until_eol"] == 160
    assert a["eol_risk_score"] == 70
    assert a["is_lts"] is True
    assert a["codename"] == "Jammy Jellyfish"
    assert a["extended_support_end"] == "2032-04-21"
    assert a["extended_support_active"] is True
    assert a["recommended_upgrade_cycle"] == "24.04"

    b = _get_assessment(api, product="ubuntu", version="24.04")
    assert b["status"] == "SUPPORTED"
    assert b["eol_risk_score"] == 4
    assert b["risk_band"] == "minimal"
    assert b["recommended_upgrade_cycle"] == "24.04"
    assert b["upgrade_required"] is False


def test_product_status_alias_and_input_forms(api):
    a = _get_assessment(api, product="node.js", version="20.11.1")
    assert a["product"] == "nodejs"
    assert a["product_alias_used"] is True
    assert a["status"] == "END_OF_LIFE"
    assert a["recommended_upgrade_cycle"] == "24"
    b = _get_assessment(api, product="postgres", version="15")
    assert b["product"] == "postgresql"
    assert b["status"] == "SUPPORTED"
    assert b["eol_risk_score"] == 25


def test_product_status_unknown_product_suggestions(api):
    r = api.get("/v1/product-status", params={"product": "pythom", "as_of": AS_OF})
    assert r.status_code == 200
    a = r.json()["assessment"]
    assert a["status"] == "UNKNOWN"
    assert a["eol_risk_score"] == 0
    assert a["risk_band"] == "unknown"
    assert a["unknown_reason"] == "product_not_in_endoflife_date_catalog"
    assert "python" in a["suggestions"]
    assert a["action_required"]["code"] == "VERIFY_PRODUCT"
    # catalog only, no product fetch was attempted
    assert r.json()["evidence"]["upstream_requests"] == 1


def test_product_status_unknown_version_lists_available_cycles(api):
    r = api.get("/v1/product-status", params={"product": "python", "version": "3.99", "as_of": AS_OF})
    assert r.status_code == 200
    a = r.json()["assessment"]
    assert a["status"] == "UNKNOWN"
    assert a["unknown_reason"] == "version_matches_no_published_cycle"
    assert "3.9" in a["suggestions"]
    assert len(a["available_cycles"]) == 12
    assert a["available_cycles"][0] == "3.15"
    assert a["available_cycles_total"] == 23
    assert a["eol_risk_score"] == 0


def test_product_status_in_catalog_but_no_cycle_data(api):
    # dotnet is in the catalog fixture but has no product fixture -> mock 404
    a = _get_assessment(api, product="dotnet")
    assert a["product"] == "dotnet"
    assert a["in_catalog"] is True
    assert a["status"] == "UNKNOWN"
    assert a["unknown_reason"] == "cycle_data_unavailable"


def test_product_status_include_cycles(api):
    a = _get_assessment(api, product="python", version="3.9.18", include_cycles="true")
    assert len(a["cycles"]) == 23
    assert a["cycles_total"] == 23
    assert a["cycles_truncated"] is False
    assert a["cycles"][0]["cycle"] == "3.15"
    assert a["cycles"][0]["status"] == "SUPPORTED"
    row39 = next(c for c in a["cycles"] if c["cycle"] == "3.9")
    assert row39["status"] == "END_OF_LIFE"
    assert row39["eol_risk_score"] == 100
    assert row39["latest_patch"] == "3.9.25"


def test_product_status_include_cycles_truncated(client_factory):
    # synthetic product with 130 cycles via override
    cycles = [{"cycle": f"1.{i}", "eol": "2035-01-01", "latest": f"1.{i}.0"} for i in range(130)]
    rec = Recorder(
        overrides=[
            (lambda req: req.url.path == "/api/all.json", httpx.Response(200, json=["bigprod"])),
            (lambda req: req.url.path == "/api/bigprod.json", httpx.Response(200, json=cycles)),
        ]
    )
    client = client_factory(rec)
    a = _get_assessment(client, product="bigprod", include_cycles="true")
    assert len(a["cycles"]) == 100
    assert a["cycles_total"] == 130
    assert a["cycles_truncated"] is True


@pytest.mark.parametrize("params", [{"product": ""}, {"product": "python", "version": "x" * 41}, {"product": "python", "as_of": "not-a-date"}])
def test_product_status_query_validation(api, params):
    r = api.get("/v1/product-status", params=params)
    assert r.status_code == 422


def test_product_status_upstream_500_returns_503(client_factory):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    client = client_factory(handler)
    r = client.get("/v1/product-status", params={"product": "python", "as_of": AS_OF})
    assert r.status_code == 503
    assert "500" in r.json()["detail"]


def test_product_status_upstream_429_retry_then_success(client_factory):
    state = {"n": 0}
    base = Recorder()

    def handler(request: httpx.Request) -> httpx.Response:
        state["n"] += 1
        if state["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0.1"}, json={"error": "slow down"})
        return base(request)

    client = client_factory(handler)
    r = client.get("/v1/product-status", params={"product": "python", "version": "3.9.18", "as_of": AS_OF})
    assert r.status_code == 200
    assert state["n"] == 3  # 429 -> retry catalog -> product
    assert r.json()["assessment"]["status"] == "END_OF_LIFE"


def test_product_status_upstream_invalid_json_returns_503(client_factory):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>not json</html>", headers={"content-type": "text/html"})

    client = client_factory(handler)
    r = client.get("/v1/product-status", params={"product": "python", "as_of": AS_OF})
    assert r.status_code == 503


def test_proxy_secret_guard(client_factory, monkeypatch):
    monkeypatch.setenv("RAPIDAPI_PROXY_SECRET", "s3cret")
    client = client_factory(Recorder())
    try:
        r = client.get("/v1/product-status", params={"product": "python", "as_of": AS_OF})
        assert r.status_code == 401
        r2 = client.get(
            "/v1/product-status",
            params={"product": "python", "as_of": AS_OF},
            headers={"X-RapidAPI-Proxy-Secret": "wrong"},
        )
        assert r2.status_code == 401
        r3 = client.get(
            "/v1/product-status",
            params={"product": "python", "as_of": AS_OF},
            headers={"X-RapidAPI-Proxy-Secret": "s3cret"},
        )
        assert r3.status_code == 200
        # health is always public
        assert client.get("/health").status_code == 200
    finally:
        monkeypatch.delenv("RAPIDAPI_PROXY_SECRET", raising=False)


# --------------------------------------------------------------------------- #
# API tests — /v1/audit-stack (mocked)
# --------------------------------------------------------------------------- #
AUDIT_STACK = "python 3.9.18, nodejs@20.11.1, postgresql 15, ubuntu 22.04, nginx, k8s:1.35.12, python 3.9.18"


def test_audit_stack_ci_fail_and_summary(api):
    r = api.get("/v1/audit-stack", params={"stack": AUDIT_STACK, "as_of": AS_OF})
    assert r.status_code == 200
    body = r.json()
    assert body["endpoint"] == "stack_eol_audit"
    assert body["service"] == "stack-eol-risk-radar"
    assert body["as_of"] == AS_OF
    assert body["ci_should_fail"] is True
    assert body["ci_exit_code"] == 1
    assert body["ci_gate"] == {
        "fail_on_statuses": ["END_OF_LIFE", "CRITICAL_SOON"],
        "fail_on_score": 80,
        "fail_on_unknown": False,
    }
    assert len(body["ci_reasons"]) == 3
    assert any(x.startswith("python 3.9.18:") and "END_OF_LIFE" in x and "100 >= 80" in x for x in body["ci_reasons"])
    assert any(x.startswith("nodejs@20.11.1:") for x in body["ci_reasons"])
    assert any(x.startswith("k8s:1.35.12:") and "CRITICAL_SOON" in x for x in body["ci_reasons"])

    s = body["summary"]
    assert s["items_total"] == 6
    assert s["items_scored"] == 6
    assert s["items_unknown"] == 0
    assert s["duplicates_removed"] == 1
    assert s["max_risk_score"] == 100
    assert s["mean_risk_score"] == 61.33
    assert s["worst_item"] == "nodejs@20.11.1"
    assert s["status_counts"] == {
        "END_OF_LIFE": 2,
        "CRITICAL_SOON": 1,
        "WARNING": 1,
        "SUPPORTED": 2,
        "UNKNOWN": 0,
    }
    assert s["risk_band_counts"] == {
        "critical": 2,
        "high": 2,
        "medium": 0,
        "low": 1,
        "minimal": 1,
        "unknown": 0,
    }
    assert s["upgrade_required_count"] == 4
    assert s["ci_failed_item_count"] == 3

    items = body["items"]
    assert [a["input_text"] for a in items] == [
        "nodejs@20.11.1",
        "python 3.9.18",
        "k8s:1.35.12",
        "ubuntu 22.04",
        "postgresql 15",
        "nginx",
    ]
    assert [a["eol_risk_score"] for a in items] == [100, 100, 73, 70, 25, 0]
    assert items[0]["recommended_upgrade_cycle"] == "24"
    assert items[3]["recommended_upgrade_cycle"] == "24.04"
    assert body["warnings"] == []
    assert body["evidence"] == {
        "catalog_products": len(fixture("all_products")),
        "upstream_requests": 7,
        "catalog_requests": 1,
        "cache_hits": 0,
        "upstream_errors": 0,
        "item_upstream_errors": 0,
    }
    assert body["query"]["fail_on_statuses"] == ["END_OF_LIFE", "CRITICAL_SOON"]


def test_audit_stack_ci_pass_with_unknown(api):
    r = api.get(
        "/v1/audit-stack",
        params={"stack": "python 3.12.4, ubuntu 24.04, nginx, notaproduct", "as_of": AS_OF},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ci_should_fail"] is False
    assert body["ci_exit_code"] == 0
    assert body["ci_reasons"] == []
    assert body["summary"]["status_counts"] == {
        "END_OF_LIFE": 0,
        "CRITICAL_SOON": 0,
        "WARNING": 0,
        "SUPPORTED": 3,
        "UNKNOWN": 1,
    }
    assert body["items"][-1]["status"] == "UNKNOWN"
    assert body["items"][-1]["unknown_reason"] == "product_not_in_endoflife_date_catalog"


def test_audit_stack_fail_on_unknown(api):
    body = api.get(
        "/v1/audit-stack",
        params={"stack": "nginx, notaproduct", "fail_on_unknown": "true", "as_of": AS_OF},
    ).json()
    assert body["ci_should_fail"] is True
    assert body["ci_exit_code"] == 1
    assert any("notaproduct" in x and "UNKNOWN" in x for x in body["ci_reasons"])


def test_audit_stack_fail_on_score_only(api):
    # nodejs 22: WARNING, score 60
    body = api.get(
        "/v1/audit-stack",
        params={"stack": "nodejs 22", "fail_on_statuses": "", "fail_on_score": 60, "as_of": AS_OF},
    ).json()
    assert body["ci_should_fail"] is True
    assert any("risk 60 >= 60" in x for x in body["ci_reasons"])
    assert body["ci_gate"]["fail_on_statuses"] == []

    body2 = api.get(
        "/v1/audit-stack",
        params={"stack": "nodejs 22", "fail_on_statuses": "", "fail_on_score": 61, "as_of": AS_OF},
    ).json()
    assert body2["ci_should_fail"] is False


def test_audit_stack_custom_fail_on_statuses(api):
    # k8s 1.35.12 is CRITICAL_SOON (73) — passes if only END_OF_LIFE fails and score gate is high
    body = api.get(
        "/v1/audit-stack",
        params={"stack": "k8s:1.35.12", "fail_on_statuses": "END_OF_LIFE", "fail_on_score": 100, "as_of": AS_OF},
    ).json()
    assert body["ci_should_fail"] is False
    body2 = api.get(
        "/v1/audit-stack",
        params={"stack": "k8s:1.35.12", "fail_on_statuses": "CRITICAL_SOON", "fail_on_score": 100, "as_of": AS_OF},
    ).json()
    assert body2["ci_should_fail"] is True


def test_audit_stack_deferred_contains_ok(api):
    r = api.get("/v1/audit-stack", params={"stack": "nginx\npython 3.12.4", "as_of": AS_OF})
    assert r.status_code == 200
    assert r.json()["summary"]["items_total"] == 2


def test_audit_stack_validation(api):
    r = api.get("/v1/audit-stack", params={"stack": " , , ", "as_of": AS_OF})
    assert r.status_code == 422
    r2 = api.get("/v1/audit-stack", params={"stack": "nginx", "fail_on_statuses": "BOGUS", "as_of": AS_OF})
    assert r2.status_code == 422
    assert "fail_on_statuses" in r2.json()["detail"]
    r3 = api.get("/v1/audit-stack", params={"stack": "nginx", "fail_on_score": 101, "as_of": AS_OF})
    assert r3.status_code == 422


def test_audit_stack_item_limit():
    rec = Recorder()
    calls: list[TestClient] = []

    def override():
        http = httpx.Client(transport=httpx.MockTransport(rec), timeout=10.0)
        try:
            yield SourceClient(http, cache=TTLCache())
        finally:
            http.close()

    app.dependency_overrides[get_source_client] = override
    try:
        client = TestClient(app)
        calls.append(client)
        too_many = ", ".join(f"python 3.9.{i}" for i in range(1, 52))
        r = client.get("/v1/audit-stack", params={"stack": too_many, "as_of": AS_OF})
        assert r.status_code == 422
        assert "50" in r.json()["detail"]

        fifty = ", ".join(f"python 3.9.{i}" for i in range(1, 51))
        r2 = client.get("/v1/audit-stack", params={"stack": fifty, "as_of": AS_OF})
        assert r2.status_code == 200
        body = r2.json()
        assert body["summary"]["items_total"] == 50
        assert body["evidence"]["upstream_requests"] == 2  # catalog + python (cached once)
    finally:
        app.dependency_overrides.clear()


def test_audit_stack_item_upstream_failure_marks_unknown(client_factory):
    def fail_python(request: httpx.Request) -> bool:
        return request.url.path.endswith("/python.json")

    rec = Recorder(overrides=[(fail_python, httpx.Response(500, json={"error": "boom"}))])
    client = client_factory(rec)
    r = client.get("/v1/audit-stack", params={"stack": "python 3.9.18, nginx 1.31.11", "as_of": AS_OF})
    assert r.status_code == 200
    body = r.json()
    assert len(body["warnings"]) == 1
    assert "python" in body["warnings"][0]
    items = {a["product"]: a for a in body["items"]}
    assert items["python"]["status"] == "UNKNOWN"
    assert items["python"]["unknown_reason"] == "upstream_fetch_failed"
    assert "upstream_error" in items["python"]
    assert items["nginx"]["status"] == "SUPPORTED"
    assert body["evidence"]["item_upstream_errors"] == 1
    assert body["summary"]["items_unknown"] == 1
    assert body["ci_should_fail"] is False


# --------------------------------------------------------------------------- #
# API tests — /v1/upcoming-eols (mocked)
# --------------------------------------------------------------------------- #
UPCOMING_PRODUCTS = "python,nodejs,kubernetes,ubuntu,nginx,react,django,angular"


def test_upcoming_eols_window_and_sorting(api):
    r = api.get("/v1/upcoming-eols", params={"days": 180, "products": UPCOMING_PRODUCTS, "as_of": AS_OF})
    assert r.status_code == 200
    body = r.json()
    assert body["endpoint"] == "stack_eol_upcoming"
    assert body["window"] == {"as_of": "2026-12-23", "until": "2027-06-21", "days": 180}
    assert body["query"]["used_default_products"] is False
    s = body["summary"]
    assert s["products_requested"] == 8
    assert s["products_scanned"] == 8
    assert s["products_failed"] == 0
    assert s["unknown_products"] == 0
    assert s["cycles_scanned"] == 205
    assert s["upcoming_count"] == 4
    assert s["returned"] == 4
    assert s["within_30_days"] == 0
    assert s["within_90_days"] == 1
    assert s["within_180_days"] == 4
    assert s["by_status"] == {
        "END_OF_LIFE": 0,
        "CRITICAL_SOON": 1,
        "WARNING": 3,
        "SUPPORTED": 0,
        "UNKNOWN": 0,
    }
    rows = [(x["product"], x["cycle"], x["days_until_eol"], x["status"]) for x in body["upcoming"]]
    assert rows == [
        ("kubernetes", "1.35", 67, "CRITICAL_SOON"),
        ("django", "6.0", 128, "WARNING"),
        ("nodejs", "22", 128, "WARNING"),
        ("ubuntu", "22.04", 160, "WARNING"),
    ]
    top = body["upcoming"][0]
    assert top["eol_date"] == "2027-02-28"
    assert top["eol_risk_score"] == 73
    assert top["recommended_upgrade_cycle"] == "1.36"
    assert top["latest_patch"] == "1.35.12"
    assert body["upcoming"][2]["recommended_upgrade_cycle"] == "24"
    assert body["upcoming"][3]["recommended_upgrade_cycle"] == "24.04"
    assert body["upcoming"][3]["is_lts"] is True
    assert body["evidence"]["upstream_requests"] == 9  # catalog + 8 products
    assert body["errors"] == []
    assert body["unknown_products"] == []


def test_upcoming_eols_days_window_and_limit(api):
    body = api.get(
        "/v1/upcoming-eols", params={"days": 90, "products": UPCOMING_PRODUCTS, "as_of": AS_OF}
    ).json()
    assert body["window"]["until"] == "2027-03-23"
    assert [x["cycle"] for x in body["upcoming"]] == ["1.35"]
    assert body["summary"]["within_90_days"] == 1

    body2 = api.get(
        "/v1/upcoming-eols", params={"days": 180, "products": UPCOMING_PRODUCTS, "limit": 2, "as_of": AS_OF}
    ).json()
    assert len(body2["upcoming"]) == 2
    assert body2["summary"]["upcoming_count"] == 4
    assert body2["summary"]["returned"] == 2


def test_upcoming_eols_lts_only(api):
    body = api.get(
        "/v1/upcoming-eols",
        params={"days": 180, "products": UPCOMING_PRODUCTS, "lts_only": "true", "as_of": AS_OF},
    ).json()
    assert [(x["product"], x["cycle"]) for x in body["upcoming"]] == [("nodejs", "22"), ("ubuntu", "22.04")]


def test_upcoming_eols_status_filter(api):
    body = api.get(
        "/v1/upcoming-eols",
        params={"days": 180, "products": UPCOMING_PRODUCTS, "status": "WARNING", "as_of": AS_OF},
    ).json()
    assert [x["product"] for x in body["upcoming"]] == ["django", "nodejs", "ubuntu"]
    r = api.get(
        "/v1/upcoming-eols", params={"days": 180, "products": "python", "status": "BOGUS", "as_of": AS_OF}
    )
    assert r.status_code == 422


def test_upcoming_eols_unknown_products_and_aliases(api):
    body = api.get(
        "/v1/upcoming-eols", params={"days": 180, "products": "python, pythom, notreal, node.js, k8s", "as_of": AS_OF}
    ).json()
    assert body["summary"]["products_requested"] == 5
    assert body["summary"]["products_scanned"] == 3
    assert body["summary"]["unknown_products"] == 2
    unk = {x["product"]: x for x in body["unknown_products"]}
    assert "python" in unk["pythom"]["suggestions"]
    assert unk["notreal"]["suggestions"] == [] or isinstance(unk["notreal"]["suggestions"], list)
    products_seen = {x["product"] for x in body["upcoming"]}
    assert "nodejs" in products_seen  # node.js resolved to nodejs
    assert "kubernetes" in products_seen


def test_upcoming_eols_only_unknown_products(api):
    body = api.get("/v1/upcoming-eols", params={"products": "pythom, notreal", "as_of": AS_OF}).json()
    assert body["upcoming"] == []
    assert body["summary"]["products_scanned"] == 0
    assert body["summary"]["unknown_products"] == 2
    # catalog only
    assert body["evidence"]["upstream_requests"] == 1


def test_upcoming_eols_default_product_list(api):
    body = api.get("/v1/upcoming-eols", params={"days": 180, "as_of": AS_OF}).json()
    assert body["query"]["used_default_products"] is True
    assert body["summary"]["products_requested"] == 32
    assert body["query"]["products"] == list(R.DEFAULT_UPCOMING_PRODUCTS)
    assert body["summary"]["products_failed"] == 23  # only 9 fixture products exist in the mock


def test_upcoming_eols_upstream_error_recorded(client_factory):
    rec = Recorder(
        overrides=[(lambda req: req.url.path.endswith("/python.json"), httpx.Response(500, json={"error": "boom"}))]
    )
    client = client_factory(rec)
    body = client.get(
        "/v1/upcoming-eols", params={"days": 180, "products": "python,nodejs,kubernetes", "as_of": AS_OF}
    ).json()
    assert len(body["errors"]) == 1
    assert body["errors"][0]["product"] == "python"
    assert body["summary"]["products_scanned"] == 2
    assert body["summary"]["products_failed"] == 1
    assert any(x["product"] == "kubernetes" for x in body["upcoming"])


def test_upcoming_eols_products_limit(api):
    catalog = fixture("all_products")
    slugs = ",".join(catalog[:61])
    r = api.get("/v1/upcoming-eols", params={"products": slugs, "as_of": AS_OF})
    assert r.status_code == 422
    assert "60" in r.json()["detail"]


@pytest.mark.parametrize("params", [{"days": 0}, {"days": 3651}, {"limit": 0}, {"limit": 201}])
def test_upcoming_eols_query_validation(api, params):
    r = api.get("/v1/upcoming-eols", params={"products": "python", "as_of": AS_OF, **params})
    assert r.status_code == 422


def test_upcoming_eols_upstream_503_when_catalog_fails(client_factory):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    client = client_factory(handler)
    r = client.get("/v1/upcoming-eols", params={"products": "python", "as_of": AS_OF})
    assert r.status_code == 503


# --------------------------------------------------------------------------- #
# live smoke tests — real endoflife.date API (network required)
# --------------------------------------------------------------------------- #
@pytest.fixture
def live_api():
    clear_cache()
    app.dependency_overrides.clear()
    with TestClient(app) as client:
        yield client
    clear_cache()


@pytest.mark.live
def test_live_health(live_api):
    r = live_api.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.live
def test_live_catalog_contains_default_products(live_api):
    from app.sources import SourceClient as SC
    import httpx

    with httpx.Client(timeout=30.0) as http:
        catalog = SC(http).all_products()
    assert len(catalog) > 300
    assert set(R.DEFAULT_UPCOMING_PRODUCTS) <= set(catalog)


@pytest.mark.live
def test_live_product_status_python_39(live_api):
    r = live_api.get("/v1/product-status", params={"product": "python", "version": "3.9.18", "as_of": AS_OF})
    assert r.status_code == 200
    a = r.json()["assessment"]
    assert a["status"] == "END_OF_LIFE"
    assert a["eol_date"] == "2025-10-31"
    assert a["eol_risk_score"] >= 90
    assert a["recommended_upgrade_cycle"] is not None
    assert a["recommended_upgrade"]["cycle"] != "3.9"
    assert r.json()["evidence"]["upstream_requests"] >= 1


@pytest.mark.live
def test_live_product_status_unknown_product(live_api):
    r = live_api.get("/v1/product-status", params={"product": "definitely-not-a-real-product-xyz", "as_of": AS_OF})
    assert r.status_code == 200
    a = r.json()["assessment"]
    assert a["status"] == "UNKNOWN"
    assert a["unknown_reason"] == "product_not_in_endoflife_date_catalog"


@pytest.mark.live
def test_live_audit_stack(live_api):
    r = live_api.get(
        "/v1/audit-stack",
        params={
            "stack": "python 3.9, nodejs 20, k8s 1.35, ubuntu 22.04, nginx, react 18",
            "as_of": AS_OF,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["items_total"] == 6
    assert body["summary"]["items_unknown"] == 0
    assert body["ci_should_fail"] is True
    assert body["items"][0]["status"] in {"END_OF_LIFE", "CRITICAL_SOON"}
    assert body["items"][0]["recommended_upgrade_cycle"] is not None


@pytest.mark.live
def test_live_upcoming_eols(live_api):
    r = live_api.get(
        "/v1/upcoming-eols",
        params={"days": 180, "products": UPCOMING_PRODUCTS, "as_of": AS_OF},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["products_scanned"] == 8
    assert body["summary"]["upcoming_count"] >= 1
    days = [x["days_until_eol"] for x in body["upcoming"]]
    assert days == sorted(days)
    assert all(0 <= d <= 180 for d in days)
    assert body["errors"] == []
