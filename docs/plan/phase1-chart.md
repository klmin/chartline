# 1~3단계 상세: 종목 검색, 일봉 차트, 기본 지표

로드맵(`roadmap.md`) 1~3단계의 API·계산·테스트 설계. 결정의 이유는 `docs/adr/`.

## 범위
- 종목 검색(이름·코드 자동완성), WTI·금·은 고정 항목
  - 국내외 자주 찾는 종목 약 190개는 한글 이름을 코드에 둔다(`market/popular.py`). 야후 검색이 한글을 받지 않아 인증키 없이는 "삼성전자"도, 키가 있어도 "엔비디아"는 찾을 수 없었다. 국내 전체를 한글로 찾으려면 여전히 `DATA_GO_KR_SERVICE_KEY` 가 필요하다(ADR 0007, 0025)
- 일봉 OHLCV(기간 지정, 수정주가)
- 지표: 이동평균(SMA 5·20·60·120, EMA 선택), 거래량 + 거래량 이평, 볼린저밴드(20, 2), RSI(14), MACD(12, 26, 9), 스토캐스틱(14, 3, 3), ATR(14), 일목균형표(9, 26, 52)
- 화면: 캔들 + MA·BB(메인 창), 거래량 막대 창, RSI 창, MACD 창(MACD·시그널·히스토그램), 스토캐스틱 창(%K·%D), ATR 창. 지표 켜기·끄기, 기간 설정

하지 않음: 매매 주문, 분봉·실시간(나중에).

## 백엔드 구조
```
backend/
  pyproject.toml, uv.lock
  app/
    main.py                 FastAPI 앱, 라우터 등록, lifespan(제공처 클라이언트·캐시)
    core/config.py          pydantic-settings(환경변수만)
    market/
      port.py               Protocol: search_symbols, get_candles
      yfinance_adapter.py   yfinance 어댑터(타임아웃·재시도·동시성 제한)
      fake.py               테스트용 가짜 제공처
      router.py             GET /api/symbols, GET /api/symbols/{code}/chart
      schemas.py            응답 DTO(Pydantic)
    analysis/
      indicators.py         TA-Lib 래퍼: sma, ema, bbands, rsi, macd, stochastic, atr, ichimoku, volume_ma (Series → Series)
    services/chart.py       캔들 조회 + 워밍업 + 지표 계산 + 기간 자르기
  tests/
    analysis/test_indicators.py   골든 테스트
    api/test_chart.py             Fake 제공처로 API 테스트
```

## API
```
GET /api/symbols?q=삼성&limit=20
→ [{ "code": "005930.KS", "name": "삼성전자", "market": "KOSPI", "kind": "stock" }]

GET /api/symbols/005930.KS/chart?from=2025-01-01&to=2026-12-15&interval=1d
    &ma=5,20,60,120&ema=12,26&bb=20,2&rsi=14&macd=12,26,9&volume_ma=20&stoch=14,3,3&atr=14
→ {
    "symbol": { "code": "005930.KS", "name": "삼성전자", "market": "KOSPI", "kind": "stock" },
    "interval": "1d",
    "adjusted": true,
    "source": "yfinance",
    "candles": [{ "t": "2025-01-02", "o": 0, "h": 0, "l": 0, "c": 0, "v": 0 }],
    "indicators": {
      "ma":        { "5": [null, …], "20": […] },
      "ema":       { "12": […], "26": […] },
      "bb":        { "period": 20, "k": 2, "upper": […], "middle": […], "lower": […] },
      "volume_ma": { "20": […] },
      "rsi":       { "period": 14, "values": [null, …] },
      "macd":      { "fast": 12, "slow": 26, "signal": 9, "macd": […], "signal_line": […], "histogram": […] },
      "stoch":     { "period": 14, "smooth": 3, "signal": 3, "k": […], "d": […] },
      "atr":       { "period": 14, "values": [null, …] }
    }
  }
```

