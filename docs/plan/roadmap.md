# chartline 로드맵

## 요구사항 (사용자가 말한 것)
- 종목별 검색
- 개별종목, WTI, 금, 은 차트 조회
- 차트 기반 분석: 지지선, 저항선, 분할매수 가격
- 유명한 계산식 + 본인 계산식으로 종목별 금액선 표시
- 글로벌 시황 표시
- 프론트는 Next.js, 나중에 Electron 등으로 감싸 PC 앱으로 만들 수 있어야 함

## 분석 기능 구현안
| 기능 | 방법 |
|---|---|
| 기본 지표 | 이동평균, 볼린저밴드, RSI, MACD, 스토캐스틱, ATR (TA-Lib, ADR 0004) |
| 지지선·저항선 | 오른쪽 확인 봉이 지나야 확정하는 고점·저점을 찾고, ATR 폭 안의 가격끼리 묶어 여러 번 반응한 가격대를 표시(ADR 0009) |
| 피보나치 되돌림 | 최근 120봉의 최고가와 최저가를 정해진 비율로 나눈다(ADR 0015) |
| 피벗 포인트 | 끝난 지난주·지난달의 고가·저가·종가로 계산(ADR 0016) |
| 매물대 | 최근 120봉의 하루 거래량을 저가~고가에 고르게 나눠 최다 거래 가격과 70% 구간을 내고, 가격대별 거래량을 가로 막대로 그린다(ADR 0017, 0019) |
| 분할매수 가격 | 지지선과 ATR 로 1·2·3차 가격 계산. 비중별 평균단가, 손절 기준도 표시 |
| 글로벌 시황 | S&P500, 나스닥, 코스피, 환율, 미 국채금리, VIX, WTI·금·은 등락률 |
| 시황 요약 (선택) | 뉴스와 지표를 LLM API 로 요약. 유료 |

금액선은 정답이 아니라 규칙에 따른 참고값이다. 근거 표시·백테스트·미래 데이터 금지는 ADR 0005.

## 개발 순서
| 단계 | 내용 | 상세 |
|---|---|---|
| 0 | 프로젝트 뼈대(frontend, backend, PostgreSQL 로컬 실행) + 하네스(훅·CI) | `docs/todo/harness.md` H1~H4 |
| 1 | 종목 검색 | `phase1-chart.md` |
| 2 | 일봉 차트(개별종목, WTI, 금, 은) | `phase1-chart.md` |
| 3 | 이동평균, 볼린저밴드, RSI(+MACD, 거래량 이평) | `phase1-chart.md` |
| 4 | 지지선·저항선 | `phase4-support-resistance.md` |
| 5 | 분할매수 가격 | `phase5-split-buy.md` |
| 6 | 글로벌 시황판 | `phase6-market-overview.md` |
| 7 | 백테스트 | `phase7-backtest.md` |
| 8 | 국내 종목 일봉을 한국투자증권 API 로(실측이 통과하면) | `phase8-kis.md` |
| 9 | 윈도우 PC 앱 | `phase9-desktop.md` |
| 10 | 매매 방식 계산식: 눌림목 매수(ADR 0021) → 돌파 매수 → 과매도 반등 매수 | 계산식마다 ADR |
| 11 | 화면 다듬기(배치, 색, 어두운 화면) | |

실시간 시세와 로그인은 그 이후에 한다.

## 저장소 운영
- `main` + 작업 브랜치. `develop` 은 두지 않는다
- GitHub 추천 설정(적용 여부는 사람이 확인)
  - PR 필수, Required approvals 0(본인 PR 은 본인이 승인할 수 없음), 필수 체크는 CI 집계 잡 하나
  - squash merge 만 허용, 머지 후 브랜치 자동 삭제
  - `main` force push·삭제 차단
- Codex 리뷰: PR 을 열거나 Ready 로 바꾸면 Codex 가 자동 리뷰, 이후 push 마다 `.github/workflows/codex-review-on-push.yml` 이 `@codex review` 를 요청한다. 전제(사람이 설정): Codex 설정에서 이 저장소 Code review 켜기, 이 저장소 전용 secret `CODEX_TRIGGER_PAT`(fine-grained, 이 저장소만, Pull requests·Issues Read and write) 등록
- 오토픽스는 완전 자동으로 두지 않는다(Codex ↔ 수정 봇 루프, 오탐 수정, 보안 지적 누락). Claude Code 세션이 PR 을 구독해 고치고, 필요하면 `@claude` 멘션으로만 부르는 액션을 둔다(`docs/todo/harness.md` H8)

## 공개 전 확인
- **시세 사용권:** 재배포가 허용된 데이터로 교체해야 한다(ADR 0003)
- **법적 규제:** 매수 가격을 불특정 다수에게 제공하면, 특히 유료일 때 유사투자자문업 신고 등의 대상이 될 수 있다. 금융감독원이나 전문가에게 확인한다
- 서비스명의 도메인, 상표 중복을 확인한다. `chartline` 은 작업용 이름이다
- TradingView Lightweight Charts 출처 표기

## 사용자에게 확인할 것
- 10단계의 세 가지 말고 넣을 본인만의 계산식이 있는지
- 국내 종목과 해외 종목 중 무엇을 먼저 지원할지
- 지표 값을 맞출 기준 도구(TradingView, 사용하는 증권사 HTS)
- 배포: 로컬만? Docker·클라우드?
