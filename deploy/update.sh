#!/usr/bin/env bash
# 새 이미지가 있으면 앱을 바꾼다. 켜지지 않으면 이전 이미지로 되돌리고, 그 이미지는 다시 시도하지 않는다.
# chartline-update.timer 가 몇 분마다 부른다. 처음 설치할 때도 쓴다
set -euo pipefail
cd "$(dirname "$0")"

latest=${IMAGE:-ghcr.io/klmin/chartline:latest}
current=chartline:current
failed_file=.failed-image

id() { docker image inspect --format '{{.Id}}' "$1" 2>/dev/null || true; }
start() { docker compose up --detach --wait --wait-timeout "${WAIT_SECONDS:-120}" app; }

docker pull --quiet "$latest" >/dev/null
new=$(id "$latest")
old=$(id "$current")
if [ "$new" = "$old" ] || [ "$new" = "$(cat "$failed_file" 2>/dev/null)" ]; then
  exit 0
fi

docker tag "$latest" "$current"
if start; then
  echo "바꿨다: $new"
  rm -f "$failed_file"
  docker image prune --force >/dev/null
  exit 0
fi

echo "켜지지 않는다: $new" >&2
docker compose logs --tail 50 app >&2
echo "$new" >"$failed_file"
if [ -n "$old" ]; then
  docker tag "$old" "$current"
  start
  echo "되돌렸다: $old" >&2
fi
exit 1
