# Stack EOL & Deprecation Risk Radar API

**Track 3 — 해외 마이크로 B2B·개발자용 유료 API (API.market / RapidAPI / Zyla) 10호 실물.**

공식 무인증 **endoflife.date API**(커뮤니티 유지보수 라이프사이클 데이터, ~490개 제품)를 이용해
**자사 기술 스택의 지원 종료(EOL)·디프리케이션 리스크**를 실시간 감사·점수화하는 REST API / MCP 툴이다.
단순 날짜 목록이 아니라 **① 항목별 `eol_risk_score`(0~100), ② `status`(`END_OF_LIFE` / `CRITICAL_SOON` ≤90일 /
`WARNING` ≤180일 / `SUPPORTED` / `UNKNOWN`), ③ 업그레이드 목표(`recommended_upgrade_cycle`, `latest_patch`),
④ 일괄 스택 감사(`/v1/audit-stack`, 최대 50개)의 CI/CD 게이트 `ci_should_fail`, ⑤ EOL 임박 스캔(`/v1/upcoming-eols`)** 을
AI 에이전트(MCP)와 DevOps·보안·감사팀이 바로 분기할 수 있는 JSON으로 반환한다.

> Informational only — not a security guarantee or vendor notice. Independent tool, not affiliated with endoflife.date.

## 라이브 서비스 · 배포 상태 (2026-12-25)

| 항목 | 값 |
| --- | --- |
| Base URL | https://stack-eol-risk-radar-api.onrender.com |
| 헬스 체크 | https://stack-eol-risk-radar-api.onrender.com/health — HTTP 200 `{"status":"ok", ...}` (2026-12-25 실측) |
| 문서 / OpenAPI | https://stack-eol-risk-radar-api.onrender.com/docs · https://stack-eol-risk-radar-api.onrender.com/openapi.json (저장소 `docs/openapi.json`이 정본 · 2026-12-25 갱신, 다음 Render 배포 후 라이브 `/openapi.json`에 반영) |
| API.market | https://api.market/store/workflowrefugee/stack-eol-radar — **In Review** (2026-12-24 재제출 · 승인 전에는 404) |
| MCP 엔드포인트 | https://prod.api.market/api/mcp/workflowrefugee/stack-eol-radar (API.market 승인 후 활성) |
| 카탈로그(허브) | https://tehygh-hue.github.io/b2b-api-mcp-hub/#stack-eol-radar |

### 빠른 실행 (라이브)

```bash
curl -s "https://stack-eol-risk-radar-api.onrender.com/v1/product-status?product=python&version=3.9.18"
```

위 Render URL로 직접 호출하면 인증 헤더 없이 동작한다(2026-12-25 실측). API.market 게이트웨이 경유 시에는 API.market 대시보드가 알려준 인증 헤더를 붙인다.

### 요금제 (API.market, 2026-12-24 기준)

| 플랜 | 가격 | 호출 한도 | 초과 처리 | 대상 |
| --- | --- | --- | --- | --- |
| **Free trial** | $0 | 50 calls / 7일 | HARD — 초과 호출 없음 | 평가용, 엔드포인트 5개 전부 |
| **Pro** | $19 / mo | 1,000 calls / mo | HARD | Weekly stack audits, CI jobs, Slack bots |
| **Ultra** | $49 / mo | 5,000 calls / mo | HARD | Daily agent polling, multi-repo/org stack audits |

RapidAPI 리스팅 초안(`RAPIDAPI_LISTING.md`)의 사다리는 별도다: Free 20/mo · Pro $19/mo 1,000 · Ultra $49/mo 5,000 (아직 미제출).

## 엔드포인트

