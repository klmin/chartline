#!/usr/bin/env bash
# PostToolUse(Edit|Write): 고친 파일 하나만 포맷한다. 포맷 실패로 작업을 막지 않는다(실패하면 stderr 에 한 줄 남김).
#   backend(py)                               → import 정렬(ruff check --fix --select I) + ruff format. 다른 자동 수정은 하지 않는다
#                                               (편집 도중 아직 안 쓴 import 를 F401 로 지우지 않게). backend/.venv 가 없으면 건너뜀
#   frontend(ts·tsx·js·mjs·cjs·css·json·md)    → prettier. node_modules 가 없으면 건너뜀(pnpm install 먼저)
set -u
. "$(dirname "$0")/lib.sh"

file=$(tool_input file_path) || exit 0

case "$file" in
  */node_modules/*|*/.venv/*|*/frontend/src/lib/api/generated/*|*/pnpm-lock.yaml) exit 0 ;;
  */backend/*.py)
    backend=${file%/backend/*}/backend
    [ -x "$backend/.venv/bin/ruff" ] || exit 0
    # backend 에서 돌린다 — 다른 곳에서 --config 로 돌리면 src 기준이 바뀌어 app 을 서드파티로 보고 import 순서를 뒤집는다
    (cd "$backend" && .venv/bin/ruff check --fix --select I --quiet "$file" && .venv/bin/ruff format --quiet "$file") >&2 \
      || echo "[format] ruff 실패: ${file##*/} (작업은 계속한다)" >&2 ;;
  */frontend/*.ts|*/frontend/*.tsx|*/frontend/*.js|*/frontend/*.mjs|*/frontend/*.cjs|*/frontend/*.css|*/frontend/*.json|*/frontend/*.md)
    front=${file%/frontend/*}/frontend
    [ -x "$front/node_modules/.bin/prettier" ] || exit 0
    (cd "$front" && node_modules/.bin/prettier --write --log-level warn --ignore-unknown "$file") >&2 \
      || echo "[format] prettier 실패: ${file##*/} (작업은 계속한다)" >&2 ;;
esac
exit 0
