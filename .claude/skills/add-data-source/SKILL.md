---
name: add-data-source
description: 시세·종목 검색·현재값 제공처(한국투자증권 등)를 새로 붙이거나 기존 제공처 어댑터를 고칠 때 사용.
---

# 시세 제공처 추가

외부 호출은 `backend/app/market/` 어댑터에서만 한다(ADR 0003). 나머지 코드는 `port.py` 만 안다.

## 0. ADR 과 사용 조건
- 무엇을 어느 제공처에서 받을지, 기존 제공처와의 관계(대체·우선순위·함께 사용)를 ADR 로 쓰고 사용자 확인을 받는다.
- 확인할 것: 이용 약관(공개·재배포), 호출 한도, 지연, 수정주가 여부, 종목 코드 체계, 거래일·시간대.

## 1. 포트 고르기 — `market/port.py`
| 포트 | 실패할 때 | 본보기 |
|---|---|---|
| `CandleSource` 일봉 | 종목 없음 `CandlesNotFoundError`, 기간에 봉 없음 빈 결과, 장애 `ProviderError` | `yfinance_candles.py` |
| `QuoteSource` 현재값 | 못 받은 종목은 결과에서 뺀다, 장애 `ProviderError` | `yahoo_quotes.py` |
| `SymbolSource` 검색 | 예외 대신 빈 목록 | `yahoo_search.py`, `krx_listing.py` |

`name` 은 캐시 키와 화면의 "출처"에 쓰인다. 제공처마다 다르게 짓는다.

## 2. 호출
- HTTP 는 `ResilientHttp`, 동기 라이브러리는 `ThreadedCaller`. 야후 주소는 일반 HTTP 로 부르면 자주 429 라 `yahoo_session.py` 로 부른다(본보기 `yahoo_search.py`). 타임아웃·재시도·동시 호출 제한이 들어 있다. 직접 만들지 않는다.
- 헤더 인증은 `get_json(headers=…)`, 토큰 발급은 `post_json`, 초당 한도는 `RateLimiter` 를 쓴다(본보기 `kis.py`). "없는 종목" 판정은 `ProviderError` 의 `status`·`code` 로 한다. `code` 는 `error_code_fields` 로 정한 본문 필드에서만 꺼낸다. 토큰 발급처럼 다시 부르면 안 되는 호출은 `RetryPolicy(attempts=1)` 로 만든 `ResilientHttp` 를 따로 쓴다. 만료 전에 거절된 토큰을 다시 받는 것은 아직 없다.
- 다시 해도 같은 오류(429 를 뺀 4xx, 없는 종목)는 재시도하지 않는다. 일시적인 인증 실패로 401 이 오는 제공처는 예외다(`yfinance_candles.classify`). "없는 종목"과 "장애"를 구별하지 못하면 장애로 본다.
- 키는 `core/config.py` 에 `SecretStr | None` 으로 받고 `.env.example` 에 빈 항목과 설명을 더한다. `.env` 는 열지 않는다. 키가 없어도 앱은 뜬다. 그때 기본 제공처로 받을지 끌지는 ADR 에 정한다. `.env.example` 을 그대로 복사하면 키가 `None` 이 아니라 빈 문자열이므로 둘 다 '없음'으로 본다.
- 로그·예외·응답에 URL 쿼리, 헤더, 응답 본문을 넣지 않는다. 키가 섞일 수 있다.

