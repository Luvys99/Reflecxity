# Git·코드 컨벤션

> 목적: **누가 (어떤 AI가) 짜도 같은 모양** → 코드를 읽고 고치는 시간이 줄어든다.
> 코드 작성 원칙은 [CLEAN_CODE.md](CLEAN_CODE.md), AI 작업 원칙은 [AGENTS.md](../AGENTS.md)를 따른다.

# Part 1. Git

## 작업 순서

```bash
# 1. 이슈 먼저 만든다 (문제, 방법, 할 일)

# 2. 최신 main에서 브랜치
git switch main
git pull --ff-only
git switch -c feat/119-google-login

# 3. 관련된 변경만 골라서 커밋 (단계마다 나눈다)
git add <관련 파일>
git commit -m "Feat: 구글 ID 토큰을 확인하고 UUID를 돌려준다 (#119)"

# 4. 이슈 정리 문서 작성 → 커밋 (docs/issues/119-google-login.md)

# 5. push → main 대상으로 PR
git push -u origin feat/119-google-login
```

## 브랜치

- `main` 하나만 쓴다. 직접 push하지 않고 PR로만 합친다. 🔧
- 기능 브랜치 이름: `<type>/<이슈번호>-<기능명>` (영어 소문자, 하이픈)

```
feat/48-heartbeat
fix/111-combine-raise
perf/76-edge-tts-timeout
```

## type (브랜치·커밋 공통)

| type | 용도 |
| --- | --- |
| `feat` | 새 기능 |
| `fix` | 버그 수정 |
| `refactor` | 동작은 그대로, 구조 개선 |
| `perf` | 성능 개선 (개선 전후 측정값을 PR에 남긴다) |
| `test` | 테스트 추가·수정 |
| `docs` | 문서 |
| `chore` | 설정·빌드·의존성·CI |

## 커밋 메시지

형식: `<Type>: 변경 내용 (#이슈번호)` — type은 **대문자로 시작**, 내용은 한국어 문장

```
Perf: 기계 음성을 직접 받고 4초 시간 제한·빠른 재시도를 둔다 (#76)

rvc_cli의 run_tts_script는 새 프로세스로 기계 음성을 받고 시간 제한이 없어서,
tts.py에서 edge-tts를 직접 부르고 4초를 넘으면 다시 받는다.
```

- **목적이 다른 변경은 커밋을 나눈다** (기능 추가 + 버그 수정 섞지 않기).
- 설명이 필요하면 한 줄 띄우고 본문에 **이유와 영향**을 쓴다.

## 이슈

- 제목: **무엇을 왜** 하는지 한 문장 (type을 앞에 붙이지 않는다)
  - 예: `녹음 합치기가 실패해도 오류를 삼키고 다음 단계로 넘어간다`, `구글 로그인을 붙여 UUID만으로 사용자를 믿지 않게 한다`
- 라벨: 새 기능·개선 `enhancement`, 버그 `bug`, 문서 `documentation`
- 본문: 「작업 이슈」 템플릿 (문제 → 방법 → 할 일). 정할 것이 있으면 「정할 것」 칸에 선택지와 결정을 남긴다.
- **이슈 1개 = 브랜치 1개 = PR 1개.** 작업 중에 다른 문제를 찾으면 새 이슈로 만든다.
- 할 일 체크박스는 **실제로 확인한 것만** 체크한다.

## PR

- 템플릿 (`.github/pull_request_template.md`): 변경 내용 → 확인 결과 → 공유 사항 → `Closes #번호`
- **확인 결과에는 실제로 실행한 것만** 쓴다. 테스트 결과, 요청과 응답, 로그, 스크린샷. 성능 PR은 개선 전후 측정값.
- PR에는 **이슈 정리 문서**(`docs/issues/<브랜치에서 type을 뺀 이름>.md`)를 같이 넣는다. 양식은 [docs/issues/README.md](issues/README.md). 🔧
- CI(`.github/workflows/ci.yml`)를 통과해야 합칠 수 있다. 🔧
  - `issue note`: 이슈 정리 문서가 있는지
  - `secrets`: gitleaks로 키·비밀번호처럼 생긴 문자열 검사 (예외는 `.gitleaks.toml`)
  - `backend`: ruff → Main 테스트 → Model 테스트
  - `android`: `assembleDebug` + `lintDebug` (린트는 오류만 실패)
- 병합 방식: **Create a merge commit** (브랜치의 단계별 커밋을 남긴다). 병합한 브랜치는 원격·로컬 모두 지운다.
- 서버와 앱의 약속 (URL, 응답 키, Redis 키)을 바꾸면 양쪽 코드, 테스트, API 매뉴얼(`backend/MainServer/manual.txt`)을 **같은 PR**에서 바꾼다.

---

# Part 2. 코드 모양

> 이름·함수 설계·주석 같은 **작성 원칙은 [CLEAN_CODE.md](CLEAN_CODE.md)**. 여기는 "모양" 규칙만.

## Python (MainServer, ModelServer)

