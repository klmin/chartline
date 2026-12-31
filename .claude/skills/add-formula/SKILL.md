---
name: add-formula
description: 금액선 계산식(지지·저항, 매수가, 목표가처럼 가격에 긋는 수평선)을 추가하거나 기존 계산식을 바꿀 때 사용. 봉마다 값이 있는 지표는 add-indicator 를 쓴다.
---

# 금액선 계산식 추가

`formulas/split_buy.py`(ADR 0011)와 `formulas/support_resistance.py`(ADR 0009)가 본보기다. 피벗·ATR 을 쓰지 않는 짧은 식은 `formulas/fibonacci.py`(ADR 0015)를 본다. 매수가 하나에 손절가·목표가를 붙이는 매매 방식은 `formulas/pullback.py`(ADR 0021)를 본다.

## 0. ADR 먼저
ADR(`docs/adr/README.md` 목록에도 추가)에 아래를 정하고 **사용자 확인을 받은 뒤** 구현한다. 기존 계산식의 규칙을 바꿀 때도 새 ADR 이다.
- 규칙, 값을 내지 않는 조건, 기본 파라미터와 그 근거
- 기준 봉(마지막 봉)을 계산 창에 넣는지. 넣으면 종가가 늘 최고·최저 사이라 돌파를 볼 수 없다
- `valid_from`(필수값)의 뜻. 피벗에서 온 선이 아니면 언제부터 유효한 선인지 정한다

## 1. 계산 — `backend/app/analysis/formulas/<이름>.py`
- `Formula(name, version, title, params, compute, history_bars)` 를 만들어 `formulas/__init__.py` 의 `_REGISTRY` 에 넣는다. `/api/formulas` 에는 저절로 나온다.
- 순수 함수: `(Ohlcv, Params) -> list[PriceLine]`. 지표는 `app.analysis.indicators` 것만 쓴다.
- **미래 데이터 금지(P0).** 받은 봉의 마지막 시점에 알 수 있던 것만 쓴다. 뒤 봉이 나와야 정해지는 고점·저점(피벗)은 `pivots.confirmed_pivots` 로 확정된 것만 쓴다. 최근 N 봉의 최고·최저가처럼 마지막 봉에서 이미 정해진 값은 그대로 써도 된다. 장중인 오늘 봉은 서비스가 빼고 넘긴다.
- `on_complete_bars` 로 감싼다. 고가·저가·종가가 빠진 봉을 빼고 계산한 뒤 봉 번호를 되돌려 준다. **거래량만 빠진 봉은 남는다(NaN)** — 거래량을 쓰는 식은 그 처리를 정하고 테스트한다.
- `ParamSpec` 마다 최솟값·최댓값을 둔다. 계산량과 받을 봉 수의 상한이 된다. `PriceLine` 에 봉 번호가 든 필드를 더하면 `on_complete_bars` 도 그 번호를 되돌리게 고친다(`swing`·`pivot`·`profile` 처럼). 주·월 경계가 필요하면 `Ohlcv.dates` 를 쓴다(ADR 0016, 테스트 입력에도 날짜를 넣는다).
- 파라미터 이름은 소문자와 `_` 만 쓴다(`n1` 은 API 에서 늘 422). 설명은 화면의 설정 칸 이름으로 그대로 보인다. 소수 파라미터의 최솟값·기본값은 0.01 단위로 둔다(화면이 0.01 단위로 받는다).
- `history_bars` 는 창과 지표 워밍업을 더한 봉 수다. 모자라면 선이 비거나 전체 이력으로 계산한 값과 달라진다. 화면 기간을 바꿔 봐도 같은 봉으로 계산하므로 드러나지 않는다 → 2절의 테스트로 잡는다.
- 매수·손절·목표를 내는 식은 `trade.trade_lines` 와 `TRADE_PARAMS` 를 쓰고, 매수가의 근거는 `Entry` 로 낸다(새 근거는 `EntryBasis` 와 화면의 `ENTRY_BASIS` 에 더한다).
- 이동평균끼리나 종가와 견줄 때는 여유를 둔다. 거래정지로 값이 멈추면 TA-Lib 의 부동소수 오차가 추세로 보인다(ADR 0021 1항).
- 값을 낼 수 없으면(봉 부족, ATR 0, 0 이하 가격) 예외 대신 빈 목록이거나 그 선만 뺀다.
- 평균처럼 계산한 값을 원래 가격과 비교할 때는 같은 값이 부동소수 오차로 갈리지 않는지 본다.
- 새 종류의 선이면 `contract.py` 의 `Kind` 를 더한다. 새 종류이거나 `touches`·`valid_from` 의 뜻이 기존과 다르면 `PriceLine` 주석과 `services/chart/schemas.py` 의 `PriceLineOut` 설명도 고친다.
- 이미 있는 계산식의 결과가 바뀌면 `version` 을 올린다. 캐시 키에 들어간다. 피벗·묶기처럼 함께 쓰는 코드를 바꾸면 그것을 쓰는 계산식(`support_resistance`, `split_buy`)을 모두 올린다.

