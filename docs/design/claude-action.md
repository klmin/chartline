# `@claude` 멘션으로 부르는 자동 수정(하네스 H8)

- 상태: 제안(2026-12-26). 사용자가 확인하기 전에는 워크플로를 만들지 않는다
- 근거: `anthropics/claude-code-action` v1.0.298(`bbf0250c`)의 `docs/security.md`, `docs/setup.md`, `docs/usage.md`, `action.yml`. 이 저장소에서 실행해 보지는 않았다

## 무엇을 하나
PR 댓글에 `@claude CI 실패 고쳐줘` 처럼 쓰면 GitHub Actions 에서 Claude 가 그 PR 브랜치를 고쳐 push 한다. 스스로 시작하지 않고, 머지하지 않는다.

## 먼저 정할 것: 지금 필요한가
**권장: 설계만 남기고 만들지 않는다.** Claude Code 세션이 이미 PR 을 구독해 CI 실패와 Codex 지적을 고친다(`steward` 스킬). 새로 얻는 것은 세션을 열지 않고 GitHub 댓글로 시키는 것 하나다. 그 대신 공개 저장소에 쓰기 권한이 있는 봇과 비밀 키가 하나씩 늘고, 관리할 것도 생긴다.

만들 때: 세션을 열 수 없는 곳(휴대폰의 GitHub 앱 등)에서 고치고 싶은 일이 되풀이되거나, 다른 사람이 함께 개발할 때.

아래는 만들기로 했을 때의 설계다.

## 위험과 막는 방법
| 위험 | 막는 방법 |
|---|---|
| 아무나 불러 비용을 쓰거나 코드를 바꾼다(공개 저장소라 누구나 댓글을 쓴다) | 워크플로 `if` 에서 댓글 작성자가 `klmin` 이고 `@claude` 로 **시작**하는 댓글만 받는다. 액션도 쓰기 권한자인지 다시 확인한다 |
| 남이 쓴 댓글에 숨긴 지시를 따른다 | `include_comments_by_actor` 로 `klmin` 과 Codex 봇의 댓글만 넘긴다. 이슈에서는 돌지 않는다. PR 본문과 코드는 그대로 읽으므로 남이 연 PR 에서는 부르지 않는다 |
| fork 의 코드를 비밀 키가 있는 곳에서 실행한다 | 액션의 기본값(`allow_fork_prs: false`)이 fork PR 을 건너뛴다. 값을 명시해 둔다 |
| PR 이 Claude 설정이나 훅을 바꿔 규칙을 피한다 | 액션이 `.claude/`, `CLAUDE.md`, `AGENTS.md` 등을 대상 브랜치의 것으로 되돌리고 시작한다. `issue_comment` 이벤트라 워크플로 파일도 `main` 의 것을 쓴다 |
| 워크플로를 고쳐 권한을 넓힌다 | `.github/` 수정을 금지한다. 액션의 push 명령은 그 PR 브랜치에만 올릴 수 있고, `main` 은 규칙(PR 필수, force push 금지, `ci-passed`)이 막는다 |
| 키나 토큰이 새어 나간다 | 테스트를 허용하면 Claude 가 고친 코드가 실행되므로 **완전히 막을 수는 없다**. 부르는 사람과 읽는 글을 좁히고, 키에 한도를 두고, GitHub 토큰은 실행이 끝나면 만료되는 앱 토큰만 쓴다. 실행 로그는 공개되므로 `show_full_output` 과 Actions 디버그 모드를 켜지 않는다 |
| 액션이 바뀌어 다르게 동작한다 | 태그 대신 커밋 해시로 고정하고 Dependabot 이 올리게 한다 |

## 정한 것
1. **트리거:** `issue_comment` 의 `created` 하나만. 코드 줄에 단 댓글과 이슈는 받지 않는다. Codex 의 줄 댓글은 PR 대화에 `@claude Codex 지적 고쳐줘` 라고 쓰면 읽는다
2. **GitHub 인증:** 공식 Claude GitHub App. 기본 `GITHUB_TOKEN` 으로 push 하면 CI 가 다시 돌지 않지만, 앱이 push 하면 돈다. 개인 토큰은 쓰지 않는다
3. **명령:** `acceptEdits` 모드에서 `AGENTS.md` 의 검사 명령만 허용한다. 기본값인 auto 모드는 목록에 없는 명령도 심사를 통과하면 실행된다
4. **커밋:** `bot_name`·`bot_id` 로 작성자를 저장소 소유자로 한다. 액션은 `Co-authored-by` 를 넣으라고 지시하므로 넣지 말라고 덧붙이고, 머지할 때 메시지를 직접 적는다(`AGENTS.md` 서명 규칙)
5. **비용 상한:** 한 번에 20분, 40턴, 5달러. 같은 PR 에서는 하나씩 돈다. 달마다의 한도는 키 쪽에서 건다(아래). Actions 시간은 공개 저장소라 무료다
6. **Codex 와의 반복:** 돌지 않는다. Claude 가 push 하면 `codex-review-on-push.yml` 이 `@codex review` 를 달고 Codex 가 리뷰하지만, 그 댓글들은 `@claude` 로 시작하지 않는다. 다음 수정은 사람이 다시 불러야 시작된다. `allowed_bots` 는 비워 둔다
7. **보안 지적과 머지:** `steward` 와 같다. 보안 지적은 닫지 않고, 머지는 사람이 한다

