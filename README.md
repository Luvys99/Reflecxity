# Reflecxity

녹음한 **내 목소리**로 번역된 문장을 읽어 주는 AI 음성 통역 앱입니다.
졸업 작품(2024)의 원본 코드를 가져와서, **Model Server를 분석하고 개선하는 개인 저장소**입니다.

## 원본과 역할

| 구분 | 내용 |
| --- | --- |
| 원본 백엔드 | [Reflecxity/Reflecxity-Back-End-Project](https://github.com/Reflecxity/Reflecxity-Back-End-Project) |
| 원본 Android 앱 | [Reflecxity/Reflecxity-Project](https://github.com/Reflecxity/Reflecxity-Project) |
| 원본 개발 | 졸업 작품 팀 (코드는 팀원이 작성, 저는 보고서와 발표 담당) |
| 이 저장소 | 원본을 가져온 뒤 제가 진행한 **분석과 개선 작업** |

- 첫 커밋(`졸업 작품 원본 코드 가져옴`)은 원본 커밋의 파일을 **수정 없이** 옮긴 것입니다.
- 그 이후의 커밋이 이 저장소에서 진행한 개선 작업입니다.

## 구조

```
Reflecxity/
├── backend/
│   ├── MainServer/    구글 로그인, 번역 대행, 학습·TTS 대기열 (FastAPI + MariaDB + Redis)
│   └── ModelServer/   녹음 저장(FastAPI), 학습 워커(참고 토막 고르기), TTS 워커(GPT-SoVITS 호출)
└── android/           녹음, STT, 번역, 재생 (Android)
```

```
학습: 녹음 → 참고 토막(깨끗하고 또렷한 5~10초 + 그 토막에서 한 말) 고르기 → GPT-SoVITS 미세 학습(내 목소리 모델)
TTS:  번역된 문장 + 참고 토막 → [GPT-SoVITS] → 내 목소리·말투의 음성
```

원본은 기계 음성(edge-tts)을 RVC로 내 음색만 바꾸는 방식이라 말투가 기계 같았습니다. GPT-SoVITS 미세 학습으로 바꾼 과정과 비교는 아래 "번역 음성: RVC → GPT-SoVITS"에 있습니다. 바꾸기 전 코드는 태그 [`rvc-final`](../../tree/rvc-final)에 있습니다.

## 번역 음성: RVC → GPT-SoVITS

### 들어 보기

같은 1분 녹음(공개 화자)으로 학습해 같은 문장을 읽힌 결과입니다. 학습한 목소리 → 번역할 문장 → RVC → GPT-SoVITS 학습 없이 → GPT-SoVITS 미세 학습 순서로 나옵니다. 모든 소리는 같은 음량(-23 LUFS)으로 맞췄습니다.

<!-- 영상: GitHub 웹에서 README를 편집해 docs/media의 mp4를 이 자리에 끌어다 놓으면 재생기가 붙는다 -->
- 여성: [docs/media/compare_female.mp4](docs/media/compare_female.mp4)
https://github.com/user-attachments/assets/a5a3015e-4300-4b80-b27b-6805607a53bc 
- 남성: [docs/media/compare_male.mp4](docs/media/compare_male.mp4)
https://github.com/user-attachments/assets/3a068fd4-828c-447f-9063-a2c5c1a07ef5





### 비교

공개 화자 2명([Zeroth-Korean](https://openslr.org/40/) 126번 여성·149번 남성, CC BY 4.0, 1분 녹음), 같은 10문장(한국어 5·영어 5), GPT-SoVITS는 3회 평균, 음량을 맞춘 뒤 측정 ([#136](../../issues/136), [#150](../../issues/150)).

| 방식 | 목소리 닮음 ↑ (여/남) | 영어 발음 오류 ↓ | 한국어 발음 오류 ↓ | 음질 ↑ | 실패 | 학습 (1분 녹음) |
| --- | --- | --- | --- | --- | --- | --- |
| RVC (원래) | 0.67 / 0.67 | 12% / 12% | 19% / 6% | **3.05 / 3.20** | 1/10 | 약 3분 |
| GPT-SoVITS 학습 없이 ([#139](../../issues/139)) | 0.67 / 0.72 | 35% / 22% | 13% / 21% | 2.56 / 2.75 | 0 | 30초 |
| GPT-SoVITS → RVC 조합 | 0.72 / 0.68 | 49% / 40% | 31% / 23% | 2.79 / 2.89 | 0 | 약 3분 |
| **GPT-SoVITS 미세 학습 (지금)** | **0.81 / 0.80** | **5%** / 12% | **4% / 4%** | 2.97 / 2.89 | **0** | 6분 31초 |

- 목소리 닮음: 원래 녹음과 결과의 화자 임베딩(ERes2NetV2) 코사인 유사도
- 발음 오류: 결과를 Whisper large-v3로 받아 적어 입력 문장과 비교 (영어 단어 오류율, 한국어 글자 오류율)
- 음질: DNSMOS 전체 점수 (1~5)
- TTS 한 문장: RVC 2~3.5초(+ edge-tts 실패), 미세 학습 1~2.3초 (사용자가 바뀌면 모델 바꿔 끼우기 +2.2초)

### 시행착오

1. **기계 말투 ([#135](../../issues/135))**: RVC는 edge-tts 기계 음성 위에 음색만 바꿔서 억양·끊어 읽기가 기계 그대로였다.
2. **성급한 교체 ([#136](../../issues/136), [#139](../../issues/139))**: 내 녹음으로 한 번 들어 보고 GPT-SoVITS를 **학습 없이**(5~10초 참고 토막만 따라 읽기) 붙였다.
3. **지표로 다시 비교**: 공개 녹음과 지표로 RVC와 비교하니 학습 없이는 발음·음질이 RVC보다 나빴다. 원인은 두 가지였다.
   - 출력 음량이 다른 방식보다 15~25dB 작았다 (작게 들리고, 키우면 지지직) → 음량 맞추기
   - 공식 WebUI의 기본 사용법은 1분 이상 녹음으로 SoVITS·GPT를 **미세 학습**하는 것이었다
4. **미세 학습 ([#150](../../issues/150))**: WebUI와 같은 순서·기본값으로 학습 워커가 미세 학습 → 위 표처럼 닮음·발음 모두 1등
5. **공용 서버 → 워커 = 엔진 ([#152](../../issues/152))**: #139에서 Python 버전 차이로 엔진을 공용 HTTP 서버 하나(모델 자리 1개)로 떼어 놓아, 사용자별 모델이 생기자 동시에 읽지 못했다. RVC 때처럼 워커마다 엔진을 들게 되돌렸다. 반복("이이이…")·잘림은 결과 길이로 알아채 다시 만든다.
6. **GPU 1대의 한계 ([#155](../../issues/155))**: GPT-SoVITS는 RVC보다 GPU를 많이 써서, 워커를 늘려도 처리량이 늘지 않고 학습과 GPU를 다퉈 학습이 2배 느려졌다 → 워커 1개. 구조는 GPU를 늘리면 워커만 추가하면 되게 만들었고, 자원의 한계로 GPU를 늘리지 못했다.

배운 점: 평가 기준과 기준선(기존 방식)을 먼저 정하고, 새 방식은 공식 사용법대로 쓰며, 확인될 때까지 옛 방식을 남겨 둔다(태그 `rvc-final`).

## Model Server 실행 (Windows + NVIDIA GPU)

Model Server와 학습·TTS 워커는 GPT-SoVITS(아래)와 **같은 Windows 컴퓨터**에서 돌립니다. 워커가 GPT-SoVITS의 Python과 API를 쓰기 때문입니다.

### 확인한 환경

| 항목 | 버전 |
| --- | --- |
| OS | Windows |
| GPU | NVIDIA GeForce RTX 3060 12GB |
| Python | 3.9 (`install.bat`이 Miniconda로 설치. GPT-SoVITS는 자기 Python 3.12를 따로 가짐) |

### 1. 설치

Git이 필요합니다. 경로에 한글이나 띄어쓰기가 없는 곳에 받습니다.

```powershell
mkdir C:\dev
cd C:\dev
git clone https://github.com/Luvys99/Reflecxity.git
cd Reflecxity\backend\ModelServer
.\install.bat
```

`install.bat`은 `%UserProfile%\Miniconda3`에 Miniconda를 설치하고 `ModelServer\env`에 Python 3.9 환경을 만든 뒤 `requirements.txt`(FastAPI·Redis·requests 정도)를 설치합니다. 시스템에 Python을 등록하지는 않습니다.

### 2. 설정 (`.env`)

```powershell
copy .env.example .env
```

`REDIS_HOST`(Main Server가 있는 컴퓨터), `REDIS_PASSWORD`를 채웁니다. GPT-SoVITS를 기본 위치(`C:\dev\gpt-sovits`)가 아닌 곳에 두었다면 `GPT_SOVITS_DIR`도 적습니다.

### 3. 실행

창 3개에서 하나씩 켭니다. TTS 워커는 GPT-SoVITS 엔진을 직접 들고 있어서 **GPT-SoVITS의 Python**으로 실행합니다 ([#152](../../issues/152)).

```powershell
.\start.bat                                                  # Model Server (녹음 저장, 48000)
env\python.exe train_worker.py                                # 학습 워커 (참고 토막 + 미세 학습)
C:\dev\gpt-sovits\runtime\python.exe tts_worker.py --number 1 # TTS 워커 (사용자 모델로 읽기)
```

- **GPU 1대에서는 TTS 워커를 1개만 켭니다.** 워커마다 엔진을 따로 들어 동시에 읽을 수 있지만, GPT-SoVITS는 RVC보다 GPU를 많이 써서 2개를 켜면 학습과 GPU 메모리가 부딪쳐 학습이 2배 가까이 느려졌습니다 ([#155](../../issues/155)). GPU 컴퓨터를 늘리면 그 컴퓨터에서 워커를 켜면 됩니다 (같은 대기열을 나눠 처리)
- TTS 워커는 켜질 때 `backend/ModelServer/assets/warmup_ko.wav`로 한 번 읽어 둡니다(안 하면 첫 요청만 약 14초). 이 녹음은 [Zeroth-Korean](https://openslr.org/40/)(CC BY 4.0) 126번 화자의 문장입니다

- Main Server(다른 컴퓨터)에서 접속하려면 Windows 방화벽에서 48000 포트를 허용합니다.
- 동작 확인은 Main까지 켜고 아래 "Main Server 실행"의 동작 확인으로 봅니다.

1분 녹음 기준 걸린 시간입니다 (RTX 3060).

| 단계 | 시간 |
| --- | --- |
| 학습: 참고 토막 고르기 + 미세 학습 ([#150](../../issues/150)) | 6분 31초 (원래 RVC 학습 3분 7초) |
| TTS 한 문장 (Main 요청 → 음성 받기) | 1.3~3.7초 (원래 edge-tts + RVC 3~17초, 10문장 중 2개 실패) |

### 몇 명까지 감당하나 (부하 테스트, [#155](../../issues/155))

RTX 3060 1대, 미세 학습한 사용자 2명이 번갈아, 같은 영어 문장을 한꺼번에 보냈을 때 (TTS 워커 2개로 측정, 2회).

| 동시 요청 | 평소: 가장 늦은 요청 | 평소: 분당 처리 | 학습 중: 가장 늦은 요청 | 학습 중: 분당 처리 |
| --- | --- | --- | --- | --- |
| 1 | 2.1초 | — | 2.6초 | — |
| 5 | 10~11초 | 27~29 | 17초 | 17 |
| 10 | 15~16초 | 37~39 | 25초 | 24 |

- 60개 모두 성공, 반복·잘림으로 다시 만든 것 0개
- 워커 2개가 동시에 읽으면 GPU를 나눠 써서 각자 느려진다(1명 2초 → 2명 동시 각자 4~5초). **처리량은 GPU 계산에 묶여 있다**
- TTS 워커 2개(엔진 2개, 약 4.8GB)를 띄워 두면 학습과 GPU 메모리가 부딪쳐 1분 녹음 학습이 6분 31초 → 12분 8초(SoVITS 185초 → 516초)로 느려졌다 → 워커 1개로 줄였다
- 결론: GPU 작업을 대기열 뒤 워커로 나눠 **GPU를 늘리면 워커만 추가해 처리량을 늘리는 구조**로 만들었고, 이 프로젝트는 GPU 1대라 그 한계 안에서 워커 1개로 운영한다

### 원래 스크립트에서 고친 것

- **`install.bat`**: `setuptools<70`으로 고정했습니다 (최신 setuptools에는 `pkg_resources`가 없어 설치한 패키지를 불러올 때 오류). RVC용 torch(CUDA) 설치는 뺐습니다 ([#141](../../issues/141)).
- **`start.bat`**: 원래 팀 컴퓨터의 경로(`C:\Users\user\rvc-cli`)가 고정돼 있어서, 파일이 있는 폴더 기준으로 실행하게 바꿨습니다.

## GPT-SoVITS 설치 (Windows + NVIDIA GPU)

번역 음성을 RVC 대신 GPT-SoVITS(v2ProPlus, 학습 없이 참고 토막만 사용)로 만들기 위한 설치입니다 ([#135](../../issues/135), 비교 결과 [#136](../../issues/136)). Model Server와 같은 Windows에 **따로** 설치합니다 (패키지가 Python 3.12 전용 환경을 갖고 있음).

- 필요한 공간: 약 35GB (패키지 10.9GB + 푼 폴더 약 20GB + 받아 적기 모델 약 3GB). 설치가 끝나면 패키지(`C:\dev\gpt-sovits-download`)는 지워도 됩니다
- 확인한 환경: Windows, RTX 3060 12GB (드라이버 610.88)

### 1. 설치

```powershell
cd C:\dev\Reflecxity\backend\ModelServer
powershell -ExecutionPolicy Bypass -File scripts\install_gpt_sovits.ps1
```

`C:\dev\gpt-sovits`에 아래 순서로 설치하고, 다시 실행하면 끝난 단계는 건너뜁니다.

1. 통합 패키지 `GPT-SoVITS-v5-20261005.7z` 받기 (Hugging Face `lj1995/GPT-SoVITS-windows-package`, SHA256 확인). 이미 받은 파일이 있으면 `-PackagePath <파일>`
2. 압축 풀기 (7-Zip 공식 `7zr.exe`, 설치 없이 실행만)
3. 한국어 형태소 분석기 `python-mecab-ko` + `eunjeon` 연결 파일 (아래 "패키지에서 고친 것")
4. 받아 적기 모델 Faster Whisper `large-v3` → `models\faster-whisper-large-v3`
5. 참고 토막 깨끗함 점수 모델 DNSMOS (Microsoft, CC BY 4.0) → `models\dnsmos\sig_bak_ovr.onnx`
6. 확인: 한국어 형태소 분석, Whisper(GPU), DNSMOS, 목소리 닮음 모델(ERes2NetV2, GPU)이 `[OK]`로 나와야 합니다

### 2. 쓰는 곳

따로 켤 서버는 없습니다. 워커들이 이 폴더를 씁니다.
- 학습 워커는 학습할 때 이 폴더의 Python으로 참고 토막을 고르고([#138](../../issues/138)) 미세 학습합니다([#150](../../issues/150)). 다른 곳에 설치했다면 Model Server `.env`에 `GPT_SOVITS_DIR`를 적습니다 (기본 `C:\dev\gpt-sovits`)

- TTS 워커는 이 폴더에서 엔진(v2ProPlus + GPU, `GPT_SoVITS/configs/tts_infer.yaml`)을 올리고, 작업마다 그 사용자의 미세 학습 모델로 바꿔 끼워 읽습니다 ([#152](../../issues/152))

### 패키지에서 고친 것

- **한국어 형태소 분석**: 패키지(g2pk2)는 Windows에서 `eunjeon`을 쓰는데 `eunjeon`은 Python 3.6용만 있어 설치되지 않습니다 (한국어 문장이 전부 실패). 같은 일을 하는 `python-mecab-ko`를 설치하고 `eunjeon` 이름으로 연결합니다 (`scripts/gpt_sovits/eunjeon`)
- **Faster Whisper가 켜지지 않음**: `ctranslate2` 3.24가 cuDNN 8(`cudnn64_8.dll`)을 찾는데 패키지의 torch에는 cuDNN 9만 있습니다. cuDNN 8은 패키지 안 `nvidia\cudnn\bin`에 있지만 Windows가 찾지 못해서, 쓰는 쪽에서 그 폴더를 DLL 경로와 `PATH`에 넣습니다 (`scripts/gpt_sovits/cuda_dlls.py`)

## Main Server 실행 (macOS)

Main Server는 사용자(UUID)를 MariaDB에 저장하고, 녹음 업로드·학습·TTS 요청을 Model Server로 전달합니다. Model Server가 다른 컴퓨터(예: Windows GPU 컴퓨터)에 있어도 됩니다 ([#2](../../issues/2)).

### 1. 설정 (`.env`)

DB 계정과 Model Server 주소처럼 컴퓨터마다 다른 값은 `backend/MainServer/.env`에 둡니다 (git에 올리지 않음). 환경 변수가 있으면 `config.ini` 값보다 우선합니다.

```bash
cd backend/MainServer
cp .env.example .env
# .env를 열어 DB_USER, DB_PASSWORD, REDIS_PASSWORD, TAILSCALE_IP를 채우고,
# Model Server가 다른 컴퓨터면 MODEL_SERVER_URL=http://<그 컴퓨터 IP>:48000
```

### 2. MariaDB + Redis (Docker)

`backend/MainServer/docker-compose.yml`이 `.env` 값으로 두 컨테이너를 띄웁니다. 처음 실행할 때 `reflecxity` DB와 계정이 만들어지고, 테이블은 Main Server가 시작할 때 `db_schema.sql`로 만듭니다. Redis는 학습·TTS 작업 큐로 씁니다 ([#17](../../issues/17)).

```bash
docker volume create reflecxity-db           # 처음 한 번만 (데이터를 컨테이너 밖에 보관)
docker volume create reflecxity-redis-data
docker compose up -d                         # 끄기: docker compose stop
```

| 컨테이너 | 열리는 주소 | 이유 |
| --- | --- | --- |
| `reflecxity-db` (MariaDB 11) | `127.0.0.1:3306` | Main(같은 Mac)만 쓴다 |
| `reflecxity-redis` (Redis 7, AOF) | `127.0.0.1:6379`, `TAILSCALE_IP:6379` | Main + Tailscale로 들어오는 Windows 워커. 비밀번호 `REDIS_PASSWORD` 필요 |

- **Tailscale을 먼저 켜야 합니다.** `TAILSCALE_IP` 주소가 없으면 Redis 포트를 열 수 없어 컨테이너가 뜨지 않습니다
- `DB_ROOT_PASSWORD`는 DB 관리용이라 `.env`에 따로 적어 둡니다 (Main Server는 쓰지 않음)

### 3. Python 가상 환경과 실행

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

- 주소: `http://localhost:28300`, API 문서: `http://localhost:28300/docs`
- 로그에 `테이블 생성 완료`가 나와야 합니다
- `mysql-connector-python`은 8.x로 고정했습니다. 9.x에서는 `cursor.execute(..., multi=True)`가 없어져 테이블 생성이 실패합니다

### 4. 동작 확인 (Main → Model)

모든 요청에 앱 키 헤더(`X-App-Key`, `.env`의 `APP_KEY`, [#103](../../issues/103))가, 사용자별 요청에는 출입증(`Authorization: Bearer <access token>`)이 필요합니다. 사용자와 출입증은 앱의 구글 로그인(`POST /auth/google`, [#119](../../issues/119))으로 만듭니다.

```bash
H1="X-App-Key: <APP_KEY>"; H2="Authorization: Bearer <access token>"

# 1) 녹음 업로드 (m4a / ogg / wav, 그 밖은 400)
curl -H "$H1" -H "$H2" -F "file=@voice.m4a" localhost:28300/users/<uuid>/recordings

# 2) 학습 요청 (대기열에 들어감) → 상태 확인: {"status": "queued" | "progress" | "success" | "fail", ...}
curl -H "$H1" -H "$H2" -X POST localhost:28300/users/<uuid>/training
curl -H "$H1" -H "$H2" localhost:28300/users/<uuid>/training

# 3) 번역 (Main이 Google 번역을 대신 부름, .env에 GOOGLE_TRANSLATE_API_KEY 필요)
curl -H "$H1" -H "$H2" -X POST localhost:28300/translations -H "Content-Type: application/json" -d '{"text": "안녕하세요", "target": "en"}'

# 4) TTS (결과 음성 파일을 바로 받음)
curl -H "$H1" -H "$H2" -X POST localhost:28300/users/<uuid>/tts -F "tts_text=Hello, this is my voice." -o result.wav
```

걸린 시간은 위 "Model Server 실행"의 표를 봅니다 (학습 1분 녹음 28초, TTS 1.3~3.7초).

### 5. 다른 사람에게 잠깐 열기 (체험·시연용)

팀원 폰처럼 Tailscale 밖의 기기가 써 보게 할 때만 Main을 HTTPS로 엽니다 ([#77](../../issues/77)). 다른 서버(Redis, DB, Model)는 열리지 않습니다.

```bash
tailscale funnel --bg 28300          # 열기 → https://<이 Mac 이름>.<tailnet>.ts.net
tailscale funnel status              # 열려 있는지
tailscale funnel --https=443 off     # 닫기
```

- 열려 있는 동안은 주소를 아는 누구나 부를 수 있고, 주소는 인증서 공개 기록으로 금방 알려집니다. **쓸 때만 열고 끝나면 닫습니다**
- 보호 장치 ([#103](../../issues/103), [#105](../../issues/105)). 값은 `.env` (`.env.example` 참고)
  - 요청 수 제한: 사용자 만들기·학습 요청·번역은 IP별, 업로드·TTS는 사용자별. 넘으면 429. Funnel을 거친 요청은 Tailscale이 넘겨준 진짜 IP로 센다
  - 번역 하루 글자 수 상한 (`TRANSLATE_DAILY_CHAR_LIMIT`)
  - 앱 전용 문구 `APP_KEY`: 있으면 헤더 `X-App-Key`가 같은 요청만 받는다(401). 앱은 `local.properties`의 `app_key`로 보낸다. curl·Swagger로 확인할 때도 이 헤더가 필요하다 (Swagger는 Authorize 버튼)
  - 열기 전에 `.env`에 `DOCS_ENABLED=false`를 넣고 Main을 다시 켜면 API 목록(`/docs`)이 꺼진다
- 사용자 확인(로그인·토큰)은 없다. UUID가 비밀번호 역할이라 남의 UUID를 모르면 그 목소리는 못 쓴다
- 앱: `android/local.properties`의 `mainapi_url`을 위 HTTPS 주소로 바꿔 빌드한 APK를 나눠 줍니다. 개발용 빌드만 에뮬레이터 주소 http를 허용하고, release 빌드는 HTTPS만 씁니다 ([#107](../../issues/107))
- 처음 한 번은 Tailscale 관리 페이지에서 HTTPS 인증서와 Funnel을 허용해야 합니다 (명령이 허용 링크를 보여 줌)

## 개선 작업

개선은 이슈 → 브랜치 → PR로 하나씩 진행합니다. 진행 상황은 [Issues](../../issues)에서 볼 수 있습니다.
