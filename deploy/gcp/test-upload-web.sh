#!/usr/bin/env bash
# upload-web.sh 가 확장자 없는 주소로도 화면을 올리는지 가짜 gcloud 로 확인한다
set -euo pipefail
cd "$(dirname "$0")"

tmp=$(mktemp --directory)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp"/{bin,bucket,out/_next/static,out/community}
# rsync 의 마지막 두 인자는 폴더와 버킷이다. 버킷에서는 community 와 community/post 가 함께 있을 수 있어 / 를 @ 로 적는다
cat >"$tmp/bin/gcloud" <<'FAKE'
#!/usr/bin/env bash
to=${*: -1}
cd "${*: -2:1}"
find . -type f -printf '%P\n' | while read -r file; do
  name=${to#gs://bucket}/$file
  name=${name#/}
  cp "$file" "$BUCKET/${name//\//@}"
done
FAKE
chmod +x "$tmp/bin/gcloud"
for page in index 404 _not-found chart community community/post; do echo "$page" >"$tmp/out/$page.html"; done
echo script >"$tmp/out/_next/static/a.js"

BUCKET=$tmp/bucket PATH=$tmp/bin:$PATH ./upload-web.sh "$tmp/out" gs://bucket

for page in chart community community/post; do
  [ "$(zcat <"$tmp/bucket/${page//\//@}")" = "$page" ] || { echo "/$page 가 없다" >&2; exit 1; }
done
[ "$(zcat <"$tmp/bucket/_next@static@a.js")" = script ]
for hidden in index 404 _not-found; do [ ! -e "$tmp/bucket/$hidden" ]; done
echo "화면 올리기: 통과"
