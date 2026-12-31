#!/usr/bin/env bash
# 블루그린을 실제 컨테이너로 돌려 본다. gcloud 는 가짜로 바꾸고 서버 대신 이 PC 의 Docker 를 쓴다
# 이미지(chartline:test)를 먼저 만들어 둔다. 서버에서 돌리지 않는다
set -euo pipefail
cd "$(dirname "$0")"

tmp=$(mktemp --directory)
image=localhost:5001/chartline
cleanup() {
  docker rm --force chartline-blue chartline-green chartline-registry-gcp >/dev/null 2>&1 || true
  docker image rm --force "$image:good" "$image:bad" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
if [ -n "$(docker ps --all --quiet --filter name='^chartline-(blue|green)$')" ]; then
  echo "chartline-blue 나 green 이 이미 있다. 서버라면 돌리지 않는다" >&2
  exit 1
fi
trap cleanup EXIT

# 붙은 쪽은 $STATE 의 파일로 둔다. sudo 와 이미지 정리는 이 PC 를 건드리므로 뺀다
mkdir "$tmp/bin" "$tmp/state"
cat >"$tmp/bin/gcloud" <<'FAKE'
#!/usr/bin/env bash
set -euo pipefail
slot=${4#chartline-}
case "$1 $2 $3" in
  "compute ssh "*)
    command=${*: -1}
    sed '/docker image prune/d' | bash -s -- ${command#sudo bash -s -- } ;;
  "compute network-endpoint-groups list-network-endpoints")
    [ ! -e "$STATE/broken" ] || exit 1
    cat "$STATE/$slot" 2>/dev/null || true ;;
  "compute network-endpoint-groups update")
    case $5 in
      --add-endpoint) [ ! -e "$STATE/full" ] || exit 1; echo "${6##*port=}" >"$STATE/$slot" ;;
      --remove-endpoint) rm "$STATE/$slot" ;;
    esac ;;
  "compute backend-services get-health")
    [ ! -e "$STATE/blind" ] || exit 1
    for f in "$STATE"/blue "$STATE"/green; do
      [ -e "$f" ] || continue
      state=UNHEALTHY
      if [ ! -e "$STATE/sick" ] && curl --fail --silent --noproxy '*' --output /dev/null "http://localhost:$(<"$f")/health"; then state=HEALTHY; fi
      echo "{\"status\":{\"healthStatus\":[{\"port\":$(<"$f"),\"healthState\":\"$state\"}]}}"
    done | jq --slurp . ;;
esac
FAKE
chmod +x "$tmp/bin/gcloud"
export PATH="$tmp/bin:$PATH" STATE="$tmp/state" ENV_FILE="$tmp/none"
export DRAIN_SECONDS=0 SETTLE_SECONDS=0 POLL_SECONDS=1 HEALTH_TRIES=3 WAIT_SECONDS=30

docker run --detach --name chartline-registry-gcp --publish 127.0.0.1:5001:5000 registry:2 >/dev/null
until curl --silent --noproxy '*' --output /dev/null localhost:5001/v2/; do sleep 1; done
docker tag chartline:test "$image:good" && docker push --quiet "$image:good" >/dev/null
printf 'FROM chartline:test\nCMD ["false"]\n' | docker build --quiet --tag "$image:bad" - >/dev/null
docker push --quiet "$image:bad" >/dev/null

# 붙은 쪽과 돌고 있는 컨테이너가 모두 $1 하나인지
only() {
  local on running
  on=$(ls "$STATE") running=$(docker ps --format '{{.Names}}' --filter name='^chartline-(blue|green)$')
  [ "$on" = "$1" ] && [ "$running" = "chartline-$1" ] || { echo "$1 만 있어야 한다: 붙음=$on 실행=$running" >&2; exit 1; }
}
fails() { if ./release.sh "$1"; then echo "실패해야 한다" >&2; exit 1; fi; }

echo "== 처음"
./release.sh "$image:good"
only blue
echo "== 바꾸기"
./release.sh "$image:good"
only green
echo "== 켜지지 않는 이미지"
WAIT_SECONDS=3 fails "$image:bad"
only green
# 실패하는 상황을 만드는 파일: sick 비정상, full 붙이기 실패, broken 붙은 쪽 조회 실패
for trouble in sick full broken; do
  echo "== $trouble"
  touch "$STATE/$trouble"
  fails "$image:good"
  rm "$STATE/$trouble"
  only green
done
echo "== 둘 다 붙음: 정상인 쪽을 모르면 지우지 않는다"
echo 8001 >"$STATE/blue"
for trouble in sick blind; do
  touch "$STATE/$trouble"
  fails "$image:good"
  rm "$STATE/$trouble"
  [ "$(docker ps --quiet --filter name='^chartline-green$')" ]
done
echo "== 둘 다 붙음: 죽은 blue 를 바꾼다"
./release.sh "$image:good"
only blue
echo "통과"
