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
# glob 이 .env 류 파일 이름과 맞을 수 있는지: 0 이면 맞음. python3 가 없으면 판단할 수 없어 막는다
glob_hits_secret() {
  command -v python3 >/dev/null 2>&1 || return 0
  python3 - "$1" <<'PY'
import fnmatch, re, sys

LIMIT = 64
def braces(word):
    m = re.search(r"\{([^{}]*,[^{}]*)\}", word)
    if not m:
        return [word]
    return [w for part in m.group(1).split(",") for w in braces(word[:m.start()] + part + word[m.end():])]

# 대표 이름. rg 의 -g 는 숨김·.gitignore 무시보다 우선하고 '*' 는 맨 앞의 점도 맞추므로, 점으로 시작하지 않는 패턴('*', '*.env')도 본다
SECRETS = (".env", ".env.local", ".env.dev", ".env.development", ".env.prod", ".env.production", ".env.staging", ".env.test",
           ".env.development.local", ".env.production.local")
patterns = braces(sys.argv[1])
if len(patterns) > LIMIT:
    sys.exit(0)  # 다 볼 수 없으면 막는다
for pattern in patterns:
    name = pattern.rstrip("/").rsplit("/", 1)[-1].replace("[^", "[!")
    if any(fnmatch.fnmatchcase(secret, name) for secret in SECRETS):
        sys.exit(0)
sys.exit(1)
PY
}
block() { echo "$1 은 비밀값이 있을 수 있어 읽지 않습니다. 필요한 키는 .env.example 로 확인하고, 로컬 값만 채우세요. 비밀값은 사람에게 요청하세요." >&2; exit 2; }

# Read: file_path / Grep: path(검색 대상 파일·폴더), glob(파일 패턴)
for field in file_path path glob; do
  value=$(tool_input "$field") || fail_closed
  [ -n "$value" ] || continue
  is_secret_env "$value" && block "${value##*/}"
  # Grep glob 은 패턴이라 실제로 .env 류와 맞을 수 있는지 본다(중괄호 확장 후 마지막 조각을 fnmatch).
  # '*' 처럼 넓은 패턴도 .env 를 고르므로 막는다(rg 의 glob 은 숨김·.gitignore 무시보다 우선한다)
  if [ "$field" = glob ]; then
    glob_hits_secret "$value" && block "$value"
  fi
done
exit 0
