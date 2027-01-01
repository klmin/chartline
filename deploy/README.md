# 서버 한 대로 올리기(Caddy)

**지금 사이트는 이 구성이 아니다.** 지금 것은 [docs/deploy.md](../docs/deploy.md)에 있다. 이 문서는 OCI 로 옮길 때와 GCP 서버를 처음 만들 때 쓴다.

서버 한 대에 앱과 Caddy 를 컨테이너로 띄운다. OCI ARM 서버를 쓰기로 했고([ADR 0035](../docs/adr/0035-public-server.md)), 자리가 날 때까지는 GCP 에 임시로 둔다([ADR 0036](../docs/adr/0036-temporary-gcp.md)). GCP 에서 이 구성으로 띄운 뒤 로드 밸런서로 옮기는 방법은 [gcp/README.md](gcp/README.md)에 있다.

```
브라우저 → Caddy(HTTPS, 압축) → 앱(화면 + API) → 야후, 재무부, 공공데이터포털
main 머지 → Actions 의 Image 가 이미지(ARM, x86)를 GHCR 에 올림 → 서버가 5분마다 확인해 바꿈
```

## 처음 한 번

### 1. 서버
둘 중 하나를 만든다.

**OCI**
- `VM.Standard.A1.Flex` 1 OCPU, 4GB, Ubuntu 24.04, 공인 IP 있음. "out of host capacity" 가 나오면 장애 도메인을 지정하지 않고 다시 만들거나 나중에 한다
- 서버가 있는 서브넷의 보안 목록에서 TCP 80, 443 의 수신을 연다(소스 `0.0.0.0/0`). 80 은 인증서를 받을 때 쓴다

**GCP(임시)**
- Compute Engine `e2-medium`(4GB) 또는 `e2-small`(2GB, 처음 여는 차트가 더 느릴 수 있다), 서울(`asia-northeast3`), Ubuntu 24.04 LTS x86/64, 디스크 20GB. 방화벽에서 HTTP, HTTPS 트래픽을 허용한다
- 크레딧이 끝난 뒤 요금이 나오지 않게 **서버가 저절로 삭제될 날짜를 정한다.** 가용성 정책 > VM 프로비저닝 모델 고급 설정 > VM 시간 제한 설정에서 날짜를 고르고, 종료할 때 할 일을 **삭제**로 바꾼다(기본은 중지이고, 중지하면 디스크 요금이 남는다). 최대 120일 뒤까지 정할 수 있다
- 외부 IP 를 고정으로 바꾸지 않는다. 고정 IP 는 서버를 지워도 남아 요금이 나온다

어느 쪽이든 접속해서 Docker 를 깐다.

```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 git
```

### 2. 야후가 응답하는지 확인
화면을 공개하기 전에 본다. 앱이 쓰는 라이브러리로 받아 보고, 행이 나오면 된다. 받지 못하면 멈추고 시세를 다시 정한다.

```bash
sudo docker run --rm ghcr.io/klmin/chartline:latest python -c "import yfinance; print(yfinance.Ticker('005930.KS').history(period='5d'))"
```

이미지를 받지 못하면(`denied`) GitHub 의 chartline 패키지 설정에서 공개로 바꾼다. 처음 올라간 패키지는 비공개다.

### 3. DNS
Cloudflare 에 `chart` A 레코드를 서버의 공인 IP 로 넣는다. 프록시는 끈다(DNS 만). 켜면 모든 방문자가 Cloudflare 의 IP 로 보여 요청 수 제한이 함께 걸린다.

### 4. 켜기

```bash
sudo git clone https://github.com/klmin/chartline /opt/chartline
```

국내 전체 종목을 한글로 찾으려면 공공데이터포털 키를 `/opt/chartline/deploy/.env` 에 넣는다. 없어도 켜진다. GCP 의 로드 밸런서 구성으로 옮긴 뒤에는 Secret Manager 에 둔다([docs/deploy.md](../docs/deploy.md#설정과-키)).

```bash
sudo install -m 600 /dev/null /opt/chartline/deploy/.env && sudo nano /opt/chartline/deploy/.env
```

파일의 내용은 한 줄이다. 값에 `$` 가 있으면 작은따옴표로 감싼다.

```
DATA_GO_KR_SERVICE_KEY=일반 인증키(Decoding)
```

앱을 받아 켜고, 이어서 Caddy 를 켠다.

```bash
sudo /opt/chartline/deploy/update.sh && sudo docker compose -f /opt/chartline/deploy/compose.yml up -d
```

자동으로 바꾸게 한다.

```bash
sudo cp /opt/chartline/deploy/chartline-update.* /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now chartline-update.timer
```

https://chart.klmin.dev 를 연다. GCP 에서 로드 밸런서 구성으로 갈 것이면 타이머는 켜지 않아도 된다.

## 그 뒤

- **앱:** `main` 에 머지하면 저절로 바뀐다. 새 이미지가 켜지지 않으면 이전 이미지로 되돌리고, 그 이미지는 다시 시도하지 않는다. 기록은 `journalctl -u chartline-update` 에 남는다
- **건너뛴 이미지를 다시 시도하기:** 이미지가 아니라 서버의 일시적인 문제로 실패했을 때 쓴다

```bash
sudo rm /opt/chartline/deploy/.failed-image && sudo /opt/chartline/deploy/update.sh
```

- **이 폴더의 설정과 `.env`:** 저절로 바뀌지 않는다. 서버에서 받아 다시 켠다

```bash
sudo git -C /opt/chartline pull && sudo docker compose -f /opt/chartline/deploy/compose.yml up -d && sudo docker compose -f /opt/chartline/deploy/compose.yml restart caddy
```

- **서버를 다시 만들 때:** 위 순서를 다시 하고 DNS 의 IP 를 바꾼다. 이 구성에는 아직 DB 가 없어 로그인을 쓸 수 없다. GCP 에서 옮겨 올 때는 `compose.yml` 에 DB 를 더하고 [데이터를 옮긴다](../docs/deploy.md#db)

## 설정을 고칠 때

이미지를 만들고 실제로 켜서 본다. CI 의 Image 도 ARM 과 x86 에서 같은 것을 돌린다.

```bash
docker build -t chartline:test . && deploy/test-update.sh
```
