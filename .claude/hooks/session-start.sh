#!/usr/bin/env bash
# SessionStart: git 훅(.githooks/pre-push)을 켜고, 의존성이 설치돼 있는지 알려 준다. 실패해도 세션은 막지 않는다.
# core.hooksPath 는 비어 있을 때만 켠다 — 개발자가 따로 둔 훅 경로는 덮어쓰지 않고 안내만 한다.
set -u
root=${CLAUDE_PROJECT_DIR:-.}

if [ -d "$root/.githooks" ]; then
  # 조회는 모든 범위(전역·시스템 포함)에서 한다 — 전역으로 둔 개인·조직 훅 경로도 덮어쓰지 않는다. 쓸 때만 저장소 범위
  current=$(git -C "$root" config core.hooksPath 2>/dev/null || true)
  if [ -n "$current" ] && [ "$current" != ".githooks" ]; then
    echo "core.hooksPath 가 '$current' 로 설정돼 있어 바꾸지 않았습니다. 저장소 pre-push 검사(.githooks/pre-push)를 쓰려면 그 훅에서 함께 부르세요."
  elif [ -z "$current" ] && git -C "$root" config --local core.hooksPath .githooks 2>/dev/null; then
    echo "git 훅을 켰습니다(core.hooksPath=.githooks) — push 전에 .githooks/pre-push 가 바뀐 쪽을 검사합니다."
  fi
fi

[ -d "$root/backend" ] && [ ! -d "$root/backend/.venv" ] \
  && echo "백엔드 의존성이 없습니다: 'cd backend && uv sync' (포맷 훅·pre-push 검사가 건너뛰거나 실패합니다)"
[ -d "$root/frontend" ] && [ ! -d "$root/frontend/node_modules" ] \
  && echo "프론트 의존성이 없습니다: 'cd frontend && pnpm install' (포맷 훅·pre-push 검사가 건너뛰거나 실패합니다)"
exit 0
