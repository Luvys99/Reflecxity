# 참고 토막 고르기 규칙(reference_clip.py)을 확인한다. 점수를 내는 모델(Whisper·DNSMOS·ERes2NetV2)은 쓰지 않는다 (#138)
# 실행: cd backend/ModelServer && .venv/bin/python -m pytest tests
import numpy as np
import pytest

import reference_clip

SAMPLE_RATE = 16000


def speech(seconds, amplitude=0.3):
    # 말소리 대신 쓰는 소리 (200Hz)
    times = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    return amplitude * np.sin(2 * np.pi * 200 * times)


def silence(seconds):
    return np.zeros(int(seconds * SAMPLE_RATE))


def test_0_5초_넘게_쉬면_말소리_구간을_나눈다():
    audio = np.concatenate([speech(2), silence(1), speech(3)])

    segments = reference_clip.find_speech_segments(audio, SAMPLE_RATE)

    assert len(segments) == 2
    assert segments[0] == pytest.approx((0, 2), abs=0.05)
    assert segments[1] == pytest.approx((3, 6), abs=0.05)


def test_숨_쉬는_짧은_틈은_같은_말로_이어_붙인다():
    audio = np.concatenate([speech(2), silence(0.2), speech(2)])

    segments = reference_clip.find_speech_segments(audio, SAMPLE_RATE)

    assert len(segments) == 1


def test_후보는_말_구간_경계에서_자르고_5초에서_10초_사이다():
    segments = [(0, 3), (4, 7), (8, 11), (12, 15)]

    candidates = reference_clip.make_candidates(segments, audio_seconds=15)

    assert candidates  # 3초 구간 둘을 붙이면 5초를 넘는다
    for start, end in candidates:
        assert reference_clip.MIN_CLIP_SECONDS <= end - start <= reference_clip.MAX_CLIP_SECONDS
        assert any(abs(start + reference_clip.EDGE_PADDING_SECONDS - s) < 1e-9 or start == 0 for s, _ in segments)


def test_10초가_넘게_쉬지_않고_말한_구간은_후보가_아니다():
    assert reference_clip.make_candidates([(0, 12)], audio_seconds=12) == []


def test_찢어지거나_너무_작은_소리는_쓰지_않는다():
    assert reference_clip.has_usable_level(speech(5))
    assert not reference_clip.has_usable_level(np.clip(speech(5, amplitude=2), -1, 1))
    assert not reference_clip.has_usable_level(speech(5, amplitude=0.001))


def test_받아_적기_확신도는_구간_길이로_가중_평균한_확률이다():
    confidence = reference_clip.transcript_confidence([np.log(0.9), np.log(0.5)], [3, 1])

    assert confidence == pytest.approx(np.exp((3 * np.log(0.9) + np.log(0.5)) / 4))
    assert reference_clip.transcript_confidence([], []) == 0


def test_점수가_높은_순서로_3개만_남긴다():
    clips = [{"name": name, "score": score} for name, score in [("a", 0.5), ("b", 0.9), ("c", 0.7), ("d", 0.8)]]

    assert [clip["name"] for clip in reference_clip.rank_clips(clips)] == ["b", "d", "c"]


def test_깨끗하고_닮고_또렷할수록_점수가_높다():
    clean = reference_clip.combined_score(dnsmos_ovrl=3.2, speaker_similarity=0.95, confidence=0.9)
    noisy = reference_clip.combined_score(dnsmos_ovrl=2.3, speaker_similarity=0.64, confidence=0.9)

    assert clean > noisy
    assert 0 <= noisy < clean <= 1


def test_저장한_참고_토막을_다시_읽는다(tmp_path):
    reference_clip.write_reference_clips(str(tmp_path), [{"file": "ref_1.wav", "text": "화장실이 어디예요?"}])

    assert reference_clip.read_reference_clips(str(tmp_path)) == [{"file": "ref_1.wav", "text": "화장실이 어디예요?"}]
    assert reference_clip.read_reference_clips(str(tmp_path / "없음")) == []
