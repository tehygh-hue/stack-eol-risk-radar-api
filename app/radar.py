"""Stack EOL & deprecation risk scoring engine (endoflife.date).

Deterministic, auditable scoring (v1.0):

    eol_risk_score = min(100, eol_proximity + security_support + patch_currency)

    status (from the cycle's `eol` field at the reference date `as_of`)
      END_OF_LIFE    eol date passed (days_until_eol <= 0) or eol=true
      CRITICAL_SOON  EOL in 1–90 days
      WARNING        EOL in 91–180 days
      SUPPORTED      EOL in 181+ days, or eol=false (no EOL announced)
      UNKNOWN        product not in endoflife.date, version matches no cycle, or eol field missing

    eol_proximity (0–70)
      END_OF_LIFE 70 · CRITICAL_SOON: 1–30 d 65, 31–90 d 55 · WARNING (91–180 d) 40 ·
      SUPPORTED: 181–365 d 25, 366–730 d 12, 731+ d 4 · no EOL announced 0

    security_support (0–20) — the cycle's `support` date when it ends BEFORE `eol`
      ended 20 · 1–30 d 18 · 31–90 d 14 · 91–180 d 10 · 181–365 d 4 · 365+ d 0

    patch_currency (0–15)
      requested version is not the latest patch of the cycle +10
      latest patch release of the cycle older than 365 d +10, older than 180 d +5 (cap 15)

    risk band: critical 80–100 · high 60–79 · medium 40–59 · low 20–39 · minimal 0–19 ·
               unknown when status is UNKNOWN

Upgrade target: the OLDEST newer cycle whose EOL is at least 180 days away
(or eol=false). When no newer cycle reaches 180 days, the newer cycle with the
longest remaining EOL. SUPPORTED items keep their current cycle (no upgrade required).
"""

from __future__ import annotations

import difflib
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any

from .sources import API_BASE, SourceClient, SourceError, product_api_url

SCORING_VERSION = "1.0"

STATUS_END_OF_LIFE = "END_OF_LIFE"
STATUS_CRITICAL_SOON = "CRITICAL_SOON"
STATUS_WARNING = "WARNING"
STATUS_SUPPORTED = "SUPPORTED"
STATUS_UNKNOWN = "UNKNOWN"
STATUSES: tuple[str, ...] = (
    STATUS_END_OF_LIFE,
    STATUS_CRITICAL_SOON,
    STATUS_WARNING,
    STATUS_SUPPORTED,
    STATUS_UNKNOWN,
)

CRITICAL_SOON_DAYS = 90
WARNING_DAYS = 180
UPGRADE_MIN_EOL_DAYS = 180

MAX_AUDIT_ITEMS = 50
MAX_UPCOMING_PRODUCTS = 60
MAX_INCLUDE_CYCLES = 100

# Built-in default scan list for /v1/upcoming-eols (all verified slugs in endoflife.date's catalog).
DEFAULT_UPCOMING_PRODUCTS: tuple[str, ...] = (
    "python",
    "nodejs",
    "postgresql",
    "mysql",
    "mariadb",
    "mongodb",
    "redis",
    "kubernetes",
    "docker-engine",
    "ubuntu",
    "debian",
    "rhel",
    "alpine-linux",
    "amazon-linux",
    "nginx",
    "react",
    "angular",
    "vue",
    "nextjs",
    "django",
    "laravel",
    "spring-boot",
    "php",
    "ruby",
    "go",
    "dotnet",
    "oracle-jdk",
    "terraform",
    "elasticsearch",
    "apache-kafka",
    "rabbitmq",
    "tomcat",
)

# Common developer spellings -> endoflife.date product slug.
PRODUCT_ALIASES: dict[str, str] = {
    "node": "nodejs",
    "node-js": "nodejs",
    "nodejs": "nodejs",
    "node.js": "nodejs",
    "postgres": "postgresql",
    "psql": "postgresql",
    "k8s": "kubernetes",
    "golang": "go",
    "reactjs": "react",
    "react.js": "react",
    "vuejs": "vue",
    "vue.js": "vue",
    "nextjs": "nextjs",
    "next.js": "nextjs",
    "net": "dotnet",
    ".net": "dotnet",
    "aspnet": "dotnet",
    "asp.net": "dotnet",
    "dotnet": "dotnet",
    "java": "oracle-jdk",
    "jdk": "oracle-jdk",
    "openjdk": "oracle-jdk",
    "docker": "docker-engine",
    "mongo": "mongodb",
    "alpine": "alpine-linux",
    "amazonlinux": "amazon-linux",
    "elastic": "elasticsearch",
    "kafka": "apache-kafka",
    "python3": "python",
    "py": "python",
    "ubuntu-server": "ubuntu",
    "redhat": "rhel",
}

SCORING_MODEL: dict[str, Any] = {
    "version": SCORING_VERSION,
    "formula": "eol_risk_score = min(100, eol_proximity + security_support + patch_currency)",
    "status_thresholds": {
        "END_OF_LIFE": "days_until_eol <= 0, or eol=true without a date",
        "CRITICAL_SOON": "days_until_eol 1-90",
        "WARNING": "days_until_eol 91-180",
        "SUPPORTED": "days_until_eol > 180, or eol=false (no EOL announced)",
        "UNKNOWN": "product not in endoflife.date catalog, version matches no published cycle, or eol field missing",
    },
    "eol_proximity_points": {
        "END_OF_LIFE": 70,
        "CRITICAL_SOON_1_30_days": 65,
        "CRITICAL_SOON_31_90_days": 55,
        "WARNING_91_180_days": 40,
        "SUPPORTED_181_365_days": 25,
        "SUPPORTED_366_730_days": 12,
        "SUPPORTED_731_plus_days": 4,
        "no_eol_announced": 0,
    },
    "security_support_points": {
        "ended": 20,
        "1_30_days": 18,
        "31_90_days": 14,
        "91_180_days": 10,
        "181_365_days": 4,
        "365_plus_days": 0,
        "note": "only counted when the cycle publishes a `support` date that ends before its EOL date",
    },
    "patch_currency_points": {
        "requested_version_not_latest_patch_in_cycle": 10,
        "latest_release_older_than_365_days": 10,
        "latest_release_older_than_180_days": 5,
        "cap": 15,
    },
    "risk_bands": {
        "critical": "80-100",
        "high": "60-79",
        "medium": "40-59",
        "low": "20-39",
        "minimal": "0-19",
        "unknown": "status UNKNOWN",
    },
    "upgrade_target_rule": (
        "oldest newer cycle whose EOL is at least 180 days away (or eol=false); if none, the newer cycle "
        "with the longest remaining EOL; SUPPORTED items keep their current cycle (no upgrade required)"
    ),
    "ci_gate": (
        "ci_should_fail = any(item.status in fail_on_statuses OR item.eol_risk_score >= fail_on_score "
        "OR (fail_on_unknown AND item.status == UNKNOWN))"
    ),
}

