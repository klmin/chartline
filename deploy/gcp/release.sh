#!/usr/bin/env bash
# API 를 블루그린으로 바꾼다(ADR 0037). GitHub Actions 와 Cloud Shell 에서 쓴다
#   release.sh ghcr.io/klmin/chartline:<커밋>
# 쉬는 쪽에 띄워 로드 밸런서가 정상으로 볼 때까지 옛 쪽을 건드리지 않는다
set -euo pipefail
cd "$(dirname "$0")"

image=$1
vm=${VM:-chartline}
export CLOUDSDK_COMPUTE_ZONE=${ZONE:-asia-northeast3-a}
declare -A ports=([blue]=8001 [green]=8002)

on_vm() { gcloud compute ssh "$vm" --tunnel-through-iap --quiet --ssh-key-expire-after=10m --command "sudo bash -s -- $*" <slot.sh; }
neg() { gcloud compute network-endpoint-groups "$@"; }
endpoint() { neg list-network-endpoints "chartline-$1" --format='value(networkEndpoint.port)'; }
attach() { neg update "chartline-$1" --add-endpoint "instance=$vm,port=${ports[$1]}"; }
detach() { neg update "chartline-$1" --remove-endpoint "instance=$vm,port=${ports[$1]}"; }
health() { gcloud compute backend-services get-health chartline-api --global --format=json; }
# healthy <이름> <health 의 결과>
healthy() {
  jq --exit-status --argjson port "${ports[$1]}" \
    'any(.[].status.healthStatus[]?; .port == $port and .healthState == "HEALTHY")' <<<"$2" >/dev/null
}
# 로드 밸런서에서 떼고, 처리하던 요청이 끝나기를 기다렸다가 내린다
retire() {
  local port
  port=$(endpoint "$1")
  if [ -n "$port" ]; then
    detach "$1"
    sleep "${DRAIN_SECONDS:-35}"
  fi
  on_vm stop "$1"
}

[[ $image =~ ^[a-z0-9./:_-]+$ ]] || { echo "이미지 이름이 이상하다: $image" >&2; exit 2; }

# 조회에 실패하면 여기서 멈춘다. 붙어 있지 않다고 잘못 알면 지금 쪽을 지우게 된다
blue=$(endpoint blue)
green=$(endpoint green)
if [ -n "$blue" ] && [ -n "$green" ]; then
  # 앞 배포가 바꾸다 끊겼다. 정상인 쪽만 남기고, 알 수 없으면 어느 쪽도 지우지 않는다
  now=$(health)
  if healthy blue "$now"; then live=blue
  elif healthy green "$now"; then live=green
  else echo "둘 다 붙어 있는데 정상인 쪽이 없다. 서버를 살핀 뒤 다시 한다" >&2; exit 1; fi
elif [ -n "$blue" ]; then live=blue
elif [ -n "$green" ]; then live=green
else live=''; fi
if [ "$live" = blue ]; then next=green; else next=blue; fi
echo "지금: ${live:-없음}, 새로: $next ($image)"
if [ -n "$blue" ] && [ -n "$green" ]; then retire "$next"; fi

on_vm start "$next" "${ports[$next]}" "$image"
undo() {
  echo "$1. 새 쪽($next)을 지운다. 지금 쪽(${live:-없음})은 그대로다" >&2
  retire "$next" || true
  exit 1
}
wait_healthy() {
  local now
  for _ in $(seq "${HEALTH_TRIES:-36}"); do
    if now=$(health) && healthy "$next" "$now"; then return; fi
    sleep "${POLL_SECONDS:-5}"
  done
  return 1
}
attach "$next" || undo "로드 밸런서에 붙이지 못했다"
wait_healthy || undo "로드 밸런서가 $next 를 정상으로 보지 않는다"
sleep "${SETTLE_SECONDS:-15}" # 모든 거점에 퍼지기를 기다린다

if [ -n "$live" ]; then retire "$live"; fi
echo "바꿨다: $next"
