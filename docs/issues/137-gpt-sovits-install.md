# #137 GPT-SoVITS 설치 스크립트와 실행 안내 (Windows)

- 이슈: #137 · 작성일: 2026-12-12

## 한 줄 요약

RVC를 대체할 GPT-SoVITS(#135)를 Windows에 스크립트 하나로 다시 설치할 수 있게 하고, 패키지 그대로는 안 되던 한국어 읽기·받아 적기를 고쳤다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| 새 파일 | `backend/ModelServer/scripts/install_gpt_sovits.ps1` — 받기·체크섬 → 압축 풀기 → 형태소 분석기 → Whisper 모델 → DNSMOS → 확인. 끝난 단계는 건너뜀 |
| 새 파일 | `scripts/gpt_sovits/eunjeon/__init__.py` — `eunjeon.Mecab` 이름으로 `python-mecab-ko`를 연결 |
| 새 파일 | `scripts/gpt_sovits/check_install.py` — 4가지가 실제로 켜지는지 확인, cuDNN 8 폴더를 알려 주는 `add_cuda_dll_dirs` |
| 문서 | README "GPT-SoVITS 설치 (Windows + NVIDIA GPU)" |

## 흐름

```
install_gpt_sovits.ps1 (C:\dev\gpt-sovits)
  1. 통합 패키지 10.9GB 받기 → SHA256 비교            (다르면 멈춤, 끊기면 이어 받기)
  2. 7zr.exe로 풀기 → 안의 폴더를 C:\dev\gpt-sovits로   (runtime\python.exe가 있으면 건너뜀)
  3. pip install python-mecab-ko + eunjeon 연결 파일 복사
  4. Faster Whisper large-v3 받기                        (model.bin이 있으면 건너뜀)
  5. DNSMOS sig_bak_ovr.onnx 받기 → SHA256 비교
  6. check_install.py → [OK] 4줄                         (하나라도 실패하면 멈춤)
```

## 고른 방법과 이유

- **패키지는 저장소에 넣지 않고 스크립트로 받는다.** 17GB라 git에 넣을 수 없다. 버전(파일 이름)과 SHA256을 스크립트에 고정해서 같은 패키지만 설치된다.
- **Model Server 환경(Python 3.9)과 합치지 않고 따로 둔다.** 패키지가 Python 3.12 + 자기 torch를 갖고 있어, 합치면 RVC 쪽 패키지와 버전이 부딪힌다. TTS 워커는 HTTP(`api_v2.py`, 127.0.0.1:9880)로 부른다(#139).
- **eunjeon은 연결 파일로 대신한다.** 패키지(g2pk2)가 Windows에서 `eunjeon`을 import하는데 Python 3.6용만 있다. 패키지 코드를 고치지 않고 같은 이름의 작은 모듈로 `python-mecab-ko`를 연결했다.
- **cuDNN 8은 새로 설치하지 않는다.** 처음엔 cuDNN 8이 없는 줄 알았는데, 패키지 안 `nvidia\cudnn\bin`에 이미 있었다. Windows가 그 폴더를 찾지 못한 것이 원인이라 폴더를 알려 주기만 한다.

## 헷갈리기 쉬운 것

- **DLL(Windows의 공용 라이브러리 파일)을 찾는 길이 두 개다.** `os.add_dll_directory`는 파이썬이 처음 불러오는 DLL(`ctranslate2.dll` → `cudnn64_8.dll`)에만 쓰인다. cuDNN이 나중에 스스로 부속 DLL(`cudnn_ops_infer64_8.dll`)을 부를 때는 `PATH`만 본다. 그래서 둘 다 넣는다.
- **`.ps1`은 BOM 있는 UTF-8로 저장한다.** Windows 기본 PowerShell 5.1은 BOM이 없으면 한국어 Windows의 옛 인코딩(CP949)으로 읽어 한글이 깨진다.

## 확인

- Windows(RTX 3060)에서 빈 `C:\dev\gpt-sovits`에 처음부터 실행: 받기(10.9GB, 약 3분) → 체크섬 일치 → 풀기(약 15분, 18.6GB) → 형태소 분석기 설치
- 처음 실행은 4단계에서 실패 — `faster_whisper.download_model`이 import 순간 `ctranslate2.dll`(cuDNN 8)을 찾다가 멈춤. Hugging Face에서 직접 받게(`snapshot_download`, 받는 파일 같음) 고침
- 다시 실행: 1·2단계 "이미 받음/이미 풀려 있음"으로 건너뜀 → 4·5단계 → 확인 `[OK]` 4줄 (형태소 `[('화장실', 'NNG'), ...]`, Whisper GPU, DNSMOS, ERes2NetV2 GPU)
- 새 설치로 `api_v2.py`를 켜서 한국어 "화장실이 어디예요?"·영어 "Where is the restroom?"를 내 녹음 7초 토막으로 읽기 → 둘 다 200, 1.5초 음성 (첫 요청이라 준비 포함 10.7초·5.9초)
- #136 시험 폴더(`C:\dev\tts-test`)는 지움

## 한계·다음 이슈

- `GPT_SOVITS_URL` 설정은 실제로 읽는 코드가 생기는 #139에서 추가한다
- GPT-SoVITS API는 Model Server처럼 재부팅하면 자동으로 켜지지 않는다
- 참고 토막 고르기(Whisper·DNSMOS·ERes2NetV2 사용)는 #138