## 사용자가 고를 것: Claude 인증
| 방법 | 비용 | 새어 나갔을 때 |
|---|---|---|
| **전용 워크스페이스의 API 키(권장)** | 쓴 만큼 따로 낸다. 워크스페이스에 월 한도를 건다 | 한도까지만 쓰이고, 그 키만 지우면 된다 |
| 구독 토큰(`claude setup-token`) | 추가 비용 없이 구독 사용량을 나눠 쓴다 | 구독 사용량을 남이 쓴다. 금액 한도를 걸 수 없다 |
| 키 없이 연결(Workload Identity Federation) | API 키와 같다 | 저장된 키가 없어 가장 안전하다. Console 관리자 설정이 필요하다 |

## 사람이 할 일
1. Claude GitHub App 을 `klmin/chartline` 에만 설치한다
2. 위 인증 방법을 골라 한도를 걸고 저장소 secret 에 등록한다. 키는 채팅이나 커밋에 적지 않는다

## 워크플로 초안
```yaml
name: Claude

on:
  issue_comment:
    types: [created]

permissions: {}

jobs:
  claude:
    if: >-
      github.event.issue.pull_request
      && github.event.issue.state == 'open'
      && github.event.comment.user.login == 'klmin'
      && startsWith(github.event.comment.body, '@claude')
    # 조건은 잡에 건다. 워크플로에 걸면 @claude 가 아닌 댓글이 기다리던 실행을 밀어낸다
    concurrency:
      group: claude-${{ github.event.issue.number }}
      cancel-in-progress: false
    runs-on: ubuntu-latest
    timeout-minutes: 20
    permissions:
      contents: read
      pull-requests: read
      actions: read    # CI 결과 읽기
      id-token: write  # 앱 토큰 받기. 쓰기는 앱 토큰으로만 한다
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      # 여기에 ci.yml 과 같은 uv·pnpm 설치 단계(main 의 lock 파일 기준)
      - uses: anthropics/claude-code-action@bbf0250c9672175517039bce8e01e0ec1dfc7b23 # v1.0.298
        with:
          anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
          allow_fork_prs: "false"
          include_comments_by_actor: "klmin,chatgpt-codex-connector[bot]"
          bot_name: klmin
          bot_id: "30703188"
          claude_args: |
            --permission-mode acceptEdits
            --max-turns 40
            --max-budget-usd 5
            --allowedTools "Bash(uv run ruff:*),Bash(uv run mypy:*),Bash(uv run pytest:*),Bash(pnpm lint:*),Bash(pnpm typecheck:*),Bash(pnpm test:*),Bash(pnpm format:*)"
            --disallowedTools "Edit(.github/**),Write(.github/**),WebFetch,WebSearch"
            --append-system-prompt "AGENTS.md 를 따른다. 지적은 재현한 뒤에만 고친다. 커밋에 Co-authored-by 를 넣지 않는다."
```

## 만들 때 확인할 것
시험용 PR 하나에서 본다. 하나라도 다르면 이 문서를 고치고 다시 확인받는다.
- [ ] 다른 계정의 댓글, `@claude` 가 문장 중간에 있는 댓글, fork PR 에서 돌지 않는다
- [ ] Claude 가 push 한 뒤 CI 와 Codex 리뷰가 새 head 에서 돌고, 그 뒤로 저절로 이어지지 않는다
- [ ] 커밋 작성자가 저장소 소유자이고 서명이 없다. `main` 규칙의 "출처가 확인되지 않은 변경은 추가 승인" 설정이 머지를 막지 않는다
- [ ] 허용하지 않은 명령과 `.github/` 수정이 거부된다. 초안의 최소 권한으로 동작한다
- [ ] 턴·금액 한도에서 멈춘다. 공개 로그에 키나 도구 출력 전체가 남지 않는다
- [ ] 의존성을 바꾼 PR 에서 검사가 도는지(설치는 `main` 기준이다)
