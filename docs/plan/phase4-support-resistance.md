# 4단계 상세: 지지선·저항선

로드맵(`roadmap.md`) 4단계의 계산·API·화면·테스트 설계. 계산 정의는 ADR 0009, 결과 저장은 ADR 0010, 계산식 형태는 ADR 0005.

## 범위
- 계산식 레지스트리(ADR 0005)를 처음 만든다. 첫 계산식은 `support_resistance`
- 지지·저항선: 확정된 고점·저점 → 폭이 tol·ATR 이하인 묶음으로 묶기 → 마지막 종가 기준 지지·저항, 종가에서 가까운 순으로 각 3개
- 차트 위 수평선과 근거 표시(반응 횟수, 첫·마지막 반응일, 파라미터), 켜기·끄기

하지 않음: 추세선(기울어진 선), 매물대(거래량 가중), 봉별 선 이력(백테스트 7단계), DB 저장(ADR 0010).

## 계산(`backend/app/analysis/`)
```
analysis/
  formulas/
    __init__.py        레지스트리: get(name), all_formulas()
    contract.py        Ohlcv 입력, PriceLine(price, kind, touches, first_touch, last_touch, valid_from),
                       Formula(name, version, title, params, compute) — resolve 로 파라미터 범위 검증
    support_resistance.py
  pivots.py            confirmed_pivots(high, low, atr, left, right, k) → [Pivot(index, price, side, confirmed_at)]
```

- 입력: 일봉 OHLCV(날짜 오름차순)와 파라미터. 출력: `PriceLine` 목록. 프레임워크·DB·네트워크를 모른다
- 파라미터와 기본값(ADR 0009)

  | 이름 | 기본 | 범위 | 뜻 |
  |---|---|---|---|
  | `left`, `right` | 5, 5 | 2~20 | 피벗 좌우 창. `right` 는 확정까지 기다리는 봉 수 |
  | `k` | 1.0 | 0~5 | 피벗 최소 폭(ATR14 배수) |
  | `tol` | 0.5 | 0.1~2 | 묶음 폭(마지막 봉 ATR14 배수) |
  | `min_touches` | 2 | 1~10 | 선이 되는 최소 반응 횟수 |
  | `lookback` | 250 | 50~1000 | 피벗을 찾는 최근 봉 수 |
  | `max_lines` | 3 | 1~10 | 지지·저항 각각 최대 개수 |

- 기준 시점은 요청 구간의 **확정된 마지막 봉**이다. 화면이 1년을 보여 줘도 선은 끝일 기준이다. 장중인 오늘 봉은 빼고 계산한다(ADR 0009 6항). 근거(계산식·파라미터)는 서비스가 레지스트리에서 붙인다
- 워밍업: `lookback + left + ATR 워밍업(14·14 ≈ 200봉, 지표와 같은 기준)` 만큼 앞 봉을 더 가져온다. 3단계 `warmup_start` 를 넓혀 쓴다
- 틀리기 쉬운 곳

  | 항목 | 함정 |
  |---|---|
  | 미래 데이터 | `find_peaks` 의 prominence·width 는 뒤쪽 봉을 본다. 쓰지 않는다(ADR 0009). 마지막 `right` 봉 안의 고점·저점은 아직 피벗이 아니다 |
  | 같은 값 고점 | 창 안에 최고가가 여럿이면 가장 왼쪽 하나만 쓴다. 안 하면 같은 반응이 두 번 세진다 |
  | ATR 워밍업 | ATR 이 null 인 봉에서 확정되는 피벗은 버린다(폭을 판단할 수 없다) |
  | 빠진 봉 | 고가·저가·종가가 NaN 인 봉은 계산에서 빼고 봉 번호는 원래대로 돌린다(TA-Lib ATR 은 NaN 하나로 뒤가 전부 NaN). `confirmed_pivots` 만 따로 쓸 때는 빠진 봉이 든 창을 판단하지 않는다 |
  | 유효 시작 봉 | "반응이 min_touches 번 쌓인 것이 확정된 봉"이다. 선 가격은 기준 시점까지의 평균이라, 그날의 선 가격과 같다는 뜻이 아니다. 봉별 이력은 봉마다 다시 계산한다 |
  | 종가와 같은 선 | 종가 이하 = 지지(같으면 지지) |
  | 응답 | 선이 없으면 빈 목록. NaN·Infinity 를 넣지 않는다 |

## API
3단계 차트 응답에 `lines` 를 더한다. 같은 캔들로 계산하므로 요청을 나누지 않는다.

```
GET /api/symbols/005930.KS/chart?from=…&to=…&sr=true            (기본 파라미터)
GET /api/symbols/005930.KS/chart?…&sr=true&sr_params=left:5,right:5,tol:0.5
→ { …3단계 응답…,
    "lines": [
      { "price": 71250.0, "kind": "support", "touches": 3,
        "first_touch": "2026-03-04", "last_touch": "2026-10-21", "valid_from": "2026-05-12", "as_of": "2026-12-14",
        "formula": { "name": "support_resistance", "version": 1,
                     "params": { "left": 5.0, "right": 5.0, "k": 1.0, "tol": 0.5, "min_touches": 2.0, "lookback": 250.0, "max_lines": 3.0 } } }
    ] }

GET /api/formulas
→ [{ "name": "support_resistance", "version": 1, "title": "지지선·저항선",
     "params": [{ "name": "left", "default": 5, "min": 2, "max": 20, "description": "…" }, …] }]
```