| Method | Path | operationId (MCP 툴명) | 설명 |
| --- | --- | --- | --- |
| GET | `/health` | `health_check` | 헬스 체크 |
| GET | `/`, `/openapi.json`, `/docs` | `service_index` / — | 서비스 인덱스(+스코어링 모델) / OpenAPI 3.1 스키마 / Swagger UI |
| GET | `/v1/product-status` | `stack_eol_product_status` | 제품 하나(`product[@version]`)의 EOL 상태·리스크 점수·업그레이드 목표·조치 단계 |
| GET | `/v1/audit-stack` | `stack_eol_audit` | 스택 항목 최대 50개 일괄 감사 → 리스크순 정렬 + CI/CD 게이트(`ci_should_fail`, `ci_exit_code`, `ci_reasons[]`) |
| GET | `/v1/upcoming-eols` | `stack_eol_upcoming` | 앞으로 N일(기본 180일) 안에 EOL을 맞는 사이클 레이더(제품당 모든 사이클 스캔) |

모든 비즈니스 엔드포인트는 **GET + 쿼리 파라미터**(평문 JSON 응답). 모든 응답은 공통 봉투:
`api_version`, `service`, `endpoint`, `request_id`, `generated_at`, `query`, `as_of`, 결과, `evidence`, `disclaimer`.

### 스택 항목 문법

`product`, `product version`, `product@version`, `product:version`, `product==version` —
예: `python`, `python 3.9.18`, `nodejs@20.11.1`, `k8s:1.33.5`, `ubuntu 22.04`, `postgres 15`, `react 18.3.1`.

- 별칭 해석: `node`·`node.js` → `nodejs`, `postgres` → `postgresql`, `k8s` → `kubernetes`, `golang` → `go`,
  `.net` → `dotnet`, `docker` → `docker-engine`, `java`/`jdk` → `oracle-jdk` 등.
- 버전은 가장 구체적인 공개 사이클에 매칭: `3.9.18` → `3.9` · `20.11.1` → `20` · `1.33.5` → `1.33` · `22.04.3` → `22.04`.
- 버전을 생략하면 최신 공개 사이클을 평가하고 `cycle_assumption: "latest_cycle_no_version_supplied"`로 표시한다.
- 사이클 문자열만 준 경우(`nodejs 22`, `ubuntu 24.04`)는 패치 수준을 모르므로 "최신 패치 뒤처짐" 감점을 하지 않는다
  (`update_available: null`, 사유 `cycle-level version supplied — patch level not assessed`).

### `GET /v1/product-status` 주요 파라미터

| 파라미터 | 기본 | 설명 |
| --- | --- | --- |
| `product` (필수) | — | 제품 슬러그 또는 별칭 (`python`, `nodejs`, `k8s`, `.net`, …) |
| `version` | — | 버전(선택). 사이클 매칭 후 패치 최신 여부 판정 |
| `include_cycles` | false | true면 제품의 전체 사이클(최신순, 최대 100개)별 점수·상태를 `cycles[]`에 포함 |
| `as_of` | 오늘(UTC) | 일수 계산 기준일 고정(YYYY-MM-DD, 과거 재현·미래 투영) |

### `GET /v1/audit-stack` 주요 파라미터

| 파라미터 | 기본 | 설명 |
| --- | --- | --- |
| `stack` (필수) | — | 쉼표/줄바꿈 구분 스택 항목 최대 50개. 정확히 같은 항목 중복은 제거하고 `summary.duplicates_removed`에 기록 |
| `fail_on_statuses` | `END_OF_LIFE,CRITICAL_SOON` | 이 상태 중 하나면 게이트 실패. 빈 문자열이면 상태 검사 비활성 |
| `fail_on_score` | 80 | 점수(0~100)가 이 값 이상이면 게이트 실패 |
| `fail_on_unknown` | false | true면 `UNKNOWN` 항목도 게이트 실패 |
| `as_of` | 오늘(UTC) | 기준일 |

- 응답: `ci_should_fail`(bool), `ci_exit_code`(0/1), `ci_reasons[]`, `ci_gate`(에코), `summary`(상태·밴드 분포,
  `max_risk_score`, `mean_risk_score`, `worst_item`, `upgrade_required_count`), `items[]`(점수 내림차순,
  각 항목은 `/v1/product-status` 평가 전체), `warnings[]`, `evidence`.
