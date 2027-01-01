# AGENTS.md

AI 코딩 도구(Claude Code, Codex 등)가 이 저장소에서 작업·리뷰할 때 참고하는 지침.

## 프로젝트 맥락
- chartline: 차트를 기반으로 종목별 **금액선**(지지선, 저항선, 분할매수 가격 등)을 계산해 보여 주는 증권 분석 웹앱. 유명한 계산식과 사용자가 직접 만든 계산식을 함께 쓴다
- 1차 용도는 본인이 보는 개인용, 이후 공개 가능성 있음(공개 전 확인 사항은 `docs/plan/roadmap.md`)
- 대상: 개별 종목 검색·차트, WTI·금·은, 글로벌 시황
- 상태: 0~7단계 완료(검색, 일봉 차트, 기본 지표, 지지선·저항선, 분할매수 가격, 글로벌 시황판, 백테스트). 진행 순서와 단계별 상세 문서는 `docs/plan/roadmap.md`
- 결정과 그 이유는 `docs/adr/`(ADR). 결정을 바꾸거나 새로 정하면 ADR 을 추가한다(아래 "ADR")

## 기술 스택과 구조
| 영역 | 선택 | ADR |
|---|---|---|
| 프론트 | Next.js + TypeScript, TradingView Lightweight Charts | 0001 |
| 백엔드 | Python + FastAPI (모듈러 모놀리스 하나) | 0001, 0002 |
| 분석 | pandas, SciPy, TA-Lib | 0004 |
| DB | PostgreSQL + SQLAlchemy, Alembic. 로그인한 사람의 것만 둔다 | 0038 |
| 시세 | yfinance 로 시작, 제공처 포트 뒤에(나중에 한국투자증권) | 0003 |

```
chartline/
├── frontend/          # Next.js: 화면, 차트에 선 그리기. 비즈니스 로직 없음
└── backend/           # FastAPI: 시세 수집, 계산, API
    └── app/
        ├── core/      # 설정, 캐시, DB 연결처럼 기능을 모르는 것
        ├── analysis/  # 지표, 금액선 계산식(순수 함수)
        ├── market/    # 시세 제공처 어댑터(외부 호출은 여기서만)
        ├── services/  # 시세와 계산을 묶어 API 로 준다: chart, company(배당·실적), market(시황·순위), economy(금리·지표)
        ├── visit/     # 방문 통계와 접속 기록(ADR 0045). 관리자만 본다
        ├── push/      # 앱을 꺼도 오는 가격 알림(ADR 0053). 기기를 적고 1분마다 시세를 본다
        ├── community/ # 글, 댓글, 좋아요, 신고(ADR 0049)
        └── user/      # 로그인한 사람과 그가 적어 둔 것(ADR 0038). 로그인하지 않으면 브라우저에만 둔다
```

- 부르는 방향은 한쪽이다: `analysis` 와 `core` 는 다른 폴더를 모르고, `market` 은 `core` 만, `services` 는 셋을 부른다. `services` 안에서는 `chart` ← `company` ← `market` 이고 `economy` 는 따로다. `user` 는 `core` 만 부른다. `backend/tests/test_architecture.py` 가 확인하니 폴더를 더하면 그 표에 한 줄을 넣는다
- 서비스는 기능마다 `services/*/assembly.py` 에서 만들고, 닫을 것은 `app.closing(...)` 으로 감싼다. 켜고 끄는 순서는 `app/assembly.py` 에 있다
- 처음부터 서비스를 나누지 않는다. FastAPI 하나에서 폴더 경계만 나눈다(ADR 0002)
- 비즈니스 로직은 FastAPI 에 둔다. Next.js 서버 기능(API Routes, Server Actions)에 의존하지 않는다 — Electron 으로 감쌀 때 제약이 된다
- 계산식은 하나씩 독립된 함수로, 같은 형태(OHLCV → 금액선)로 맞춘다(ADR 0005)

