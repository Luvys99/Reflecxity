# 참고 토막 (#138): GPT-SoVITS가 내 목소리로 읽을 때 따라 하는 5~10초 녹음과 그 토막에서 한 말
# 고르는 규칙: 말소리 구간 자르기 → 5~10초 후보 만들기 → 소리 크기로 거르기 → 점수(깨끗함·목소리 닮음·또렷함)로 줄 세우기
# 모델(DNSMOS·ERes2NetV2·Whisper)로 점수를 내는 부분은 scripts/gpt_sovits/pick_reference.py (GPT-SoVITS Python 3.12에서 실행)
# 이 파일은 numpy만 써서 Model Server(Python 3.9)와 GPT-SoVITS가 같이 쓴다
import json
import math
import os

import numpy as np

REFERENCE_FILE = "reference.json"

FRAME_SECONDS = 0.03
# 가장 큰 소리보다 이만큼 작은 구간은 무음으로 본다 (마이크마다 소리 크기가 달라서 고정값 대신 상대값)
SILENCE_BELOW_LOUDEST_DB = 35
# 이보다 짧게 쉬면 같은 말로 본다 (숨 쉬는 틈에서 자르지 않게)
MIN_SILENCE_SECONDS = 0.5
# GPT-SoVITS는 3~10초만 받는다. 짧으면 목소리를 덜 닮아서 5초부터
MIN_CLIP_SECONDS = 5.0
MAX_CLIP_SECONDS = 10.0
# 말 앞뒤를 조금 남긴다 (첫소리·끝소리가 잘리지 않게)
EDGE_PADDING_SECONDS = 0.15
CLIPPING_PEAK = 0.99
MIN_LEVEL_DBFS = -40
# GPT-SoVITS가 읽을 수 있는 참고 녹음 언어 (prompt_lang)
SUPPORTED_LANGUAGES = ("ko", "en", "ja", "zh", "yue")
KEEP_CLIPS = 3  # 1등은 쓰고, 2~3등은 예비


def to_dbfs(value):
    return 20 * math.log10(max(value, 1e-10))


def frame_levels_db(audio, sample_rate):
    frame_length = int(FRAME_SECONDS * sample_rate)
    frame_count = len(audio) // frame_length
    frames = audio[: frame_count * frame_length].reshape(frame_count, frame_length)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-10))


# 말소리 구간 [(시작 초, 끝 초), ...]. MIN_SILENCE_SECONDS보다 짧은 쉼은 이어 붙인다
def find_speech_segments(audio, sample_rate):
    levels = frame_levels_db(audio, sample_rate)
    if len(levels) == 0:
        return []
    loud = levels > levels.max() - SILENCE_BELOW_LOUDEST_DB

    segments = []
    start = None
    for index, is_loud in enumerate(loud):
        if is_loud and start is None:
            start = index
        elif not is_loud and start is not None:
            segments.append([start * FRAME_SECONDS, index * FRAME_SECONDS])
            start = None
    if start is not None:
        segments.append([start * FRAME_SECONDS, len(loud) * FRAME_SECONDS])

    merged = [segments[0]]
    for segment in segments[1:]:
        if segment[0] - merged[-1][1] < MIN_SILENCE_SECONDS:
            merged[-1][1] = segment[1]
        else:
            merged.append(segment)
    return [(start, end) for start, end in merged]


# 이어진 말소리 구간을 붙여 5~10초 후보를 만든다. 구간마다 그 구간에서 시작하는 후보를 하나씩
# 말 중간에서 자르지 않도록 구간 경계에서만 자른다
def make_candidates(segments, audio_seconds):
    candidates = []
    for first in range(len(segments)):
        for last in range(first, len(segments)):
            start = max(0.0, segments[first][0] - EDGE_PADDING_SECONDS)
            end = min(audio_seconds, segments[last][1] + EDGE_PADDING_SECONDS)
            if end - start > MAX_CLIP_SECONDS:
                break
            if end - start >= MIN_CLIP_SECONDS:
                candidates.append((start, end))
                break
    return candidates


# 찢어진 소리(최고점이 끝까지 닿음)나 너무 작은 소리는 쓰지 않는다
def has_usable_level(clip):
    rms = float(np.sqrt(np.mean(clip**2)))
    return float(np.max(np.abs(clip))) < CLIPPING_PEAK and to_dbfs(rms) >= MIN_LEVEL_DBFS


# DNSMOS 전체 점수(1~5)를 0~1로
def normalize_dnsmos(ovrl):
    return min(1.0, max(0.0, (ovrl - 1) / 4))


# Whisper 구간별 평균 로그 확률을 길이로 가중 평균해 확률(0~1)로 바꾼다
def transcript_confidence(avg_logprobs, durations):
    total = sum(durations)
    if total <= 0:
        return 0.0
    return math.exp(sum(p * d for p, d in zip(avg_logprobs, durations)) / total)


# Whisper 전에 거르는 점수 (깨끗함 + 목소리 닮음). Whisper는 느려서 상위 몇 개만 받아 적는다
def prescore(dnsmos_ovrl, speaker_similarity):
    return (normalize_dnsmos(dnsmos_ovrl) + max(0.0, speaker_similarity)) / 2


# 최종 점수: 깨끗함 · 목소리 닮음 · 또렷함을 같은 비중으로
def combined_score(dnsmos_ovrl, speaker_similarity, confidence):
    return (normalize_dnsmos(dnsmos_ovrl) + max(0.0, speaker_similarity) + confidence) / 3


def rank_clips(clips):
    return sorted(clips, key=lambda clip: clip["score"], reverse=True)[:KEEP_CLIPS]


def reference_dir(user_uuid):
    return os.path.join("user", user_uuid, "reference")


# 저장한 참고 토막 목록 (점수 높은 순). 없으면 빈 목록
def read_reference_clips(reference_dir):
    path = os.path.join(reference_dir, REFERENCE_FILE)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)["clips"]


def write_reference_clips(reference_dir, clips):
    with open(os.path.join(reference_dir, REFERENCE_FILE), "w", encoding="utf-8") as f:
        json.dump({"clips": clips}, f, ensure_ascii=False, indent=2)
