#!/usr/bin/env bash
# 훅 공용: stdin 의 훅 입력 JSON 에서 tool_input 필드를 꺼낸다. jq → python3 순으로 시도한다.
# 둘 다 쓸 수 없으면 1 을 돌려준다(예: Xcode 도구가 없는 macOS 의 python3 스텁, Windows Git Bash).
# 막는 훅(guard-*)은 이때 판단할 수 없으므로 막고, 막지 않는 훅(format·remind)은 그냥 넘어간다.
hook_input=$(cat)

tool_input() {
  if command -v jq >/dev/null 2>&1; then
    jq -er --arg k "$1" '.tool_input[$k] // ""' <<< "$hook_input" 2>/dev/null && return 0
  fi
  if command -v python3 >/dev/null 2>&1 && python3 -c 'pass' >/dev/null 2>&1; then
    python3 -c 'import json,sys; v=json.loads(sys.argv[1]).get("tool_input",{}).get(sys.argv[2]); print("" if v is None else v)' \
      "$hook_input" "$1" 2>/dev/null && return 0
  fi
  return 1
}

# 막는 훅용: 입력을 못 읽으면 막는다. $(...) 안에서 exit 하면 서브셸만 끝나므로 호출하는 쪽에서 쓴다
#   file=$(tool_input file_path) || fail_closed
fail_closed() {
  echo "훅 입력을 읽지 못해 안전을 위해 막았습니다. jq 나 python3 를 설치하세요(.claude/hooks/lib.sh)." >&2
  exit 2
}

# 저장소 안 상대 경로. symlink 를 거친 경로(/var ↔ /private/var 등)도 git 기준으로 계산한다
repo_rel() {
  local dir; dir=$(dirname "$1")
  [ -d "$dir" ] || return 1
  local prefix; prefix=$(git -C "$dir" rev-parse --show-prefix 2>/dev/null) || return 1
  echo "${prefix}$(basename "$1")"
}

# 기준 main ref: origin/main 이 없으면 다른 원격의 main 을 찾는다
main_ref() {
  git -C "$1" rev-parse --verify -q origin/main >/dev/null 2>&1 && { echo origin/main; return 0; }
  git -C "$1" for-each-ref --format='%(refname:short)' 'refs/remotes/*/main' | head -1 | grep . || return 1
}
