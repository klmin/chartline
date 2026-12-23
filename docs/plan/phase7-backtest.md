# 7단계 상세: 백테스트

로드맵(`roadmap.md`) 7단계의 계산·API·화면·테스트 설계. 체결·익절·비용 규칙은 ADR 0013, 분할매수 가격은 ADR 0011.

## 범위
- 분할매수 가격대로 한 종목을 사고팔았을 때의 과거 결과, 단순 보유와 비교

하지 않음: 파라미터 자동 탐색(ADR 0013 7항), 여러 종목 한꺼번에, 공매도, 투자 금액·수량, DB 저장.

## 계산(`backend/app/analysis/backtest.py`)
- `run_backtest(ohlcv, params, rules, start)`. 순수 함수다. 화면과 같은 `split_buy.ladder_at` 을 봉마다 부른다
- 피벗은 한 번만 찾고, 봉마다 그 시점까지 확정된 것만 묶는다
- 시작일 앞의 봉은 `Formula.history_bars` 만큼 더 받아 가격 계산에만 쓴다

틀리기 쉬운 곳

| 항목 | 함정 |
|---|---|
| 신호 시점 | 봉 `t` 의 주문은 `t−1` 종가까지로 정한다. 같은 봉의 종가로 정하면 미래를 본다 |
| 고정 | 1차가 체결되면 나머지 차수·손절가·ATR 을 바꾸지 않는다 |
| 수익률 | 준비한 돈 전체 대비다. 1차만 체결된 묶음은 가격이 3% 올라도 약 1% 다 |
| 평가 금액 | 날마다 종가에 모두 판다고 보고 팔 때 비용까지 뺀다. 단순 보유도 같다 |
| 새로 산 날 | 고가가 매수보다 먼저였을 수 있어 익절하지 않는다 |

## API
```
GET /api/symbols/005930.KS/backtest?from=…&to=…[&buy_params=steps:3,gap:1][&take=2][&max_hold=60][&cost=0.0015]
→ { "symbol", "source", "formula", "rules", "missing",
    "summary": { "first_date", "last_date", "bars", "strategy": { "total_return", "max_drawdown" }, "hold": {…},
                 "trade_count", "win_rate", "average_win", "average_loss", "average_bars_held", "exposure", "ambiguous_bars" },
    "trades": [ { "fills": [ { "t", "step", "price", "weight" } ], "end_date", "end_price", "reason", "return_rate", "bars_held" } ],
    "open_trade": null }
```
- 기간 기본 5년, 최대 10년. 장중인 오늘 봉은 뺀다
- 형식·범위 오류는 422. 기간에 봉이 없으면 `summary` 가 null

## 화면(7-2)
- 차트 화면에 "백테스트" 묶음. 눌러야 계산한다
- 전략과 단순 보유의 누적 수익률·최대 낙폭을 나란히 먼저 보이고, 승률은 그다음에 둔다
- 거래 목록, 보유 중인 묶음, 쓴 규칙과 파라미터. 비용은 바꿀 수 있게 한다
- 문구: 과거 결과이며 미래 수익을 보장하지 않음, 지정가에 닿으면 모두 체결로 봄, 거래가 30번보다 적으면 표본이 적음, 불리한 쪽으로 본 날의 수, 선물은 월물 교체 가격 차이가 섞임

## 테스트
| 종류 | 내용 |
|---|---|
| 손계산 | 갭 매수·손절, 같은 날 매수와 손절, 같은 날 손절과 익절, 시가 익절, 기간 만료, 보유 중, 비용, 최대 낙폭, 0 이하 가격 |
| 독립 구현 교차 | `reference.py` 가 봉마다 잘라 계산식을 다시 불러 만든 거래 목록과 랜덤워크 비교 |
| 미래 데이터 없음 | 뒤에 다른 봉을 붙여도 그 전에 끝난 거래가 같다 |
| API·서비스 | 오늘 봉 제외, 날짜, 캐시, 422·404·502 |

## PR 순서
| PR | 내용 |
|---|---|
| 7-1 | ADR 0013 + 계산 + API + 생성 타입 |
| 7-2 | 화면 |
