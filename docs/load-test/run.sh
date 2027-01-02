#!/usr/bin/env bash
# 요청을 계속 보내면서 배포해 실패를 세고, 초당 몇 건까지 받는지 잰다. 5분쯤 걸린다
#   docker build -t chartline:test . && docs/load-test/run.sh <결과를 둘 폴더>
# 다른 이미지로 재려면 BASE=<이미지>. 이 PC 의 Docker 만 쓴다. 서버에서 돌리지 않는다
set -euo pipefail
[ $# = 1 ] || { echo "결과를 둘 폴더를 적는다" >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
cd "$(dirname "$0")"

release=../../deploy/gcp/release.sh
base=${BASE:-chartline:test}
image=localhost:5001/chartline
work=$(mktemp --directory)
if [ -n "$(docker ps --all --quiet --filter name='^chartline-(blue|green|db|load-registry|load-lb|load-k6)$')$(docker volume ls --quiet --filter name='^chartline-db$')" ]; then
  echo "시험에 쓸 이름의 컨테이너나 볼륨이 이미 있다. 서버라면 돌리지 않는다" >&2
  exit 1
fi
cleanup() {
  docker rm --force --volumes chartline-load-k6 chartline-blue chartline-green chartline-db chartline-load-lb chartline-load-registry >/dev/null 2>&1 || true
  docker volume rm chartline-db >/dev/null 2>&1 || true
  docker network rm chartline-db >/dev/null 2>&1 || true
  docker image rm --force "$image:v1" "$image:v2" "$image:bad" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT
trap 'exit 130' INT TERM # 하던 배포가 끝난 뒤에 치운다. 바로 치우면 남은 release.sh 가 다음 시험의 컨테이너를 내린다

mkdir "$work/state"
echo '# 키 없이 켠다' >"$work/env"
export PATH="$PWD/bin:$PATH" STATE="$work/state" ENV_FILE="$work/env" DB_ENV="$work/db.env" AUTH_KEY="$work/auth.pem" PUSH_KEY="$work/push.pem"

docker run --detach --name chartline-load-registry --publish 127.0.0.1:5001:5000 registry:2 >/dev/null
until curl --silent --noproxy '*' --output /dev/null localhost:5001/v2/; do sleep 1; done
for version in v1 v2; do
  docker build --quiet --label "version=$version" --tag "$image:$version" --file - --build-arg "BASE=$base" . >/dev/null <<'D'
ARG BASE
FROM $BASE
COPY app.py /app/loadapp.py
CMD ["uvicorn", "--factory", "loadapp:create", "--host", "0.0.0.0", "--forwarded-allow-ips", "*", "--no-access-log", "--timeout-keep-alive", "620"]
D
done
printf 'FROM %s\nCMD ["false"]\n' "$base" | docker build --quiet --tag "$image:bad" - >/dev/null
for version in v1 v2 bad; do docker push --quiet "$image:$version" >/dev/null; done
docker run --detach --name chartline-load-lb --network host --volume "$PWD/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro" haproxy:3.0-alpine >/dev/null
sleep 1

DRAIN_SECONDS=0 SETTLE_SECONDS=0 $release "$image:v1"
docker exec --interactive "chartline-$(ls "$STATE")" python - <seed.py >"$work/tokens.txt"

# load <이름> <초당 건수> <시간> [k6 에 줄 것]
load() {
  docker run --rm --name chartline-load-k6 --network host --user 0 --volume "$work/tokens.txt:/work/tokens.txt:ro" --volume "$PWD/k6.js:/work/k6.js:ro" --volume "$out:/out" \
    --env "RATE=$2" --env "DURATION=$3" "${@:4}" grafana/k6:2.4.0 run --quiet --summary-export "/out/$1.json" /work/k6.js >"$out/$1.log" 2>&1
}
report() {
  jq --raw-output --arg name "$1" '.metrics | "\($name): \(.http_reqs.count)건, 실패 \(.bad.count // 0), 못 보냄 \(.dropped_iterations.count // 0), p95 \(.http_req_duration["p(95)"] | round)ms, p99 \(.http_req_duration["p(99)"] | round)ms"' "$out/$1.json"
}

load warm 20 5s # 시세를 캐시에 넣는다
echo "== 블루그린 2회와 켜지지 않는 이미지 1회"
load deploy 50 185s --env SLOW=1 &
pid=$!
sleep 4
for version in v2 v1; do
  SECONDS=0
  $release "$image:$version"
  echo "$version: ${SECONDS}초"
done
if WAIT_SECONDS=5 $release "$image:bad" 2>/dev/null; then
  echo "켜지지 않는 이미지가 배포됐다" >&2
  exit 1
fi
wait "$pid"
report deploy

echo "== 비교: 기다리게 하는 것 없이 컨테이너만 다시 띄우기"
load naive 50 40s &
pid=$!
sleep 8
docker restart --timeout 30 "chartline-$(ls "$STATE")" >/dev/null
wait "$pid"
report naive
grep --only-matching 'BAD [^ ]*' "$out/naive.log" | sed --quiet '1p;$p'

echo "== 초당 건수"
for rate in 100 200 300 400; do
  load "r$rate" "$rate" 10s &
  pid=$!
  sleep 6
  docker stats --no-stream --format 'CPU {{.CPUPerc}}, 메모리 {{.MemUsage}}' "chartline-$(ls "$STATE")"
  wait "$pid"
  report "r$rate"
done
