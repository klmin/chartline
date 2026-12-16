# 생성 API 타입

백엔드 `openapi.json`(`backend/app/openapi_export.py` 가 내보냄)과 그것으로 `openapi-typescript` 가 만든 `schema.d.ts` 가 들어간다(`docs/todo/harness.md` H7). 다시 만들기: `cd frontend && pnpm api:generate`. 손으로 고치지 않는다 — Claude Code 훅(`.claude/hooks/guard-files.sh`, `guard-bash.sh`)이 막고, CI 가 재생성 결과와 비교한다.
