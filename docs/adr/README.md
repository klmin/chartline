# ADR (Architecture Decision Records)

되돌리기 비싼 결정과 그 이유를 남긴다. 규칙은 `AGENTS.md` 의 "ADR" 절.

| 번호 | 제목 | 상태 |
|---|---|---|
| [0001](0001-stack-nextjs-fastapi-postgres.md) | 프론트 Next.js, 백엔드 FastAPI, DB PostgreSQL | 채택 |
| [0002](0002-modular-monolith.md) | 서비스를 나누지 않고 FastAPI 하나에서 폴더 경계만 | 채택 |
| [0003](0003-market-data-port.md) | 시세 제공처는 포트 뒤에, yfinance 로 시작 | 채택 |
| [0004](0004-indicator-library.md) | 지표는 TA-Lib, 금액선 계산은 pandas·SciPy 로 직접 | 채택 |
| [0005](0005-price-line-formula-contract.md) | 금액선 계산식은 같은 형태의 독립 함수, 확정된 봉만 사용 | 채택 |
| [0006](0006-nextjs-app-router-static-export.md) | Next.js 는 App Router + 정적 내보내기 | 채택 |
| [0007](0007-symbol-search-source.md) | 종목 검색: 국내는 금융위 KRX상장종목정보, 해외는 Yahoo 검색, 선물은 고정 목록 | 채택 |
| [0008](0008-indicator-golden-baseline.md) | 지표 골든 테스트 기준: 손계산 + 독립 구현 교차(기준 도구 CSV 는 나중에) | 채택 |
| [0009](0009-support-resistance-pivots.md) | 지지선·저항선: 오른쪽 확인 봉으로 확정한 고점·저점을 ATR 폭으로 묶는다 | 채택 |
| [0010](0010-analysis-result-storage.md) | 분석 결과는 4단계에서 메모리 캐시로, PostgreSQL 저장은 백테스트(7단계)부터(저장 시점은 0013 이 바꿨다) | 채택 |
| [0011](0011-split-buy-prices.md) | 분할매수 가격: 종가 아래 지지선을 ATR 간격으로 고르고, 없으면 ATR 로 채운다 | 채택 |
| [0012](0012-market-overview-quotes.md) | 시황판의 현재값·등락은 야후가 준 등락률로. 일봉과 전일 종가는 쓰지 않는다 | 채택 |
| [0013](0013-backtest-rules.md) | 백테스트: 전날 확정된 분할매수 가격에 다음 날 지정가로 사고, 불리한 쪽으로 체결한다(0010 의 DB 도입 시점을 바꾼다. 관심종목의 DB 저장 시점은 0018 이 바꿨다) | 채택 |
| [0014](0014-kis-domestic-daily-candles.md) | 국내 종목 일봉은 한국투자증권 API 로 받을 수 있게 하되, 수정주가를 실측해 맞을 때만 켠다 | 채택 |
| [0015](0015-fibonacci-retracement.md) | 피보나치 되돌림: 최근 N 봉의 최고가와 최저가를 잇고, 창이 잘린 구간이면 그렇다고 알린다 | 채택 |
| [0016](0016-pivot-points.md) | 피벗 포인트: 끝난 지난주·지난달의 고가·저가·종가로 계산하고, 계산식 입력에 날짜를 더한다 | 채택 |
| [0017](0017-volume-profile.md) | 매물대: 일봉 거래량을 그날의 고가와 저가 사이에 고르게 나눠, 거래가 가장 많았던 가격과 70% 구간을 낸다 | 채택 |
| [0018](0018-watchlist.md) | 관심종목은 브라우저에 저장하고, 시세는 시황판과 같은 경로로 한꺼번에 받는다(0013 의 DB 도입 시점을 바꾼다) | 채택 |
| [0019](0019-volume-profile-bars.md) | 매물대 가로 막대: 계산해 둔 50칸 거래량을 매물대 선의 근거에 함께 싣고, 가격 차트 오른쪽 끝에 봉 뒤로 그린다 | 채택 |
| [0020](0020-desktop-app-pywebview.md) | PC 앱은 pywebview 창과 FastAPI 를 한 프로그램으로 묶는다 | 채택 |
| [0021](0021-pullback-buy.md) | 눌림목 매수: 상승 추세에서 종가 아래 가장 가까운 이동평균, ATR 손절, 손절 폭의 2배 목표 | 채택 |
| [0022](0022-breakout-buy.md) | 돌파 매수: 최근 20일 최고가를 매수가로, 손절·목표는 눌림목과 같게 | 채택 |
| [0023](0023-oversold-rebound.md) | 과매도 반등 매수: RSI 가 30 을 다시 넘는 가격을 매수가로, 손절·목표는 눌림목과 같게 | 채택 |
| [0024](0024-trade-formula-backtest.md) | 매매 방식 백테스트: 눌림목·돌파·과매도 반등을 자기 손절·목표로 사고팔고, 아무 날이나 샀을 때와 견준다(0013 을 넓힌다) | 채택 |
| [0025](0025-popular-symbol-names.md) | 자주 찾는 종목의 한글 이름은 코드에 둔다(0007 의 일부를 바꾼다) | 채택 |
| [0026](0026-unknown-change-after-open.md) | 장 시작 뒤 새 시세가 없는데 등락이 0 이면 모르는 것으로 본다(0012 에 예외를 둔다) | 채택 |
| [0027](0027-overview-batches-and-crypto.md) | 시황을 나눠 받고, 코인은 UTC 하루와 수량으로 다룬다(0012 2항을 바꾼다) | 채택 |
| [0028](0028-treasury-yields.md) | 미 국채 2년·20년과 금리 차는 미 재무부가 하루 한 번 내는 값을 쓴다 | 채택 |
| [0029](0029-market-sentiment.md) | 시장 심리는 공개 시세 다섯 값의 1년 백분위 평균으로 직접 계산하고 참고용으로만 보인다 | 채택 |
| [0030](0030-ichimoku.md) | 일목균형표는 9·26·52 로 계산하고 구름을 25봉 앞에 그린다. 후행스팬은 화면에서만 옮긴다 | 채택 |
| [0031](0031-holdings-in-browser.md) | 보유 종목의 손익은 브라우저에서 계산한다 | 채택 |
| [0032](0032-earnings-dates.md) | 실적 발표일은 yfinance 로 받아 차트에 찍고, 다음 발표일은 예상이라고 적는다 | 제안 |
| [0033](0033-price-alerts.md) | 내 가격에 닿으면 화면 안내와 브라우저 알림으로 알린다 | 제안 |

## 템플릿

```markdown
# ADR NNNN. 제목

- 상태: 제안 | 채택 | 대체됨 → NNNN
- 날짜: YYYY-MM-DD

## 배경
무엇을 정해야 했고, 어떤 제약이 있었는지.

## 결정
무엇을 하기로 했는지. 고려한 다른 안과 고르지 않은 이유.

## 결과
- 좋은 점:
- 나쁜 점:
- 다시 볼 조건: 이런 일이 생기면 이 결정을 다시 본다
```