## 명령어
- PC 앱(윈도우, ADR 0020): `cd frontend && pnpm build:desktop`(결과는 `out-desktop/`) 뒤에 `cd backend && uv run --group desktop python -m app.desktop`. 실행 파일은 Actions 의 Desktop 워크플로가 만든다(`docs/plan/phase9-desktop.md`)
- 공개 서버(지금 구성과 운영은 `docs/deploy.md`): `docker build -t chartline:test . && deploy/test-update.sh` 로 배포 설정까지 켜 본다. `main` 에 머지하면 Actions 의 Image 워크플로가 바뀐 쪽(화면, API)만 GCP 에 배포한다(ADR 0037). 블루그린은 `deploy/gcp/test-release.sh`, 화면 올리기는 `deploy/gcp/test-upload-web.sh` 로 돌려 본다
- 백엔드(`backend/`, Python 3.13 + uv)
  - 설치: `cd backend && uv sync`
  - 실행: `uv run uvicorn --factory app.main:create_app --reload` (http://localhost:8000/health, `/docs`)
  - 검사: `uv run ruff check --fix && uv run ruff format`, `uv run mypy`, `uv run pytest`
- 프론트(`frontend/`, Node 22 + pnpm, Next.js App Router + 정적 내보내기, ADR 0006)
  - 설치: `cd frontend && pnpm install`
  - 실행: `pnpm dev` (http://localhost:3000)
  - 검사: `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm format:check`(고치기는 `pnpm format`), `pnpm build`(결과는 `out/`)
  - API 타입: 백엔드 API 를 바꾸면 `pnpm api:generate`(백엔드 `openapi.json` 내보내기 → `openapi-typescript` 로 `src/lib/api/generated/schema.d.ts`). 생성 파일은 손으로 고치지 않고, CI 가 재생성 결과와 비교한다
  - Next.js 16 은 학습 데이터와 API 가 다를 수 있다. 코드를 쓰기 전에 `frontend/node_modules/next/dist/docs/` 의 해당 문서를 먼저 읽는다(`frontend/AGENTS.md`)
- 로컬 DB(로그인을 쓰지 않으면 켜지 않아도 된다): `docker compose up -d postgres` (계정·DB 는 `compose.yml`, 접속 문자열은 `.env.example`)
  - 스키마 맞추기: `cd backend && uv run alembic upgrade head`. 배포할 때는 새 앱을 띄우기 전에 저절로 돈다
  - 스키마 바꾸기: `app/user/tables.py`(방문은 `app/visit/tables.py`, 커뮤니티는 `app/community/tables.py`, 알림은 `app/push/tables.py`)를 고치고 `uv run alembic revision --autogenerate --rev-id 0005 -m "무엇"`. 배포하는 동안 옛 앱도 같은 DB 를 쓰므로 바로 앞 버전의 앱도 돌 수 있게 바꾼다
  - 마이그레이션 테스트는 `TEST_DATABASE_URL` 이 있을 때만 돈다(그 DB 는 비운다). CI 는 늘 돌린다
- push 전 검사: `git config core.hooksPath .githooks` 로 켜는 `.githooks/pre-push` 가 바뀐 쪽(backend·frontend·`.claude/hooks`)만 검사한다. Claude Code 는 세션 시작 훅이 자동으로 켠다. 실패하면 원인을 고친다(`--no-verify` 금지)
- CI(`.github/workflows/ci.yml`): 바뀐 쪽(backend·frontend·훅)만 돈다. 필수 체크는 `ci-passed` 하나(이름을 바꾸면 브랜치 보호 설정도 바꾼다). draft PR 에서는 돌지 않는다
- 환경변수: 백엔드는 루트 `.env`(셸 환경변수 우선), 프론트는 `frontend/.env.local`. 항목은 `.env.example`

## 규칙
- `.env`(와 `.env.local` 등 변형)는 읽지 않는다. 셸(`cat` 등)로도 열지 않는다. 필요한 키는 `.env.example` 로 확인한다. API 키는 환경변수로만 쓰고 커밋하지 않는다
- 외부 시세 호출은 `backend/app/market/` 어댑터에서만 한다. 타임아웃·재시도·동시 호출 제한을 둔다
- 계산식(`analysis/`)은 프레임워크·DB·네트워크를 모르는 순수 함수로 만들고, 골든 테스트(손으로 계산 가능한 작은 시계열 + 기준 도구 값)를 같이 넣는다
- API 응답에 NaN·Infinity 를 넣지 않는다(값이 없으면 `null`)
- Claude Code 훅(`.claude/hooks/`): `.env` 읽기·force push·lock 파일과 생성 API 타입 직접 수정을 막고, 편집한 파일을 포맷한다(ruff·prettier). 훅을 바꾸면 `bash .claude/hooks/test-hooks.sh` 로 판정 사례를 확인하고, 규칙을 바꿨으면 사례도 고친다(CI 가 돌린다)
- lock 파일(`backend/uv.lock`, `frontend/pnpm-lock.yaml`)은 손으로 고치지 않는다. `uv add/remove`, `pnpm add/remove` 로 바꾼다
- 커밋·push 전 리뷰: Claude Code 는 `reviewer` 서브에이전트(`.claude/agents/reviewer.md`)로 변경분을 리뷰받는다
- PR 은 draft 로 올린다. 머지는 사람이 확인한 뒤에 한다. `main` 에 직접 push 하지 않고, force push·`--no-verify` 로 검사를 우회하지 않는다
- 커밋 작성자는 저장소 소유자(`git log --author=klmin -1` 과 같은 이름·메일)로 하고, 커밋 메시지와 PR 본문에 도구 서명(`Co-Authored-By`, 세션 링크 등)을 넣지 않는다
- 지표, 금액선 계산식, 시세 제공처를 추가할 때는 `.claude/skills/` 의 `add-indicator`, `add-formula`, `add-data-source` 를 따른다. 스킬이 코드와 어긋나면 같은 PR 에서 고친다
- PR 을 올리고 지켜보고 머지하는 순서는 `.claude/skills/steward/SKILL.md` 를 따른다

## ADR
- 위치: `docs/adr/NNNN-제목.md`, 번호는 이어서 붙인다. 목록은 `docs/adr/README.md`
- 형식: 상태(제안·채택·대체됨 → NNNN), 날짜, 배경, 결정, 결과(좋은 점·나쁜 점·다시 볼 조건)
- 채택된 ADR 은 내용을 고치지 않는다. 결정이 바뀌면 새 ADR 을 쓰고 옛 ADR 상태를 "대체됨 → NNNN" 으로만 바꾼다
- 스택·구조·데이터 제공처·계산식 형태·저장 방식처럼 되돌리기 비싼 결정은 ADR 을 먼저 쓰고 구현한다

## Review guidelines
- 리뷰 코멘트와 요약은 반드시 한국어로 작성
- 우선순위 (높은 순)
  1. 분석 정확성: 미래 데이터 참조, 지표 정의·워밍업, 인덱스 어긋남 (아래 체크리스트)
  2. 버그, 예외 처리 누락, null·NaN 처리
  3. 보안: 키 노출, 입력 검증, 외부 호출
  4. 외부 시세 호출: 타임아웃·재시도·동시성 제한·캐시
  5. DB: 마이그레이션 호환성, 인덱스, N+1
  6. 테스트 누락 (특히 계산식 골든 테스트)
- `docs/adr/` 의 결정과 어긋나는 변경은 해당 ADR 을 근거로 지적한다(결정을 바꾸려면 새 ADR 이 필요하다)
- 생략할 것: 네이밍, 포맷팅, 취향 수준의 리팩터링 제안, 이미 동작하는 코드에 대한 대안 제시

### 분석 정확성 체크리스트
변경된 코드가 아래 항목에 닿으면 반드시 확인한다.

- 미래 데이터(look-ahead)
  - 금액선·신호가 그 시점에 아직 확정되지 않은 봉을 쓰는지. `scipy.signal.find_peaks` 의 고점·저점은 이후 봉이 나와야 확정된다(오른쪽 확인 봉 수만큼 늦게 표시해야 한다)
  - `shift(-n)`, 중앙 정렬 rolling(`center=True`), 전체 구간 정규화처럼 뒤쪽 값을 끌어오는 계산
  - 백테스트에서 진입 가격을 같은 봉의 종가·고가로 쓰는지
- 지표 정의
  - RSI 는 Wilder 평활인지, EMA 초기값(시드) 정의가 문서와 같은지. TA-Lib 과 pandas 구현이 섞여 값이 달라지지 않는지
  - 지표 배열이 캔들과 같은 길이·같은 인덱스인지, 앞부분 워밍업 구간이 `null` 인지
  - 요청 기간 앞의 봉을 더 가져와 계산한 뒤 자르는지(안 하면 앞부분 지표가 틀린다)
- 가격 데이터
  - 수정주가(분할·배당 반영) 여부가 일관되는지. 원주가로 계산하면 분할일에 금액선이 튄다
  - 거래일만 봉으로 쓰는지(달력일로 개수를 세지 않는지), 시장별 시간대·통화
  - 선물(WTI `CL=F` 등) 연결 시세의 롤오버 구간
- 캐시·저장
  - 캐시 키·저장된 분석 결과에 제공처·종목·봉 종류·수정 여부·계산식 버전·파라미터가 모두 들어가는지. 계산식을 바꿨는데 옛 결과를 계속 쓰면 틀린 선이 보인다
- 보안·민감정보
  - API 키·토큰이 로그·예외 메시지·API 응답·프론트 번들(`NEXT_PUBLIC_*`)에 들어가는지
  - 사용자 입력(종목 코드, 기간)이 외부 요청 URL·파일 경로에 검증 없이 들어가는지, 기간·파라미터 상한이 없어 계산·호출이 폭주할 수 있는지
- 표시
  - 화면에 금액선의 계산 근거(식, 기간, 파라미터)를 함께 보여 주는지. 금액선은 참고값이다

### 심각도 기준
- P0: 미래 데이터 참조로 금액선·백테스트 결과가 틀림, 키·비밀값 노출, 데이터 손상
- P1: 지표 정의·워밍업·인덱스 오류로 값이 틀림, 외부 호출 실패 시 장애(타임아웃·재시도 없음), 예외 처리 누락
- P2: 성능 저하, 불필요한 외부 호출, 테스트 누락
- P3(사소한 문제)는 코멘트하지 않음
