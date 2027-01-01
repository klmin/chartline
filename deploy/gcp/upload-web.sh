#!/usr/bin/env bash
# 빌드한 화면(frontend/out)을 Cloud Storage 에 올린다(ADR 0037)
#   upload-web.sh <out 폴더> gs://<버킷>
# 로드 밸런서가 압축하지 않으므로 압축해서 올린다. gzip 을 받지 않는 방문자에게는 Cloud Storage 가 풀어서 준다
set -euo pipefail

out=$1 bucket=$2
[ -f "$out/index.html" ] || { echo "$out 에 화면이 없다" >&2; exit 1; }
work=$(mktemp --directory)
trap 'rm -rf "$work"' EXIT
cp -r "$out" "$work/site"
find "$work/site" -type f -exec gzip --best --no-name {} + -exec sh -c 'for f; do mv "$f.gz" "$f"; done' _ {} +

# /chart 로 chart.html 을, /community/post 로 community/post.html 을 준다. /, 404 는 버킷의 웹사이트 설정이 한다.
# 버킷과 달리 디스크에서는 community 가 파일이면서 폴더일 수 없어 깊이마다 따로 모은다
while IFS= read -r page; do
  name=${page%.html}
  case $name in index | 404 | _*) continue ;; esac
  depth=${name//[!\/]/}
  mkdir -p "$work/pages/${#depth}/$(dirname "$name")"
  cp "$work/site/$page" "$work/pages/${#depth}/$name"
done < <(cd "$work/site" && find . -name '*.html' -printf '%P\n')

put() { gcloud storage rsync --recursive --content-encoding=gzip "$@"; }
# 새 화면이 찾을 파일을 먼저 올린다. 열어 둔 탭이 쓰는 옛 파일은 지우지 않는다
put --cache-control='public, max-age=31536000, immutable' "$work/site/_next/static" "$bucket/_next/static"
put --cache-control=no-cache --exclude='^_next/static/.*' "$work/site" "$bucket"
for pages in "$work"/pages/*; do
  put --cache-control=no-cache --content-type='text/html; charset=utf-8' "$pages" "$bucket"
done
