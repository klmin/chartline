#!/usr/bin/env bash
# 서버 안에서 blue 나 green 컨테이너를 켜고 끈다. release.sh 가 SSH 로 흘려보내므로 서버에 따로 두지 않는다
#   slot.sh start <이름> <포트> <이미지> | stop <이름>
set -euo pipefail

name=chartline-$2

case $1 in
  start)
    port=$3 image=$4
    set -a
    # 공공데이터포털 키. 없어도 켜진다
    if [ -f "${ENV_FILE:=/opt/chartline/deploy/.env}" ]; then . "$ENV_FILE"; fi
    set +a
    docker pull --quiet "$image" >/dev/null
    docker rm --force "$name" >/dev/null 2>&1 || true
    # 제한은 ../compose.yml 과 같다
    docker run --detach --name "$name" --publish "$port:8000" --env DATA_GO_KR_SERVICE_KEY \
      --memory 1g --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
      --restart unless-stopped --log-opt max-size=10m --log-opt max-file=3 "$image" >/dev/null
    for _ in $(seq "${WAIT_SECONDS:-60}"); do
      if curl --fail --silent --noproxy '*' --max-time 5 --output /dev/null "http://localhost:$port/health"; then exit 0; fi
      sleep 1
    done
    echo "켜지지 않는다: $image" >&2
    docker logs --tail 50 "$name" >&2 || true
    docker rm --force "$name" >/dev/null
    exit 1
    ;;
  stop)
    docker stop --time 30 "$name" >/dev/null 2>&1 || true
    docker rm --force "$name" >/dev/null 2>&1 || true
    docker image prune --all --force --filter until=72h >/dev/null
    ;;
  *) echo "모르는 명령: $1" >&2; exit 2 ;;
esac