- `interval` 은 `1d`·`1w`·`1mo`·`1y`. 주봉·월봉·연봉은 일봉을 묶어 만들고 날짜는 마지막 거래일이다(phase11 11-8)
- 지표 배열은 `candles` 와 **같은 길이·같은 인덱스**. 값이 없는 앞부분은 `null`(NaN 을 JSON 에 넣지 않는다)
- 파라미터 상한: 차트 기간은 1970-01-01 부터 제한 없음(백테스트는 최대 10년), MA 개수 최대 6·기간 2~250(EMA·RSI·MACD·ATR 은 2~100: 워밍업이 기간의 7~14배라서), 형식이 틀린 코드·파라미터는 422, 제공처에 없는 코드는 404
- 일봉 날짜는 거래소 현지 날짜(`YYYY-MM-DD`)
- WTI·금·은은 `kind: "future"`(`CL=F`, `GC=F`, `SI=F`)

## 지표 — 틀리기 쉬운 곳
| 항목 | 정의 | 함정 |
|---|---|---|
| SMA(n) | n 일 종가 평균 | 앞 n-1 개는 null |
| EMA(n) | α = 2/(n+1) | TA-Lib 은 첫 n 개 SMA 로 시드한다. pandas `ewm` 과 앞부분 값이 다르다 — TA-Lib 으로 통일(ADR 0004) |
| RSI(14) | Wilder 평활 | 단순평균 RSI 와 값이 다르다. 하락만 0 이면 100. 상승·하락이 모두 0(완전 횡보)이면 도구마다 다르다(설치한 TA-Lib 0.8.4 는 50, TradingView 는 100 — ADR 0008) → 응답은 `null` 로 두고 골든 테스트에서 별도 사례로 고정 |
| MACD | EMA12 − EMA26, 시그널 = MACD 의 EMA9 | 안정되려면 수십~백여 봉 필요 |
| 스토캐스틱(14, 3, 3) | Slow. %K = 100·(종가 − 14일 최저)/(14일 최고 − 14일 최저)의 SMA 3, %D = %K 의 SMA 3 | Fast(평활 없음)와 다르다. TA-Lib 은 %K 도 %D 가 나오는 18번째 봉부터 준다. 14일 최고와 최저가 같으면(거래정지) 0/0 인데 TA-Lib 은 0 을 준다 → 그 봉이 평균에 드는 %K·%D 를 모두 `null` 로 둔다 |
| ATR(14) | TR = max(고−저, \|고−전일 종가\|, \|저−전일 종가\|)의 Wilder 평균 | 첫 봉은 전일 종가가 없어 15번째 봉부터 값이 나온다. 단위가 가격이라 종목끼리 견주지 않는다. 수정주가로 계산한다. 금액선의 ATR 은 장중인 오늘 봉을 빼고 늘 일봉으로 계산해 이 값과 다를 수 있다 |
| 일목균형표(9, 26, 52) | n봉 최고가와 최저가의 가운데. 전환선 9, 기준선 26, 선행스팬 1 = 둘의 평균, 선행스팬 2 = 52. 선행스팬은 25봉 앞, 후행스팬(종가)은 25봉 뒤에 그린다(ADR 0030) | 첫 구름은 77번째 봉부터다. 마지막 봉 뒤의 25개는 `ahead_a`·`ahead_b` 로 따로 준다. 후행스팬은 뒤에 나온 종가라 API 가 주지 않고 화면이 캔들로 그린다 |
| VWAP(분봉만, ADR 0056) | 장이 열린 때부터 (고 + 저 + 종)/3 을 거래량으로 가중해 누적한 평균가. 다음 장에서 새로 시작한다 | 30분봉까지만 낸다. 묶기 전의 봉으로 쌓는다. 환율·코인처럼 분봉 거래량이 없으면 `null` 이다. 장이 열린 때의 봉이 없는 첫날과 장 첫 봉의 거래량이 0 으로 온 날은 비운다(저녁에 여는 선물은 빼고) |
| 볼린저밴드 | SMA ± k·표준편차 | 모표준편차(ddof=0)인지 표본(ddof=1)인지 — TA-Lib 은 모표준편차 |
| 워밍업 | 요청 `from` 이전 봉을 더 가져와 계산 후 자른다 | EMA·Wilder 평활은 시작점 영향이 지수적으로만 줄어든다(EMA26 은 (25/27)^n, RSI14 는 (13/14)^n). 필요 봉 = max(SMA·BB 기간, 스토캐스틱은 창을 이어 쓴 합(기간 + 평활 + %D − 2), 일목균형표는 선행스팬 2 + 기준선 − 1, 지수 평활은 시작점 영향이 1e-6 아래가 되는 봉 수(EMA ≈ 7·(n+1), Wilder(RSI·ATR) ≈ 14·n), **250**). 달력일은 1.6배 + 10일로 넉넉히 환산한다. 안 하면 앞부분 지표가 비거나 기준 도구와 어긋난다 |
| 수정주가 | 분할·배당 반영 가격 | 원주가로 계산하면 분할일에 지표가 튄다. `Adj Close / Close` 비율로 직접 조정한다. `auto_adjust` 를 켜면 제공처 오차(약 1e-6)가 봉마다 다르게 들어가 같은 가격이 달라진다 |
| 휴장일 | 봉은 거래일만 | 달력일로 자르면 개수가 틀린다 |

