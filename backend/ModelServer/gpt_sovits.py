# 문장 → 내 목소리 음성 (#152). TTS 워커가 GPT-SoVITS 엔진을 직접 들고, 사용자의 미세 학습 모델(#150)로 읽는다
# RVC 때 워커마다 엔진을 가졌던 것과 같은 구조라 워커를 늘리면 동시에 읽는다 (공용 HTTP 서버는 모델 자리가 하나뿐이었다)
# 엔진은 GPT-SoVITS 폴더를 현재 폴더로 가정하고 파일을 찾으므로 TTS 워커는 그 폴더에서 GPT-SoVITS Python으로 실행된다
# 결과(성공 / 실패) 기록은 부르는 쪽이 한다 (TTS 워커 → Redis)
import io
import os
import re
import sys
import time

import numpy as np

MODEL_FILES = {"gpt": "gpt.ckpt", "sovits": "sovits.pth"}

# 워커가 켜질 때 미리 한 번 읽어 둘 때 쓰는 참고 녹음 (#152). 안 하면 첫 요청만 약 14초 걸린다
# Zeroth-Korean(CC BY 4.0) 126번 화자 126_003_0149, 6.6초
WARMUP_CLIP = {
    "path": os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "warmup_ko.wav"),
    "text": "특히 중소형 빌딩은 개인투자자의 전폭적인 지지를 받고 있다",
    "language": "ko",
}
WARMUP_TEXTS = ("안녕하세요, 반갑습니다.", "Nice to meet you.")

# 반복 오류("이이이…")를 결과 길이로 알아챈다: 2초 + 글자당 시간보다 길면 다시 만든다 (#152)
# 기준은 #136·#150 결과 180개의 실제 길이: 정상은 한국어 0.16~0.36초/자(짧은 문장은 앞뒤 무음으로 김), 영어 0.05~0.14초/자,
# 반복 오류는 영어 0.24~0.27초/자(9~15초)였다
BASE_SECONDS = 2.0
SECONDS_PER_CHAR = {"ko": 0.3, "en": 0.11}
# 반대로 말이 잘려 너무 짧게 끝나기도 한다 ("Thank you so much." → 0.38초, #152 실제 확인)
# 정상 결과 중 가장 빠른 것은 한국어 0.16초/자, 영어 0.05초/자였다
MIN_SECONDS_PER_CHAR = {"ko": 0.1, "en": 0.035}
MAX_TRIES = 3  # 처음 1번 + 다시 2번 (시드가 매번 달라 다시 만들면 대부분 정상)

# 결과 음량. 엔진 결과가 참고 녹음보다 15~25dB 작게 나와서(#136) 일정한 크기로 맞춘다
TARGET_RMS_DBFS = -20
PEAK_LIMIT = 0.95


# TTS 작업에는 번역된 문장의 언어가 없다. 앱은 한국어 ↔ 영어만 번역한다
def text_language(text):
    return "ko" if re.search("[가-힣]", text) else "en"


def spoken_chars(text):
    return len(text.replace(" ", ""))


def max_seconds(text, language):
    return BASE_SECONDS + SECONDS_PER_CHAR[language] * spoken_chars(text)


def min_seconds(text, language):
    return MIN_SECONDS_PER_CHAR[language] * spoken_chars(text)


# 평균 크기(RMS)를 목표에 맞추되, 가장 큰 소리가 찢어지지 않게 줄인다
def normalize_loudness(audio):
    rms = float(np.sqrt(np.mean(audio**2)))
    if rms == 0:
        return audio
    gain = 10 ** (TARGET_RMS_DBFS / 20) / rms
    peak = float(np.max(np.abs(audio))) * gain
    if peak > PEAK_LIMIT:
        gain *= PEAK_LIMIT / peak
    return audio * gain


def to_float(audio):
    return audio.astype(np.float32) / 32768 if audio.dtype == np.int16 else audio.astype(np.float32)


class Engine:
    # 공용 모델(BERT·HuBERT)과 기본 모델을 올린다. 사용자 모델은 use_model로 바꿔 끼운다
    def __init__(self):
        sys.path.insert(0, os.getcwd())
        sys.path.insert(0, os.path.join(os.getcwd(), "GPT_SoVITS"))
        from GPT_SoVITS.TTS_infer_pack.TTS import TTS, TTS_Config  # GPT-SoVITS Python에만 있다

        self.tts = TTS(TTS_Config(os.path.join("GPT_SoVITS", "configs", "tts_infer.yaml")))
        self.loaded_model_dir = None

    # 첫 읽기는 GPU 준비 때문에 오래 걸려서, 작업을 받기 전에 한국어·영어를 한 번씩 읽어 둔다
    def warm_up(self):
        t = time.perf_counter()
        for text in WARMUP_TEXTS:
            self.synthesize(
                text, text_language(text), WARMUP_CLIP["path"], WARMUP_CLIP["text"], WARMUP_CLIP["language"]
            )
        print(f"[TTS] 미리 읽기 {time.perf_counter() - t:.2f}s", flush=True)

    # 다른 사용자 모델이면 바꿔 끼운다 (3060에서 약 2.2초). 같은 사용자가 이어서 쓰면 그대로
    def use_model(self, model_dir):
        if self.loaded_model_dir == model_dir:
            return
        t = time.perf_counter()
        self.tts.init_t2s_weights(os.path.join(model_dir, MODEL_FILES["gpt"]))
        self.tts.init_vits_weights(os.path.join(model_dir, MODEL_FILES["sovits"]))
        self.loaded_model_dir = model_dir
        print(f"[TTS] 모델 바꿔 끼우기 {time.perf_counter() - t:.2f}s", flush=True)

    # 샘플레이트와 음성(float)을 돌려준다
    def synthesize(self, text, language, clip_path, clip_text, clip_language):
        sample_rate, audio = next(
            self.tts.run(
                {
                    "text": text,
                    "text_lang": language,
                    "ref_audio_path": clip_path,
                    "prompt_text": clip_text,
                    "prompt_lang": clip_language,
                }
            )
        )
        return sample_rate, to_float(audio)


# 사용자 모델 + 1등 참고 토막으로 읽고, 반복(너무 김)·잘림(너무 짧음)이면 다시 만든다. 결과는 음량을 맞춘 wav bytes
# 다시 만들어도 계속 비정상이면 RuntimeError → TTS 워커가 작업 전체를 다시 시도한다
def read_with_my_voice(engine, text, clips, reference_dir, model_dir):
    import soundfile as sf

    engine.use_model(model_dir)
    clip = clips[0]
    language = text_language(text)
    shortest, longest = min_seconds(text, language), max_seconds(text, language)
    for attempt in range(1, MAX_TRIES + 1):
        t = time.perf_counter()
        sample_rate, audio = engine.synthesize(
            text, language, os.path.join(reference_dir, clip["file"]), clip["text"], clip["language"]
        )
        seconds = len(audio) / sample_rate
        print(f"[TTS] {seconds:.1f}초 음성 {time.perf_counter() - t:.2f}s ({attempt}번째)", flush=True)
        if shortest <= seconds <= longest:
            buffer = io.BytesIO()
            sf.write(buffer, normalize_loudness(audio), sample_rate, format="wav")
            return buffer.getvalue()
    raise RuntimeError(f"길이 이상: {MAX_TRIES}번 모두 {shortest:.1f}~{longest:.1f}초 밖")
