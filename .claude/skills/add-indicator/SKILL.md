---
name: add-indicator
description: 차트에 표준 지표(CCI, 윌리엄스 %R 등)를 추가하거나 지표 정의를 바꿀 때 사용. 가격에 수평선을 긋는 금액선은 add-formula 를 쓴다.
---

# 지표 추가

이동평균·RSI·MACD·스토캐스틱(고가·저가를 쓰고 창을 이어 쓴다)이 본보기다. 같은 자리에 같은 모양으로 넣는다.

## 0. 정의부터
- `indicators.py` 에 이미 있는지 본다.
- 평활 방식(SMA·EMA·Wilder), 시드, 표준편차 종류, 값이 처음 나오는 봉을 정하고 `docs/plan/phase1-chart.md` "지표" 표에 한 줄 적는다.
- TA-Lib 으로 계산한다(ADR 0004). 도구마다 값이 다른 구간(분모 0 등)은 NaN 으로 둔다(ADR 0008). 그 값이 평활에 섞이는 뒤쪽 봉도 NaN 이어야 한다. TA-Lib 에 없거나 빠진 봉(NaN) 때문에 못 쓰면 ADR 을 먼저 쓴다.
- OBV 같은 누적 지표는 시작일에 따라 값이 달라져 지금의 워밍업 방식으로는 맞출 수 없다. 어디서부터 쌓을지 ADR 로 먼저 정한다. 분봉의 VWAP 은 장이 열린 때부터 쌓고, 파라미터가 없어 쿼리 없이 `/minutes` 가 늘 준다(ADR 0056, `INDICATORS` 의 `minuteOnly`).

## 1. 계산 — `backend/app/analysis/indicators.py`
- 순수 함수. 입력과 같은 길이의 배열을 돌려주고 앞부분(워밍업)은 NaN. 선이 여럿이면 `Bands`·`Macd` 처럼 dataclass 로 묶는다.
- 설치된 TA-Lib 을 한 번 돌려 값이 처음 나오는 봉과 횡보 구간의 값을 확인한다. 선이 여럿이면 가장 늦은 선에 맞춰 모두 늦게 시작한다(MACD). 이것은 TA-Lib 이 한 번에 주는 선들의 규칙이다. 따로 계산하는 선(일목균형표의 전환선·기준선)은 저마다 제 창이 차는 봉부터 준다.
- 다른 봉 자리에 옮겨 그리는 지표(일목균형표, ADR 0030)는 예외다.
  - 앞으로 옮기는 선은 옮긴 자리에 맞추므로 입력보다 옮긴 봉 수만큼 길다. `compute_indicators` 에서 캔들 길이까지는 `cut` 으로 자르고, 마지막 봉 뒤의 값은 따로 준다(`ahead_a`·`ahead_b`). 응답의 나머지 배열은 캔들과 같은 길이다. 옮긴 봉 수도 `lookback`·`warmup_bars` 에 더한다.
  - 뒤로 옮기는 선(후행스팬)은 뒤에 나온 값이라 계산과 API 에 넣지 않는다. 화면이 캔들로 그린다.
- TA-Lib 은 NaN 을 하나 만나면 그 뒤가 모두 NaN 이 된다. 거래량은 빠진 값이 있으니 `volume_ma` 를 참고한다.

## 2. 골든 테스트 — `backend/tests/analysis/test_indicators.py`
- 손계산: 종이로 풀 수 있는 짧은 시계열. 계산 과정을 주석으로 남긴다.
- 교차 비교: `reference.py` 에 정의를 파이썬 리스트로 옮긴다. **TA-Lib·numpy 를 쓰지 않는다.** `walk` 시계열로 비교한다(종가만 있다. 고가·저가를 쓰면 `test_support_resistance.py` 의 `make_ohlcv` 처럼 만든다).
- 경계: 빈 입력, 봉이 기간보다 적을 때, 완전 횡보. TA-Lib 고유의 값에 기대면 그 값도 고정한다.

## 3. API
| 파일(`backend/app/`) | 할 일 |
|---|---|
| `services/chart/schemas.py` | `IndicatorRequest` 에 필드. **`lookback` 과 `warmup_bars` 에 반드시 더한다** — 빠지면 앞부분이 비거나 기준 도구와 값이 어긋난다. 재귀 평활은 `SEED_DECAY / 평활계수` 만큼 받는다. 창을 이어 쓰는 지표(%K → 평활 → %D)는 창 길이를 더한다 |
| `services/chart/schemas.py` | `Indicators` 에 응답 필드(파라미터 + 값 배열) |
| `services/chart/indicator_params.py` | `parse_indicators` 에 파싱과 범위 검사. 재귀 평활은 `RECURSIVE_MAX` 로 더 낮게 묶는다 |
| `services/chart/chart_router.py` | `get_chart` 에 쿼리와 설명을 더하고 `parse_indicators` 로 넘긴다 |
| `services/chart/chart.py` | `compute_indicators` 에서 계산하고 `cut` 으로 자른다(NaN → null) |

이어서 `cd frontend && pnpm api:generate`. 하지 않으면 백엔드 `test_committed_openapi_matches_app` 이 실패한다.

테스트
- `tests/services/chart/test_chart.py`
  - `test_lookback_and_warmup_start`: 새 지표만 켠 요청의 `lookback` 과 `warmup_bars` 를 숫자로 단언한다. 워밍업 누락은 여기서 잡힌다.
  - `test_warmup_gives_same_values_as_full_history`: 새 지표만 켜고 250봉 넘게 필요한 기간으로 따로 비교한다. `LONG` 에만 더하면 RSI 100 이 이미 1400봉을 받아 누락을 가린다.
  - `test_empty_candles_with_all_indicators` 에도 더한다(빠뜨려도 실패하지 않는다).
- `tests/api/test_chart_api.py`: 응답 모양과 배열 길이, 틀린 파라미터 422. `test_chart` 는 `indicators` 전체를 비교하므로 꺼진 값(`None`)을 더한다.

## 4. 화면
1. `src/lib/indicators.ts`: `IndicatorKey`, `INDICATORS`(`key` 는 API 쿼리 이름, `basis` 는 파라미터로 화면에 보일 계산 근거를 만드는 함수), `DEFAULT_TOGGLES`. 새 지표는 꺼 둔다.
2. `src/app/chart/price-chart.tsx` `draw`: 가격 위에 겹쳐 읽는 값(이동평균, 밴드)이면 메인 창(0)이고 `src/lib/indicators.ts` 의 `overlays` 에 더한다(범례도 여기서 나온다). 아니면 RSI 처럼 새 창. ATR·MACD 는 단위가 가격이어도 새 창이다(메인 창에 넣으면 가격축이 넓어져 캔들이 납작해진다). 1번 창은 거래량이다. 새 창 번호는 `newPane()` 으로 받고, `chart-view.test.tsx` 의 창 번호 테스트에 새 지표를 더한다. 화면을 띄워 확인한다.
3. `indicators.test.ts` 와, 지표 응답을 만드는 `chart-view.test.tsx` 의 가짜 데이터를 고친다.

## 끝내기
- 백엔드·프론트 검사를 모두 돌린다(`AGENTS.md` "명령어").
- 테스트가 정말 잡는지 본다: 복사본에서 `warmup_bars` 추가분을 빼거나 기간을 하나 바꿔 실패하는지 확인한다.
- PR 은 `steward` 스킬을 따른다.