**골든 테스트**: 손으로 계산 가능한 작은 시계열(상승만, 하락만, 횡보)과, 기준 도구(TradingView 또는 증권사 HTS)에서 뽑은 실제 종목 구간 값을 소수점 2자리까지 비교한다. 기준 값은 `tests/fixtures/` 에 CSV 로 두고 출처·날짜를 적는다. 기준 도구는 상장 이후 전체 이력으로 계산하므로, 비교는 워밍업(250봉) 이후 구간만 한다.

## 캐시
- 키: `candles:{source}:{code}:{interval}:{adjusted}` + 날짜 구간. 지난 날짜 일봉은 길게(하루), 오늘 봉은 짧게(장중 1분). 서버 날짜와 거래소 날짜가 하루 어긋날 수 있어 어제로 끝나는 구간도 짧게 둔다
- 제공처 호출은 전용 스레드 풀로 동시 수 제한, 429·5xx 는 지수 백오프. 빈 결과는 캐시하지 않는다(yfinance 가 빈 기간과 오류 응답을 구별하지 못한다). 장애 때 만료된 캐시라도 돌려주기(stale-on-error)·같은 키 동시 요청 합치기는 나중에(제공처가 늘어날 때)
- 처음에는 메모리 TTL 캐시. 분석 결과 저장(ADR 0005)은 4단계는 메모리 캐시, PostgreSQL 은 다시 계산할 수 없는 데이터가 생길 때(ADR 0010, 0013). 관심종목은 로그인 전까지 브라우저에 둔다(ADR 0018)

## 프론트
- Next.js(App Router 또는 Pages Router — 0단계에서 정하고 Electron·정적 내보내기 제약을 ADR 로), TypeScript strict
- lightweight-charts: 메인 창(캔들, MA·BB 선), 거래량 히스토그램·RSI·MACD·스토캐스틱·ATR 은 별도 창(시간축 동기화)
- API 타입: 백엔드 `/openapi.json` → `openapi-typescript` 로 생성, 생성 파일은 손으로 고치지 않는다. CI 에서 재생성 결과와 비교
- 데이터 패칭: TanStack Query

## 단계별 끝
| 단계 | 끝 |
|---|---|
| 1 | `/api/symbols` + 검색 화면, Fake 제공처 API 테스트 |
| 2 | `/api/symbols/{code}/chart` 캔들만 + 차트 화면, WTI·금·은 |
| 3 | 지표 6종(SMA, EMA, BB, 거래량 이평, RSI, MACD) 골든 테스트 통과, 화면에서 켜고 끄기 |