- 한 제품의 endoflife.date 호출이 실패하면(재시도 후 5xx) 그 항목만 `status: UNKNOWN` +
  `unknown_reason: "upstream_fetch_failed"` + `upstream_error`로 격리하고 `warnings[]`에 남긴다(나머지는 정상 평가).

### `GET /v1/upcoming-eols` 주요 파라미터

| 파라미터 | 기본 | 설명 |
| --- | --- | --- |
| `days` | 180 | 앞으로 며칠 이내 EOL인지(1~3650) |
| `products` | 기본 32개 인기 스택 목록 | 쉼표 구분 슬러그(최대 60개). 생략 시 `python, nodejs, postgresql, mysql, mariadb, mongodb, redis, kubernetes, docker-engine, ubuntu, debian, rhel, alpine-linux, amazon-linux, nginx, react, angular, vue, nextjs, django, laravel, spring-boot, php, ruby, go, dotnet, oracle-jdk, terraform, elasticsearch, apache-kafka, rabbitmq, tomcat` |
| `lts_only` | false | `lts`가 참인 사이클만 |
| `status` | — | 상태 필터(쉼표 다중): `CRITICAL_SOON,WARNING` 등 |
| `limit` | 100 | 반환 상한(최대 200). 전체 건수는 `summary.upcoming_count` |

- 창: `[as_of, as_of + days]` (EOL 당일 포함 → `days_until_eol: 0`, `status: END_OF_LIFE`).
- 항목: `product`, `cycle`, `eol_date`, `days_until_eol`, `status`, `eol_risk_score`, `risk_band`, `support_end`,
  `support_status`, `latest_patch`, `latest_release_date`, `is_lts`, `recommended_upgrade_cycle`,
  `recommended_upgrade_latest_patch`.
- 모르는 제품 슬러그는 `unknown_products[]`(오타 제안 포함)에, 업스트림 실패는 `errors[]`에 기록한다.

## `eol_risk_score` 산출 로직 (v1.0, 결정적·감사 가능)

```
eol_risk_score = min(100, eol_proximity + security_support + patch_currency)

status (cycle의 `eol` 필드를 기준일 as_of와 비교)
  END_OF_LIFE    eol 날짜 경과(days_until_eol ≤ 0) 또는 eol=true(날짜 없음)
  CRITICAL_SOON  EOL까지 1~90일
  WARNING        EOL까지 91~180일
  SUPPORTED      EOL까지 181일 이상, 또는 eol=false(EOL 미공지)
  UNKNOWN        카탈로그에 없는 제품 / 버전이 어떤 사이클과도 불일치 / eol 필드 누락

eol_proximity (0~70)
  END_OF_LIFE 70
  CRITICAL_SOON: 1–30일 65 · 31–90일 55
  WARNING(91–180일) 40
  SUPPORTED: 181–365일 25 · 366–730일 12 · 731일+ 4 · EOL 미공지 0

security_support (0~20) — cycle의 `support` 날짜가 `eol`보다 먼저 끝날 때만
  종료됨 20 · 1–30일 18 · 31–90일 14 · 91–180일 10 · 181–365일 4 · 365일+ 0
  (support가 eol과 같거나 그 뒤면 0 — 별도 활성지원 단계 없음)

patch_currency (0~15, 상한 15)
  요청 버전이 그 사이클의 최신 패치가 아님 +10
  사이클 최신 패치 릴리스가 365일 초과 +10 / 180일 초과 +5
  (사이클 문자열만 입력한 경우 패치 수준 미상 → +0)

risk_band: critical 80–100 · high 60–79 · medium 40–59 · low 20–39 · minimal 0–19 · unknown(상태 UNKNOWN)
```

