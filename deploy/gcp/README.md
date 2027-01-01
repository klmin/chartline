# GCP 구성을 만들고 지우기

2026-12-31 에 8번까지 마쳤다. 평소의 배포, 로그, 되돌리기는 [docs/deploy.md](../../docs/deploy.md). 결정과 이유는 [ADR 0037](../../docs/adr/0037-load-balancer-blue-green.md). **2027-03-29 까지 지운다.** 서버만 저절로 삭제되고 나머지는 남아 요금이 나온다.

```
브라우저 → 로드 밸런서 ┬ /api/* → 서버의 blue(8001) 또는 green(8002) → Cloud NAT → 야후
                       └ 그 외   → Cloud CDN → Cloud Storage(화면)
```

| 파일 | 하는 일 |
|---|---|
| `*.tf` | 로드 밸런서, 버킷, NAT, 방화벽, GitHub 인증, 디스크 백업, 설정을 두는 비밀 |
| `release.sh`, `slot.sh` | DB 켜기와 마이그레이션, API 블루그린. 앞의 것은 Actions 나 Cloud Shell 에서, 뒤의 것은 서버 안에서 돈다 |
| `upload-web.sh` | 화면을 압축해 버킷에 올린다 |
| `test-upload-web.sh` | 확장자 없는 주소로도 화면이 올라가는지 가짜 gcloud 로 확인한다 |
| `test-release.sh` | 블루그린을 가짜 gcloud 와 실제 컨테이너로 돌려 본다 |

## 처음 한 번

[../README.md](../README.md) 대로 서버가 떠 있는 상태에서 시작한다. 지금 사이트는 6번까지 그대로 돈다. 모두 Cloud Shell 에서 한다.

### 1. 만들기
서버에 `chartline` 태그가 있는지 본다. 방화벽 규칙이 이 태그에만 걸린다. 없으면 `gcloud compute instances add-tags chartline --zone=asia-northeast3-a --tags=chartline`

```bash
gcloud compute instances describe chartline --zone=asia-northeast3-a --format='yaml(tags.items,networkInterfaces[].accessConfigs[].name)'
```

Cloud Shell 에는 Terraform 이 없다. 지울 때도 써야 하므로 사라지지 않는 홈 폴더에 둔다.

```bash
mkdir -p ~/bin && curl -fsSLo /tmp/terraform.zip https://releases.hashicorp.com/terraform/1.17.3/terraform_1.17.3_linux_amd64.zip && unzip -oq /tmp/terraform.zip terraform -d ~/bin && export PATH=~/bin:$PATH && terraform version
```

```bash
gcloud services enable cloudresourcemanager.googleapis.com
```

```bash
git clone https://github.com/klmin/chartline ~/chartline && cd ~/chartline/deploy/gcp && export TF_VAR_project=$(gcloud config get-value project)
```

```bash
gcloud storage buckets create gs://$TF_VAR_project-tfstate --location=asia-northeast3 --uniform-bucket-level-access --public-access-prevention && gcloud storage buckets update gs://$TF_VAR_project-tfstate --versioning
```

```bash
terraform init -backend-config=bucket=$TF_VAR_project-tfstate && terraform apply
```

API 를 켠 직후라 실패하면 1~2분 뒤 `terraform apply` 를 다시 한다.

### 2. 인증서
`terraform output dns_authorization` 의 CNAME 을 Cloudflare 에 넣는다(프록시 끔). `ACTIVE` 가 될 때까지 기다린다. 처음 만들 때 20분 넘게 `PROVISIONING` 이었다.

```bash
gcloud certificate-manager certificates describe chartline --format='value(managed.state)'
```

### 3. OS Login 켜기

```bash
gcloud compute instances add-metadata chartline --zone=asia-northeast3-a --metadata=enable-oslogin=TRUE
```

