#!/usr/bin/env bash
# 블루그린을 실제 컨테이너로 돌려 본다. gcloud 는 가짜로 바꾸고 서버 대신 이 PC 의 Docker 를 쓴다
# 이미지(chartline:test)를 먼저 만들어 둔다. 서버에서 돌리지 않는다
set -euo pipefail
cd "$(dirname "$0")"

tmp=$(mktemp --directory)
image=localhost:5001/chartline
cleanup() {
  docker rm --force chartline-blue chartline-green chartline-db chartline-registry-gcp >/dev/null 2>&1 || true
  docker volume rm chartline-db >/dev/null 2>&1 || true
  docker network rm chartline-db >/dev/null 2>&1 || true
  docker image rm --force "$image:good" "$image:bad" "$image:stuck" "$image:old" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
if [ -n "$(docker ps --all --quiet --filter name='^chartline-(blue|green|db)$')$(docker volume ls --quiet --filter name='^chartline-db$')" ]; then
  echo "chartline-blue, green, db 가운데 이미 있는 것이 있다. 서버라면 돌리지 않는다" >&2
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
  "secrets versions access")
    cat "$STATE.secret" 2>/dev/null ;;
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
    done | jq --slurp .
    if [ -e "$STATE/dies" ]; then eval "$(<"$STATE/dies")" >/dev/null; fi ;;
esac
FAKE
chmod +x "$tmp/bin/gcloud"
export PATH="$tmp/bin:$PATH" STATE="$tmp/state" ENV_FILE="$tmp/env" DB_ENV="$tmp/db.env" AUTH_KEY="$tmp/auth.pem" PUSH_KEY="$tmp/push.pem"
export DRAIN_SECONDS=0 SETTLE_SECONDS=0 POLL_SECONDS=1 HEALTH_TRIES=3 WAIT_SECONDS=30

docker run --detach --name chartline-registry-gcp --publish 127.0.0.1:5001:5000 registry:2 >/dev/null
until curl --silent --noproxy '*' --output /dev/null localhost:5001/v2/; do sleep 1; done
docker tag chartline:test "$image:good" && docker push --quiet "$image:good" >/dev/null
printf 'FROM chartline:test\nCMD ["false"]\n' | docker build --quiet --tag "$image:bad" - >/dev/null
docker push --quiet "$image:bad" >/dev/null
printf 'FROM chartline:test\nUSER root\nRUN echo "raise SystemExit(1)" >app/migrations/env.py\nUSER nobody\n' | docker build --quiet --tag "$image:stuck" - >/dev/null
docker push --quiet "$image:stuck" >/dev/null
printf 'FROM chartline:test\nUSER root\nRUN rm "$(command -v alembic)"\nUSER nobody\n' | docker build --quiet --tag "$image:old" - >/dev/null
docker push --quiet "$image:old" >/dev/null

# 붙은 쪽과 돌고 있는 컨테이너가 모두 $1 하나인지
only() {
  local on running
  on=$(ls "$STATE") running=$(docker ps --format '{{.Names}}' --filter name='^chartline-(blue|green)$')
  [ "$on" = "$1" ] && [ "$running" = "chartline-$1" ] || { echo "$1 만 있어야 한다: 붙음=$on 실행=$running" >&2; exit 1; }
}
sql() { docker exec chartline-db psql --username chartline --quiet --tuples-only --no-align --command "$1"; }
fails() { if ./release.sh "$1"; then echo "실패해야 한다" >&2; exit 1; fi; }

echo "== 설정이 없으면 시작하지 않는다"
fails "$image:good"
[ -z "$(ls "$STATE")" ]
echo "== 처음"
touch "$ENV_FILE"
./release.sh "$image:good"
only blue
[ "$(stat --format %a "$DB_ENV" "$AUTH_KEY" "$PUSH_KEY" | uniq)" = 600 ]
auth() { curl --fail --silent --noproxy '*' --header 'Cookie: __Host-session=none' "http://localhost:$1/api/auth/$2"; }
[ "$(auth 8001 me)" = '{"login_enabled":true,"user":null}' ] # DB 에서 세션을 찾아 본 답이다
jwks=$(auth 8001 jwks)
push_key=$(cat "$PUSH_KEY")
[ -z "$(docker port chartline-db)" ]
sql "insert into users (id, issuer, subject, nickname) values (gen_random_uuid(), 'i', 's', 'n')"
echo "== 바꾸기: 쓰지 않는 옛 이미지를 지우고 받는다"
docker pull --quiet "$image:bad" >/dev/null
./release.sh "$image:good"
only green
[ -z "$(docker images --quiet "$image:bad")" ]
[ "$(auth 8002 jwks)" = "$jwks" ] # 배포해도 키가 바뀌지 않는다
[ "$(docker exec chartline-green printenv PUSH_PRIVATE_KEY)" = "$push_key" ]
echo "== 설정은 Secret Manager 의 것을 먼저 쓴다"
setting() { docker exec "chartline-$1" printenv "$2"; }
echo 'BLS_API_KEY=server' >"$ENV_FILE"
cat >"$STATE.secret" <<'ENV'
# 설명
BLS_API_KEY="a b$(false)=="  # 셸로 실행하지 않는다
BEA_API_KEY= c==   # 뒤의 설명

ADMIN_SUBJECTS='1,2'
ENV
log=$(./release.sh "$image:good" 2>&1)
only blue
[ "$(setting blue BLS_API_KEY)" = 'a b$(false)==' ]
[ "$(setting blue BEA_API_KEY)" = 'c==' ]
[ "$(setting blue ADMIN_SUBJECTS)" = '1,2' ]
[[ $log != *'c=='* ]]
echo "== 설정이 틀리면 값을 찍지 않고 멈춘다"
for wrong in 'private value' 'BLS_API_KEY="private' 'BLS_API_KEY="private" value'; do
  echo "$wrong" >"$STATE.secret"
  if log=$(./release.sh "$image:good" 2>&1); then echo "실패해야 한다" >&2; exit 1; fi
  [[ $log == *'1번째 줄'* && $log != *private* ]]
done
only blue
echo "== 읽지 못하면 서버의 .env 를 쓴다"
rm "$STATE.secret"
./release.sh "$image:good"
only green
[ "$(setting green BLS_API_KEY)" = server ]
echo "== 켜지지 않는 이미지"
WAIT_SECONDS=3 fails "$image:bad"
only green
echo "== 마이그레이션이 실패하는 이미지"
fails "$image:stuck"
only green
# 실패하는 상황을 만드는 파일: sick 비정상, full 붙이기 실패, broken 붙은 쪽 조회 실패
for trouble in sick full broken; do
  echo "== $trouble"
  touch "$STATE/$trouble"
  fails "$image:good"
  rm "$STATE/$trouble"
  only green
done
echo "== 정상이 된 뒤에 죽는 새 쪽: 옛 쪽을 내리지 않는다"
for death in 'docker rm --force chartline-blue' "docker exec chartline-blue sh -c 'kill 1'; sleep 5"; do # 뒤의 것은 죽었다가 다시 켜진다
  echo "$death" >"$STATE/dies"
  fails "$image:good"
  rm "$STATE/dies"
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
echo "== 되돌리기: DB 를 넣기 전의 이미지"
./release.sh "$image:old"
only green
echo "== 되돌리기: DB 가 이미지보다 새것"
sql "update alembic_version set version_num = 'later'"
./release.sh "$image:good"
only blue
echo "== 여러 번 바꿔도 DB 는 그대로다"
[ "$(sql 'select count(*) from users')" = 1 ]
echo "통과"
