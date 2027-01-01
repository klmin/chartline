# chartline

[![CI](https://github.com/klmin/chartline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/klmin/chartline/actions/workflows/ci.yml?query=branch%3Amain)

종목별 **금액선**(지지선, 저항선, 매수 가격 등)을 계산해 차트에 그려 주는 증권 분석 웹앱입니다. 선마다 어떤 식과 기간, 값으로 계산했는지 함께 보여 줍니다.

> 금액선은 정해진 규칙으로 계산한 참고값이며 투자 권유가 아닙니다. 과거 시세로 재 보았지만 눌림목·돌파·과매도 반등 매수가 아무 날이나 사는 것보다, 피벗과 매물대가 근처의 다른 가격보다 낫다는 근거는 찾지 못했습니다.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/chart-dark.png">
  <img alt="예시 종목의 일봉 차트 위에 지지·저항선, 매물대, 분할매수 가격이 표시된 화면" src="docs/images/chart-light.png">
</picture>

*화면의 시세는 만들어 낸 값입니다.*

## 할 수 있는 것

| 기능 | 내용 |
|---|---|
| 종목 검색 | 국내(KOSPI·KOSDAQ)와 해외 종목, 지수, 주요 환율, WTI·금·은 |
| 일봉 차트 | 상장 때부터 전체 기간, 수정주가 |
| 분봉 | 1·3·5·10·30·60·120·240분. 지표도 그 봉으로 계산. 당일 평균가(VWAP)와 전일 종가선 |
| 지표 꾸미기 | 켠 지표의 기간과 색을 바꾼다 |
| 지표 | 이동평균, 지수이평, 볼린저밴드, 거래량 이평, RSI, MACD, 스토캐스틱, ATR, 일목균형표 |
| 가격대 | 지지·저항, 피보나치 되돌림, 피벗(주·월), 매물대 |
| 매매 방식 | 분할매수, 눌림목, 돌파, 과매도 반등의 매수가·손절가·목표가 |
| 종목 비교 | 최대 5개 종목의 수익률·최대 낙폭과 서로 같이 움직인 정도 |
| 수익률 | 1개월부터 10년까지 기간별 수익률과 최대 낙폭, 연도별·월별 수익률과 달마다의 평균 |
| 백테스트 | 고른 매매 방식을 과거 시세로 계산해 단순 보유와 비교. 분할매수가 아니면 아무 날이나 샀을 때와도 비교 |
| 살 수량 | 잃어도 되는 금액과 손절가로 몇 주를 살지 계산 |
| 배당·실적 발표일 | 연도별 배당과 배당수익률, 지난 실적 발표일과 다음 발표일 |
| 시황판 | 주요 지수·환율·금리·원자재·코인의 등락, 미국과 한국의 시장 심리 점수, 미국 기준금리와 다음 회의의 어림 확률, 미국 업종지수의 등락, 업종·테마·채권·국내 등 대표 ETF 의 흐름, 배수별 레버리지·인버스 ETF, S&P 500 가운데 오르는 종목의 비율, 미국 경제 지표의 발표 일정과 최근 값 |
| 순위 | 국내와 미국의 거래량·거래대금·시가총액 상위 100개 |
| 종목 정보 | 시가총액과 순위, PER·PBR(미국), 상장주식수, 공시와 뉴스 링크 |
| 관심종목 | 국내·미국·코인으로 나눠 보기, 종목 메모, 실적 발표 일정 |
| 내 가격선 | 산 가격·목표가를 직접 적어 차트에 긋고, 그 가격에 닿으면 알린다 |
| 보유 종목 | 평가금액과 손익, 원화로 합친 금액과 비중, 1년 배당, 해마다의 판 기록과 손익 |

관심종목, 내 가격, 보유 종목, 메모, 판 기록은 브라우저에만 저장하고, 서버에는 시세를 받을 종목 코드를 보냅니다. 로그인하면 서버에도 저장해 다른 기기에서 같은 것을 봅니다. 로그인은 선택이고 PC 앱에는 없습니다([ADR 0038](docs/adr/0038-login-and-user-data.md)). 공개 서버에서는 어느 화면을 열었는지도 보내고, 관리자를 정해 방문 통계를 켰을 때만 기록합니다([ADR 0045](docs/adr/0045-visit-stats.md)). 파일로 내보내고 가져올 수도 있습니다.

매매 주문과 실시간 시세는 없습니다. 분봉(1~240분)은 지연 시세이고, 지표는 고른 봉으로, 금액선은 언제나 일봉으로 계산합니다.

## 설계에서 중요하게 본 것

- **검증한 만큼만 말한다.** 백테스트는 전날까지 확정된 봉만 쓰고, 순서를 알 수 없는 날은 불리한 쪽으로 셉니다. "아무 날이나 샀다면"과도 비교합니다. ([ADR 0013](docs/adr/0013-backtest-rules.md), [ADR 0024](docs/adr/0024-trade-formula-backtest.md))
- **외부 데이터를 그대로 믿지 않는다.** 제공처를 어댑터 뒤에 두고 제한 시간·재시도·동시 호출 제한을 겁니다. 어떤 값을 쓸지는 실제로 받아 비교해서 정했습니다. ([ADR 0003](docs/adr/0003-market-data-port.md), [ADR 0012](docs/adr/0012-market-overview-quotes.md))
- **필요해질 때까지 넣지 않는다.** 계산 시간을 재 보고 데이터베이스를 미뤘다가, 사용자별 저장이 필요해졌을 때 넣었습니다. ([ADR 0013](docs/adr/0013-backtest-rules.md), [ADR 0038](docs/adr/0038-login-and-user-data.md))

## 만든 방법

코드와 문서는 대부분 AI 코딩 도구로 작성했습니다. 무엇을 만들지, 어떤 설계를 받아들일지, 어떤 조건에서 머지할지는 사람이 정했습니다.

- **결정**: 되돌리기 비싼 결정은 [ADR](docs/adr/README.md)을 먼저 쓰고, 승인한 뒤 구현합니다.
- **검사**: 자동 테스트가 1,400개 넘게 있습니다. 지표와 금액선은 따로 만든 검증용 계산과 비교하고, 뒤에 봉을 더 붙여도 앞의 결과가 바뀌지 않는지 봅니다.
- **머지**: PR마다 린트, 타입 검사, 테스트, 보안 검사(CodeQL)와 AI 리뷰를 거칩니다.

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

## 구조

```
frontend/   Next.js(정적 내보내기). 화면과 차트 그리기만 맡는다
backend/    FastAPI
  app/market/     시세·검색 제공처. 외부 호출은 여기서만 한다
  app/analysis/   지표와 금액선 계산식. 네트워크를 모르는 순수 함수
  app/services/   시세와 계산을 묶어 API 로 준다
  app/user/       로그인과 사용자별 저장
  app/desktop/    윈도우 PC 앱
  app/visit/      방문 통계와 접속 기록. 관리자만 본다
deploy/     공개 서버에 올리는 설정
  gcp/            지금 쓰는 구성(Terraform, 블루그린)
```

금액선과 백테스트는 그 시점에 확정된 봉만 씁니다. 뒤늦게 확정되는 고점·저점은 확정된 날부터 쓰고, 오늘 봉은 장이 끝났어도 다음 날부터 씁니다. 이동평균이나 RSI 같은 지표에는 오늘 봉도 들어갑니다.

- [로드맵](docs/plan/roadmap.md): 단계별 진행과 계산 방법 요약
- [결정 기록(ADR)](docs/adr/README.md): 기술과 계산식을 고른 이유
- [AGENTS.md](AGENTS.md): 검사 명령과 개발 규칙

## 데이터와 출처

- 시세는 [yfinance](https://github.com/ranaroussi/yfinance) 로 Yahoo Finance 에서 받습니다. 비공식 경로라 값이 늦거나 빠질 수 있고, 받은 시세를 다시 배포할 권리는 없습니다. 개인 용도로만 쓰세요.
- 국내 종목 목록은 금융위원회 KRX상장종목정보, 국내 순위와 시가총액은 금융위원회 주식시세정보(공공데이터포털, 공공누리 제1유형)를 씁니다.
- S&P 500 종목 목록은 위키백과의 [List of S&P 500 companies](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies)를 옮긴 [datasets/s-and-p-500-companies](https://github.com/datasets/s-and-p-500-companies)(CC BY-SA 4.0)를 계산할 때만 받아 씁니다.
- 미국 기준금리는 뉴욕 연준, 회의 일정과 보도자료는 연준(federalreserve.gov), GDP·PCE 발표일은 미국 경제분석국(BEA)에서 받습니다. 다음 회의의 확률은 야후의 선물 시세로 직접 계산한 어림값이며 CME FedWatch 가 아닙니다. `FED_OUTLOOK_ENABLED=false` 로 확률만 끌 수 있습니다. The Effective Federal Funds Rate data is subject to the [Terms of Use](https://www.newyorkfed.org/privacy/termsofuse) posted at newyorkfed.org. The New York Fed is not responsible for publication of the Effective Federal Funds Rate data by chartline, does not sanction or endorse any particular republication, and has no liability for your use.
- 미국 경제 지표의 값은 노동통계국(BLS)과 경제분석국(BEA)의 API 로 받고(`BLS_API_KEY`, `BEA_API_KEY`), CPI·PPI·고용의 발표일은 예산관리국(OMB)의 [2027년 발표 일정](https://www.whitehouse.gov/wp-content/uploads/2026/10/FY2027-PFEI.pdf)에서 옮겼습니다. 전년비와 전월비는 직접 계산합니다. BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov. This product uses the Bureau of Economic Analysis (BEA) Data API but is not endorsed or certified by BEA.
- 국내 종목의 공시는 금융감독원 OpenDART, 종목 뉴스는 네이버 뉴스 검색(NAVER API HUB)에서 받습니다(`DART_API_KEY`, `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`). 키가 없으면 그 칸만 빠집니다([ADR 0050](docs/adr/0050-filings-and-news.md)).
- 차트는 [TradingView Lightweight Charts™](https://github.com/tradingview/lightweight-charts) 로 그립니다. Copyright (c) TradingView, Inc. https://www.tradingview.com/
