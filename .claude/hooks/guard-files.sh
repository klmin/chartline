#!/usr/bin/env bash
# PreToolUse(Edit|Write): AI 가 직접 고치면 안 되는 파일을 막는다(exit 2, 사유는 stderr 로 AI 에게 전달).
#   1) lock 파일(backend/uv.lock, frontend/pnpm-lock.yaml) — uv add/remove, pnpm add/remove 로만 바꾼다.
#      손으로 고치면 해시·해석 결과가 어긋나 CI(uv sync --locked, pnpm install --frozen-lockfile)가 실패한다.
#   2) 생성 API 타입(frontend/src/lib/api/generated/) — 백엔드 openapi.json 에서 openapi-typescript 로만 만든다(H7).
# 한계: Bash(sed -i, 리다이렉트 등)로 고치는 것은 guard-bash.sh 가 맡는다. 최종 방어는 CI 다.
set -u
. "$(dirname "$0")/lib.sh"

file=$(tool_input file_path) || fail_closed
block() { echo "$1" >&2; exit 2; }

case "$file" in
  */uv.lock|*/pnpm-lock.yaml)
    block "lock 파일(${file##*/})은 직접 고치지 않습니다. 'cd backend && uv add/remove …' 또는 'cd frontend && pnpm add/remove …' 로 바꾸세요." ;;
  */frontend/src/lib/api/generated/*)
    block "생성 API 타입은 직접 고치지 않습니다. 백엔드 스키마를 고친 뒤 생성 스크립트로 다시 만드세요(AGENTS.md 명령어)." ;;
esac
exit 0
