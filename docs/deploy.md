# 배포

https://chart.klmin.dev 가 지금 어떻게 떠 있고, 어떻게 바뀌고, 문제가 생기면 무엇을 보는지 적는다. 이유는 [ADR 0037](adr/0037-load-balancer-blue-green.md), 처음부터 만드는 순서와 지우기는 [deploy/gcp/README.md](../deploy/gcp/README.md).

**2027-03-29 까지 [지운다](../deploy/gcp/README.md#지우기).** 서버와 DB 만 저절로 삭제되고 로드 밸런서, NAT, IP, 버킷, 디스크 스냅샷은 남아 요금이 나온다. 스냅샷에는 회원이 적어 둔 것과 방문자의 IP 가 들어 있으니 꼭 지운다.

## 구성

```
주소 찾기: 브라우저 → Cloudflare(DNS 만) → 로드 밸런서의 공인 IP

브라우저 ─HTTPS→ 로드 밸런서 ┬ /api/* → [사설망] 서버의 blue(8001) 또는 green(8002) ┬ PostgreSQL(같은 서버)
                             │                                                      └ Cloud NAT → 야후, 공공데이터포털
                             └ 그 외   → Cloud CDN(구글 엣지의 캐시) ┬ 있으면 바로 응답
                                                                     └ 없으면 Cloud Storage(화면)

GitHub Actions ┬ 화면 → Cloud Storage
               └ API  → IAP → 서버
```

| 자리 | 하는 일 |
|---|---|
| 로드 밸런서 | HTTPS 를 풀고 주소로 화면과 API 를 나눈다. 방문자 IP 와 나라를 정해 앱에 넘긴다 |
| Cloud CDN | 이름에 해시가 든 JS·CSS 를 가까운 엣지에서 준다. HTML 은 늘 버킷에 물어서 배포 뒤에 비우지 않아도 된다. API 는 캐시하지 않는다([ADR 0044](adr/0044-cloud-cdn.md)) |
| Cloud Storage | `frontend/out` 을 압축해 둔 것. `/chart` 는 확장자 없는 이름으로도 올려 둔다 |
| Compute Engine | API 컨테이너 하나와 DB. 공인 IP 가 없고, 배포하는 동안만 둘이 된다 |
| Cloud NAT | 서버가 밖으로 나가는 길 |
| IAP, OS Login | 관리자와 Actions 가 서버에 접속하는 길. 22번은 인터넷에 열려 있지 않다 |

DB 는 같은 서버의 PostgreSQL 컨테이너(`chartline-db`)다([ADR 0038](adr/0038-login-and-user-data.md)). 포트를 열지 않아 앱 컨테이너만 닿는다. 로그인한 사람의 것과 방문 기록을 두고, 시세는 메모리에만 둔다. **서버를 지우면 DB 도 사라지므로 먼저 옮긴다.**

## 배포되는 과정

`main` 에 머지하면 Actions 의 Image 가 돈다. 손으로 할 일은 없다.

```
이미지 빌드, 배포 시험(ARM, x86) → GHCR → API 블루그린 ┐
바뀐 쪽 확인 ──────────────────────────────────────────┴→ 화면 올리기
```

| 바뀐 것 | 배포하는 것 |
|---|---|
| `frontend/`, `deploy/gcp/upload-web.sh` | 화면만. 이미지를 기다리지 않는다 |
| `backend/app/`, 백엔드 의존성, `Dockerfile`, `release.sh`, `slot.sh` | API 만 |
| 둘 다 | API 가 성공한 뒤 화면 |
| 문서, `*.tf` | 없음. `*.tf` 는 Cloud Shell 에서 `terraform apply` 로 적용한다 |

바로 앞 커밋이 아니라 **마지막으로 배포에 성공한 커밋**과 비교한다. 그래서 실패한 배포는 다음 머지 때 다시 한다.

API 는 DB 의 스키마를 맞춘 뒤 쉬는 쪽에 새 컨테이너를 띄우고, 로드 밸런서가 정상으로 본 뒤에 옛 쪽을 뗀다. 그 전에 실패하면 새 쪽만 지우므로 사이트는 그대로다.

API 와 화면은 잠깐 버전이 어긋난다. API 는 바로 앞 버전의 화면과도 맞게 바꾼다.

Actions 는 키 없이 GCP 에 로그인한다(Workload Identity 연동). 이 저장소의 `main` 만 되고, 화면용과 API 용 계정이 다르다.

## 운영

모두 Cloud Shell 에서 한다. 서버 안에서 `gcloud` 를 치면 권한이 없다고 나온다.

**떠 있는 컨테이너**

```bash
gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo docker ps --format "{{.Names}} {{.Image}} {{.Status}}"'
```

**로그.** 떠 있는 쪽의 이름을 넣는다

```bash
gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo docker logs --tail 50 chartline-green'
```

**로드 밸런서가 보는 상태**

```bash
gcloud compute backend-services get-health chartline-api --global
```

**API 되돌리기.** 커밋은 40자로 쓴다. 다음에 API 를 바꿔 머지하면 `main` 의 것으로 다시 바뀌므로 코드도 되돌린다

```bash
cd ~/chartline/deploy/gcp && git pull && ./release.sh ghcr.io/klmin/chartline:<커밋>
```

일정 알림(ADR 0061)보다 앞의 커밋으로 되돌리면 옛 API 가 일정만 켠 기기에도 가격 알림을 보낸다. API 를 되돌린 바로 뒤에 그 기기를 지우고 화면도 되돌린다. 일정만 켰던 사람이 다시 열면 가격 알림으로 켜진다

```bash
gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo docker exec chartline-db psql -U chartline -c "delete from push_subscriptions where not prices"'
```

**화면 되돌리기.** 되돌리는 PR 을 머지한다

**금리 확률 끄기.** [설정](#설정과-키)에 `FED_OUTLOOK_ENABLED=false` 를 넣는다. 다음 회의의 확률만 빠지고 선물 시세를 받지 않는다(ADR 0040)

**경제 지표 키 넣기.** 설정에 `BLS_API_KEY` 와 `BEA_API_KEY` 를 넣는다. 없으면 일정 화면에서 그 기관의 지표만 빠진다(ADR 0043)

**공시, 실적, 뉴스 켜기.** 설정에 `DART_API_KEY`(공시와 실적, ADR 0054), 그리고 `NAVER_CLIENT_ID` 와 `NAVER_CLIENT_SECRET` 을 넣는다. 네이버 키는 개발자센터가 아니라 네이버 클라우드의 NAVER API HUB 에서 Application 을 등록해 받는다. 없으면 차트 화면에서 그 칸만 빠진다(ADR 0050)

**공공데이터포털 키 바꾸기.** 설정의 `DATA_GO_KR_SERVICE_KEY` 를 고친다. 컨테이너를 재시작하는 것으로는 바뀌지 않는다

## 설정과 키

Secret Manager 의 `chartline-env` 에 `이름=값` 을 한 줄에 하나씩 둔다([ADR 0052](adr/0052-secret-manager.md)). 배포할 때만 읽는다.

**옮기기(처음 한 번).** Cloud Shell 에서 한다. 키 값은 화면에 나오지 않는다

1. 비밀을 만든다. API 를 켠 직후라 실패하면 1~2분 뒤 다시 한다. `terraform: command not found` 가 나오면 [설치](../deploy/gcp/README.md#1-만들기)부터 한다

   ```bash
   cd ~/chartline/deploy/gcp && git pull && export PATH=~/bin:$PATH TF_VAR_project=$(gcloud config get-value project) && terraform init -backend-config=bucket=$TF_VAR_project-tfstate && terraform apply
   ```

2. 서버의 `.env` 를 그대로 옮긴다

   ```bash
   gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo cat /opt/chartline/deploy/.env' | gcloud secrets versions add chartline-env --data-file=-
   ```

3. 온전히 옮겨졌는지 본다. `같다` 가 나와야 한다. 아니면 2번을 다시 한다

   ```bash
   a=$(gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo cat /opt/chartline/deploy/.env'); b=$(gcloud secrets versions access latest --secret=chartline-env); [ -n "$a" ] && [ "$a" = "$b" ] && echo 같다 || echo 다르다; unset a b
   ```

**바꾸기.** 콘솔의 [Secret Manager](https://console.cloud.google.com/security/secret-manager) 에서 `chartline-env` 를 열고 **새 버전**을 누른다. 새 버전은 앞의 내용을 이어받지 않으므로 지금 값을 모두 복사해 고친 뒤 넣는다

**적용하기.** GitHub 의 [Actions → Image](https://github.com/klmin/chartline/actions/workflows/image.yml) 에서 **Run workflow** 를 누른다. 10분쯤 걸린다. `deploy-api` 가 성공하고 로그에 `설정: Secret Manager 에서 읽었다` 가 나와야 한다. `서버의 .env 를 쓴다` 가 나오면 권한이나 이름이 틀린 것이다. 실패하거나 취소되면 다음 머지가 대신 해 주지 않으니 다시 누른다

이 방법은 늘 `main` 을 배포한다. API 를 되돌려 둔 동안이나 급할 때는 Cloud Shell 에서 떠 있는 이미지로 `release.sh` 를 돌린다([API 되돌리기](#운영)의 명령)

**서버의 `.env` 지우기.** 3번에서 `같다` 를 보고, 적용해서 위 로그까지 확인한 뒤 지운다. 지운 뒤에는 `git pull` 하지 않은 옛 `release.sh` 를 쓰지 않는다. 키 없이 켜진다. 남겨 두면 비밀을 읽지 못했을 때 옛 값으로 켜진다

```bash
gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo rm /opt/chartline/deploy/.env'
```

아래에서 "설정에 넣는다"는 이 비밀을 바꾸고 적용한다는 뜻이다.

## 로그인

`auth.klmin.dev`(커머스 사가의 인증 서버)가 맡고, chartline 은 세션만 둔다. 인증 서버에 보이는 개인키는 처음 배포할 때 서버의 `/opt/chartline/auth.pem` 에 만든다. 인증 서버는 공개키를 https://chart.klmin.dev/api/auth/jwks 에서 읽는다.

**켜져 있는지**

```bash
curl -s https://chart.klmin.dev/api/auth/me
```

**개인키 바꾸기.** 서버의 `auth.pem` 을 지우고 떠 있는 이미지로 `release.sh` 를 다시 돌린다. 인증 서버가 새 공개키를 읽을 때까지 새로 로그인하지 못할 수 있다. 이미 로그인한 사람은 그대로다

**모두 로그아웃시키기**

```bash
gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo docker exec chartline-db psql -U chartline -c "delete from sessions"'
```

## 가격과 일정 알림

앱을 꺼도 오는 알림(ADR 0053)은 로그인이 켜져 있으면 저절로 켜진다. 푸시 서버에 보이는 키는 처음 배포할 때 서버의 `/opt/chartline/push.pem` 에 만든다. 지우면 새로 만들어지고, 사람들이 사이트를 다시 열 때까지 그 기기로 알림이 가지 않는다.

**끄기.** 설정에 `PUSH_ALERTS_ENABLED=false` 를 넣는다. 켠 사람이 있으면 화면을 보는 사람이 없어도 1분마다 야후를 부르므로, 야후가 막으면 먼저 끈다. 일정 알림(ADR 0061)도 함께 꺼진다. 일정은 평일 오전 8시 30분부터 정오까지 10분마다 본다

**켠 기기 수**

```bash
gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo docker exec chartline-db psql -U chartline -c "select count(distinct user_id) people, count(*) devices from push_subscriptions"'
```

## 커뮤니티

[설정](#설정과-키)에 `COMMUNITY_ENABLED=true` 를 넣으면 켜진다([ADR 0049](adr/0049-community.md)). 신고를 처리할 사람이 있어야 하므로 아래의 `ADMIN_SUBJECTS` 를 먼저 넣는다.

감당하지 못할 때는 `COMMUNITY_WRITABLE=false` 를 넣는다. 읽기, 신고, 지우기만 된다.

## 방문 통계

https://chart.klmin.dev/admin 에서 관리자만 본다([ADR 0045](adr/0045-visit-stats.md)). `ADMIN_SUBJECTS` 가 비어 있으면 화면이 열리지 않고 방문도 모으지 않는다.

**켜기.** 개인정보 처리방침에 방문 기록을 먼저 적는다. 순서를 지킨다

1. **`terraform apply` 를 먼저 한다.** 하지 않으면 나라가 모두 "모름"이고, 방문자가 지어낸 나라를 그대로 믿는다. `X-Client-Region` 이 보이면 된다

   ```bash
   gcloud compute backend-services describe chartline-api --global --format='value(customRequestHeaders)'
   ```

2. https://chart.klmin.dev/api/auth/login 으로 한 번 로그인한다
3. 내 회원번호(`subject`)를 본다. 마지막으로 로그인한 사람이 맨 위다

   ```bash
   gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo docker exec chartline-db psql -U chartline -c "select u.nickname, u.subject, s.created_at from sessions s join users u on u.id = s.user_id order by s.created_at desc limit 3"'
   ```

4. [설정](#설정과-키)에 `ADMIN_SUBJECTS=<회원번호>` 를 넣는다

**끄기.** 설정에서 그 줄을 지우고 적용한 뒤 아래 명령으로 비운다. 비우지 않아도 기한에는 지워진다

**이 기능이 없는 이미지로 되돌렸을 때.** 지우는 코드도 없어 IP 가 기한 없이 남는다. **되돌린 뒤 꼭 비운다**

```bash
gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo docker exec chartline-db psql -U chartline -c "truncate visit_logs, visitor_hashes" -c "update visit_days set salt = substring(salt for 0)"'
```

접속 기록, 방문자 해시, 소금이 지워지고 통계는 남는다. 비운 날에 다시 켜면 다음 날부터 센다.

**스냅샷에는 남는다.** 비워도 앞서 뜬 스냅샷에는 7일까지 남는다. 서버를 지운 뒤의 스냅샷은 저절로 지워지지 않으니 손으로 지운다([지우기](../deploy/gcp/README.md#지우기))

## DB

모두 Cloud Shell 에서 한다.

**들여다보기**

```bash
gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo docker exec chartline-db psql -U chartline -c "select count(*) from users"'
```

회원이 적어 둔 것(`user_data` 의 `value`)은 보유 내역이라 꺼내 보지 않는다.

**한 사람의 것 지우기.** 회원이 화면에서 직접 지운다. 세션과 적어 둔 것도 함께 지워지고, 백업에서는 7일 안에 사라진다. 인증 서버의 계정은 그대로다

**백업 확인.** 매일 새벽 4시에 서버의 디스크를 통째로 떠 7일 둔다(`deploy/gcp/backup.tf`)

```bash
gcloud compute snapshots list --filter='sourceDisk~/chartline$' --sort-by=~creationTimestamp
```

**되살리기.** 스냅샷으로 디스크를 만들어 지금 서버에 붙이고, DB 의 폴더를 통째로 바꾼다. 되살린 때보다 뒤에 적은 것은 사라진다. 스냅샷 뒤에 회원이 지운 것도 되살아나므로 다시 지워 달라는 요청이 있었는지 본다.

```bash
gcloud compute disks create chartline-restore --zone=asia-northeast3-a --source-snapshot=<스냅샷 이름>
```

```bash
gcloud compute instances attach-disk chartline --zone=asia-northeast3-a --disk=chartline-restore --device-name=restore
```

서버에 들어가(`gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap`) 앱과 DB 를 멈추고 바꾼다. 지금 폴더는 지우지 않고 옆에 둔다.

```bash
sudo bash -euo pipefail <<'EOF'
data=/var/lib/docker/volumes/chartline-db/_data
mkdir -p /mnt/restore
# 켜진 채 뜬 디스크라 저널을 읽어야 한다. noload 로 붙이면 오류 없이 저장한 것이 빠진다
mount /dev/disk/by-id/google-restore-part1 /mnt/restore
test -f "/mnt/restore$data/PG_VERSION"
docker stop $(docker ps --quiet --filter name='^chartline-(blue|green|db)$')
mv "$data" "$data.before"
cp -a "/mnt/restore$data" "$data"
docker start chartline-db
EOF
```

`docker logs chartline-db` 에 `ready to accept connections` 가 보이고 회원 수와 마지막으로 고친 때(`select count(*), max(updated_at) from user_data`)가 스냅샷을 뜬 때와 맞는지 본다. DB 비밀번호도 스냅샷의 것으로 돌아가므로, 바꾼 적이 있으면 `/mnt/restore/opt/chartline/db.env` 를 `/opt/chartline/db.env` 로 옮긴다.

앱은 `docker start` 로 켜지 않는다. 그러면 스냅샷 뒤에 바뀐 표와 비밀번호를 모른 채 켜진다. 저장소의 `deploy/gcp` 에서 지금 쓰던 이미지로 다시 배포한다.

```bash
./release.sh ghcr.io/klmin/chartline:<커밋>
```

확인이 끝나면 `$data.before` 와 `chartline-restore` 디스크를 지운다.

- **해 본 것(2027-01-01, 개발 환경의 같은 `postgres:17-alpine`):** 초마다 수천 건을 쓰는 도중에 DB 를 강제로 끊고 폴더를 새 볼륨에 복사해 켰다. 2초 만에 저절로 복구됐고, 끊기 전에 저장된 10만 명이 모두 있었으며 `pg_amcheck` 도 이상이 없었다. ext4 디스크 이미지로도 해 봤고, 저널을 읽으면 12만 행이 모두, `noload` 로 붙이면 3만 4천 행만 남았다
- **아직 해 보지 않은 것:** 실제 스냅샷으로 디스크를 만들어 붙이는 위의 `gcloud`, `mount` 명령. 처음 할 때는 새 서버를 하나 만들어 거기에 붙여 본다

**다른 서버로 옮기기.** 옮기는 동안 저장이 갈라지지 않게 앱을 먼저 내린다. `pg_dump` 로 받아 새 서버의 DB 에 넣는다.

## 막힐 때

| 증상 | 볼 것 |
|---|---|
| Actions 의 Push 가 `unknown blob` 으로 실패 | GHCR 업로드 오류. 실패한 작업만 다시 돌린다(첫 배포에서 한 번 났고 다시 돌려 풀렸다) |
| deploy-api 의 접속이 거부됨 | 서버에 서비스 계정이 다시 붙었는지, OS Login 이 켜져 있는지 |
| `둘 다 붙어 있는데 정상인 쪽이 없다` | 앞 배포가 끊겼고 앱도 죽었다. 로그를 본 뒤 `release.sh` 를 다시 돌린다 |
| 한글 종목 검색만 비어 있음 | 로그의 `국내 종목 마스터 갱신 실패`. 400 이면 포털의 API 주소가 바뀌었는지, 403 이면 활용신청 상태를 본다 |
| 시세가 모두 안 나옴 | 야후가 NAT 의 IP 를 막았는지. 공인 IP 를 붙여 비교한다(`gcloud compute instances add-access-config chartline --zone=asia-northeast3-a`) |
| 사이트 전체가 안 열림 | 도메인의 A 레코드가 `terraform output -raw ip` 와 같은지, 인증서가 `ACTIVE` 인지 |

서버를 재시작하면 컨테이너는 저절로 켜지고, API 만 1~2분 멈춘다.

## 검색에 나오게 하기

화면마다 제목, 설명, 대표 주소가 있고 `sitemap.xml` 과 `robots.txt` 는 빌드할 때 만든다. 검색에 내보낼 화면을 더하려면 `frontend/src/lib/site.ts` 의 `PAGES` 에 한 줄을 넣는다. 종목마다 주소가 다른 차트와 비교는 내보내지 않는다(ADR 0046). 많이 찾는 종목의 화면(`/stocks/{코드}`)은 `frontend/src/lib/stocks.ts` 에 코드, 이름, 회사 설명을 넣으면 사이트맵까지 들어간다(ADR 0060). 카카오는 2027년 3월 분할이 끝난 뒤에 넣는다.

검색 회사에 사이트를 알리는 일은 처음 한 번 손으로 한다.

1. [Google Search Console](https://search.google.com/search-console): "도메인"으로 `klmin.dev` 를 넣고, 받은 TXT 값을 Cloudflare 의 DNS 에 넣는다. 확인되면 Sitemaps 에 `https://chart.klmin.dev/sitemap.xml` 을 넣는다(2027-01-01 에 마쳤다. TXT 는 지우지 않는다)
2. [네이버 서치어드바이저](https://searchadvisor.naver.com): `https://chart.klmin.dev` 를 넣고 "HTML 태그"의 값을 `frontend/src/app/layout.tsx` 의 `verification` 에 적어 배포한다. 확인되면 요청 > 사이트맵 제출에 같은 주소를 넣는다