- `sr` 가 없으면 `lines` 는 빈 목록이다(3단계 응답과 호환)
- 파라미터 형식·범위 밖·모르는 이름, `sr` 없이 `sr_params` 만 주면 422
- `as_of` 는 계산 기준 봉이다. 거래소 현지 날짜로 오늘인 봉(장중)은 뺀다. 시간대는 코드로 정한다(`.KS`·`.KQ`·`^KS11` 서울, `.T` 도쿄, 그 밖 뉴욕 — `market/calendar.py`). 장 마감 뒤에도 그날 봉은 다음 날부터 쓴다(몇 시간 늦는 대신 거래소별 마감 시각을 몰라도 된다)
- 계산 구간은 끝일로만 정한다(끝일 앞 `Formula.history_bars`: lookback + 창 + ATR 워밍업 196봉). 화면 시작일을 바꿔도 같은 끝일이면 같은 선이다. 끝일이 오늘보다 뒤면 오늘로 잡는다
- `sr_params` 는 `이름:10진수` 를 쉼표로 잇는다. 같은 이름을 두 번 쓰면 422
- 생성 타입(`pnpm api:generate`)을 같은 PR 에서 갱신한다(H7 drift 검사)

## 화면
- 지표 토글 옆에 "지지·저항" 토글. 켜면 `sr=true` 로 다시 요청한다
- 메인 창에 수평선을 그린다(lightweight-charts `createPriceLine`). 지지는 초록 점선, 저항은 빨강 점선이다. 오른쪽 축 라벨에 가격을 보인다
  - 가격축 범위에 선 가격을 넣는다(`autoscaleInfoProvider`). 짧은 기간을 볼 때 먼 선이 화면 밖으로 빠지지 않게 한다
  - 새 응답을 기다리는 동안(이전 응답을 잠시 보여 줄 때)과 끈 뒤에는 선을 그리지 않는다. 패널과 같은 응답의 선만 보인다
- 선 목록 패널: 가격, 종류, 반응 횟수, 첫·마지막 반응일, 계산식·파라미터. 금액선은 참고값이라는 문구를 넣는다(AGENTS.md 표시 항목)
  - 선이 없으면 응답에 근거가 없으므로 `/api/formulas` 의 기본값과 바꾼 값으로 근거를 보인다
- 파라미터는 금액선을 켜면 나오는 "설정"에서 바꾼다(모든 계산식 공통). 입력 칸의 이름·범위·기본값은 `/api/formulas` 에서 받고, "적용"을 눌러야 다시 계산한다. 기본값과 다른 값만 `*_params` 로 보낸다
- 고른 기간, 켜 둔 지표·금액선, 바꾼 파라미터는 브라우저(`localStorage`)에 기억해 새로고침하거나 다른 종목을 열어도 그대로 쓴다. 열려 있는 다른 탭에도 바로 적용된다. 기본값과 다른 값만 기억하므로 서버의 기본값이 바뀌면 따라간다. 백테스트의 기간은 기억하지 않는다

## 캐시(ADR 0010)
- 키: `lines:{source}:{code}:{interval}:{adjusted}:{formula}:{version}:{params}:{계산 구간 첫 봉}:{첫 봉 수정 종가}:{기준 봉}`
- 파라미터는 손실 없는 표기(`repr`)로 쓴다. 첫 봉 수정 종가는 분할·배당으로 과거 가격이 다시 계산되면 바뀌어 옛 선을 쓰지 않게 한다
- 만료는 캔들 캐시와 같다(오늘 봉이면 짧게)

## 테스트
| 종류 | 내용 |
|---|---|
| 손계산 | 20~30봉 시계열에서 피벗(같은 값 고점 포함)·묶음·지지/저항 구분을 주석으로 계산해 고정 |
| 독립 구현 교차 | `tests/analysis/reference.py` 에 리스트·반복문 구현. 600봉 결정적 랜덤워크에서 피벗·선 일치 |
| 미래 데이터 없음 | 여러 `t` 에 대해 `t` 까지 자른 결과 = 전체에서 `t` 까지 확정된 피벗만 쓴 결과, 모든 `valid_from ≤ t` |
| 경계 | 봉 수 < 창, ATR 전부 null, 횡보(폭 0), NaN 봉, `min_touches=1` |
| API | Fake 제공처로 `sr` 켜기·끄기, 422, 레지스트리 목록 |
| 프론트 | 토글 시 요청 파라미터, 선 개수·색·라벨, 패널 문구 |

## PR 순서
| PR | 내용 | 끝 |
|---|---|---|
| 4-1 | 계산식 레지스트리 + 피벗 + `support_resistance` + 골든·미래 데이터 테스트 | `uv run pytest` 통과, API 변경 없음 |
| 4-2 | 차트 API `lines`·`/api/formulas` + 캐시 + 생성 타입 | Fake API 테스트, CI drift 통과 |
| 4-3 | 화면: 토글·수평선·근거 패널 | 프론트 테스트, 빌드 |
