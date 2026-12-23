#!/usr/bin/env bash
# PR 의 head 커밋 기준 상태: 체크, Codex 리뷰, 리뷰 코멘트, 머지 가능 여부. 조회가 하나라도 실패하면 실패로 끝난다
# 사용: bash .claude/skills/steward/pr-status.sh <PR 번호>
set -euo pipefail

number=${1:?"사용: pr-status.sh <PR 번호>"}
repo=repos/klmin/chartline
bot='chatgpt-codex-connector[bot]'

# 명령 치환 안의 실패는 echo 에 묻히므로 먼저 모두 변수로 받는다
pr=$(gh api "$repo/pulls/$number")
sha=$(jq -r .head.sha <<< "$pr")
# 같은 커밋에 draft 때 건너뛴 실행과 ready 뒤의 실행이 함께 남는다. 이름마다 가장 최근 것만 본다
checks=$(gh api --paginate "$repo/commits/$sha/check-runs" --jq '.check_runs[]' | jq -s 'group_by(.name) | map(max_by(.id))')
issue_comments=$(gh api --paginate "$repo/issues/$number/comments" --jq '.[]' | jq -s .)
comments=$(gh api --paginate "$repo/pulls/$number/comments" --jq '.[]' | jq -s .)

echo "head: $sha"
echo "머지: $(jq -r '"\(.state), draft=\(.draft), \(.mergeable_state)"' <<< "$pr")"
echo "필수 체크 ci-passed: $(jq -r 'map(select(.name == "ci-passed")) | first | if . then .conclusion // .status else "아직 없음" end' <<< "$checks")"
jq -r '.[] | select(.name != "ci-passed" and .conclusion != "skipped") | "  \(.name): \(.conclusion // .status)"' <<< "$checks"

# Codex 는 요약 댓글 하나를 고쳐 쓰며 상태를 JSON 으로 숨겨 둔다. 누구나 같은 댓글을 달 수 있어 작성자를 확인한다
codex=$(jq -r --arg bot "$bot" '.[] | select(.user.login == $bot) | .body' <<< "$issue_comments" |
  sed -n 's/^<!-- codex-review-state:v1 \(.*\) -->$/\1/p' | tail -n 1)
echo "Codex: $(jq -r --arg head "$sha" '.code_review
  | if .commit_sha != $head then "head 결과 없음 (마지막 리뷰 \(.commit_sha // "없음" | .[:7]))"
    else "\(.status), 남은 지적: \(.has_unresolved_findings)" end' <<< "${codex:-"{}"}")"
echo "Codex 가 지적을 남긴 라운드: $(jq --arg bot "$bot" 'map(select(.user.login == $bot and .in_reply_to_id == null) | .pull_request_review_id) | unique | length' <<< "$comments")"

echo "리뷰 코멘트(커밋이 head 와 다르면 이미 고친 지적일 수 있다):"
jq -r --arg head "$sha" '.[]
  | "- [\(.user.login)] \(.original_commit_id[:7])\(if .original_commit_id == $head then " (head)" else "" end) \(.path):\(.line // .original_line // "파일")\n\(.body)\n"' <<< "$comments"