## 3. 변환
- 종목 코드는 앱 안에서 yfinance 표기(`005930.KS`, `CL=F`)다. 제공처 표기로는 어댑터 안에서만 바꾼다. 새 시장이면 `calendar.py` 의 시간대와 `services/params.py` 의 `CODE_PATTERN` 도 본다.
- 일봉: 거래소 현지 날짜, 날짜 오름차순, 같은 날짜는 하나, **수정주가**(분할·배당 반영).
- 수정 비율을 직접 곱하면 `yfinance_candles.adjust` 의 순서를 따른다: 배당락 사이의 비율을 하나로 맞추고(봉마다 흔들리면 같은 가격이 갈린다), float32 로 줄인다(평균과 비교할 때 동점을 지킨다). 뒤 단계는 원주가도 유효 자릿수가 24비트 이하일 때만 맞으니(Yahoo 는 float32) 새 제공처의 원주가를 확인한다. 거래량에 분할이 반영됐는지도 확인한다.
- 값이 빠졌거나 NaN·Infinity 이거나 시가·고가·저가·종가가 모두 0 인 봉은 `candles` 에서 빼고 지난 평일이면 `missing` 에 넣는다. 거래량만 없으면 `null`.
- 같은 과거 봉을 두 번 받아 값이 정확히 같은지 확인한다. 1e-6 만 달라도 백테스트 결과가 바뀐다.

## 4. 연결 — `app/services/*/assembly.py`
- 그 기능의 `assembly.py` 에서 만들고, 스레드 풀이나 백그라운드 작업이 있으면 `app.closing(...)` 으로 감싸 닫는다. 켜고 끄는 순서는 `app/assembly.py` 에 있다.
- 검색은 `services/chart/assembly.py` 의 `build_symbol_search` 의 목록에 넣는다. 앞에 있을수록 우선한다.
- 일봉 제공처를 설정으로 고르려면 `core/config.py` 의 `market_data_provider` 에 값을 더하고(`Literal` 이라 없는 값이면 앱이 뜨지 않는다) `.env.example` 의 목록도 고친다. `services/chart/assembly.py` 가 이 값을 쓰는지 먼저 확인한다(2026-12 기준 쓰지 않는다).
- **일부 시장만 다루는 제공처**로 `YFinanceCandles` 를 통째로 바꾸면 나머지 종목·지수·선물·환율이 404 가 된다. 종목마다 제공처를 고르고, 출처 표시와 캐시 키(`services/chart/chart.py`, `services/chart/backtest.py`)도 그 종목의 제공처 이름을 쓴다.
- 새 서비스는 `app.provide(이름, 만드는 함수)` 로 둔다. API 테스트는 `app.state` 에 가짜를 미리 넣어 만드는 함수를 건너뛴다. 그 함수 밖에서 토큰 발급이나 목록 받기를 하면 테스트와 CI 가 외부를 부른다.
- 같은 이유로 만드는 함수는 테스트되지 않는다. 제공처를 고르는 코드는 `build_symbol_search` 처럼 함수로 빼서 따로 시험한다.

## 5. 테스트 — `backend/tests/market/`
- 네트워크 없이: HTTP 는 `fakes.http_with`(가짜 응답), 동기 라이브러리는 `fetch` 를 주입하고 재시도는 `NO_WAIT`.
- 사례: 정상 변환, 빈 값과 `missing`, 빈 결과, 없는 종목, 재시도 뒤 성공, 재시도 뒤 실패, 깨진 응답, 키가 로그·예외에 없음, 키 없음, 설정에 따른 선택(`Settings(_env_file=None, ...)`), 다루지 않는 종목.
- 실제 응답을 `fixtures/` 에 둘 때는 키와 개인정보를 지우고 필요한 만큼만 남긴다.
- 실제 호출은 `@pytest.mark.live` 하나로. 기본 실행과 CI 에서는 돌지 않는다.

## 끝내기
- 백엔드 검사를 모두 돌린다(`AGENTS.md` "명령어"). 응답 모양이 바뀌었으면 `pnpm api:generate`.
- 실제 종목으로 기존 제공처와 날짜·종가·거래량을 견줘 본다. 호출은 적게 한다.
- 클라우드 환경 `chartline` 의 허용 호스트에 새 호스트를 더해야 한다(`docs/todo/harness.md` H9). 사용자에게 알린다.
- PR 은 `steward` 스킬을 따른다.
