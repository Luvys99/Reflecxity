# #125 ruff로 코드 실수와 모양을 자동으로 검사한다

- 이슈: #125 · 작성일: 2026-12-05

## 한 줄 요약

ruff(Python 코드 검사·모양 맞추기 도구)로 확실한 실수, import 순서, 코드 모양을 검사하게 하고, 지금 코드를 그 기준에 맞췄다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| 새 파일 | `backend/ruff.toml` — 켤 규칙(`E4 E7 E9 F I`), 한 줄 120자, 원래 모델 코드 제외 |
| 바뀐 것 | Main·Model `requirements-dev.txt`에 `ruff==0.17.6` |
| 자동 수정 | import 정리 7곳, 안 쓰는 import 2곳(`db_manager.py`의 `os`, `main.py`의 `List`) |
| 모양 맞추기 | 18개 파일 (따옴표 통일, 짧은 줄 합치기, 긴 import 목록은 한 줄에 하나) |
| 문서 | AGENTS.md 명령어에 검사 명령, CLEAN_CODE·CONVENTION의 🔧를 실제로 막는 규칙에만 남김 |

## 흐름

```
코드 수정
→ backend 폴더에서 ruff check --fix .   (실수 찾기 + import 정리, 고칠 수 있는 건 자동)
→ ruff format .                         (모양 맞추기)
→ 테스트
→ 커밋 → PR (다음 이슈: CI가 PR마다 ruff check / ruff format --check를 돌린다)
```

## 고른 방법과 이유

- **ruff 기본 규칙 묶음을 쓰지 않고 다섯 묶음만 직접 골랐다.** ruff 0.17의 기본 묶음은 수백 개라서 처음 검사에서 71개가 걸렸다. 대부분 "더 좋은 습관"(로그 쓰는 방식 28, 환경 변수 기본값 8, 넓은 `except Exception` 7 등)이었다. 확실한 실수와 import 순서만 막고, 필요해지면 규칙을 하나씩 추가한다.

  | 묶음 | 막는 것 |
  | --- | --- |
  | `F` | 안 쓰는 import·변수, 없는 이름(오타), 다시 정의된 이름 |
  | `E4` | 파일 중간의 import, 한 줄에 import 여러 개 |
  | `E7` | 빈 `except:`, `== None`, `l`·`O` 같은 헷갈리는 이름 |
  | `E9` | 문법 오류 |
  | `I` | import 순서 (Python 기본 → 설치한 라이브러리 → 우리 코드) |

- **한 줄 120자.** ruff 기본 88자로 하면 한국어 설명이 들어간 긴 줄이 잘게 쪼개져서 24개 파일·약 1,000줄이 바뀐다. 120자는 18개 파일·약 400줄.
- **ASYNC 규칙은 이번에 켜지 않았다.** `async def` 안에서 서버를 멈추는 호출이 7곳 걸렸는데(Main HTTP 3, Model 파일 처리 4), 고치면 동작이 바뀐다. 별도 bug 이슈에서 고치면서 켠다.
- **원래 모델 코드(`rvc/`, `rvc_cli.py`, `uvr*`, `docs/`, `assets/`)는 검사하지 않는다.** 고치지 않기로 한 코드라서.

## 확인

- `ruff check .` → `All checks passed!`, `ruff format --check .` → `28 files already formatted`
- 테스트: Main 45개, Model 51개 모두 통과 (Mac compose 켜고)
- import 순서가 바뀌어도 동작이 그대로인지: `train_worker.py`의 `os.environ.setdefault("OMP_NUM_THREADS", "1")`(torch보다 먼저 설정해야 함)은 import 묶음 사이에 있어서 위치가 그대로다
- 확인 못 한 것: Windows에서 워커를 이 코드로 켜 보지는 않았다. 바뀐 건 모양과 import 순서뿐이다(`training.py`에서 torch가 librosa 뒤로 감)

## 헷갈리기 쉬운 것

- `ruff check --fix`는 **고칠 수 있는 것만** 고친다. 안 쓰는 변수처럼 지우면 뜻이 바뀔 수 있는 건 표시만 한다.
- 함수 안에서 하는 import(`tts.py`의 `from rvc_cli import ...`)는 `E402`(파일 중간 import)에 걸리지 않는다. `E402`는 파일 맨 바깥의 import만 본다.

## 한계·다음 이슈

- ASYNC 7곳 bug 이슈 → 고치면서 `ASYNC` 규칙 켜기
- CI 이슈: PR마다 ruff, 테스트, gitleaks, Android 빌드·린트
- 넓은 `except Exception` 7곳은 #123(없는 파일 삭제 → 500)과 같은 원인이라 그때 같이 본다