DISCLAIMER = (
    "Informational only — not a security guarantee, warranty or vendor notice. EOL dates come from the "
    "community-maintained endoflife.date API, aggregated from vendor lifecycle pages. Verify against the "
    "vendor's official support policy before making procurement or production decisions. Independent tool, "
    "not affiliated with endoflife.date."
)

# --------------------------------------------------------------------------- #
# Input parsing errors
# --------------------------------------------------------------------------- #


class InputError(ValueError):
    """Caller supplied an invalid query/parameter (mapped to HTTP 422)."""


# --------------------------------------------------------------------------- #
# date / version helpers
# --------------------------------------------------------------------------- #
def _parse_date(value: Any) -> date | None:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _days(target: date | None, ref: date) -> int | None:
    if target is None:
        return None
    return (target - ref).days


def _clean_version(raw: Any) -> str | None:
    if raw is None:
        return None
    v = str(raw).strip().strip("\"'").lower()
    if not v:
        return None
    if v.startswith("v") and len(v) > 1 and v[1].isdigit():
        v = v[1:]
    v = v.split("+")[0].split("-")[0].strip().strip(".")
    v = re.sub(r"(\.[x*])+$", "", v).strip(".")
    return v or None


def _version_tuple(v: str | None) -> tuple[int, ...] | None:
    cleaned = _clean_version(v)
    if not cleaned:
        return None
    m = re.match(r"^(\d+(?:\.\d+)*)", cleaned)
    if not m:
        return None
    parts = [int(x) for x in m.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _same_version(a: Any, b: Any) -> bool:
    ca, cb = _clean_version(a), _clean_version(b)
    if ca is None or cb is None:
        return False
    if ca == cb:
        return True
    ta, tb = _version_tuple(ca), _version_tuple(cb)
    return ta is not None and ta == tb


def _cycle_norm(value: Any) -> str:
    if value is None:
        return ""
    c = str(value).strip().lower()
    if c.startswith("v") and len(c) > 1 and c[1].isdigit():
        c = c[1:]
    return c


def _cycle_sort_key(cycle_obj: dict[str, Any]) -> tuple:
    c = _cycle_norm(cycle_obj.get("cycle"))
    nums = tuple(int(x) for x in re.findall(r"\d+", c)) or (0,)
    rel = str(cycle_obj.get("releaseDate") or "")
    return (nums, rel, c)


def cycle_sort_key(cycle_obj: dict[str, Any]) -> tuple:
    """Public alias used by tests."""
    return _cycle_sort_key(cycle_obj)


def match_cycle(cycles: list[dict[str, Any]], version: Any) -> dict[str, Any] | None:
    """Match a supplied version to the most specific published cycle.

    "3.9.18" -> cycle "3.9"; "20.11.1" -> cycle "20"; "1.33.5" -> cycle "1.33";
    "22.04.3" -> cycle "22.04"; exact cycle strings also match.
    """
    v = _clean_version(version)
    if not v:
        return None
    best: dict[str, Any] | None = None
    best_len = -1
    for c in cycles:
        cn = _cycle_norm(c.get("cycle"))
        if not cn:
            continue
        if v == cn or v.startswith(cn + "."):
            if len(cn) > best_len:
                best = c
                best_len = len(cn)
    return best


def parse_stack_item(text: str) -> dict[str, str | None]:
    """Parse a stack item like "python 3.9.18", "nodejs@20", "ubuntu:22.04"."""
    raw = (text or "").strip()
    product_part = raw
    version: str | None = None
    matched_sep = False
    for sep in ("==", "@", "=", ":"):
        if sep in raw:
            p, _, v = raw.partition(sep)
            product_part, version = p, v
            matched_sep = True
            break
    if not matched_sep:
        parts = raw.split()
        if parts:
            product_part = parts[0]
            version = parts[1] if len(parts) > 1 else None
    version_clean = None
    if version is not None:
        v = version.strip().strip("\"'")
        version_clean = v or None
    return {
        "input": raw,
        "product_input": product_part.strip(),
        "version_input": version_clean,
    }


def resolve_product(raw_product: str, catalog: list[str]) -> tuple[str | None, bool]:
    """Resolve a user-supplied product name to an endoflife.date slug.

    Returns ``(slug_or_None_in_catalog, alias_used)``. The returned slug can also be
    an alias candidate not present in the catalog when alias mapping was applied; the
    caller checks membership with ``slug in catalog``.
    """
    key = (raw_product or "").strip().lower()
    if not key:
        return None, False
    catalog_set = set(catalog)
    compact = re.sub(r"[^a-z0-9]", "", key)
    candidates = [
        key,
        key.replace(" ", "-"),
        re.sub(r"[^a-z0-9]+", "-", key).strip("-"),
        compact,
    ]
    for cand in candidates:
        if cand and cand in catalog_set:
            return cand, cand != key
    for cand in candidates:
        mapped = PRODUCT_ALIASES.get(cand)
        if mapped:
            return mapped, True
    # last resort: compact form of a catalog slug ("post gre sql" etc.)
    for cand in candidates:
        if cand and cand in catalog_set:
            return cand, True
    return None, False


def _suggest_products(raw_product: str, catalog: list[str]) -> list[str]:
    key = (raw_product or "").strip().lower()
    compact = re.sub(r"[^a-z0-9]", "", key)
    pool = list(catalog)
    matches = difflib.get_close_matches(compact, [re.sub(r"[^a-z0-9]", "", p) for p in pool], n=3, cutoff=0.6)
    out: list[str] = []
    for m in matches:
        for p in pool:
            if re.sub(r"[^a-z0-9]", "", p) == m and p not in out:
                out.append(p)
                break
    return out


# --------------------------------------------------------------------------- #
# scoring primitives
# --------------------------------------------------------------------------- #
def eol_kind(value: Any) -> str:
    """Classify the raw ``eol`` field: date | no_eol_announced | eol_flag_true | missing."""
    if isinstance(value, bool):
        return "eol_flag_true" if value else "no_eol_announced"
    if _parse_date(value) is not None:
        return "date"
    return "missing"


def status_for_days(kind: str, days_until_eol: int | None) -> str:
    if kind == "date" and days_until_eol is not None:
        if days_until_eol <= 0:
            return STATUS_END_OF_LIFE
        if days_until_eol <= CRITICAL_SOON_DAYS:
            return STATUS_CRITICAL_SOON
        if days_until_eol <= WARNING_DAYS:
            return STATUS_WARNING
        return STATUS_SUPPORTED
    if kind == "no_eol_announced":
        return STATUS_SUPPORTED
    if kind == "eol_flag_true":
        return STATUS_END_OF_LIFE
    return STATUS_UNKNOWN


def eol_proximity(status: str, days_until_eol: int | None) -> tuple[int, str]:
    if status == STATUS_END_OF_LIFE:
        if days_until_eol is not None:
            return 70, f"EOL date passed {-days_until_eol} days ago (END_OF_LIFE)"
        return 70, "endoflife.date marks this cycle end-of-life (no date published)"
    if status == STATUS_CRITICAL_SOON and days_until_eol is not None:
        if days_until_eol <= 30:
            return 65, f"EOL in {days_until_eol} days (1-30 day critical window)"
        return 55, f"EOL in {days_until_eol} days (31-90 day critical window)"
    if status == STATUS_WARNING and days_until_eol is not None:
        return 40, f"EOL in {days_until_eol} days (91-180 day warning window)"
    if status == STATUS_SUPPORTED:
        if days_until_eol is None:
            return 0, "no EOL date announced (eol=false)"
        if days_until_eol <= 365:
            return 25, f"EOL in {days_until_eol} days (181-365)"
        if days_until_eol <= 730:
            return 12, f"EOL in {days_until_eol} days (366-730)"
        return 4, f"EOL in {days_until_eol} days (731+)"
    return 0, "status UNKNOWN — not scored"


def support_status_for_days(days_until_support_end: int | None) -> str:
    if days_until_support_end is None:
        return "UNKNOWN"
    if days_until_support_end <= 0:
        return "SUPPORT_ENDED"
    if days_until_support_end <= CRITICAL_SOON_DAYS:
        return "SUPPORT_ENDING_SOON"
    return "SUPPORTED"


def support_points(support_end: date | None, eol_date: date | None, ref: date) -> dict[str, Any]:
    """Active-support pressure (0-20) when the cycle's support ends before its EOL."""
    if support_end is None:
        return {"points": 0, "reason": "no active-support end date published"}
    days = _days(support_end, ref)
    assert days is not None
    if eol_date is not None and support_end >= eol_date:
        return {"points": 0, "reason": "support end equals or follows EOL (no separate active-support phase)"}
    if days <= 0:
        return {"points": 20, "reason": f"active support ended {-days} days ago (security-only mode)"}
    if days <= 30:
        return {"points": 18, "reason": f"active support ends in {days} days (1-30)"}
    if days <= 90:
        return {"points": 14, "reason": f"active support ends in {days} days (31-90)"}
    if days <= 180:
        return {"points": 10, "reason": f"active support ends in {days} days (91-180)"}
    if days <= 365:
        return {"points": 4, "reason": f"active support ends in {days} days (181-365)"}
    return {"points": 0, "reason": f"active support runs for {days} more days (365+)"}


def currency_points(
    requested_version: str | None,
    latest_patch: str | None,
    latest_release_date: date | None,
    ref: date,
    cycle_level: bool = False,
) -> dict[str, Any]:
    """Patch currency pressure (0-15, capped).

    ``cycle_level`` is true when the caller supplied only the cycle itself (e.g. ``22`` for
    nodejs cycle 22, ``24.04`` for Ubuntu 24.04) — the patch level is unknown, so no
    "behind latest patch" penalty is applied.
    """
    points = 0
    reasons: list[str] = []
    update_available: bool | None = None
    age_days: int | None = None

    if cycle_level:
        reasons.append("cycle-level version supplied — patch level not assessed")
    elif requested_version and latest_patch:
        update_available = not _same_version(requested_version, latest_patch)
        if update_available:
            points += 10
            reasons.append(f"requested version {requested_version} is not the latest patch in this cycle ({latest_patch})")

    if latest_release_date is not None:
        age_days = (ref - latest_release_date).days
        if age_days > 365:
            points += 10
            reasons.append(f"latest patch release is {age_days} days old (>365)")
        elif age_days > 180:
            points += 5
            reasons.append(f"latest patch release is {age_days} days old (>180)")

    if points > 15:
        points = 15
        reasons.append("patch_currency capped at 15")
    if not reasons:
        reasons.append("up to date with the latest patch in this cycle")
    return {"points": points, "reasons": reasons, "update_available": update_available, "latest_release_age_days": age_days}


def band_for(score: int, status: str) -> str:
    if status == STATUS_UNKNOWN:
        return "unknown"
    if score >= 80:
        return "critical"
    if score >= 60:
        return "high"
    if score >= 40:
        return "medium"
    if score >= 20:
        return "low"
    return "minimal"


# --------------------------------------------------------------------------- #
# cycle scoring
# --------------------------------------------------------------------------- #
def score_cycle(
    cycle_obj: dict[str, Any],
    ref: date,
    requested_version: str | None = None,
) -> dict[str, Any]:
    """Score one endoflife.date cycle object against the reference date."""
    cycle_str = str(cycle_obj.get("cycle")) if cycle_obj.get("cycle") is not None else None
    release_date = _parse_date(cycle_obj.get("releaseDate"))
    latest_patch = cycle_obj.get("latest") if isinstance(cycle_obj.get("latest"), str) else None
    latest_release_date = _parse_date(cycle_obj.get("latestReleaseDate"))

    eol_raw = cycle_obj.get("eol")
    kind = eol_kind(eol_raw)
    eol_date = _parse_date(eol_raw) if kind == "date" else None
    days_until_eol = _days(eol_date, ref)
    status = status_for_days(kind, days_until_eol)

    # support / lts / extended support normalization
    support_raw = cycle_obj.get("support")
    support_end = _parse_date(support_raw) if isinstance(support_raw, str) else None
    days_until_support_end = _days(support_end, ref)

    lts_raw = cycle_obj.get("lts")
    if isinstance(lts_raw, bool):
        is_lts = lts_raw
        lts_start_date = None
    elif isinstance(lts_raw, str) and _parse_date(lts_raw):
        is_lts = True
        lts_start_date = _parse_date(lts_raw)
    else:
        is_lts = False
        lts_start_date = None

    ext_raw = cycle_obj.get("extendedSupport")
    extended_support_end = _parse_date(ext_raw) if isinstance(ext_raw, str) else None
    extended_support_active: bool | None = None
    if extended_support_end is not None:
        extended_support_active = extended_support_end >= ref

    prox_pts, prox_reason = eol_proximity(status, days_until_eol)
    sup = support_points(support_end, eol_date, ref)
    cycle_level = bool(
        requested_version and cycle_str and _clean_version(requested_version) == _cycle_norm(cycle_str)
    )
    cur = currency_points(
        requested_version, latest_patch, latest_release_date, ref, cycle_level=cycle_level
    )

    if status == STATUS_UNKNOWN:
        total = 0
        components = {
            "eol_proximity": {"points": 0, "reason": prox_reason},
            "security_support": {"points": 0, "reason": "cycle eol field missing — not scored"},
            "patch_currency": {"points": 0, "reasons": ["cycle eol field missing — not scored"]},
            "raw_total": 0,
            "capped": False,
        }
        reasons = ["cycle has no usable eol value — assessment is UNKNOWN"]
        band = "unknown"
    else:
        raw_total = prox_pts + sup["points"] + cur["points"]
        total = min(100, raw_total)
        components = {
            "eol_proximity": {
                "points": prox_pts,
                "days_until_eol": days_until_eol,
                "reason": prox_reason,
            },
            "security_support": {
                "points": sup["points"],
                "support_end": _iso(support_end),
                "days_until_support_end": days_until_support_end,
                "reason": sup["reason"],
            },
            "patch_currency": {
                "points": cur["points"],
                "reasons": cur["reasons"],
                "latest_release_age_days": cur["latest_release_age_days"],
            },
            "raw_total": raw_total,
            "capped": raw_total > 100,
        }
        reasons = [prox_reason, sup["reason"], *cur["reasons"]]
        band = band_for(total, status)

    return {
        "cycle": cycle_str,
        "release_date": _iso(release_date),
        "eol_date": _iso(eol_date),
        "days_until_eol": days_until_eol,
        "eol_basis": kind,
        "status": status,
        "eol_risk_score": total,
        "risk_band": band,
        "eol_risk": {
            "score": total,
            "band": band,
            "scoring_version": SCORING_VERSION,
            "components": components,
            "reasons": reasons,
        },
        "latest_patch": latest_patch,
        "latest_release_date": _iso(latest_release_date),
        "latest_release_age_days": cur["latest_release_age_days"],
        "update_available": cur["update_available"],
        "requested_version": _clean_version(requested_version),
        "is_lts": is_lts,
        "lts_start_date": _iso(lts_start_date),
        "support_end": _iso(support_end),
        "days_until_support_end": days_until_support_end,
        "support_status": support_status_for_days(days_until_support_end) if support_end else "NO_DATA",
        "extended_support_end": _iso(extended_support_end),
        "extended_support_active": extended_support_active,
        "codename": cycle_obj.get("codename") if isinstance(cycle_obj.get("codename"), str) else None,
        "link": cycle_obj.get("link") if isinstance(cycle_obj.get("link"), str) else None,
    }


# --------------------------------------------------------------------------- #
# upgrade recommendation
# --------------------------------------------------------------------------- #
def _target_is_safe(cycle_obj: dict[str, Any], ref: date) -> tuple[bool, int | None]:
    kind = eol_kind(cycle_obj.get("eol"))
    if kind == "no_eol_announced":
        return True, None
    if kind == "date":
        days = _days(_parse_date(cycle_obj.get("eol")), ref)
        if days is not None and days >= UPGRADE_MIN_EOL_DAYS:
            return True, days
        return False, days
    return False, None


def recommend_upgrade(
    cycles: list[dict[str, Any]],
    current_cycle: dict[str, Any],
    ref: date,
    status: str,
) -> dict[str, Any]:
    """Pick an upgrade target cycle for an assessed cycle.

    Returns ``{"required": bool, "target": dict | None, "rationale": str, "cycles_behind_latest": int}``.
    """
    ordered = sorted(cycles, key=_cycle_sort_key, reverse=True)  # newest first
    cur_key = _cycle_sort_key(current_cycle)
    newer = [c for c in ordered if _cycle_sort_key(c) > cur_key]
    cycles_behind_latest = len(newer)

    def _target_obj(cycle_obj: dict[str, Any], rationale: str) -> dict[str, Any]:
        scored = score_cycle(cycle_obj, ref)
        skipped = sum(1 for c in newer if _cycle_sort_key(c) < _cycle_sort_key(cycle_obj))
        return {
            "cycle": scored["cycle"],
            "latest_patch": scored["latest_patch"],
            "release_date": scored["release_date"],
            "eol_date": scored["eol_date"],
            "days_until_eol": scored["days_until_eol"],
            "support_end": scored["support_end"],
            "is_lts": scored["is_lts"],
            "upgrade_cycles_skipped": skipped,
            "rationale": rationale,
        }

    if status == STATUS_SUPPORTED:
        rationale = (
            "current cycle is supported (EOL is more than 180 days away or no EOL is announced) — no upgrade required now"
        )
        return {
            "required": False,
            "target": _target_obj(current_cycle, rationale),
            "rationale": rationale,
            "cycles_behind_latest": cycles_behind_latest,
        }

    if not newer:
        rationale = (
            "no newer cycle is published for this product in endoflife.date — the product line may be "
            "discontinued; evaluate a successor product"
        )
        return {
            "required": True,
            "target": None,
            "rationale": rationale,
            "cycles_behind_latest": 0,
        }

    qualifying = [c for c in newer if _target_is_safe(c, ref)[0]]
    if qualifying:
        target = sorted(qualifying, key=_cycle_sort_key)[0]  # oldest qualifying -> smallest jump
        scored = score_cycle(target, ref)
        if scored["eol_date"]:
            rationale = (
                f"oldest newer cycle whose EOL is at least {UPGRADE_MIN_EOL_DAYS} days away "
                f"(cycle {scored['cycle']}: EOL {scored['eol_date']}, {scored['days_until_eol']} days left)"
            )
        else:
            rationale = f"oldest newer cycle with no EOL announced (cycle {scored['cycle']})"
        return {
            "required": True,
            "target": _target_obj(target, rationale),
            "rationale": rationale,
            "cycles_behind_latest": cycles_behind_latest,
        }

    # No newer cycle reaches the 180-day horizon: pick the one with the longest remaining EOL.
    def _fallback_key(c: dict[str, Any]) -> tuple:
        kind = eol_kind(c.get("eol"))
        if kind == "no_eol_announced":
            return (0, _cycle_sort_key(c))
        days = _days(_parse_date(c.get("eol")), ref)
        return (-(days if days is not None else -10**6), _cycle_sort_key(c))

    target = sorted(newer, key=_fallback_key)[0]
    scored = score_cycle(target, ref)
    rationale = (
        f"no newer cycle has {UPGRADE_MIN_EOL_DAYS}+ days of remaining EOL; chose the newer cycle with the "
        f"longest remaining EOL (cycle {scored['cycle']}: "
        + (f"EOL {scored['eol_date']}, {scored['days_until_eol']} days left)" if scored["eol_date"] else "no EOL announced)")
    )
    return {
        "required": True,
        "target": _target_obj(target, rationale),
        "rationale": rationale,
        "cycles_behind_latest": cycles_behind_latest,
    }


# --------------------------------------------------------------------------- #
# action guidance
# --------------------------------------------------------------------------- #
def action_for(status: str, cycle: str | None, days_until_eol: int | None, upgrade: dict[str, Any] | None) -> dict[str, Any]:
    target = (upgrade or {}).get("target")
    target_cycle = target.get("cycle") if target else None
    target_patch = target.get("latest_patch") if target else None

    if status == STATUS_END_OF_LIFE:
        steps = [
            f"Treat {cycle or 'this cycle'} as end-of-life: schedule an upgrade to "
            + (f"cycle {target_cycle} (latest patch {target_patch})" if target_cycle else "a supported cycle")
            + " now.",
            "Pin the target version, run the upgrade in staging, then re-run /v1/audit-stack to confirm the item drops out of END_OF_LIFE.",
            "Check the vendor lifecycle page for extended-support options and security patch availability until the upgrade lands.",
        ]
        return {
            "code": "UPGRADE_NOW",
            "priority": "P0_CRITICAL",
            "summary": "End-of-life: no further security patches from the vendor. Upgrade off this cycle now.",
            "steps": steps,
        }
    if status == STATUS_CRITICAL_SOON:
        steps = [
            f"EOL is {days_until_eol} days away: open an upgrade ticket to "
            + (f"cycle {target_cycle} (latest patch {target_patch})" if target_cycle else "a supported cycle")
            + " in the current sprint.",
            "Test the upgrade in staging and roll it out before the EOL date.",
            "Add this item to the CI gate so the build fails once EOL is reached.",
        ]
        return {
            "code": "PLAN_UPGRADE_NOW",
            "priority": "P1_HIGH",
            "summary": "EOL within 90 days: plan and schedule the upgrade in the current sprint.",
            "steps": steps,
        }
    if status == STATUS_WARNING:
        steps = [
            f"EOL is {days_until_eol} days away: add an upgrade to "
            + (f"cycle {target_cycle} (latest patch {target_patch})" if target_cycle else "a supported cycle")
            + " to the next quarterly plan.",
            "Track the EOL date and re-check monthly with /v1/product-status.",
        ]
        return {
            "code": "SCHEDULE_UPGRADE",
            "priority": "P2_MEDIUM",
            "summary": "EOL within 180 days: schedule the upgrade in the next planning cycle.",
            "steps": steps,
        }
    if status == STATUS_SUPPORTED:
        steps = [
            "No EOL action required now — keep the cycle on the latest patch and re-check before your next planning cycle.",
            "Call /v1/audit-stack in CI to catch when this cycle enters the 180-day warning window.",
        ]
        return {
            "code": "MONITOR",
            "priority": "P3_LOW",
            "summary": "Supported: EOL is more than 180 days away or no EOL has been announced.",
            "steps": steps,
        }
    return {
        "code": "VERIFY_PRODUCT",
        "priority": "P4_UNKNOWN",
        "summary": "Unknown product or cycle: endoflife.date has no lifecycle data to score.",
        "steps": [
            "Check the product/version spelling against the endoflife.date catalog (/v1/upcoming-eols shows valid slugs).",
            "If the product is tracked under another name, retry with that slug; otherwise verify the vendor lifecycle page manually.",
        ],
    }


# --------------------------------------------------------------------------- #
# assessment builder
# --------------------------------------------------------------------------- #
def _unknown_assessment(
    *,
    input_text: str,
    product_input: str,
    version_input: str | None,
    product_slug: str | None,
    in_catalog: bool,
    reason: str,
    suggestions: list[str] | None = None,
    available_cycles: list[str] | None = None,
    available_cycles_total: int | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    band = "unknown"
    assessment: dict[str, Any] = {
        "input_text": input_text,
        "product": product_slug,
        "product_input": product_input,
        "in_catalog": in_catalog,
        "cycle": None,
        "cycle_assumption": None,
        "matched_cycle": False,
        "requested_version": _clean_version(version_input),
        "latest_patch": None,
        "latest_release_date": None,
        "latest_release_age_days": None,
        "update_available": None,
        "status": STATUS_UNKNOWN,
        "eol_risk_score": 0,
        "risk_band": band,
        "eol_risk": {
            "score": 0,
            "band": band,
            "scoring_version": SCORING_VERSION,
            "components": {
                "eol_proximity": {"points": 0, "days_until_eol": None, "reason": "status UNKNOWN — not scored"},
                "security_support": {"points": 0, "support_end": None, "days_until_support_end": None, "reason": "not scored"},
                "patch_currency": {"points": 0, "reasons": ["not scored"], "latest_release_age_days": None},
                "raw_total": 0,
                "capped": False,
            },
            "reasons": [f"assessment UNKNOWN: {reason}"],
        },
        "eol_date": None,
        "days_until_eol": None,
        "eol_basis": "unknown",
        "release_date": None,
        "is_lts": None,
        "lts_start_date": None,
        "support_end": None,
        "days_until_support_end": None,
        "support_status": "UNKNOWN",
        "extended_support_end": None,
        "extended_support_active": None,
        "codename": None,
        "link": None,
        "cycles_behind_latest": None,
        "latest_cycle": None,
        "recommended_upgrade_cycle": None,
        "recommended_upgrade": None,
        "upgrade_required": False,
        "action_required": action_for(STATUS_UNKNOWN, None, None, None),
        "unknown_reason": reason,
        "suggestions": suggestions or [],
        "available_cycles": available_cycles or [],
        "available_cycles_total": available_cycles_total,
        "source_urls": {
            "api": product_api_url(product_slug) if product_slug else None,
            "page": f"https://endoflife.date/{product_slug}" if product_slug else None,
            "catalog": f"{API_BASE}/all.json",
        },
    }
    if extra:
        assessment.update(extra)
    return assessment


def build_assessment(
    *,
    input_text: str,
    product_input: str,
    version_input: str | None,
    as_of: date,
    catalog: list[str],
    slug: str | None,
    alias_used: bool,
    cycles: list[dict[str, Any]] | None,
    include_cycles: bool = False,
) -> dict[str, Any]:
    """Build the full assessment for one stack item."""
    in_catalog = bool(slug and slug in catalog)

    if not slug or not in_catalog:
        return _unknown_assessment(
            input_text=input_text,
            product_input=product_input,
            version_input=version_input,
            product_slug=slug,
            in_catalog=in_catalog,
            reason="product_not_in_endoflife_date_catalog",
            suggestions=_suggest_products(product_input, catalog),
        )

    if cycles is None:
        return _unknown_assessment(
            input_text=input_text,
            product_input=product_input,
            version_input=version_input,
            product_slug=slug,
            in_catalog=True,
            reason="cycle_data_unavailable",
        )

    if len(cycles) == 0:
        return _unknown_assessment(
            input_text=input_text,
            product_input=product_input,
            version_input=version_input,
            product_slug=slug,
            in_catalog=True,
            reason="no_cycles_published",
        )

    ordered = sorted(cycles, key=_cycle_sort_key, reverse=True)  # newest first

    if version_input:
        cycle_obj = match_cycle(ordered, version_input)
        assumption = "explicit_version"
        if cycle_obj is None:
            available = [str(c.get("cycle")) for c in ordered if c.get("cycle") is not None]
            suggestions = difflib.get_close_matches(_clean_version(version_input) or "", available, n=3, cutoff=0.5)
            return _unknown_assessment(
                input_text=input_text,
                product_input=product_input,
                version_input=version_input,
                product_slug=slug,
                in_catalog=True,
                reason="version_matches_no_published_cycle",
                suggestions=suggestions,
                available_cycles=available[:12],
                available_cycles_total=len(available),
            )
    else:
        # No version supplied: assess the newest published cycle.
        cycle_obj = ordered[0]
        assumption = "latest_cycle_no_version_supplied"

    requested = _clean_version(version_input) if version_input else None
    scored = score_cycle(cycle_obj, as_of, requested_version=requested)
    status = scored["status"]

    upgrade = recommend_upgrade(ordered, cycle_obj, as_of, status)
    latest_cycle_scored = score_cycle(ordered[0], as_of)

    assessment: dict[str, Any] = {
        "input_text": input_text,
        "product": slug,
        "product_input": product_input,
        "in_catalog": True,
        "product_alias_used": alias_used,
        "cycle": scored["cycle"],
        "cycle_assumption": assumption,
        "matched_cycle": True,
        "requested_version": scored["requested_version"],
        "latest_patch": scored["latest_patch"],
        "latest_release_date": scored["latest_release_date"],
        "latest_release_age_days": scored["latest_release_age_days"],
        "update_available": scored["update_available"],
        "status": status,
        "eol_risk_score": scored["eol_risk_score"],
        "risk_band": scored["risk_band"],
        "eol_risk": scored["eol_risk"],
        "eol_date": scored["eol_date"],
        "days_until_eol": scored["days_until_eol"],
        "eol_basis": scored["eol_basis"],
        "release_date": scored["release_date"],
        "is_lts": scored["is_lts"],
        "lts_start_date": scored["lts_start_date"],
        "support_end": scored["support_end"],
        "days_until_support_end": scored["days_until_support_end"],
        "support_status": scored["support_status"],
        "extended_support_end": scored["extended_support_end"],
        "extended_support_active": scored["extended_support_active"],
        "codename": scored["codename"],
        "link": scored["link"],
        "cycles_behind_latest": upgrade["cycles_behind_latest"],
        "latest_cycle": {
            "cycle": latest_cycle_scored["cycle"],
            "latest_patch": latest_cycle_scored["latest_patch"],
            "release_date": latest_cycle_scored["release_date"],
            "eol_date": latest_cycle_scored["eol_date"],
            "days_until_eol": latest_cycle_scored["days_until_eol"],
            "status": latest_cycle_scored["status"],
            "is_lts": latest_cycle_scored["is_lts"],
        },
        "recommended_upgrade_cycle": upgrade["target"]["cycle"] if upgrade["target"] else None,
        "recommended_upgrade": upgrade["target"],
        "upgrade_required": upgrade["required"],
        "upgrade_rationale": upgrade["rationale"],
        "action_required": action_for(status, scored["cycle"], scored["days_until_eol"], upgrade),
        "unknown_reason": None,
        "suggestions": [],
        "available_cycles": [],
        "available_cycles_total": len(ordered),
        "source_urls": {
            "api": product_api_url(slug),
            "page": f"https://endoflife.date/{slug}",
            "catalog": f"{API_BASE}/all.json",
        },
    }

    if include_cycles:
        rows: list[dict[str, Any]] = []
        for c in ordered[:MAX_INCLUDE_CYCLES]:
            row = score_cycle(c, as_of)
            rows.append(
                {
                    "cycle": row["cycle"],
                    "release_date": row["release_date"],
                    "eol_date": row["eol_date"],
                    "days_until_eol": row["days_until_eol"],
                    "status": row["status"],
                    "eol_risk_score": row["eol_risk_score"],
                    "risk_band": row["risk_band"],
                    "latest_patch": row["latest_patch"],
                    "latest_release_date": row["latest_release_date"],
                    "support_end": row["support_end"],
                    "is_lts": row["is_lts"],
                    "eol_basis": row["eol_basis"],
                }
            )
        assessment["cycles"] = rows
        assessment["cycles_total"] = len(ordered)
        assessment["cycles_truncated"] = len(ordered) > MAX_INCLUDE_CYCLES

    return assessment


# --------------------------------------------------------------------------- #
# core endpoints logic
# --------------------------------------------------------------------------- #
class Radar:
    """Per-request helper: caches catalog + cycles across one API call."""

    def __init__(self, sc: SourceClient) -> None:
        self.sc = sc
        self._catalog: list[str] | None = None
        self._cycles: dict[str, list[dict[str, Any]] | None | Exception] = {}
        self.catalog_requests_before = sc.catalog_requests
        self.requests_before = sc.requests
        self.cache_hits_before = sc.cache_hits
        self.errors_before = sc.errors

    def catalog(self) -> list[str]:
        if self._catalog is None:
            self._catalog = self.sc.all_products()
        return self._catalog

    def prefetch_cycles(self, slugs: list[str], max_workers: int = 8) -> None:
        todo = [s for s in dict.fromkeys(slugs) if s and s not in self._cycles]
        if not todo:
            return
        if len(todo) == 1 or max_workers <= 1:
            for s in todo:
                try:
                    self._cycles[s] = self.sc.product_cycles(s)
                except SourceError as exc:  # keep per-item errors for audit/upcoming resilience
                    self._cycles[s] = exc
            return
        with ThreadPoolExecutor(max_workers=min(max_workers, len(todo))) as pool:
            futures = {s: pool.submit(self.sc.product_cycles, s) for s in todo}
            for s, fut in futures.items():
                try:
                    self._cycles[s] = fut.result()
                except SourceError as exc:
                    self._cycles[s] = exc

    def cycles(self, slug: str) -> list[dict[str, Any]] | None:
        if slug not in self._cycles:
            self.prefetch_cycles([slug], max_workers=1)
        result = self._cycles.get(slug)
        if isinstance(result, Exception):
            raise result
        return result

    def evidence(self) -> dict[str, Any]:
        return {
            "catalog_products": len(self._catalog) if self._catalog is not None else None,
            "upstream_requests": self.sc.requests - self.requests_before,
            "catalog_requests": self.sc.catalog_requests - self.catalog_requests_before,
            "cache_hits": self.sc.cache_hits - self.cache_hits_before,
            "upstream_errors": self.sc.errors - self.errors_before,
        }


def product_status_core(
    sc: SourceClient,
    as_of: date,
    product: str,
    version: str | None = None,
    include_cycles: bool = False,
) -> dict[str, Any]:
    if not (product or "").strip():
        raise InputError("`product` must not be empty.")
    radar = Radar(sc)
    catalog = radar.catalog()
    slug, alias_used = resolve_product(product, catalog)
    cycles: list[dict[str, Any]] | None = None
    if slug and slug in catalog:
        cycles = radar.cycles(slug)
    input_text = f"{product.strip()} {version.strip()}".strip() if version else product.strip()
    assessment = build_assessment(
        input_text=input_text,
        product_input=product.strip(),
        version_input=version,
        as_of=as_of,
        catalog=catalog,
        slug=slug,
        alias_used=alias_used,
        cycles=cycles,
        include_cycles=include_cycles,
    )
    return {
        "as_of": as_of.isoformat(),
        "assessment": assessment,
        "evidence": radar.evidence(),
    }


def _split_tokens(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in re.split(r"[,\n]", value) if part.strip()]


def audit_stack_core(
    sc: SourceClient,
    as_of: date,
    stack: str,
    *,
    fail_on_statuses: list[str],
    fail_on_score: int,
    fail_on_unknown: bool,
) -> dict[str, Any]:
    raw_items = _split_tokens(stack)
    if not raw_items:
        raise InputError("`stack` must contain at least one item, e.g. `python 3.9, nodejs@20, ubuntu 22.04`.")

    parsed: list[dict[str, str | None]] = []
    seen: set[tuple[str, str | None]] = set()
    duplicates_removed = 0
    for text in raw_items:
        item = parse_stack_item(text)
        if not item["product_input"]:
            continue
        key = (str(item["product_input"]).lower(), (item["version_input"] or "").lower() or None)
        if key in seen:
            duplicates_removed += 1
            continue
        seen.add(key)
        parsed.append(item)

    if not parsed:
        raise InputError("`stack` must contain at least one product name.")
    if len(parsed) > MAX_AUDIT_ITEMS:
        raise InputError(f"`stack` supports at most {MAX_AUDIT_ITEMS} items per call (got {len(parsed)}).")

    for s in fail_on_statuses:
        if s not in STATUSES:
            raise InputError(
                f"Invalid fail_on_statuses value '{s}'. Valid statuses: {', '.join(STATUSES)}."
            )

    radar = Radar(sc)
    catalog = radar.catalog()

    resolved: list[dict[str, Any]] = []
    for item in parsed:
        slug, alias_used = resolve_product(str(item["product_input"]), catalog)
        resolved.append({**item, "slug": slug, "alias_used": alias_used, "in_catalog": bool(slug and slug in catalog)})

    radar.prefetch_cycles([str(r["slug"]) for r in resolved if r["in_catalog"] and r["slug"]], max_workers=8)

    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    upstream_item_errors = 0
    for r in resolved:
        slug = r["slug"]
        cycles: list[dict[str, Any]] | None = None
        if r["in_catalog"] and slug:
            try:
                cycles = radar.cycles(slug)
            except SourceError as exc:
                upstream_item_errors += 1
                warnings.append(f"endoflife.date fetch failed for '{slug}': {exc}")
                assessment = _unknown_assessment(
                    input_text=str(r["input"]),
                    product_input=str(r["product_input"]),
                    version_input=r["version_input"],
                    product_slug=slug,
                    in_catalog=True,
                    reason="upstream_fetch_failed",
                    extra={"upstream_error": str(exc)},
                )
                items.append(assessment)
                continue
        assessment = build_assessment(
            input_text=str(r["input"]),
            product_input=str(r["product_input"]),
            version_input=r["version_input"],
            as_of=as_of,
            catalog=catalog,
            slug=slug,
            alias_used=bool(r["alias_used"]),
            cycles=cycles,
            include_cycles=False,
        )
        items.append(assessment)

    status_order = {s: i for i, s in enumerate(STATUSES)}
    items.sort(key=lambda a: (-a["eol_risk_score"], status_order.get(a["status"], 99), str(a["product"] or a["product_input"])))

    status_counts = {s: 0 for s in STATUSES}
    band_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "minimal": 0, "unknown": 0}
    for a in items:
        status_counts[a["status"]] = status_counts.get(a["status"], 0) + 1
        band_counts[a["risk_band"]] = band_counts.get(a["risk_band"], 0) + 1

    scored_items = [a for a in items if a["status"] != STATUS_UNKNOWN]
    scores = [a["eol_risk_score"] for a in items]

    ci_reasons: list[str] = []
    for a in items:
        status_hit = a["status"] in fail_on_statuses
        score_hit = a["status"] != STATUS_UNKNOWN and a["eol_risk_score"] >= fail_on_score
        unknown_hit = fail_on_unknown and a["status"] == STATUS_UNKNOWN
        if status_hit or score_hit or unknown_hit:
            label = a["input_text"]
            reasons_parts = []
            if status_hit:
                reasons_parts.append(f"status {a['status']}")
            if score_hit:
                reasons_parts.append(f"risk {a['eol_risk_score']} >= {fail_on_score}")
            if unknown_hit:
                reasons_parts.append(f"UNKNOWN ({a['unknown_reason']})")
            ci_reasons.append(f"{label}: " + ", ".join(reasons_parts))

    ci_should_fail = bool(ci_reasons)

    summary: dict[str, Any] = {
        "items_total": len(items),
        "items_scored": len(scored_items),
        "items_unknown": status_counts.get(STATUS_UNKNOWN, 0),
        "duplicates_removed": duplicates_removed,
        "max_risk_score": max(scores) if scores else 0,
        "mean_risk_score": round(sum(scores) / len(scores), 2) if scores else 0.0,
        "worst_item": items[0]["input_text"] if items else None,
        "status_counts": status_counts,
        "risk_band_counts": band_counts,
        "upgrade_required_count": sum(1 for a in items if a.get("upgrade_required")),
        "ci_failed_item_count": len(ci_reasons),
    }

    return {
        "as_of": as_of.isoformat(),
        "ci_should_fail": ci_should_fail,
        "ci_exit_code": 1 if ci_should_fail else 0,
        "ci_reasons": ci_reasons,
        "ci_gate": {
            "fail_on_statuses": list(fail_on_statuses),
            "fail_on_score": fail_on_score,
            "fail_on_unknown": fail_on_unknown,
        },
        "summary": summary,
        "items": items,
        "warnings": warnings,
        "evidence": {**radar.evidence(), "item_upstream_errors": upstream_item_errors},
    }


def upcoming_eols_core(
    sc: SourceClient,
    as_of: date,
    days: int,
    *,
    products_raw: list[str] | None,
    lts_only: bool,
    status_filter: list[str],
    limit: int,
) -> dict[str, Any]:
    for s in status_filter:
        if s not in STATUSES:
            raise InputError(f"Invalid status filter value '{s}'. Valid statuses: {', '.join(STATUSES)}.")

    radar = Radar(sc)
    catalog = radar.catalog()

    unknown_products: list[dict[str, Any]] = []
    product_inputs = products_raw if products_raw else list(DEFAULT_UPCOMING_PRODUCTS)
    used_default = not products_raw

    slugs: list[str] = []
    for raw in product_inputs:
        slug, _alias = resolve_product(raw, catalog)
        if not slug or slug not in catalog:
            unknown_products.append({"product": raw, "suggestions": _suggest_products(raw, catalog)})
            continue
        if slug not in slugs:
            slugs.append(slug)

    if len(slugs) > MAX_UPCOMING_PRODUCTS:
        raise InputError(f"`products` supports at most {MAX_UPCOMING_PRODUCTS} products per call (got {len(slugs)}).")
    if not slugs and unknown_products:
        # Nothing valid to scan
        return {
            "as_of": as_of.isoformat(),
            "window": {"as_of": as_of.isoformat(), "until": (as_of + timedelta(days=days)).isoformat(), "days": days},
            "query": {
                "products": product_inputs,
                "used_default_products": used_default,
                "lts_only": lts_only,
                "status": status_filter,
                "limit": limit,
            },
            "window_end": (as_of + timedelta(days=days)).isoformat(),
            "summary": {
                "products_requested": len(product_inputs),
                "products_scanned": 0,
                "products_failed": 0,
                "unknown_products": len(unknown_products),
                "cycles_scanned": 0,
                "upcoming_count": 0,
                "returned": 0,
                "within_30_days": 0,
                "within_90_days": 0,
                "within_180_days": 0,
                "by_status": {s: 0 for s in STATUSES},
            },
            "upcoming": [],
            "unknown_products": unknown_products,
            "errors": [],
            "evidence": radar.evidence(),
        }

    radar.prefetch_cycles(slugs, max_workers=8)

    window_end = as_of + timedelta(days=days)
    errors: list[dict[str, str]] = []
    scanned_slugs: list[str] = []
    cycles_scanned = 0
    matched: list[dict[str, Any]] = []

    for slug in slugs:
        try:
            cycles = radar.cycles(slug)
        except SourceError as exc:
            errors.append({"product": slug, "error": str(exc)})
            continue
        if cycles is None:
            errors.append({"product": slug, "error": "endoflife.date returned 404 for this product"})
            continue
        scanned_slugs.append(slug)
        ordered = sorted(cycles, key=_cycle_sort_key, reverse=True)
        for c in ordered:
            cycles_scanned += 1
            kind = eol_kind(c.get("eol"))
            if kind != "date":
                continue
            eol_date = _parse_date(c.get("eol"))
            if eol_date is None:
                continue
            d = (eol_date - as_of).days
            if d < 0 or eol_date > window_end:
                continue
            scored = score_cycle(c, as_of)
            if lts_only and not scored["is_lts"]:
                continue
            if status_filter and scored["status"] not in status_filter:
                continue
            upgrade = recommend_upgrade(ordered, c, as_of, scored["status"])
            target = upgrade["target"]
            matched.append(
                {
                    "product": slug,
                    "cycle": scored["cycle"],
                    "release_date": scored["release_date"],
                    "eol_date": scored["eol_date"],
                    "days_until_eol": scored["days_until_eol"],
                    "status": scored["status"],
                    "eol_risk_score": scored["eol_risk_score"],
                    "risk_band": scored["risk_band"],
                    "support_end": scored["support_end"],
                    "support_status": scored["support_status"],
                    "latest_patch": scored["latest_patch"],
                    "latest_release_date": scored["latest_release_date"],
                    "is_lts": scored["is_lts"],
                    "recommended_upgrade_cycle": target["cycle"] if target and target["cycle"] != scored["cycle"] else None,
                    "recommended_upgrade_latest_patch": target["latest_patch"]
                    if target and target["cycle"] != scored["cycle"]
                    else None,
                }
            )

    matched.sort(key=lambda x: (x["days_until_eol"], x["product"], tuple(int(n) for n in re.findall(r"\d+", str(x["cycle"]))) if re.findall(r"\d+", str(x["cycle"])) else (0,)))
    returned = matched[:limit]

    by_status = {s: 0 for s in STATUSES}
    for m in matched:
        by_status[m["status"]] = by_status.get(m["status"], 0) + 1

    summary = {
        "products_requested": len(product_inputs),
        "products_scanned": len(scanned_slugs),
        "products_failed": len(errors),
        "unknown_products": len(unknown_products),
        "cycles_scanned": cycles_scanned,
        "upcoming_count": len(matched),
        "returned": len(returned),
        "within_30_days": sum(1 for m in matched if m["days_until_eol"] <= 30),
        "within_90_days": sum(1 for m in matched if m["days_until_eol"] <= 90),
        "within_180_days": sum(1 for m in matched if m["days_until_eol"] <= 180),
        "by_status": by_status,
    }

    return {
        "as_of": as_of.isoformat(),
        "window": {"as_of": as_of.isoformat(), "until": window_end.isoformat(), "days": days},
        "query": {
            "products": product_inputs,
            "used_default_products": used_default,
            "lts_only": lts_only,
            "status": status_filter,
            "limit": limit,
        },
        "summary": summary,
        "upcoming": returned,
        "unknown_products": unknown_products,
        "errors": errors,
        "evidence": radar.evidence(),
    }
