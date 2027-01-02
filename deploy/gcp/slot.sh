#!/usr/bin/env bash
# 서버 안에서 blue 나 green 컨테이너를 켜고 끈다. release.sh 가 SSH 로 흘려보내므로 서버에 따로 두지 않는다
#   slot.sh start <이름> <포트> <이미지> | check <이름> <포트> | stop <이름>
set -euo pipefail

name=chartline-$2
db=chartline-db # 네트워크, 볼륨, 컨테이너의 이름

# DB 를 켜고 DATABASE_URL 을 정한다. 배포할 때 다시 만들지 않는다. 포트를 열지 않아 같은 네트워크의 앱만 닿는다(ADR 0038)
start_db() {
  local password
  # 비밀번호는 처음 켤 때 서버에서 만들고 밖으로 보내지 않는다
  if [ ! -s "${DB_ENV:=/opt/chartline/db.env}" ]; then
    password=$(openssl rand -hex 32)
    (umask 077 && echo "POSTGRES_PASSWORD=$password" >"$DB_ENV")
  fi
  . "$DB_ENV"
  export DATABASE_URL="postgresql+psycopg://chartline:$POSTGRES_PASSWORD@$db/chartline"
  docker network inspect "$db" >/dev/null 2>&1 || docker network create "$db" >/dev/null
  if docker container inspect "$db" >/dev/null 2>&1; then
    docker start "$db" >/dev/null
  else
    docker run --detach --name "$db" --network "$db" --volume "$db:/var/lib/postgresql/data" \
      --env-file "$DB_ENV" --env POSTGRES_USER=chartline \
      --memory 256m --security-opt no-new-privileges:true \
      --restart unless-stopped --log-opt max-size=10m --log-opt max-file=3 postgres:17-alpine >/dev/null
  fi
  for _ in $(seq "${WAIT_SECONDS:-60}"); do
    # 처음 준비하는 동안에는 소켓으로만 답한다
    if docker exec "$db" pg_isready --quiet --host 127.0.0.1 --username chartline; then return; fi
    sleep 1
  done
  # DB 의 로그에는 저장한 값이 남을 수 있다. Actions 의 로그는 누구나 보므로 찍지 않는다
  echo "DB 가 켜지지 않는다. 서버에서 docker logs $db 를 본다" >&2
  return 1
}

