# #141 RVC·edge-tts 코드를 지운다 (태그 rvc-final)

- 이슈: #141 · 작성일: 2026-12-13

## 한 줄 요약

#139부터 쓰이지 않는 RVC(원래 팀의 rvc-cli·UVR), edge-tts, 자동 피치 코드와 그 패키지를 지우고, Main·Redis 약속에서 pitch를 뺐다. 지우기 전 코드는 태그 `rvc-final`에 남겼다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| 태그 | `rvc-final` = `39d0341` (#138 merge, RVC로 번역 음성을 만들던 마지막 main) |
| 지운 것 (Model) | `rvc/`, `uvr/`, `rvc_cli.py`, `uvr_cli.py`, `docs/`·`assets/`(rvc-cli 문서·설정), `logs/mute`, `tts.py`(edge-tts + RVC), `auto_pitch.py`, `training.py`의 합치기·UVR·RVC 학습과 그 테스트 |
| 줄인 것 (Model) | `requirements.txt` 50여 줄 → 9줄 (FastAPI·uvicorn·Redis·requests·numpy 등), `install.bat`의 CUDA torch 설치, CI의 CPU torch, ruff 예외 목록 |
| 지운 것 (Main) | `POST /users/{uuid}/tts`의 `pitch`, `config.ini`의 `default_pitch`, Redis `job:{id}`의 `pitch`·`default_pitch` |
| 문서 | README(구조·Model Server 설치·동작 확인), AGENTS(구조·Redis 표), CLEAN_CODE·CONVENTION(외부 코드 경계를 GPT-SoVITS로) |

## 고른 방법과 이유

- **설정으로 RVC를 고르게 남기지 않았다.** 학습 방식이 완전히 달라(3분 학습 vs 토막 고르기) 두 갈래를 계속 관리해야 한다. 대신 태그로 "바꾸기 전"을 언제든 꺼내 볼 수 있게 했다.
- **옛 앱이 보내는 pitch는 에러로 막지 않는다.** FastAPI는 선언하지 않은 form 값을 무시해서, 높이 설정이 있던 옛 앱도 그대로 TTS를 받는다 (테스트로 확인).
- **RVC가 내려받은 파일은 `.gitignore`에 남겼다.** Windows·Mac 폴더에 `rvc/models`, `uvrmodel/`, `ffmpeg.exe`가 남아 있어 무시 목록에서 빼면 새 파일로 잡힌다. 지워도 되는 파일이라고 적었다.

## 확인

- ruff 통과, Main `76 passed`, Model `40 passed`
- 줄인 `requirements-ci.txt`만 설치한 새 Python 3.9 환경에서 Model `40 passed` (torch 없이)
- 확인 못 함: Windows가 꺼져 있어 지운 뒤의 워커를 실제로 켜 보지 못했다. 워커는 지운 파일을 import하지 않고(테스트로 확인), Windows의 `env`에는 예전 패키지가 남아 있어 그대로 켜진다

## 한계·다음 이슈

- Windows `ModelServer`의 `rvc/`·`uvrmodel/`·`logs/{uuid}`(예전 RVC 모델)는 손으로 지워야 공간이 돌아온다
- RVC로 학습한 기존 사용자는 다시 학습해야 TTS가 된다 (#139)
