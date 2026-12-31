# 하네스 할 일

AI 도구(Claude Code, Codex)가 이 저장소에서 안전하고 일관되게 작업하도록 하는 장치 목록.
klmin/drive(`.claude/hooks`, `.githooks`, `ci.yml`)와 klmin/commerce-saga(`codex-review-on-push.yml`)의 구성을 이 저장소에 맞게 가져온다.

## 지금 있는 것 (2026-12-23)

| 장치 | 위치 | 하는 일 |
|---|---|---|
| 지침 | `AGENTS.md`(`CLAUDE.md` 는 `@AGENTS.md`) | 맥락, 규칙, Review guidelines(분석 정확성 체크리스트, P0~P2) |
| ADR | `docs/adr/` | 결정 기록, 템플릿 |
| 리뷰어 | `.claude/agents/reviewer.md` | 커밋 전 리뷰 서브에이전트 |
| 권한 | `.claude/settings.json` `permissions.deny` | `.env`·키 파일 Read, force push 앞부분 일치 차단(변형은 아래 훅이 잡는다) |
| 훅 | `.claude/hooks/` | `.env` 읽기·force push·lock 파일·생성 API 타입 수정 차단, 편집 파일 포맷, 판정 테스트 `test-hooks.sh` (#3) |
| pre-push | `.githooks/pre-push` | push 직전에 바뀐 쪽만 검사 (#4) |
| CI | `.github/workflows/ci.yml`, `codeql.yml`, `.github/dependabot.yml` | 바뀐 쪽 검사, 생성 API 타입 비교, 필수 체크 `ci-passed` (#6, #7) |
| PR 진행 | `.claude/skills/steward/` | 올리기 → 지켜보기 → 머지 순서, 상태 확인 스크립트 `pr-status.sh` (#30) |
| 작업 스킬 | `.claude/skills/add-indicator`, `add-formula`, `add-data-source` | 지표·금액선 계산식·시세 제공처를 추가하는 순서, 필요한 테스트, 놓치기 쉬운 점 (#32) |
| 클라우드 환경 | Claude Code 환경 `chartline`(저장소 밖 설정, 아래 H9) | 새 세션이 의존성이 설치된 상태로 시작. 패키지 저장소, MCP 서버, 시세 호스트만 허용 |
| Codex | `.github/workflows/codex-review-on-push.yml` | push 마다 `@codex review`. **사람이 할 일:** ① 이 저장소용 `CODEX_TRIGGER_PAT` 발급·등록(다른 저장소 토큰은 그 저장소에만 권한이 있다. 없으면 non-draft PR push 마다 잡 실패) ② Codex 설정에서 이 저장소 Code review 켜기 |
| PR 템플릿 | `.github/PULL_REQUEST_TEMPLATE.md` | Summary / Notes |
| 뼈대 | `backend/`, `frontend/`, `compose.yml` | uv + FastAPI, Next.js 16 정적 내보내기(ADR 0006), 로컬 postgres. 명령은 `AGENTS.md` "명령어" (#2) |
| 비밀값 | `.gitignore`, `.env.example` | `.env*` 커밋 방지 |

## 할 일

순서: H1 → H2 → H3 → H4 는 0단계에 함께(한 PR 또는 연속 PR). 나머지는 필요할 때.

- [x] **H1. 0단계 뼈대 + 명령어 확정** (#2)
  - 끝: `backend/`(uv, FastAPI, 헬스체크, pytest 1개), `frontend/`(Next.js + TS strict, 빈 페이지), `compose.yml`(postgres), `AGENTS.md` "명령어" 절을 실제 명령으로. TA-Lib 설치 확인 결과를 PR 에 적는다(안 되면 ADR 0004 대체 ADR)
  - 명령:
    ```
    docs/todo/harness.md 의 H1 을 진행해줘. docs/plan/phase1-chart.md 의 백엔드 구조대로 backend(uv + FastAPI + ruff + mypy + pytest, /health)와
    frontend(Next.js + TypeScript strict + ESLint + prettier, 빈 페이지, 비즈니스 로직 없음), compose.yml(postgres)을 만들어줘.
    Next.js 라우터(App/Pages)와 정적 내보내기 여부는 Electron 제약을 보고 ADR 0006 으로 먼저 정해줘. TA-Lib 이 로컬에서 설치되는지 확인해 결과를 PR 에.
    AGENTS.md 명령어 절을 실제 명령으로 고치고, reviewer 리뷰 후 드래프트 PR.
    ```

- [x] **H2. Claude Code 훅** (#3)
  - 왜: 실수로 `.env` 를 읽거나, 생성 파일을 손으로 고치거나, force push 하는 것을 도구 호출 단계에서 막는다. 포맷은 편집 직후 자동으로
  - 어디: `.claude/hooks/` + `.claude/settings.json`
    - PreToolUse `Read|Grep`: `guard-secrets.sh`(`.env*` 차단, `.env.example` 허용)
    - PreToolUse `Bash`: `guard-bash.sh`(drive 것을 가져와 보호 경로만 이 저장소 것으로: 생성 타입 파일, `uv.lock`, `pnpm-lock.yaml` 직접 수정. force push, `.env` 읽기)
    - PreToolUse `Edit|Write`: `guard-files.sh`(생성 파일·lock 파일 직접 수정 차단)
    - PostToolUse `Edit|Write`: `format-changed.sh`(`.py` → `ruff format` + `ruff check --fix`, `.ts(x)` → prettier)
    - SessionStart: `session-start.sh`(`git config core.hooksPath .githooks`, 의존성 설치 확인)
    - 판정 테스트 `test-hooks.sh`(CI 가 돌린다)
  - 끝: `bash .claude/hooks/test-hooks.sh` 통과, AGENTS.md 에 "훅을 바꾸면 test-hooks.sh" 규칙
  - 명령:
    ```
    docs/todo/harness.md 의 H2 를 진행해줘. klmin/drive 의 .claude/hooks(guard-secrets, guard-bash, guard-files, format-changed, session-start, test-hooks)를 참고해
    이 저장소(Python uv + Next.js)에 맞게 가져와줘. 보호 경로는 생성 API 타입·lock 파일. drive 전용(jOOQ, openapi, Flyway) 규칙은 빼고,
    guard-bash 머리 주석의 "한계" 절은 유지. settings.json 등록, test-hooks.sh 사례, AGENTS.md 규칙 추가. reviewer 리뷰 후 드래프트 PR.
    ```

- [x] **H3. git pre-push 훅** (#4)
  - 어디: `.githooks/pre-push` — 바뀐 쪽만 검사. 백엔드 `ruff check`·`ruff format --check`·`mypy`·`pytest`, 프론트 `lint`·`typecheck`·`test`
  - 끝: 백엔드만 바꾼 push 는 프론트 검사를 건너뛴다. AGENTS.md 에 "`--no-verify` 로 우회 금지"(이미 있음)와 켜는 법
  - 명령: `docs/todo/harness.md 의 H3 을 진행해줘. klmin/drive 의 .githooks/pre-push 를 참고해 바뀐 쪽만 검사하게.`

- [x] **H4. CI** (#6)
  - 어디: `.github/workflows/ci.yml` — changes 필터 → backend / frontend / hooks 잡 → `ci-passed` 집계(브랜치 보호 필수 체크는 이것 하나). Dependabot(pip·npm·actions), CodeQL(python, javascript-typescript)
    - backend: `astral-sh/setup-uv` → `uv sync --locked` → ruff → mypy → pytest
    - API 타입 drift: 백엔드 `openapi.json` 내보내기 → 프론트 생성 타입 재생성 → `git status --porcelain` 으로 비교(새 파일도 잡는다, H7 과 함께)
  - 끝: 드래프트가 아닌 PR 에서 CI 초록, 문서만 바꾼 PR 은 잡이 skip 되고 `ci-passed` 는 성공. 브랜치 보호 설정은 사람이(로드맵 "저장소 운영")
  - 명령: `docs/todo/harness.md 의 H4 를 진행해줘. klmin/drive 와 klmin/commerce-saga 의 ci.yml 구조(changes → 잡 → ci-passed)를 참고해.`

- [x] **H5. PR 진행 규칙 스킬(`steward`)** (#30)
  - 왜: Claude Code 원격 세션의 PR 구독은 `.claude/skills/steward/SKILL.md` 가 있으면 먼저 읽는다. 드래프트로 올리기, 지적은 재현 후 수정, Codex 라운드 3회 넘으면 후속 PR, 머지는 사람 승인 뒤
  - 끝: 새 세션에서 "PR 올리고 지켜봐줘"만으로 같은 절차. klmin/drive 에 먼저 만들면(그쪽 harness A1) 그대로 가져온다(squash merge 로만 바꿈)
  - 명령: `docs/todo/harness.md 의 H5 를 진행해줘. klmin/drive 에 .claude/skills/steward 가 있으면 가져오고 merge 방식은 squash 로.`

- [x] **H6. 반복 작업 스킬** (#32)
  - `add-formula`: 금액선 계산식 추가(순수 함수 → 레지스트리 등록 → 골든 테스트 → 미래 데이터 검사 → 화면 토글, ADR 0005)
  - `add-indicator`: 지표 추가(TA-Lib 래퍼 → 골든 테스트 → 응답 스키마 → 프론트 창)
  - `add-data-source`: 제공처 어댑터(포트 구현 → 변환 규칙 → 타임아웃·재시도·제한 → Fake 계약 테스트, ADR 0003)
  - 끝: 각 스킬을 실제 작업 하나에 써 보고 고친 뒤 커밋. 3단계(지표) 이후에
  - 명령: `docs/todo/harness.md 의 H6 add-indicator 를 만들어줘. 방금 추가한 지표 작업 절차를 그대로 정리해.`

- [x] **H7. API 타입 생성·drift 검사** (#7)
  - 어디: 백엔드 `openapi.json` 내보내기 스크립트 → 프론트 `openapi-typescript`(버전 고정) → 생성 파일 보호(H2)·CI 비교(H4)
  - 끝: 백엔드 스키마를 바꾸고 재생성하지 않으면 CI 실패. 1단계 API 를 만들 때
  - 명령: `docs/todo/harness.md 의 H7 을 진행해줘.`

- [ ] **H8. 사람이 부르는 오토픽스(`@claude` 멘션)**
  - 완전 자동은 하지 않는다(Codex ↔ 수정 봇 루프, 오탐 수정, 보안 지적 누락). `anthropics/claude-code-action` 을 `@claude` 멘션 + 쓰기 권한자만 트리거
  - 끝: 설계 문서 `docs/design/claude-action.md` 를 먼저 쓰고 사람 확인 후 워크플로
  - 설계 문서를 썼다(제안). 지금은 만들지 않는 쪽을 권한다. 만들지는 사용자가 정한다
  - 명령: `docs/todo/harness.md 의 H8 설계 문서만 먼저 써줘(트리거 제한, 권한 최소화, fork 제외, 봇 push 후 CI 재실행, 비용 상한, Codex 와 루프 방지).`

- [x] **H9. 클라우드 세션 환경 설정** (#31)
  - 왜: 새 세션마다 uv·pnpm 의존성과 TA-Lib 을 다시 설치한다
  - 끝: 환경 setup script 로 첫 `uv run pytest` 가 설치 없이 시작(저장소 밖 설정이라 승인 필요). H1 이후
  - 명령: `docs/todo/harness.md 의 H9 를 진행해줘. 지금 컨테이너에서 각 설치 단계를 직접 돌려 보고 돈 것만 setup script 로 제안해줘.`
  - 결과: 여러 저장소가 함께 쓰는 Default 대신 개인 환경 `chartline` 을 만들었다. 새 세션을 열 때 이 환경을 고른다
    - 확인(2026-12-23): 새 세션에서 추가 설치 없이 백엔드 398개, 프론트 70개, 야후 실제 호출 2개 테스트 통과
    - 허용 호스트: `query1.finance.yahoo.com`, `query2.finance.yahoo.com`, `fc.yahoo.com`, `apis.data.go.kr`, `home.treasury.gov`. 금리 칸(ADR 0040)에는 `markets.newyorkfed.org`, `www.federalreserve.gov`, `apps.bea.gov` 도 필요하다. 패키지 저장소와 MCP 서버는 기본으로 열려 있다. 시세 제공처를 추가하면 여기에도 더한다
    - setup script(저장소를 받은 폴더의 상위에서 돈다. 실패해도 세션은 시작하고 세션 시작 훅이 빠진 쪽을 알려 준다):
      ```bash
      if [ -d chartline ]; then
        (cd chartline/backend && uv sync --locked) || rm -rf chartline/backend/.venv
        (cd chartline/frontend && pnpm install --frozen-lockfile) || rm -rf chartline/frontend/node_modules
      fi
      ```

## 진행 방법
1. 새 세션을 연다(이 저장소).
2. 위 항목의 "명령"을 붙여 넣는다.
3. PR 을 연 뒤 추가 커밋으로 이 파일의 체크박스를 `[x] (#PR 번호)` 로 바꾸고 "지금 있는 것" 표를 갱신한다.