### 4. 처음 배포
설정을 먼저 넣는다([docs/deploy.md](../../docs/deploy.md#설정과-키)). 비밀도 서버의 `.env` 도 없으면 시작하지 않는다. 화면은 이미지에 든 것을 꺼내 올린다.

```bash
./release.sh ghcr.io/klmin/chartline:latest
```

```bash
docker create --name site ghcr.io/klmin/chartline:latest && docker cp site:/app/site /tmp/site && docker rm site && ./upload-web.sh /tmp/site gs://$TF_VAR_project-chartline-web
```

### 5. 도메인을 옮기기 전에 확인
첫 화면 200, 차트 200, 없는 주소 404, API 200 이 나와야 한다. 로드 밸런서는 만든 뒤 몇 분이 걸린다.

```bash
for p in / /chart /none /api/formulas; do curl -s -o /dev/null -w "%{http_code} $p\n" --resolve chart.klmin.dev:443:$(terraform output -raw ip) https://chart.klmin.dev$p; done
```

### 6. 도메인 옮기기
Cloudflare 의 `chart` A 레코드를 `terraform output -raw ip` 의 값으로 바꾼다(프록시 끔). 사이트를 열어 확인한다. 문제가 있으면 서버의 IP 로 되돌린다. 옛 IP 를 기억하는 방문자가 있으므로 10분쯤 지난 뒤 7번을 한다. 7번 뒤에는 되돌릴 수 없다.

### 7. 서버를 안으로 넣기
공인 IP 와 서버의 서비스 계정을 뗀다. 서비스 계정은 서버를 꺼야 뗄 수 있어 API 가 1~2분 멈춘다. 떼지 않으면 배포 계정이 그 권한까지 쓸 수 있어야 해서 Actions 의 접속이 거부된다.

```bash
gcloud compute instances delete-access-config chartline --zone=asia-northeast3-a --access-config-name="$(gcloud compute instances describe chartline --zone=asia-northeast3-a --format='value(networkInterfaces[0].accessConfigs[0].name)')"
```

```bash
gcloud compute instances stop chartline --zone=asia-northeast3-a && gcloud compute instances set-service-account chartline --zone=asia-northeast3-a --no-service-account --no-scopes; gcloud compute instances start chartline --zone=asia-northeast3-a
```

자동 삭제 날짜가 남아 있는지 본다.

```bash
gcloud compute instances describe chartline --zone=asia-northeast3-a --format='yaml(scheduling)'
```

NAT 의 IP 에서도 야후가 응답하는지 사이트의 차트로 확인한다. 막히면 공인 IP 를 다시 붙인다(`gcloud compute instances add-access-config chartline --zone=asia-northeast3-a`).

옛 구성을 내리고, 누구나 닿던 방화벽 규칙을 지운다. 타이머를 켠 적이 있으면 함께 끈다.

```bash
gcloud compute ssh chartline --zone=asia-northeast3-a --tunnel-through-iap --command='sudo systemctl disable --now chartline-update.timer; sudo docker compose -f /opt/chartline/deploy/compose.yml down'
```

```bash
gcloud compute firewall-rules delete chartline-web default-allow-ssh default-allow-rdp
```

### 8. Actions 에서 배포하기
`terraform output github_variables` 의 두 값을 GitHub 저장소의 Settings > Secrets and variables > Actions > **Variables** 에 넣는다. 그다음 Actions 의 Image 를 `main` 에서 한 번 돌리거나 PR 을 머지한다. 비교할 배포가 없어 처음에는 둘 다 배포한다. `GCP_PROJECT` 가 없으면 배포 작업은 건너뛴다. 회사 로고를 보이려면 Logo.dev 의 공개용 키(`pk_`)도 `LOGO_DEV_KEY` 로 넣는다(ADR 0041).

## 지우기
**키를 먼저 옮겨 적는다.** Secret Manager 의 `chartline-env` 도 함께 지워진다. 서버의 `.env` 를 지웠다면 이것이 하나뿐인 사본이다.

**DB 에 남길 것이 있으면 먼저 옮긴다**([docs/deploy.md](../../docs/deploy.md#db)). 도메인이 이 로드 밸런서를 가리키지 않는지 먼저 본다.

```bash
terraform destroy
```

디스크 스냅샷은 서버를 지워도 남는다. `gcloud compute snapshots list` 로 보고 지운다. 상태를 두던 버킷과, 서버가 남아 있으면 서버도 지운다. GitHub 의 `GCP_PROJECT` 변수도 지운다.
