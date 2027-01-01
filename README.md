# chartline

[![CI](https://github.com/klmin/chartline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/klmin/chartline/actions/workflows/ci.yml?query=branch%3Amain)

지지선, 저항선, 매수 가격 같은 **금액선**을 계산해 차트에 그리고, 그 규칙이 과거에 통했는지 백테스트로 확인하는 증권 분석 웹앱입니다. 기획부터 백엔드, 화면, 인프라, 운영까지 혼자 맡았고, 코드는 대부분 AI 도구로 작성했습니다([만든 방법](#만든-방법)).

**[chart.klmin.dev](https://chart.klmin.dev)** · [배포 구성](docs/deploy.md) · [결정 기록(ADR) 61개](docs/adr/README.md)

| 영역 | 기술 |
|---|---|
| 백엔드 | Python 3.13, FastAPI, SQLAlchemy(async), Alembic, PostgreSQL 17, pandas, NumPy, TA-Lib |
| 프론트엔드 | TypeScript, Next.js(정적 내보내기), TanStack Query, Lightweight Charts |
| 인프라 | GCP(Load Balancing, Cloud CDN, Compute Engine, Secret Manager), Terraform, Docker, GitHub Actions |
| 인증 | OIDC(Authorization Code + PKCE, `private_key_jwt`, Back-Channel Logout) |

> 금액선은 정해진 규칙으로 계산한 참고값이며 투자 권유가 아닙니다. 과거 시세로 재 보았지만 눌림목·돌파·과매도 반등 매수가 아무 날이나 사는 것보다, 피벗과 매물대가 근처의 다른 가격보다 낫다는 근거는 찾지 못했습니다.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/chart-dark.png">
  <img alt="예시 종목의 일봉 차트 위에 지지·저항선, 매물대, 분할매수 가격이 표시된 화면" src="docs/images/chart-light.png">
</picture>

*화면의 시세는 만들어 낸 값입니다.*

## 시스템 구성

```mermaid
flowchart LR
  B([브라우저]) -->|HTTPS| LB[로드 밸런서]
  LB -->|"/api/*"| API
  LB -->|화면| CDN[Cloud CDN] --> GCS[(Cloud Storage)]
  subgraph VM["Compute Engine (공인 IP 없음)"]
    API["FastAPI<br/>blue 또는 green"] --> DB[(PostgreSQL)]
  end
  API -->|Cloud NAT| OUT["시세·공시·지표 제공처<br/>인증 서버(OIDC)<br/>브라우저 푸시 서버"]
```

- `main` 에 머지하면 GitHub Actions 가 바뀐 쪽(화면, API)만 배포합니다. GCP 키를 GitHub 에 두지 않고 Workload Identity 로 인증합니다.
- 서버 한 대 규모에 로드 밸런서와 블루그린이 꼭 필요해서 넣은 것은 아닙니다. 실무에서 흔한 구성을 직접 만들고 운영해 보려고 골랐고, 그 이유와 비용을 [ADR 0037](docs/adr/0037-load-balancer-blue-green.md)에 적었습니다. 이 구성은 2027년 3월까지 운영합니다.
- 인증 서버(`auth.klmin.dev`)는 따로 만든 커머스 사가 프로젝트의 것입니다. 두 서비스를 한 계정으로 씁니다.

## 풀어 본 문제

### 1. 서버가 둘 떠 있어도 알림은 한 번만

배포하는 동안에는 옛 서버와 새 서버가 함께 돌아, 둘이 같은 알림을 찾습니다. 분산 락이나 메시지 큐를 더하지 않고 **읽은 값이 그대로일 때만 바꾸는 조건부 UPDATE** 로 풀었습니다. 먼저 바꾼 쪽만 보냅니다. 늦으면 뜻이 없는 가격 알림은 실패해도 다시 보내지 않고, 일정 알림은 보낸 표시를 되돌려 그날 정오까지 다시 보냅니다. 푸시 서버가 받고도 답을 잃으면 일정 알림이 두 번 갈 수 있지만, 이름표가 같으면 기기에서 하나로 합쳐집니다.

[ADR 0053](docs/adr/0053-push-alerts.md), [ADR 0061](docs/adr/0061-schedule-push.md) · [`store.py`](backend/app/push/store.py), [`schedule.py`](backend/app/push/schedule.py)

### 2. 서버 한 대에서 멈추지 않고 배포하기

새 컨테이너를 쉬는 포트에 띄우고, 로드 밸런서가 정상으로 본 뒤에 옛 쪽을 떼어 처리하던 요청까지 마치게 합니다. 중간에 실패하면 새 쪽만 지우므로 사이트는 그대로입니다. 두 버전이 같은 DB 를 쓰기 때문에 마이그레이션은 바로 앞 버전도 돌 수 있게 만들고, API 는 옛 화면과도 맞춥니다. 배포 스크립트도 CI 에서 시험합니다.

[ADR 0037](docs/adr/0037-load-balancer-blue-green.md) · [`release.sh`](deploy/gcp/release.sh), [`test-release.sh`](deploy/gcp/test-release.sh)

### 3. 믿을 수 없는 외부 데이터

시세 제공처가 주는 "전일 종가"는 경로마다 달랐습니다. 31개 종목을 받아 비교하니 일봉으로 계산한 코스피 등락은 부호까지 뒤집혔고(+1.0% → −1.3%), 일봉과 대조할 수 있는 14개 가운데 3개는 하루 더 앞의 종가가 왔습니다. 그래서 시황판의 등락률은 14개 모두 일봉과 맞은 값으로 바꿨습니다. 제공처는 포트 뒤에 두고 제한 시간, 재시도, 동시 호출 제한을 걸었으며, 같은 요청이 몰리면 한 번만 부르고 결과를 나눕니다.

[ADR 0003](docs/adr/0003-market-data-port.md), [ADR 0012](docs/adr/0012-market-overview-quotes.md) · [`market/`](backend/app/market), [`latest.py`](backend/app/services/latest.py)

### 4. 바로 끊을 수 있는 로그인

로그아웃이 바로 적용되도록 JWT 대신 **DB 세션**을 쓰고, 쿠키에는 무작위 값을, DB 에는 그 해시만 둡니다. 계정 정지처럼 인증 서버가 끊은 로그인은 Back-Channel Logout 으로 받아 세션과 알림 등록을 함께 지웁니다. 이 알림을 놓쳐도 세션은 7일 안에 끝납니다. 인증 서버와 나눠 갖는 비밀값이 없도록 클라이언트 인증은 `private_key_jwt` 로 합니다. 여러 기기에서 동시에 고친 데이터는 버전을 비교하는 낙관적 잠금으로 지킵니다.

[ADR 0038](docs/adr/0038-login-and-user-data.md) · [`user/`](backend/app/user)

### 5. 결과를 좋게 꾸미지 않는 백테스트

전날까지 확정된 봉만으로 가격을 계산하고 다음 날부터 체결합니다. 하루 안에 손절가와 익절가에 모두 닿아 순서를 알 수 없으면 불리한 쪽으로 셉니다. 단순 보유와 견주고, 분할매수가 아니면 아무 날이나 샀을 때와도 견줍니다. 그 결과 눌림목·돌파·과매도 반등 매수가 아무 날이나 사는 것보다 낫다는 근거는 찾지 못했고, 그대로 밝혔습니다.

[ADR 0013](docs/adr/0013-backtest-rules.md), [ADR 0024](docs/adr/0024-trade-formula-backtest.md) · [`analysis/`](backend/app/analysis)

### 넣지 않은 것

- **마이크로서비스:** 앱은 하나로 두고 폴더 경계만 나눴습니다. 부르는 방향은 [구조 테스트](backend/tests/test_architecture.py)가 지킵니다. ([ADR 0002](docs/adr/0002-modular-monolith.md))
- **Redis:** 평소에 도는 앱이 하나라 프로세스 안의 캐시로 충분합니다. 서버를 여러 대로 늘리면 다시 봅니다. ([ADR 0001](docs/adr/0001-stack-nextjs-fastapi-postgres.md), [ADR 0010](docs/adr/0010-analysis-result-storage.md))
- **처음부터 넣는 DB:** 시간을 재 보니 다시 계산해도 충분히 빨라 미뤘고, 로그인한 사용자의 데이터가 생겼을 때 PostgreSQL 을 넣었습니다. ([ADR 0010](docs/adr/0010-analysis-result-storage.md), [ADR 0013](docs/adr/0013-backtest-rules.md), [ADR 0038](docs/adr/0038-login-and-user-data.md))

## 기능

| 영역 | 내용 |
|---|---|
| 차트 | 국내외 종목·지수·환율·원자재 검색, 상장 때부터의 일봉, 1~240분봉, 이동평균·볼린저밴드·RSI·MACD·일목균형표 등 지표 |
| 금액선 | 지지·저항, 피보나치 되돌림, 피벗, 매물대, 분할매수·눌림목·돌파·과매도 반등의 매수가·손절가·목표가. 선마다 계산 근거를 함께 표시 |
| 분석 | 백테스트, 최대 5개 종목 비교, 기간별 수익률과 최대 낙폭, 손절가로 계산하는 살 수량 |
| 시장 | 지수·환율·금리·업종·ETF, 직접 계산한 한국과 미국의 시장 심리, 기준금리 어림 확률, 거래량·거래대금·시가총액 순위 |
| 일정 | 휴장일, 경제 지표, 내 종목의 실적 발표와 배당락일을 모은 달력. 캘린더로 내보내기 |
| 내 종목 | 관심종목, 내 가격선, 보유 종목의 손익과 배당, 메모. 로그인하면 기기끼리 이어짐 |
| 알림 | 내 가격에 닿거나 실적 발표·배당락일이 다가오면 앱을 꺼도 웹 푸시로 알림(로그인 필요). 국내 종목의 배당락일은 미리 나오지 않는 일이 많아 대부분 빠짐 |
| 그 밖에 | 공시와 뉴스, 게시판, 관리자용 방문 통계, 윈도우 PC 앱 |

매매 주문과 실시간 시세는 없습니다. 분봉은 지연 시세이고, 금액선은 언제나 일봉으로 계산합니다.

로그인은 선택이고 PC 앱에는 없습니다. 하지 않으면 관심종목, 내 가격, 보유 종목, 메모, 판 기록은 브라우저에만 저장하고, 서버에는 시세를 받을 종목 코드를 보냅니다. 로그인하면 서버에도 저장해 다른 기기에서 같은 것을 봅니다([ADR 0038](docs/adr/0038-login-and-user-data.md), [개인정보 처리방침](https://chart.klmin.dev/privacy)). 파일로 내보내고 가져올 수도 있습니다. 공개 서버에서는 어느 화면을 열었는지도 보내며, 관리자를 정해 방문 통계를 켰을 때만 기록합니다([ADR 0045](docs/adr/0045-visit-stats.md)).

## 만든 방법

코드와 문서는 대부분 AI 코딩 도구로 작성했습니다. 무엇을 만들지, 어떤 설계를 받아들일지, 어떤 조건에서 머지할지는 사람이 정했습니다.

- **결정:** 되돌리기 비싼 결정은 [ADR](docs/adr/README.md)을 먼저 쓰고 구현합니다. 좋은 점만이 아니라 나쁜 점과 다시 볼 조건도 적습니다.
- **테스트:** 백엔드 약 2,100개, 프론트엔드 약 800개입니다. 지표와 금액선은 따로 만든 계산과 비교하고, 뒤에 봉을 더 붙여도 앞의 결과가 바뀌지 않는지 봅니다. DB 를 쓰는 테스트는 실제 PostgreSQL 로 돌립니다.
- **머지:** PR 마다 린트, 타입 검사, 테스트, 보안 검사(CodeQL)와 AI 리뷰를 거칩니다.

## 구조

```
frontend/   Next.js(정적 내보내기). 화면과 차트 그리기만 맡는다
backend/    FastAPI
  app/market/     시세·검색 제공처. 외부 시세 호출은 여기서만 한다
  app/analysis/   지표와 금액선 계산식. 네트워크를 모르는 순수 함수
  app/services/   시세와 계산을 묶어 API 로 준다
  app/user/       로그인과 사용자별 저장
  app/desktop/    윈도우 PC 앱
  app/push/       앱을 꺼도 오는 가격과 일정 알림
  app/community/  게시판
  app/visit/      방문 통계와 접속 기록. 관리자만 본다
deploy/     공개 서버에 올리는 설정
  gcp/            지금 쓰는 구성(Terraform, 블루그린)
```

금액선과 백테스트는 그 시점에 확정된 봉만 씁니다. 뒤늦게 확정되는 고점·저점은 확정된 날부터 쓰고, 오늘 봉은 장이 끝났어도 다음 날부터 씁니다. 이동평균이나 RSI 같은 지표에는 오늘 봉도 들어갑니다.

- [로드맵](docs/plan/roadmap.md): 단계별 진행과 계산 방법 요약
- [결정 기록(ADR)](docs/adr/README.md): 기술과 계산식을 고른 이유
- [AGENTS.md](AGENTS.md): 검사 명령과 개발 규칙

## 실행하기

Python 3.13, [uv](https://docs.astral.sh/uv/), Node 22, [pnpm](https://pnpm.io/) 이 필요합니다. 터미널 두 개로 켭니다.

```bash
cd backend
uv sync
uv run uvicorn --factory app.main:create_app --reload
```

```bash
cd frontend
pnpm install
pnpm dev
```

http://localhost:3000 을 엽니다. API 문서는 http://localhost:8000/docs 에 있습니다.

키 없이도 켜지고, 자주 찾는 종목은 한글 이름으로 찾을 수 있습니다. 국내 전체 종목을 한글 이름으로 찾으려면 공공데이터포털에서 [금융위원회_KRX상장종목정보](https://www.data.go.kr/data/15094775/openapi.do) 활용신청을 하고, 받은 **일반 인증키(Decoding)** 를 저장소 루트의 `.env` 에 `DATA_GO_KR_SERVICE_KEY` 로 넣은 뒤 백엔드를 다시 켭니다. 국내 순위와 시가총액은 같은 키로 [금융위원회_주식시세정보](https://www.data.go.kr/data/15094808/openapi.do)도 활용신청해야 나옵니다. 전체 항목은 [`.env.example`](.env.example) 에 있습니다.

윈도우에서는 `chartline.exe` 하나로 켤 수도 있습니다. 실행 파일은 따로 배포하지 않습니다. 저장소를 포크해 자기 저장소의 Actions 에서 만들며, 방법은 [윈도우 PC 앱](docs/plan/phase9-desktop.md) 문서에 있습니다. 공개 서버의 구성과 배포 과정은 [배포](docs/deploy.md) 문서에 있습니다.

## 데이터와 출처

- 시세는 [yfinance](https://github.com/ranaroussi/yfinance) 로 Yahoo Finance 에서 받습니다. 비공식 경로라 값이 늦거나 빠질 수 있고, 받은 시세를 다시 배포할 권리는 없습니다. 개인 용도로만 쓰세요.
- 국내 종목 목록은 금융위원회 KRX상장종목정보, 국내 순위와 시가총액은 금융위원회 주식시세정보(공공데이터포털, 공공누리 제1유형)를 씁니다.
- S&P 500 종목 목록은 위키백과의 [List of S&P 500 companies](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies)를 옮긴 [datasets/s-and-p-500-companies](https://github.com/datasets/s-and-p-500-companies)(CC BY-SA 4.0)를 계산할 때만 받아 씁니다.
- 미국 기준금리는 뉴욕 연준, 회의 일정과 보도자료는 연준(federalreserve.gov), GDP·PCE 발표일은 미국 경제분석국(BEA)에서 받습니다. 다음 회의의 확률은 야후의 선물 시세로 직접 계산한 어림값이며 CME FedWatch 가 아닙니다. `FED_OUTLOOK_ENABLED=false` 로 확률만 끌 수 있습니다. The Effective Federal Funds Rate data is subject to the [Terms of Use](https://www.newyorkfed.org/privacy/termsofuse) posted at newyorkfed.org. The New York Fed is not responsible for publication of the Effective Federal Funds Rate data by chartline, does not sanction or endorse any particular republication, and has no liability for your use.
- 미국 경제 지표의 값은 노동통계국(BLS)과 경제분석국(BEA)의 API 로 받고(`BLS_API_KEY`, `BEA_API_KEY`), CPI·PPI·고용의 발표일은 예산관리국(OMB)의 [2027년 발표 일정](https://www.whitehouse.gov/wp-content/uploads/2026/10/FY2027-PFEI.pdf)에서 옮겼습니다. 전년비와 전월비는 직접 계산합니다. BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov. This product uses the Bureau of Economic Analysis (BEA) Data API but is not endorsed or certified by BEA.
- 국내 종목의 공시는 금융감독원 OpenDART, 종목 뉴스는 네이버 뉴스 검색(NAVER API HUB)에서 받습니다(`DART_API_KEY`, `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`). 키가 없으면 그 칸만 빠집니다([ADR 0050](docs/adr/0050-filings-and-news.md)).
- 차트는 [TradingView Lightweight Charts™](https://github.com/tradingview/lightweight-charts) 로 그립니다. Copyright (c) TradingView, Inc. https://www.tradingview.com/
