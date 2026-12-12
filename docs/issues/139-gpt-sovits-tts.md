# #139 TTS를 GPT-SoVITS로 바꾸고 RVC 학습을 뺀다

- 이슈: #139 · 작성일: 2026-12-12

## 한 줄 요약

번역 음성을 edge-tts(기계 음성) + RVC(음색 바꾸기) 대신 GPT-SoVITS가 참고 토막을 따라 바로 읽게 바꾸고, 학습은 참고 토막 고르기만 하게 했다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| 새 파일 | `gpt_sovits.py` `read_with_my_voice` — GPT-SoVITS `POST /tts`에 문장 + 참고 토막(경로·글·언어). 거절당하면 다음 토막 |
| 바뀐 것 | `tts_worker.py` — 참고 토막을 읽어 GPT-SoVITS로. pitch·자동 피치·RVC 미리 올리기 없앰 |
| 바뀐 것 | `train_worker.py` — RVC 학습 대신 `make_reference_clips`만 |
| 옮긴 것 | `reference_dir`를 `training.py` → `reference_clip.py` (TTS 워커가 torch·librosa 없이 쓰게) |
| 설정 | Model `.env` `GPT_SOVITS_URL` (기본 `http://127.0.0.1:9880`) |
| 문서 | Main TTS 설명·`manual.txt`의 pitch 설명, AGENTS 구조 |

## 흐름

```
앱 → Main POST /users/{uuid}/tts (그대로)
   → Redis stream:tts → TTS 워커 run_tts_job
     ① 문장 없음 → JobFailed("문장 없음")
     ② user/{uuid}/reference/reference.json 없음 → JobFailed("참고 토막 없음")
     ③ read_with_my_voice: 1등 토막으로 POST /tts (text_lang=auto)
          200 → wav를 job:{id}:result에
          4xx·5xx → 2등, 3등 토막으로 / 다 거절 → RuntimeError → 작업 다시 시도 (최대 3번)
          서버에 닿지 않음 → 예외 그대로 → 작업 다시 시도
```

## 고른 방법과 이유

- **`text_lang=auto`.** TTS 작업에는 문장의 언어가 없다(앱은 번역할 언어를 Main에 보내지 않음). GPT-SoVITS의 auto가 한국어·영어·일본어를 글자로 나눠 읽는 것을 확인했다. 앱·Main 약속을 바꾸지 않아도 된다.
- **거절과 연결 실패를 다르게 처리한다.** 400·500은 그 토막 문제일 수 있어 다음 토막을 쓴다. 연결이 안 되면 토막을 바꿔도 같으니 바로 예외를 올려 워커 재시도에 맡긴다.
- **pitch는 받지만 쓰지 않는다.** RVC가 기계 음성 높이를 내 목소리에 맞추던 값이라 GPT-SoVITS에는 필요 없다. 앱의 높이 설정은 #140, Main·Redis의 pitch는 #141에서 지운다.
- **RVC 코드는 이번에 지우지 않는다.** 바뀐 흐름을 실제로 확인한 뒤 #141에서 지운다(태그 `rvc-final`).

## 확인

- Model `64 passed`(GPT-SoVITS 요청 4개, TTS 워커 규칙 다시 씀), Main `76 passed`, ruff 통과
- Windows 실제 흐름 (Main 업로드 → 학습 → TTS, 앱과 같은 요청), 내 1분 녹음:
  - 학습 3분 7초 → **28초** (참고 토막 고르기만)
  - TTS 10문장(한국어 5·영어 5) **10/10 성공**, 요청 → 음성 받기 **1.3~3.7초** (#136의 edge-tts + RVC는 8/10, 3~17초)

## 한계·다음 이슈

- RVC로 학습한 기존 사용자는 참고 토막이 없어 TTS가 `참고 토막 없음`으로 실패한다 → 다시 학습해야 한다
- 앱은 아직 "학습 약 3분", 높이 설정을 보여 준다 → #140
- RVC·edge-tts·자동 피치 코드와 Main의 pitch는 #141
