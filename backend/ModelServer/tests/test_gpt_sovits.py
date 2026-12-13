# gpt_sovits.py의 읽기 규칙(모델 바꿔 끼우기, 반복 오류 다시 만들기, 음량, 언어)을 확인한다. 엔진은 가짜로 바꾼다 (#152)
# 실행: cd backend/ModelServer && .venv/bin/python -m pytest tests
import io
import os

import numpy as np
import pytest
import soundfile as sf

import gpt_sovits

CLIPS = [{"file": "ref_1.wav", "text": "안녕하세요", "language": "ko"}]
SAMPLE_RATE = 32000


class FakeEngine:
    # 부를 때마다 lengths의 길이(초)만큼 작은 소리를 돌려준다
    def __init__(self, *lengths):
        self.lengths = list(lengths)
        self.synthesized = []
        self.models = []

    def use_model(self, model_dir):
        self.models.append(model_dir)

    def synthesize(self, text, language, clip_path, clip_text, clip_language):
        self.synthesized.append((text, language, clip_path, clip_text, clip_language))
        seconds = self.lengths[len(self.synthesized) - 1]
        times = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
        return SAMPLE_RATE, (0.001 * np.sin(2 * np.pi * 200 * times)).astype(np.float32)


def read_wav(data):
    return sf.read(io.BytesIO(data))


def test_사용자_모델로_바꾸고_1등_참고_토막과_그_글로_읽는다():
    engine = FakeEngine(1.5)

    gpt_sovits.read_with_my_voice(engine, "Where is the restroom?", CLIPS, "reference", "model")

    assert engine.models == ["model"]
    assert engine.synthesized[0] == (
        "Where is the restroom?",
        "en",
        os.path.join("reference", "ref_1.wav"),
        "안녕하세요",
        "ko",
    )


def test_한글이_있으면_한국어로_없으면_영어로_읽는다():
    assert gpt_sovits.text_language("화장실이 어디예요?") == "ko"
    assert gpt_sovits.text_language("Where is the restroom?") == "en"


def test_글자_수에_비해_너무_길면_반복_오류로_보고_다시_만든다():
    # "Wow, the view here is amazing! ..." 같은 감탄 + 질문 문장에서 9~15초로 반복이 생겼다 (#136)
    text = "Wow, the view here is amazing! Would you mind taking a picture of us?"
    engine = FakeEngine(15.0, 6.5)

    audio, _ = read_wav(gpt_sovits.read_with_my_voice(engine, text, CLIPS, "reference", "model"))

    assert len(engine.synthesized) == 2
    assert len(audio) / SAMPLE_RATE == pytest.approx(6.5, abs=0.01)


def test_다시_만들어도_계속_길면_RuntimeError():
    engine = FakeEngine(15.0, 15.0, 15.0)

    with pytest.raises(RuntimeError, match="길이 이상"):
        gpt_sovits.read_with_my_voice(engine, "Thank you so much.", CLIPS, "reference", "model")
    assert len(engine.synthesized) == gpt_sovits.MAX_TRIES


def test_말이_잘려_너무_짧으면_다시_만든다():
    # 실제로 "Thank you so much."가 0.38초로 나왔다 (#152)
    engine = FakeEngine(0.38, 1.5)

    audio, _ = read_wav(gpt_sovits.read_with_my_voice(engine, "Thank you so much.", CLIPS, "reference", "model"))

    assert len(engine.synthesized) == 2
    assert len(audio) / SAMPLE_RATE == pytest.approx(1.5, abs=0.01)


def test_정상_길이의_기준은_실제_결과보다_넉넉하다():
    # 정상 결과 중 가장 길었던 것 (#150): 한국어 "정말 감사합니다." 2.86초, 영어 "Wow, ..." 7.56초
    assert gpt_sovits.max_seconds("정말 감사합니다.", "ko") > 2.86
    assert gpt_sovits.max_seconds("Wow, the view here is amazing! Would you mind taking a picture of us?", "en") > 7.56
    assert gpt_sovits.max_seconds("Wow, the view here is amazing! Would you mind taking a picture of us?", "en") < 9.2
    # 정상 결과 중 가장 짧았던 것 (#150): 영어 "Where is the restroom?" 1.74초, 한국어 "화장실이 어디예요?" 1.78초
    assert gpt_sovits.min_seconds("Where is the restroom?", "en") < 1.74
    assert gpt_sovits.min_seconds("화장실이 어디예요?", "ko") < 1.78


def test_작게_나온_결과를_일정한_크기로_키운다():
    engine = FakeEngine(2.0)  # 진폭 0.001 = 약 -63dBFS (실제 결과처럼 아주 작게)

    audio, _ = read_wav(gpt_sovits.read_with_my_voice(engine, "Hello", CLIPS, "reference", "model"))

    rms_dbfs = 20 * np.log10(np.sqrt(np.mean(audio**2)))
    assert rms_dbfs == pytest.approx(gpt_sovits.TARGET_RMS_DBFS, abs=0.5)


def test_키울_때_가장_큰_소리가_찢어지지_않게_한다():
    audio = np.zeros(32000, dtype=np.float32)
    audio[100] = 0.5  # 평균은 아주 작고 한 점만 큰 소리

    assert np.max(np.abs(gpt_sovits.normalize_loudness(audio))) <= gpt_sovits.PEAK_LIMIT + 1e-6


def test_미리_읽기용_참고_녹음이_저장소에_있고_5초에서_10초다():
    # GPT-SoVITS는 3~10초 참고 녹음만 받는다
    audio, sample_rate = sf.read(gpt_sovits.WARMUP_CLIP["path"])

    assert 3 <= len(audio) / sample_rate <= 10
