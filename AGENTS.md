# 작업 원칙

이 저장소의 코드는 다음 작업의 본보기가 됩니다. 기존 코드의 패턴을 따르되,
따르려는 패턴이 우회 코드나 중복으로 보이면 복제하지 말고 먼저 알려 주세요.
코드 작성 원칙은 docs/CLEAN_CODE.md, Git·코드 컨벤션은 docs/CONVENTION.md를 따릅니다.

## 문제를 고칠 때
- 증상을 덮지 말고 근본 원인을 고칩니다. sleep, 재시도, 예외 무시, 경고 억제로
  넘어가고 싶어질 때는 멈추고 원인을 설명해 주세요.
- 린트, 타입, 테스트가 실패하면 규칙을 끄거나 테스트를 약하게 만들지 않습니다.
  규칙이 틀렸다고 판단되면 고치기 전에 이유를 말해 주세요.
- 옳은 일을 하지 않은 이유를 주석이나 문서에 적어 두지 않습니다.
  주석은 코드만으로 알 수 없는 사실에만 씁니다.
- 새로 만들기 전에 기존 함수·파일이 있는지 먼저 찾습니다.

## 작업을 끝냈다고 말하기 전에
- 빌드와 전체 테스트를 실행하고 결과를 보여 주세요.
- 동작이 바뀌었다면 실제로 실행해 확인한 증거(요청과 응답, 로그, 스크린샷)를 남겨 주세요.
- 확인하지 못한 부분이 있으면 그대로 밝혀 주세요.