# 설정(키 등)을 환경변수로 내보낸다. 셸로 실행하지 않고 이름=값만 읽는다. Actions 의 로그는 누구나 보므로 틀린 줄은 번호만 찍는다
load_settings() {
  local text line name value number=0
  if [ -n "${SETTINGS:-}" ]; then
    text=$(base64 --decode <<<"$SETTINGS")
  elif [ -f "${ENV_FILE:=/opt/chartline/deploy/.env}" ]; then
    text=$(<"$ENV_FILE")
  else
    echo "설정이 없다. Secret Manager 의 chartline-env 나 서버의 $ENV_FILE 을 만든다. 넣을 키가 없으면 # 로 시작하는 설명 한 줄만 둔다" >&2
    return 1
  fi
  while IFS= read -r line || [ -n "$line" ]; do
    number=$((number + 1))
    line=${line%$'\r'}
    [[ $line =~ ^[[:space:]]*(#.*)?$ ]] && continue
    if [[ $line =~ ^[[:space:]]*(export[[:space:]]+)?([A-Z][A-Z0-9_]*)=[[:space:]]*(.*)$ ]]; then
      name=${BASH_REMATCH[2]} value=${BASH_REMATCH[3]}
    else
      echo "설정의 ${number}번째 줄이 이름=값이 아니다" >&2
      return 1
    fi
    if [[ $value =~ ^\"([^\"]*)\"[[:space:]]*(#.*)?$ || $value =~ ^\'([^\']*)\'[[:space:]]*(#.*)?$ ]]; then
      value=${BASH_REMATCH[1]}
    elif [[ $value == [\"\']* ]]; then
      echo "설정의 ${number}번째 줄은 따옴표가 맞지 않는다" >&2
      return 1
    else
      value=${value%%[[:space:]]#*}
      value=${value%"${value##*[![:space:]]}"}
    fi
    export "$name=$value"
  done <<<"$text"
}

# 인증 서버에 chartline 임을 보이는 키. 처음 한 번 서버에서 만든다. 공개키는 앱이 /api/auth/jwks 로 준다
load_auth_key() {
  if [ ! -s "${AUTH_KEY:=/opt/chartline/auth.pem}" ]; then
    (umask 077 && openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$AUTH_KEY")
  fi
  AUTH_PRIVATE_KEY=$(cat "$AUTH_KEY")
  export AUTH_PRIVATE_KEY
}

# 가격 알림을 보내는 서버임을 푸시 서버에 보이는 키(ADR 0053). 잃으면 기기마다 알림을 다시 켜야 한다
load_push_key() {
  if [ ! -s "${PUSH_KEY:=/opt/chartline/push.pem}" ]; then
    (umask 077 && openssl genpkey -quiet -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$PUSH_KEY")
  fi
  PUSH_PRIVATE_KEY=$(cat "$PUSH_KEY")
  export PUSH_PRIVATE_KEY
}

# 쓰지 않는 옛 이미지를 지워 새 이미지를 받을 자리를 만든다. DB 도 같은 디스크라 차면 저장까지 멈춘다.
# 컨테이너가 쓰는 것은 docker 가 지우지 않는다. 되돌릴 때는 다시 받는다
make_room() {
  docker images --format '{{.Repository}}:{{.Tag}}' "${1%:*}" | grep --invert-match '<none>' |
    xargs --no-run-if-empty docker rmi >/dev/null 2>&1 || true
  docker image prune --force >/dev/null
}

case $1 in
  start)
    port=$3 image=$4
    load_settings
    make_room "$image"
    docker pull --quiet "$image" >/dev/null
    start_db
    load_auth_key
    load_push_key
    # 옛 앱이 아직 돌고 있다. 실패하면 여기서 멈춰 옛 앱을 그대로 둔다
    # DB 를 넣기 전의 이미지로 되돌릴 때는 alembic 이 없다
    docker run --rm --network "$db" --env DATABASE_URL "$image" \
      sh -c 'if command -v alembic >/dev/null; then alembic upgrade head; fi'
    docker rm --force "$name" >/dev/null 2>&1 || true
    # 제한은 ../compose.yml 과 같다
    docker run --detach --name "$name" --network "$db" --publish "$port:8000" \
      --env DATA_GO_KR_SERVICE_KEY --env DATABASE_URL --env AUTH_PRIVATE_KEY --env PUSH_PRIVATE_KEY --env PUSH_ALERTS_ENABLED --env ADMIN_SUBJECTS --env FED_OUTLOOK_ENABLED \
      --env BLS_API_KEY --env BEA_API_KEY --env DART_API_KEY --env NAVER_CLIENT_ID --env NAVER_CLIENT_SECRET --env COMMUNITY_ENABLED --env COMMUNITY_WRITABLE \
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
  check)
    # 죽었다가 다시 켜진 것도 실패로 본다. 답하는 순간만 보면 되풀이해 죽는 앱을 놓친다
    for _ in 1 2 3; do
      if [ "$(docker inspect --format '{{.RestartCount}}' "$name")" = 0 ] &&
        curl --fail --silent --noproxy '*' --max-time 5 --output /dev/null "http://localhost:$3/health"; then exit 0; fi
      sleep 1
    done
    docker logs --tail 50 "$name" >&2 || true
    exit 1
    ;;
  stop)
    docker stop --time 30 "$name" >/dev/null 2>&1 || true
    docker rm --force "$name" >/dev/null 2>&1 || true
    docker image prune --all --force --filter until=72h >/dev/null
    ;;
  *) echo "모르는 명령: $1" >&2; exit 2 ;;
esac
