#!/usr/bin/env bash
# PreToolUse(Read|Grep): .env 와 그 변형(.env.local, .env.prod 등)을 AI 가 읽거나 검색하지 못하게 막는다. .env.example 등 예시 파일은 허용.
# 내용이 모델 맥락·대화 기록에 들어가고 코드·커밋에 옮겨 적힐 수 있어서다.
# 앱·docker compose 가 실행 중에 읽는 것은 막지 않는다(프로그램이 읽지 AI 가 읽는 게 아니다).
# 한계: Bash(cat 등)로 읽는 것은 이 훅에 걸리지 않는다 — AGENTS.md 지침으로 막는다. 자주 쓰는 이름은 settings.json 의 deny 로도 막는다.
set -u
. "$(dirname "$0")/lib.sh"

is_secret_env() {
  case "${1##*/}" in
    .env.example|.env.sample|.env.template) return 1 ;;
    .env|.env.*) return 0 ;;
  esac
  return 1
}
block() { echo "$1 은 비밀값이 있을 수 있어 읽지 않습니다. 필요한 키는 .env.example 로 확인하고, 로컬 값만 채우세요. 비밀값은 사람에게 요청하세요." >&2; exit 2; }

# Read: file_path / Grep: path(검색 대상 파일·폴더), glob(파일 패턴)
for field in file_path path glob; do
  value=$(tool_input "$field") || fail_closed
  [ -n "$value" ] || continue
  is_secret_env "$value" && block "${value##*/}"
  # Grep glob 은 패턴이라 .env 가 들어가면 막는다(예시 파일만 고르는 패턴은 허용)
  if [ "$field" = glob ]; then
    case "$value" in
      *example*|*sample*|*template*) ;;
      *.env*) block "$value" ;;
    esac
  fi
done
exit 0
