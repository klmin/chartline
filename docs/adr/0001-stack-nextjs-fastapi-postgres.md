# ADR 0001. 프론트 Next.js, 백엔드 FastAPI, DB PostgreSQL

- 상태: 채택
- 날짜: 2026-12-15

## 배경

차트 화면과 금액선 계산이 핵심인 개인용 분석 앱이다. 나중에 공개하거나 Electron 등으로 감싸 PC 앱으로 만들 수 있어야 한다.

## 결정

| 영역 | 선택 | 이유 |
|---|---|---|
| 프론트 | Next.js + TypeScript | 사용자가 정했다. 공개 시 SEO, 넓은 화면의 차트 |
| 차트 | TradingView Lightweight Charts | 무료 오픈소스(Apache-2.0), 금융 차트 전용으로 가볍다. 시세는 포함되지 않는다. 출처 표기(어트리뷰션)가 필요하다 |
| 백엔드 | Python + FastAPI | 핵심이 계산·분석이라 pandas·SciPy 생태계가 유리하다. Pydantic 으로 응답 스키마 → OpenAPI → 프론트 타입 |
| DB | PostgreSQL | 공개 가능성을 고려. 분석 결과 저장, 나중에 사용자·관심종목 |

- Next.js 는 화면만 맡는다. API Routes·Server Actions 에 비즈니스 로직을 두지 않는다(Electron 내장 시 Node 서버 없이도 돌아야 한다). 정적 내보내기(`output: 'export'`)로 갈 수 있는 구성을 유지한다
- Redis, TimescaleDB, 메시지 큐는 필요해질 때 추가한다(새 ADR)

고려한 다른 안: Spring Boot 백엔드(익숙하지만 지표·통계 라이브러리가 빈약), Vite + React(SEO·라우팅을 직접 해야 하고, 사용자가 Next.js 를 정했다).

## 결과

- 좋은 점: 계산 코드는 Python 생태계를 그대로 쓴다. 프론트·백엔드가 API 로만 만나 Electron·모바일로 옮기기 쉽다
- 나쁜 점: 언어가 둘(TS·Python)이라 타입 공유는 OpenAPI 생성으로 맞춰야 한다
- 다시 볼 조건: 회원·결제·주문이 복잡해지면 그 부분만 Kotlin + Spring 서비스로 추가(ADR 0002)