## PR을 올리기 전에
- issue-note 스킬로 docs/issues/<이슈번호>-<기능명>.md를 작성해 같은 PR에 넣습니다.
- 확인한 할 일만 이슈 체크박스에 체크합니다.
- 서버와 앱의 약속(URL·응답 키·Redis 키)을 바꿨다면 앱(`android/`), 양쪽 테스트, API 매뉴얼(`backend/MainServer/manual.txt`)도 같은 PR에서 바꿉니다(#63).

## 같은 지적을 다시 받았을 때
- 이 문서에 문장을 추가하기보다, 린트 규칙이나 아키텍처 테스트나 타입으로
  자동 차단할 방법을 먼저 제안해 주세요.

## 명령어
- PR을 올리면 CI(`.github/workflows/ci.yml`)가 아래 검사·테스트·Android 빌드와 린트, 비밀 정보 검사를 다시 돌립니다. 로컬에서 먼저 통과시키고 올려 주세요.
- 코드 검사 (커밋 전, `backend` 폴더에서): `MainServer/.venv/bin/ruff check --fix .` → `MainServer/.venv/bin/ruff format .` (규칙은 `backend/ruff.toml`, 원래 모델 코드는 검사 안 함)
- Android 빌드: `cd android && JAVA_HOME=~/Library/Java/JavaVirtualMachines/ms-17.0.20.1/Contents/Home ./gradlew assembleDebug` (Gradle 7.4라 JDK 17, `android/local.properties` 필요)
- 테스트 (Mac Redis가 켜져 있어야 함, 테스트용 DB 15번만 씀)
  - Main: `cd backend/MainServer && .venv/bin/python -m pytest tests` (앱이 받는 업로드·학습·TTS API 응답)
  - Model: `cd backend/ModelServer && .venv/bin/python -m pytest tests` (학습·TTS 워커 규칙, Mac Redis가 켜져 있어야 함, 테스트용 DB 15번만 씀)
- 로컬 실행 (Mac):
  - DB·Redis: `cd backend/MainServer && docker compose up -d` (Tailscale 먼저 켜기)
  - Main: `cd backend/MainServer && .venv/bin/python main.py` → http://localhost:28300/docs (`.env` 필요, README 참고)
  - Model: `cd backend/ModelServer && .venv/bin/python main.py` → http://localhost:48000/docs
  - 학습·TTS 요청은 GPU와 수 분의 시간을 씁니다. 실행 전에 물어봐 주세요.

## 구조
- `backend/MainServer`: 앱이 부르는 API(FastAPI, 28300)와 MariaDB. Model Server의 코드를 import하지 않습니다.
  - 학습은 `train_queue.py`, TTS는 `tts_queue.py`가 Redis에 작업을 넣고 결과를 읽습니다 (Windows 워커가 처리). 그 밖의 Model 호출(업로드, 파일, 사용자 삭제)은 HTTP
- `backend/ModelServer`: 프로젝트 코드는 아래 파일뿐입니다.
  - `main.py`(FastAPI, 48000. 녹음 파일 올리기·목록·삭제, 사용자 삭제만. 학습·TTS는 HTTP 주소 없이 워커가 Redis로 받는다, #47)
  - 번역 음성은 GPT-SoVITS(같은 Windows에 따로 설치, `scripts/install_gpt_sovits.ps1`, #137)가 참고 토막을 따라 읽는다. RVC 시절 코드는 #141에서 지웠다 (태그 `rvc-final`)
  - `training.py`(학습 = 참고 토막 고르기 `make_reference_clips` → 미세 학습 `fine_tune`, #150. 모델은 `user/{uuid}/model/gpt.ckpt`·`sovits.pth`), `command.py`(하위 프로세스 실행기)
  - `scripts/gpt_sovits/finetune.py`(#150, GPT-SoVITS Python): WebUI와 같은 순서·기본값으로 자르기 → Whisper 받아 적기 → 1A·1B·1C → SoVITS 8 epoch → GPT 15 epoch(배치 6), 마지막 모델만 남기고 중간 파일은 지운다
  - `reference_clip.py`(참고 토막 고르는 규칙, #138, numpy만): 말소리 구간 자르기 → 5~10초 후보 → 소리 크기 거르기 → 점수 줄 세우기, `user/{uuid}/reference/reference.json` 읽기·쓰기. 점수를 내는 모델(DNSMOS·ERes2NetV2·Whisper)은 `scripts/gpt_sovits/pick_reference.py`가 GPT-SoVITS Python(3.12, `GPT_SOVITS_DIR`)으로 돌고, 학습 워커가 `training.make_reference_clips`로 부른다
  - `job_worker.py`(워커 공통: Redis 스트림에서 꺼내기, `job:{id}` 기록, 재시도. 다시 해도 같은 실패는 `JobFailed`). 워커 이름은 `컴퓨터이름-번호`(`--number`, 기본 1). 한 컴퓨터에 같은 종류의 워커를 여러 개 켤 때는 번호를 다르게, 다시 켤 때는 같은 번호로 (#51)
  - `train_worker.py`(학습 워커, 서버와 별개 프로세스. 학습 한 건만 하고 나머지는 `job_worker.py`)
  - `tts_worker.py`(TTS 워커, `stream:tts`. TTS 한 건만 하고 나머지는 `job_worker.py`). **GPT-SoVITS Python으로 GPT-SoVITS 폴더에서 실행**(#152): 워커마다 엔진을 들고, 사용자 파일은 `MODEL_SERVER_DIR` 기준 절대 경로. 참고 토막·학습한 모델이 없으면 바로 실패
  - `gpt_sovits.py`(#152): `Engine`(GPT-SoVITS `TTS`를 감쌈, `use_model`로 사용자 모델 바꿔 끼우기 약 2.2초, 같은 사용자면 그대로), `read_with_my_voice`(1등 참고 토막으로 읽기, 길이가 2초 + 글자당 한국어 0.3·영어 0.11초를 넘거나(반복) 글자당 0.1·0.035초보다 짧으면(잘림) 다시, 음량을 -20dBFS로 맞춤, 언어는 한글 있으면 ko 아니면 en). 엔진 import는 `Engine` 안에서만 (테스트·학습 워커는 GPT-SoVITS 없이 돈다)
  - `tests/`(pytest. 실행 명령은 위 "명령어")
  - `scripts/`: `install_gpt_sovits.ps1`(GPT-SoVITS 설치, #137), `gpt_sovits/`(GPT-SoVITS Python으로 도는 스크립트: 설치 확인, 참고 토막 고르기 `pick_reference.py`, 미세 학습 `finetune.py`)

## Redis 키 (Main과 워커의 약속)
Main(`MainServer/train_queue.py`)과 워커(`ModelServer/job_worker.py`, `*_worker.py`)는 서로 import하지 않고 아래 이름으로만 만납니다. 한쪽을 바꾸면 다른 쪽과 양쪽 테스트도 같이 바꿉니다.

| 키 | 종류 | 쓰는 쪽 → 읽는 쪽 | 내용 |
| --- | --- | --- | --- |
| `stream:train` / 그룹 `train-workers` | Stream | Main(`XADD`) → 학습 워커 | 한 줄에 `job_id` |
| `stream:tts` / 그룹 `tts-workers` | Stream | Main(`XADD`) → TTS 워커 | 한 줄에 `job_id` |
| `job:{job_id}` | Hash | Main이 만들고 워커가 상태를 바꿈 | `type`, `user`, `status`, `attempts`, `error`, `message_id`, 시각들, `started_ms`(워커가 Redis 시계로 적은 시작 시각, Main이 학습 중 지난 시간을 잰다, #148) (TTS는 `text`) |
| `user:{uuid}:train` | String | Main | 그 사용자의 최근 학습 `job_id` |
| `job:{job_id}:result` | String (bytes) | 워커 → Main(`GETDEL`) | 작업 결과 (TTS는 wav). Main이 가져가면서 지움, 못 가져가면 10분 뒤 자동 삭제 |
| `job:{job_id}:done` | List | 워커 → Main(`BLPOP`) | 최종 `success` / `fail` 신호 (재시도 중에는 없음). 10분 뒤 자동 삭제 |
| `translate:chars:{YYYY-MM-DD}` | String (숫자) | Main만 (`translation_limit.py`) | 그날 번역한 글자 수. `TRANSLATE_DAILY_CHAR_LIMIT`을 넘으면 429 (#105). 이틀 뒤 자동 삭제 |

`status`: `queued`(Main) → `progress`(워커) → `success` / `fail`(워커)
- `android/`: Java 앱. Main Server만 호출합니다.
