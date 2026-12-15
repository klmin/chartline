# 생성 API 타입

백엔드 `openapi.json` 에서 `openapi-typescript` 로 만드는 파일이 들어간다(`docs/todo/harness.md` H7). 손으로 고치지 않는다 — Claude Code 훅(`.claude/hooks/guard-files.sh`, `guard-bash.sh`)이 막고, CI 가 재생성 결과와 비교한다.
