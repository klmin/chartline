# 9단계 상세: 윈도우 PC 앱

백엔드와 화면을 `chartline.exe` 하나로 켠다. 결정과 이유는 ADR 0020.

## 받아서 쓰기
1. GitHub 저장소(쓰기 권한이 없으면 포크한 자기 저장소)의 Actions > Desktop > Run workflow 를 누른다. 끝나면 실행 결과 아래 Artifacts 의 `chartline-windows` 를 받는다. 7일 뒤 지워지므로 그때는 다시 만든다
2. 압축을 푼다. zip 안에서 바로 켜지 않는다
3. `chartline` 폴더의 `chartline.exe` 를 켠다. "Windows의 PC 보호"가 나오면 추가 정보 > 실행을 누른다

새 버전은 앱을 끄고 `chartline` 폴더를 통째로 바꾼다. 관심종목과 설정은 폴더 밖에 있어 남는다.

| 위치 | 내용 |
|---|---|
| `%LOCALAPPDATA%\chartline\.env` | 설정과 키(직접 만든다). 국내 종목 검색을 쓰려면 `DATA_GO_KR_SERVICE_KEY` 를 넣는다. 없어도 켜진다 |
| `%LOCALAPPDATA%\chartline\chartline.log` | 로그. 켜지지 않으면 먼저 본다 |
| `%LOCALAPPDATA%\chartline\webview` | 관심종목과 화면 설정 |

스마트 앱 컨트롤이 막으면 소스에서 켠다(`AGENTS.md` 의 "PC 앱").

## 확인
Desktop 워크플로가 묶은 실행 파일을 윈도우에서 켜 본다(`backend/desktop/smoke.py`). 앱을 묶는 코드가 바뀐 PR 에서도 돈다.

- `chartline.exe --check` 가 통과한다. 창 없이 지표와 금액선을 모두 계산하고 시세 라이브러리를 불러 본다
- 받은 표시가 붙은 채로 켜지고 차트 화면이 열린다(이때 시세는 확인 스크립트가 주는 가짜다)
- 실제 시세도 한 번 받아 본다. 제공처가 막으면 경고만 남긴다
- 켜진 채로 또 켜면 "이미 실행 중"이라고 알린다
- 껐다 바로 켜도 관심종목이 남는다
- 조회 중에 닫아도 프로세스가 끝난다

사람이 자기 PC 에서 볼 것: 받은 zip 을 풀어 켜지는지, 실제 시세가 나오는지, 닫은 뒤 작업 관리자에 `chartline` 이 남지 않는지.