| 항목 | 규칙 |
| --- | --- |
| 이름 | 함수·변수 `snake_case`, 상수 `UPPER_SNAKE_CASE`, 클래스 `PascalCase` |
| 설정값 | `.env`에서 읽는다 (`os.getenv`). 새 값은 `.env.example`에도 추가 |
| API 주소 | 명사 복수형 (`/users/{uuid}/recordings`, `/users/{uuid}/training`) |
| API 실패 | `HTTPException` + 상태 코드. 앱이 판단할 값은 `status` 같은 키로 |
| 외부 호출 | `timeout`을 꼭 준다 |
| 로그 | Main은 `logging`. 디버깅용 출력은 커밋 전에 지운다 |
| DB 함수 | `with self.connect() as conn`, 에러를 잡지 않고 올린다 (#19) |
| 테스트 | `tests/test_<대상>.py`, 이름은 한국어 문장, Redis 15번 DB |
| 포맷·린트 | ruff가 정한다 (`backend/ruff.toml`, 한 줄 120자). 커밋 전 `ruff check --fix .` → `ruff format .` 🔧 |
| import | Python 기본 → 설치한 라이브러리 → 우리 코드 순서, `ruff check --fix`가 맞춘다. 무거운 import는 함수 안에서 하고 이유를 적는다 🔧 |

## Android (android/)

| 항목 | 규칙 |
| --- | --- |
| 이름 | 클래스 `PascalCase`, 변수·메서드 `camelCase`, 상수 `UPPER_SNAKE_CASE` (#100) |
| 색·문자열 | 코드에 쓰지 않고 `res/values`(`colors.xml`, `strings.xml`)에 둔다 |
| 서버 호출 | `MainApi`를 거친다 (앱 키·주소를 한 곳에서 붙인다) |
| 서버 주소·키 | `local.properties` → `BuildConfig`. 코드에 쓰지 않는다 |
| 빌드 | `cd android && JAVA_HOME=<JDK 17> ./gradlew assembleDebug` (Gradle 7.4라 JDK 17 필요) |

---

# Part 3. 🚫 하지 말 것 (그리고 대신 할 것)

> 🔧 표시는 린트(ruff)·저장소 설정·CI로 **자동으로 막는** 항목이다. 나머지는 리뷰로 본다.

## Git

| ❌ 하지 말 것 | 왜 위험한가 | ✅ 대신 이렇게 |
| --- | --- | --- |
| `main`에 직접 push 🔧 | 검사 없이 코드가 들어간다 | 기능 브랜치 → PR |
| 비밀 파일 커밋 (`.env`, `local.properties`, `config.ini` 비밀번호) 🔧 | 한 번 올라가면 유출된 것으로 본다 | `.gitignore` 확인, `git status`로 확인. 올라갔으면 **키부터 재발급** |
| `git add .`로 전부 올리기 | 관련 없는 파일·실행 때 바뀐 파일(`rvc/configs/*.json`)이 섞인다 | `git add <관련 파일>` |
| 이미 push한 커밋에 `amend`, `push --force` | 기록이 어긋난다 | 새 커밋으로 고치거나 `git revert` |
| 이슈 없이 작업 시작 | 무슨 작업인지, 언제 끝인지 모른다 | 이슈 먼저 (문제·방법·할 일) |
| 기능 + 버그 수정 + 리팩토링을 한 PR에 | 리뷰·되돌리기가 어렵다 | 목적별로 이슈·PR 분리 |
| PR에 "잘 될 것 같습니다" | 확인한 게 없다 | 실행한 테스트·요청과 응답·측정값 |

## 코드

| ❌ 하지 말 것 | 왜 위험한가 | ✅ 대신 이렇게 |
| --- | --- | --- |
| 원래 모델 코드 (`rvc_cli.py`, `rvc/`, `uvr*`) 수정 | 바뀐 음질을 확인할 방법이 없고, 원본과 어긋난다 | 감싸는 쪽 (`tts.py`, `training.py`)에서 해결. 꼭 필요하면 먼저 묻는다 |
| 예외 삼키기 (`except: pass`, 로그만 찍고 넘어가기) 🔧 빈 `except:`만 | 실패가 성공처럼 보인다 (#19, #111) | 그대로 올리기, 워커는 `fail` 기록 |
| `time.sleep()`으로 타이밍 문제 덮기 | 원인은 그대로, 느려지기만 한다 | 원인 (순서, 동시성)을 찾아 고치기 |
| 시간 제한 없는 외부 호출 | 요청이 끝없이 멈춘다 | `timeout`, `asyncio.wait_for` |
| 하드코딩한 숫자·문자열 | 뜻을 모르고, 여러 곳을 고쳐야 한다 | 이름 있는 상수 (단위 포함) |
| 주석 처리한 옛 코드, `TODO 나중에` | 쌓여서 아무도 안 지운다 | 지우기 (Git에 남아 있다). 할 일은 이슈로 |
| 디버깅용 `print` 남기기 | 로그가 지저분해지고 무엇이 진짜 로그인지 모른다 | 커밋 전에 지우기 |
| 키·비밀번호를 코드에 직접 작성 🔧 | 커밋하는 순간 유출 | `.env` / `local.properties` |
| Main과 Model이 서로 import | 두 서버가 한 덩어리가 된다 | HTTP 주소, Redis 키로만 연결 |
| 테스트를 약하게 만들거나 규칙 끄기 | 검사가 있으나 마나 | 원인을 고치고, 규칙이 틀렸으면 이유를 먼저 말하기 |
| AI가 만든 코드를 이해 못 한 채 커밋 | 면접에서 설명하지 못하고, 버그를 못 고친다 | 설명할 수 있을 때까지 읽고, 실행 결과 확인 후 커밋 |