- 각 레코드에 `eol_risk.components`(eol_proximity / security_support / patch_currency / raw_total / capped)와
  `eol_risk.reasons[]`, `action_required{code, priority, summary, steps[]}`가 함께 온다.
- `UNKNOWN`은 점수를 만들지 않는다: `eol_risk_score: 0`, `risk_band: "unknown"`,
  `unknown_reason`(`product_not_in_endoflife_date_catalog` / `version_matches_no_published_cycle` /
  `cycle_data_unavailable` / `no_cycles_published` / `upstream_fetch_failed`), `suggestions[]`, `available_cycles[]`.
- 예시: Python 3.9.18 → eol 2025-10-31 경과(70) + support 2022-05-17 종료(20) + 패치 뒤처짐·오래된 릴리스(15)
  = raw 105 → **100 (critical, END_OF_LIFE)**.
  Kubernetes 1.35.12 → EOL 67일 전(55) + support 5일 남음(18) + 최신 패치(0) = **73 (high, CRITICAL_SOON)**.
  Python 3.12.4 → EOL 678일 남음(12) + support 종료(20) + 패치 뒤처짐(10) = **42 (medium, SUPPORTED)**.
  nginx 1.31.11 → eol=false(0) + 최신 패치(0) = **0 (minimal, SUPPORTED)**.

## 업그레이드 목표 규칙

- 상태가 `END_OF_LIFE` / `CRITICAL_SOON` / `WARNING`이면 `upgrade_required: true`.
  - 후보: 현재 사이클보다 새 버전 중 **EOL까지 180일 이상 남았거나 eol=false인 가장 오래된(최소 점프) 사이클**.
  - 그런 사이클이 없으면 새 버전 중 **남은 EOL이 가장 긴 사이클**.
  - 새 버전이 아예 없으면 `recommended_upgrade_cycle: null` + 사유(단종 가능성, 후속 제품 검토).
- `SUPPORTED`면 `upgrade_required: false`, `recommended_upgrade_cycle`은 현재 사이클.
- `recommended_upgrade`: `{cycle, latest_patch, release_date, eol_date, days_until_eol, support_end, is_lts,
  upgrade_cycles_skipped, rationale}`. 함께 `cycles_behind_latest`, `latest_cycle`(제품 최신 사이클 요약) 제공.
- `action_required.code`: `UPGRADE_NOW`(END_OF_LIFE) · `PLAN_UPGRADE_NOW`(CRITICAL_SOON) · `SCHEDULE_UPGRADE`(WARNING) ·
  `MONITOR`(SUPPORTED) · `VERIFY_PRODUCT`(UNKNOWN).

## 로컬 실행

```bash
cd monetization_2500/rapidapi-10-eol-radar
pip install -r requirements-dev.txt
python3 -m pytest -q                 # 95건 (모의 89 + 라이브 6)
python3 -m pytest -q -m "not live"   # 오프라인 (실제 endoflife.date 응답 픽스처 재생)
uvicorn app.main:app --reload --port 8000
# http://127.0.0.1:8000/docs
curl -s http://127.0.0.1:8000/health
curl -s "http://127.0.0.1:8000/v1/product-status?product=python&version=3.9.18"
curl -s "http://127.0.0.1:8000/v1/audit-stack?stack=python%203.9.18,nodejs@20.11.1,ubuntu%2022.04,nginx"
curl -s "http://127.0.0.1:8000/v1/upcoming-eols?days=180"
python3 scripts/build_docs.py        # docs/openapi.json + docs/SAMPLE_OUTPUT.md 재생성 (실제 라이브 캡처)
```

실제 라이브 응답 캡처는 `docs/SAMPLE_OUTPUT.md`에 그대로 기록되어 있다.

## 배포 (무료)

### Render

