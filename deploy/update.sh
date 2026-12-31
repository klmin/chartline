#!/usr/bin/env bash
# 새 이미지가 있으면 앱을 바꾼다. 켜지지 않으면 이전 이미지로 되돌리고, 그 이미지는 다시 시도하지 않는다.
# chartline-update.timer 가 몇 분마다 부른다. 처음 설치할 때도 쓴다
set -euo pipefail
cd "$(dirname "$0")"

latest=${IMAGE:-ghcr.io/klmin/chartline:latest}
failed_file=.failed-image

id() { docker image inspect --format '{{.Id}}' "$1" 2>/dev/null || true; }
run() {
  docker tag "$1" chartline:current
  docker compose up --detach --wait --wait-timeout "${WAIT_SECONDS:-120}" app
}

docker compose config --quiet # 설정이 틀렸으면 이미지를 탓하지 않고 멈춘다
docker pull --quiet "$latest" >/dev/null
new=$(id "$latest")
good=$(id chartline:good) # 마지막으로 켜진 것을 확인한 이미지

if [ "$new" = "$good" ] || [ "$new" = "$(cat "$failed_file" 2>/dev/null)" ]; then
  # 앞 실행이 바꾸다 끊겼으면 여기서 맞춘다. 이미 돌고 있으면 아무 일도 하지 않는다
  if [ -n "$good" ]; then run "$good"; fi
  exit 0
fi

if run "$new"; then
  docker tag "$new" chartline:good
  rm -f "$failed_file"
  docker image prune --force >/dev/null
  echo "바꿨다: $new"
  exit 0
fi

echo "$new" >"$failed_file"
echo "켜지지 않는다: $new" >&2
docker compose logs --tail 50 app >&2 || true
if [ -n "$good" ]; then
  run "$good"
  echo "되돌렸다: $good" >&2
fi
exit 1
