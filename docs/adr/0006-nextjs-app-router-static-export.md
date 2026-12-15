# ADR 0006. Next.js 는 App Router + 정적 내보내기(`output: 'export'`)

- 상태: 채택
- 날짜: 2026-12-15

## 배경

ADR 0001 은 Next.js 를 화면 전용으로 두고, Electron 으로 감쌀 때 Node 서버 없이 돌 수 있게 정적 내보내기로 갈 수 있는 구성을 유지하라고 했다. 0단계에서 라우터(App Router / Pages Router)와 정적 내보내기를 지금부터 켤지 정해야 한다.

제약:
- Electron 에 넣을 때 Next 서버(SSR, Route Handlers, Server Actions, 미들웨어, ISR)를 띄우지 않는다. 데이터는 전부 브라우저에서 FastAPI 를 부른다(TanStack Query)
- 정적 내보내기에서는 동적 경로(`/chart/[code]`)를 빌드 때 `generateStaticParams` 로 모두 나열해야 한다. 종목 코드는 수만 개라 나열할 수 없다
- `next/image` 기본 최적화 로더는 서버가 필요하다

## 결정

- **App Router** 를 쓴다. 새 기능·문서가 App Router 기준이고, Pages Router 는 유지보수 모드다
- `next.config.ts` 에 **처음부터 `output: 'export'`** 를 켠다. 서버 기능을 쓰면 빌드가 실패하므로 규칙을 도구가 지킨다
- 화면은 클라이언트 컴포넌트(`'use client'`)로 만들고 데이터는 TanStack Query 로 FastAPI 에서 가져온다. 서버 컴포넌트는 레이아웃·정적 껍데기에만 쓴다
- 종목 화면은 동적 세그먼트 대신 **쿼리 문자열**로 연다: `/chart?code=005930.KS`. 정적 파일 하나(`chart.html`)로 모든 종목을 연다
- 이미지는 `images.unoptimized: true`
- `cacheComponents`·`partialPrefetching` 은 끈다. Next 16 은 정적 내보내기와 함께 쓸 수 없다(`node_modules/next/dist/docs/app/guides/static-exports.md` "With Cache Components")

고려한 다른 안:
- Pages Router + `next export`: 정적 내보내기는 되지만 유지보수 모드이고 새 기능(레이아웃, 로딩 UI)이 없다
- App Router, 내보내기는 나중에 켜기: 그 사이에 서버 기능이 섞이면 Electron 단계에서 뜯어내야 한다
- 동적 세그먼트 + 클라이언트 라우팅 폴백(Electron 에서 404 를 index 로 돌리기): 서버·Electron 설정마다 따로 처리해야 해서 깨지기 쉽다

## 결과

- 좋은 점: `pnpm build` 결과(`out/`)를 정적 호스팅·Electron 에 그대로 넣을 수 있다. 서버 기능을 실수로 쓰면 빌드가 막는다
- 나쁜 점: SSR·SEO(종목 페이지별 메타태그)를 쓰지 못한다. URL 이 `/chart?code=…` 형태다
- Electron 전제: `out/` 은 루트 기준 절대 경로(`/_next/static/…`)로 자산을 부르고 `/chart` 는 `chart.html` 로 매핑돼야 한다. `file://` 로 `index.html` 을 바로 열면 깨지므로, Electron 단계에서 커스텀 프로토콜(`protocol.handle`, 예: `app://`)이나 내장 정적 서버로 `out/` 을 제공한다. 필요하면 `trailingSlash` 를 켠다(그 단계의 ADR 에서 정한다)
- 다시 볼 조건: 공개 서비스로 SEO 가 필요해지면, 웹 배포만 서버 모드로 빌드하는 이중 빌드를 새 ADR 로 검토한다