`render.yaml` 블루프린트 그대로 Blueprint 배포:
- 서비스명 `stack-eol-risk-radar-api` (Singapore, free 플랜, health check `/health`)
- 환경변수: `RAPIDAPI_PROXY_SECRET`(대시보드에서 설정, RapidAPI Secret Headers와 동일 값 — 미설정 시 게이트 검사 비활성),
  `CACHE_TTL_SECONDS`(기본 300), `CATALOG_TTL_SECONDS`(기본 21600)

### Docker

```bash
docker build -t stack-eol-risk-radar-api .
docker run -p 8000:8000 -e PORT=8000 stack-eol-risk-radar-api
```

### 환경변수

| 변수 | 기본 | 설명 |
| --- | --- | --- |
| `RAPIDAPI_PROXY_SECRET` | (없음) | 설정 시 비즈니스 엔드포인트에 `X-RapidAPI-Proxy-Secret` 헤더 필수(불일치 401). `/health`, `/`는 항상 공개 |
| `CACHE_TTL_SECONDS` | 300 | endoflife.date 제품 응답 인프로세스 캐시 TTL(초). 0이면 비활성 |
| `CATALOG_TTL_SECONDS` | 21600 | 제품 카탈로그(`all.json`) 캐시 TTL(초) |

## 마켓플레이스 등록

- **API.market** (**In Review**, 2026-12-24 재제출): `API_MARKET_LISTING.md` + `docs/openapi.json` 업로드 (operationId가 MCP 툴명이 된다)
- **RapidAPI**: `RAPIDAPI_LISTING.md` + `docs/openapi.json` Import
- **Zyla API Hub**: 같은 `docs/openapi.json` 재사용, base URL만 Zyla 배포 주소로

## 소스·한계 (정직 고지)

- 데이터 출처는 **endoflife.date**(무인증 공개 API, 커뮤니티 유지보수). 벤더 공식 라이프사이클 페이지를 집계한 값이라
  지연·누락이 있을 수 있다. 계약·구매 의사결정 전에는 벤더 공식 지원 정책을 확인해야 한다.
- `eol=false`는 "EOL이 공지되지 않음"이지 "영구 지원" 보장이 아니다(예: React 18은 eol=false지만 활성 지원은 2024-12-05 종료 →
  `support_status: SUPPORT_ENDED`, `security_support` 20점으로 리스크에 반영).
- `as_of`로 과거·미래 기준일을 고정할 수 있지만, 입력은 현재 endoflife.date 데이터의 스냅샷이다.
- 제품 카탈로그에 없는 이름·버전은 날짜를 지어내지 않고 `UNKNOWN` + 제안으로 돌려준다.
- endoflife.date와 제휴 관계 없음. 투자·법률·보안 보증 아님.

## 구조

```
rapidapi-10-eol-radar/
├── app/
│   ├── __init__.py        # API_NAME = "stack-eol-risk-radar", __version__ = "1.0.0"
│   ├── sources.py         # endoflife.date 클라이언트 (카탈로그 + 제품별 사이클, TTL 캐시, 재시도)
│   ├── radar.py           # 스코어링 엔진, 버전→사이클 매칭, 별칭, 업그레이드 추천, 3개 코어
│   └── main.py            # FastAPI 엔트리 (/, /health, /v1/product-status, /v1/audit-stack, /v1/upcoming-eols)
├── docs/
│   ├── openapi.json       # 정적 OpenAPI 3.1 (operationId 고정)
│   └── SAMPLE_OUTPUT.md   # 실제 라이브 응답 캡처 (pytest 요약 포함)
├── scripts/build_docs.py  # openapi + SAMPLE_OUTPUT 재생성
├── tests/
│   ├── fixtures/          # 라이브 endoflife.date 응답 (all_products, python, nodejs, kubernetes, ubuntu, …)
│   └── test_api.py        # 단위 + 모의 API + 라이브 스모크
├── API_MARKET_LISTING.md
├── RAPIDAPI_LISTING.md
├── README.md
├── render.yaml / Dockerfile / requirements*.txt / pytest.ini
```
