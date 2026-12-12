# 문장 → 내 목소리 음성 (#139). GPT-SoVITS가 참고 토막(#138)의 목소리·말투를 따라 바로 읽는다
# GPT-SoVITS는 Model Server와 같은 컴퓨터에 따로 켠 api_v2.py (설치 scripts/install_gpt_sovits.ps1, #137)
# 결과(성공 / 실패) 기록은 부르는 쪽이 한다 (TTS 워커 → Redis)
import os
import time

import requests

DEFAULT_GPT_SOVITS_URL = "http://127.0.0.1:9880"
# 긴 문장(결과 8초)도 6초 안쪽이었다 (#136). 서버가 멈췄으면 Main의 TTS 대기(90초)보다 먼저 끊고 다시 시도한다
REQUEST_TIMEOUT_SECONDS = 30
# TTS 작업에는 번역된 문장의 언어가 없다. auto면 GPT-SoVITS가 글자로 언어를 나눠 읽는다 (한국어·영어·일본어 확인)
TEXT_LANGUAGE = "auto"


# 참고 토막을 점수 순서로 써 보고, GPT-SoVITS가 거절(4xx·5xx)하면 다음 토막으로 읽는다
# 다 거절하면 RuntimeError, 서버에 닿지 않으면 requests 예외 → TTS 워커가 작업 전체를 다시 시도한다
def read_with_my_voice(user_uuid, text, clips, reference_dir):
    url = os.environ.get("GPT_SOVITS_URL", DEFAULT_GPT_SOVITS_URL) + "/tts"
    errors = []
    for clip in clips:
        t_start = time.perf_counter()
        response = requests.post(
            url,
            json={
                "text": text,
                "text_lang": TEXT_LANGUAGE,
                # GPT-SoVITS가 같은 컴퓨터에서 파일을 직접 읽는다
                "ref_audio_path": os.path.abspath(os.path.join(reference_dir, clip["file"])),
                "prompt_text": clip["text"],
                "prompt_lang": clip["language"],
                "media_type": "wav",
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        if response.status_code == 200:
            print(f"[Model {user_uuid}] [TTS 시간] GPT-SoVITS {time.perf_counter() - t_start:.2f}s ({clip['file']})")
            return response.content
        errors.append(f"{clip['file']} {response.status_code} {response.text[:200]}")
        print(f"[Model {user_uuid}] GPT-SoVITS 거절: {errors[-1]}", flush=True)
    raise RuntimeError(f"GPT-SoVITS 실패: {' / '.join(errors)}")