## 2. 테스트 — `backend/tests/analysis/test_<이름>.py`
- 손계산 사례(과정을 주석으로)
- `reference.py` 의 독립 구현과 랜덤워크 비교. numpy·TA-Lib 과 구현 코드를 부르지 않는다
- `test_no_lookahead`: `walk.upto(t)` 로 계산한 결과가 t 까지만 아는 독립 구현과 같은지 여러 t 에서 본다. 결과가 드물게 바뀌는 식이면 t 를 많이 잡는다
- `history_bars`: 마지막 `history_bars` 봉만 준 결과와 훨씬 긴 이력을 준 결과가 같은지(가격은 근사 비교)
- 빠진 봉이 있을 때의 봉 번호, 빈 입력과 전부 빠진 입력, 값을 내지 않는 조건, 레지스트리 등록과 버전(`test_support_resistance.py` 의 `test_registry_lists_support_resistance` 가 전체 목록을 고정한다)

## 3. API
- `backend/app/services/chart/chart_router.py` `get_chart`: `<키>` 와 `<키>_params` 쿼리를 더하고, `sr`·`buy`·`fib` 등이 든 튜플에 한 줄 넣고 docstring 을 고친다(OpenAPI 설명에 나간다). 파싱·캐시·날짜 변환은 이미 공통이다.
- 이어서 `cd frontend && pnpm api:generate`. 하지 않으면 백엔드 `test_committed_openapi_matches_app` 이 실패한다.
- `tests/api/test_chart_api.py`: 켰을 때 응답, 다른 계산식과 함께 켰을 때, 틀린 파라미터 422, `test_list_formulas`.
- `tests/services/chart/test_chart_lines.py`: `test_formulas_together_equal_each_alone` 에 더한다.

## 4. 화면
1. `src/lib/price-lines.ts`: `LineSetKey`, `LINE_SETS`(`key` 는 API 쿼리 이름, `formula` 는 등록 이름, `group` 은 가격대·매매 방식), `DEFAULT_LINE_TOGGLES`(꺼 둔다). 새 종류면 `LINE_KINDS` 의 이름과 색(밝은 화면, 어두운 화면). 색은 종류로 정해지므로 같은 종류를 내는 계산식이 이미 있으면 제목으로 구분되게 한다. **`touches` 가 null 이면 `buy`·`swing`·`pivot`·`profile` 정보가 있는 선과 손절선 말고는 새 종류도 `lineTitle` 에서 "null회"로 나온다**(`SupportResistanceTable` 도 같다. 타입 검사가 잡지 못한다). 매매 방식이면 `TRADE_TITLES` 에 이름을 더한다.
2. `src/app/chart/lines-panel.tsx` `PANELS`: 제목, 선이 없을 때 문구, 늘 보이는 안내(`note`: "참고값"과 잰 결과), 펼쳐 보는 주의할 점(`caution`), 표. 옆 칸 폭(440px)에서 표가 잘리지 않는지 화면으로 본다.
3. `price-lines.test.ts`, `chart-view.test.tsx` 에 켜기·표시·선 없음 사례. `chart-view.test.tsx` 의 가짜 응답(`serve`, `FORMULAS`)도 늘린다.

## 끝내기
- 백엔드·프론트 검사를 모두 돌린다(`AGENTS.md` "명령어").
- 테스트가 정말 잡는지 본다: 복사본에서 `Ohlcv.upto` 가 한 봉을 더 주게 하거나(`end + 2`) 피벗을 한 봉 일찍 확정하게 바꾸면 `test_no_lookahead` 가 실패해야 한다.
- 실제 종목(국내, 미국, 선물)으로 한 번씩 계산해 가격이 말이 되는지 본다.
- 매매 방식(매수가 하나에 손절선·목표선)이면 `Formula.order` 에 매수 방식(`limit` 내려오면, `stop` 넘으면)을 정한다. 그러면 백테스트(ADR 0024)에 저절로 들어간다. `tests/analysis/test_trade_backtest.py` 의 `TRADES` 와 목록 테스트에 더한다. 그 밖의 계산식은 백테스트할 수 없다.
- PR 은 `steward` 스킬을 따른다.
