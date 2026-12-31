# 공개 서버에 올리기

OCI ARM 서버 한 대에 앱과 Caddy 를 컨테이너로 띄운다. 이유는 [ADR 0035](../docs/adr/0035-public-server.md)에 있다.

```
브라우저 → Caddy(HTTPS, 압축) → 앱(화면 + API) → 야후, 재무부, 공공데이터포털
main 머지 → Actions 의 Image 가 ARM 이미지를 GHCR 에 올림 → 서버가 5분마다 확인해 바꿈
```

## 처음 한 번

### 1. 서버
- `VM.Standard.A1.Flex` 1 OCPU, 4GB, Ubuntu 24.04, 공인 IP 있음. "out of host capacity" 가 나오면 장애 도메인을 지정하지 않고 다시 만들거나 나중에 한다
- 서버가 있는 서브넷의 보안 목록에서 TCP 80, 443 의 수신을 연다(소스 `0.0.0.0/0`). 80 은 인증서를 받을 때 쓴다
- 접속해서 Docker 를 깐다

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

국내 전체 종목을 한글로 찾으려면 공공데이터포털 키를 `/opt/chartline/deploy/.env` 에 넣는다. 없어도 켜진다.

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

https://chart.klmin.dev 를 연다.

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

- **서버를 다시 만들 때:** 되살릴 데이터가 없다. 위 순서를 다시 하고 DNS 의 IP 를 바꾼다

## 설정을 고칠 때

이미지를 만들고 실제로 켜서 본다. CI 의 Image 도 ARM 에서 같은 것을 돌린다.

```bash
docker build -t chartline:test . && deploy/test-update.sh
```
