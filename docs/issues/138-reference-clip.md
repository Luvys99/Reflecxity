# #138 학습 워커가 녹음에서 참고 토막을 골라 저장한다

- 이슈: #138 · 작성일: 2026-12-12

## 한 줄 요약

학습할 때 녹음에서 GPT-SoVITS가 따라 할 5~10초 토막(참고 토막)과 그 토막의 글을 골라 저장한다. RVC 학습은 그대로 두고 앞에 단계 하나를 붙였다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| 새 파일 | `reference_clip.py` — 고르는 규칙(자르기·후보·거르기·점수), `reference.json` 읽기·쓰기. numpy만 씀 |
| 새 파일 | `scripts/gpt_sovits/pick_reference.py` — GPT-SoVITS Python에서 DNSMOS·ERes2NetV2·Whisper로 점수를 내고 상위 3개 저장 |
| 새 파일 | `scripts/gpt_sovits/cuda_dlls.py` — `check_install.py`에 있던 cuDNN 8 폴더 알려 주기를 떼어 냄 (둘이 같이 씀) |
| 바뀐 것 | `training.py` `make_reference_clips`, `NoReferenceClip` / `train_worker.py` 토막이 없으면 재시도 없이 실패 / `command.run_command`에 `cwd` |
| 설정 | Model `.env` `GPT_SOVITS_DIR` (기본 `C:\dev\gpt-sovits`) |

## 흐름

```
학습 워커 run_train_job
  → training.train_voice_model
     ① make_reference_clips: GPT-SoVITS 폴더에서 runtime\python.exe pick_reference.py <녹음 폴더> <user/{uuid}/reference>
          녹음 파일마다: 말소리 구간 (0.5초 넘게 쉬면 나눔) → 구간 경계로 5~10초 후보 → 찢어진·너무 작은 소리 버림
          전체 후보: 깨끗함(DNSMOS) + 목소리 닮음(ERes2NetV2, 후보 평균 목소리와 코사인 유사도)
          상위 10개만 Whisper로 받아 적기 → 또렷함(확신도), 언어 (GPT-SoVITS가 못 읽는 언어·빈 글은 버림)
          세 점수 평균으로 상위 3개 → ref_1~3.wav + reference.json
        토막이 0개면 NoReferenceClip → JobFailed (재시도 없음)
     ② 녹음 합치기 → UVR → RVC 학습 (그대로)
```

## 고른 방법과 이유

- **점수 모델은 하위 프로세스로 부른다.** Whisper·DNSMOS·ERes2NetV2는 GPT-SoVITS Python 3.12 환경에 있고 Model Server는 3.9다. 학습 워커가 이미 RVC 단계를 하위 프로세스로 부르는 방식(`run_command`)을 그대로 따랐다.
- **규칙과 모델을 나눴다.** 자르기·후보·점수 합치기는 numpy만 쓰는 `reference_clip.py`라 Mac·CI(3.9)에서 테스트한다. 모델을 쓰는 부분은 Windows에서 실제 녹음으로 확인했다.
- **무음 기준은 상대값(가장 큰 소리 −35dB).** 마이크마다 녹음 크기가 달라서 고정 dB 값은 어떤 녹음에서는 전부 무음, 어떤 녹음에서는 전부 말소리가 된다.
- **Whisper는 상위 10개만.** 후보 하나에 약 0.3초라 5분 녹음(후보 수십 개)이면 학습이 그만큼 늘어난다. 깨끗함·닮음이 낮은 후보는 받아 적어도 뽑히지 않는다.
- **참고 토막은 원래 녹음에서 고른다.** RVC 단계(합치기·UVR)가 원래 녹음을 지우므로 그 전에 부른다.

## 확인

- Model 테스트 `66 passed` (규칙 9개, 학습 단계 2개, 워커 1개 추가), ruff 통과
- Windows에서 내 1분 녹음(m4a): 후보 11개 → 1등 16.5~25.2초 점수 0.736 (깨끗함 2.37, 닮음 0.973, 또렷함 0.894). 3등은 받아 적기가 틀린 토막("벌써부터 부다를 하시네요")이라 또렷함이 낮아 밀림
- 앱과 같은 흐름(Main 업로드 → 학습 요청): 참고 토막 3개 저장 → RVC 학습까지 성공, 학습 전체 3분 48초 (참고 토막 전 3분 7초 → 약 40초 늘어남, 모델 불러오기 포함)
- 3초 녹음: 후보 0개 → `참고 토막으로 쓸 5~10초 말소리가 없습니다`로 1번만 시도하고 실패

## 한계·다음 이슈

- 0.5초 넘게 쉬지 않고 10초 넘게 말한 구간은 후보가 되지 않는다 (그런 녹음만 있으면 실패)
- 앱은 실패 이유를 "모델 생성 실패"로만 받는다 (Main이 자세한 에러를 내려주지 않음)
- TTS가 참고 토막을 쓰는 것은 #139
