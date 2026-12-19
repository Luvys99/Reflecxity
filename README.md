# Reflecxity

한국어로 말하면 영어로 번역해서 **내 목소리로** 읽어 주는 AI 음성 통역 앱입니다.
1분 녹음으로 내 목소리를 학습하고, 번역한 문장을 그 목소리로 들려줍니다.

https://github.com/user-attachments/assets/7d0fcb32-8c24-40a7-b14f-36e38b196621

시연에 쓴 목소리는 공개 화자 녹음([Zeroth-Korean](https://openslr.org/40/) 126번, CC BY 4.0)이고, 학습 대기(실제 6분 37초)는 줄였습니다.

## 원본과 역할

졸업 작품(2024)을 가져와 혼자 분석하고 개선하는 저장소입니다.

| 구분 | 내용 |
| --- | --- |
| 원본 | [백엔드](https://github.com/Reflecxity/Reflecxity-Back-End-Project), [Android 앱](https://github.com/Reflecxity/Reflecxity-Project) (졸업 작품 팀) |
| 원본에서 제 몫 | Model Server API 구현 (기여도 25%), 보고서·발표 |
| 이 저장소 | 원본을 가져온 뒤 진행한 **분석과 개선 작업 전부** (이슈 → 브랜치 → PR) |

첫 커밋(`졸업 작품 원본 코드 가져옴`)은 원본을 **수정 없이** 옮긴 것이고, 그 뒤의 커밋이 개선 작업입니다.

## 구조

```
Android 앱 ──HTTPS──▶ Main Server (Mac)  ──Redis Streams──▶ 학습·TTS 워커 (Windows, RTX 3060)
 녹음·음성 인식        구글 로그인·번역 대행              1분 녹음 → GPT-SoVITS 미세 학습
 번역·재생            작업 대기열·상태 장부              번역 문장 → 내 목소리 음성
                      MariaDB, Redis                    Model Server: 녹음 저장
```

- Main과 워커는 다른 컴퓨터에 있고 Tailscale로 잇습니다
- GPU 작업은 대기열 뒤 워커가 처리해서, GPU 컴퓨터를 늘리면 워커만 추가하면 됩니다

## 결과

### 번역 음성: RVC → GPT-SoVITS 미세 학습

원본은 기계 음성(edge-tts) 위에 RVC로 음색만 바꿔서 말투가 기계 같았습니다. 같은 1분 녹음(공개 화자)으로 학습해 같은 문장을 읽힌 결과입니다. 학습한 목소리 → 번역할 문장 → RVC → GPT-SoVITS 학습 없이 → GPT-SoVITS 미세 학습 순서로 나옵니다.

**여성** (Zeroth-Korean 126번)

https://github.com/user-attachments/assets/a5a3015e-4300-4b80-b27b-6805607a53bc

**남성** (Zeroth-Korean 149번)

https://github.com/user-attachments/assets/3a068fd4-828c-447f-9063-a2c5c1a07ef5

| 방식 | 목소리 닮음 ↑ (여/남) | 영어 발음 오류 ↓ | 한국어 발음 오류 ↓ | 음질 ↑ | 실패 | 학습 (1분 녹음) |
| --- | --- | --- | --- | --- | --- | --- |
| RVC (원래) | 0.67 / 0.67 | 12% / 12% | 19% / 6% | **3.05 / 3.20** | 1/10 | 약 3분 |
| GPT-SoVITS 학습 없이 | 0.67 / 0.72 | 35% / 22% | 13% / 21% | 2.56 / 2.75 | 0 | 30초 |
| **GPT-SoVITS 미세 학습 (지금)** | **0.81 / 0.80** | **5%** / 12% | **4% / 4%** | 2.97 / 2.89 | **0** | 6분 31초 |

- 공개 화자 2명([Zeroth-Korean](https://openslr.org/40/), CC BY 4.0), 같은 10문장(한국어 5·영어 5), GPT-SoVITS는 3회 평균, 음량을 -23 LUFS로 맞춘 뒤 측정 ([#136](../../issues/136), [#150](../../issues/150))
- 목소리 닮음: 화자 임베딩(ERes2NetV2) 코사인 유사도 / 발음 오류: Whisper large-v3로 받아 적어 입력 문장과 비교 / 음질: DNSMOS (1~5)
- 음질은 RVC가 조금 높고 학습은 2배 길어졌지만, 닮음과 발음이 가장 좋아 미세 학습을 골랐습니다. 바꾸기 전 코드는 태그 [`rvc-final`](../../tree/rvc-final)

### 속도와 부하 (RTX 3060 1대)

| 항목 | 원래 | 지금 |
| --- | --- | --- |
| TTS 한 문장 (Main 요청 → 음성 받기) | 3~17초, 10문장 중 2개 실패 | **1.3~3.7초**, 실패 0 |
| 동시 요청 10개, 가장 늦은 요청 | — | 15~16초 (분당 37~39개 처리) |
| Main 재시작 때 대기하던 학습 요청 | 사라짐 | 순서대로 처리 |

## 문제 해결

### 1. 들어 보고 바꿨다가, 지표로 다시 비교했다 ([#135](../../issues/135) → [#150](../../issues/150))

- **문제**: 내 녹음으로 한 번 들어 보고 GPT-SoVITS(학습 없이, 5~10초 참고 토막만 따라 읽기)로 바꿨는데, 공개 녹음과 지표로 다시 재 보니 발음·음질이 원래 RVC보다 나빴다.
- **원인**: 출력 음량이 15~25dB 작아 비교가 불공정했고, 공식 사용법은 1분 이상 녹음으로 **미세 학습**하는 것이었다.
- **해결**: 음량을 맞추고, 공식 WebUI와 같은 순서·기본값으로 학습 워커가 미세 학습하게 바꿨다 → 목소리 닮음 0.67 → 0.81, 한국어 발음 오류 19% → 4%.
- **배운 점**: 평가 기준과 기준선을 먼저 정하고, 새 방식은 공식 사용법대로 쓰고, 확인될 때까지 옛 방식을 남겨 둔다.

### 2. 서버를 재시작하면 학습 요청이 사라졌다 ([#17](../../issues/17), [#42](../../issues/42), [#48](../../issues/48))

- **문제**: 대기열이 Main 메모리(`asyncio.Queue`)에 있어, 재시작하면 "대기열에 추가되었습니다"를 받은 요청이 영영 시작되지 않았다.
- **해결**: 대기열과 작업 장부(상태·시도 횟수·에러 원인)를 Redis Streams로 옮기고 학습·TTS 워커를 나눴다. 워커가 죽으면 다른 워커가 멈춘 작업을 되찾는다 (하트비트 + `XAUTOCLAIM`).
- **결과**: 재시작해도 대기 순서가 유지되고, 학습 도중 워커를 강제 종료했다가 다시 켜면 이어서 성공한다. TTS가 학습 뒤에 줄 서지 않는다.

### 3. 워커를 늘렸더니 오히려 느려졌다 ([#152](../../issues/152), [#155](../../issues/155))

- **문제**: TTS 워커 2개를 띄우면 동시에 읽을 수 있지만, GPU 메모리를 학습과 다퉈 1분 녹음 학습이 6분 31초 → 12분 8초로 느려졌다.
- **원인**: 부하 테스트로 보니 처리량은 워커 수가 아니라 **GPU 계산에 묶여** 있었다 (1명 2초 → 2명 동시 각자 4~5초).
- **해결**: GPU 1대에서는 워커 1개로 운영한다. GPU 컴퓨터를 늘리면 그 컴퓨터에서 워커만 켜서 같은 대기열을 나눠 처리한다.

## 그 밖의 개선

- **공개 준비**: 구글 로그인 + JWT로 본인 확인([#119](../../issues/119)), 번역 키를 앱에서 빼고 Main이 대신 호출([#102](../../issues/102)), 요청 수·번역 글자 수 제한([#103](../../issues/103), [#105](../../issues/105)), Tailscale Funnel로 HTTPS 공개([#77](../../issues/77))
- **신뢰성**: 실패를 성공으로 넘기던 곳(학습 단계, 이전 결과 반환, 녹음 합치기) 수정([#5](../../issues/5), [#38](../../issues/38), [#111](../../issues/111)), async 함수 안의 동기 호출 제거([#127](../../issues/127))
- **품질 관리**: PR마다 GitHub Actions로 이슈 정리 문서·비밀 정보(gitleaks)·ruff·테스트·Android 빌드와 린트 검사([#131](../../issues/131))
- **앱**: 화면 전체 리디자인([#78](../../issues/78) ~ [#97](../../issues/97)), 학습 남은 시간 표시([#89](../../issues/89))

전체 목록은 [Issues](../../issues?q=is%3Aissue), 이슈마다 무엇을 왜 바꿨는지는 [docs/issues](docs/issues)에 있습니다.

## 기술 스택

| 구분 | 사용 |
| --- | --- |
| Android | Java, OkHttp, Android SpeechRecognizer, Credential Manager (구글 로그인) |
| Main Server | Python, FastAPI, MariaDB, Redis Streams, Docker Compose, JWT |
| Model Server·워커 | Python, FastAPI, GPT-SoVITS (v2ProPlus), Faster Whisper, DNSMOS |
| 인프라·도구 | Tailscale (Funnel), GitHub Actions, pytest, ruff, gitleaks |

## 실행 방법

GPU가 필요한 Model Server(Windows + NVIDIA GPU)와 Main Server(Mac)를 나눠 돌립니다. 설치와 실행은 [docs/SETUP.md](docs/SETUP.md)에 있습니다.
