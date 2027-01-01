#!/usr/bin/env bash
# 배포 설정을 실제로 켜 본다: 처음 설치, 화면과 API, 깨진 이미지에서 되돌리기. 이미지(chartline:test)를 먼저 만들어 둔다
# 서버에서 돌리지 않는다. 끝나면 컨테이너와 볼륨을 지운다
set -euo pipefail
cd "$(dirname "$0")"

export COMPOSE_FILE=compose.yml:compose.test.yml
export SITE_ADDRESS=http://localhost IMAGE=localhost:5000/chartline:latest WAIT_SECONDS=60
site=http://localhost:18080
if [ -n "$(docker image ls --quiet chartline:current)" ]; then
  echo "chartline:current 가 이미 있다. 서버라면 돌리지 않는다" >&2
  exit 1
fi
cleanup() {
  docker compose down --volumes >/dev/null 2>&1 || true
  docker rm --force chartline-registry >/dev/null 2>&1 || true
  docker image rm --force chartline:current chartline:good "$IMAGE" >/dev/null 2>&1 || true
  rm -f .failed-image
}
trap cleanup EXIT

running() { docker inspect --format '{{.Image}}' "$(docker compose ps --quiet app)"; }
get() { curl --fail --silent --show-error --noproxy '*' --retry 10 --retry-all-errors --retry-delay 1 "$site$1"; }
contains() { get "$1" | grep --quiet -- "$2" || { echo "$1 에 '$2' 가 없다" >&2; exit 1; }; }

docker run --detach --name chartline-registry --publish 127.0.0.1:5000:5000 registry:2 >/dev/null
until curl --silent --noproxy '*' --output /dev/null localhost:5000/v2/; do sleep 1; done

echo "== 처음 설치"
docker tag chartline:test "$IMAGE" && docker push --quiet "$IMAGE" >/dev/null
./update.sh
docker compose up --detach
good=$(running)
contains /health '"chartline"'
contains / '<title>'
contains '/chart?code=AAPL' noindex
contains /robots.txt 'Disallow: /api/'
contains /api/formulas '"'
headers=$(curl --silent --noproxy '*' --head --header 'Accept-Encoding: gzip' "$site/")
grep --quiet --ignore-case 'content-encoding: gzip' <<<"$headers" || { echo "압축하지 않는다" >&2; exit 1; }

echo "== 깨진 이미지는 되돌린다"
printf 'FROM chartline:test\nCMD ["false"]\n' | docker build --quiet --tag "$IMAGE" - >/dev/null
docker push --quiet "$IMAGE" >/dev/null
if ./update.sh; then echo "깨진 이미지인데 성공했다" >&2; exit 1; fi
[ "$(running)" = "$good" ]
contains /health '"chartline"'

echo "== 같은 이미지를 다시 시도하지 않는다"
./update.sh
[ "$(running)" = "$good" ]

echo "== 바꾸다 끊겨도 다음에 맞춘다"
docker tag "$IMAGE" chartline:current
docker compose up --detach app
./update.sh
[ "$(running)" = "$good" ]
contains /health '"chartline"'
echo "통과"
