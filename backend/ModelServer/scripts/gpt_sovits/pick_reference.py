# 녹음 폴더에서 참고 토막을 골라 저장한다 (#138). 학습 워커(training.make_reference_clips)가 부른다
# GPT-SoVITS Python으로, GPT-SoVITS 폴더에서 실행한다 (패키지의 ffmpeg로 m4a를 읽고, sv.py가 현재 폴더 기준으로 모델을 찾는다)
#   runtime\python.exe <ModelServer>\scripts\gpt_sovits\pick_reference.py <녹음 폴더> <결과 폴더>
# 결과: 결과 폴더에 ref_1.wav ~ ref_3.wav와 reference.json (고를 토막이 없으면 clips가 빈 목록)
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_SERVER_DIR = os.path.dirname(os.path.dirname(SCRIPT_DIR))
sys.path.insert(0, SCRIPT_DIR)
sys.path.insert(0, MODEL_SERVER_DIR)
sys.path.insert(0, os.path.join(os.getcwd(), "GPT_SoVITS"))

import librosa  # noqa: E402
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
from cuda_dlls import add_cuda_dll_dirs  # noqa: E402

import reference_clip  # noqa: E402

# install_gpt_sovits.ps1이 받는 위치 (GPT-SoVITS 폴더 기준)
WHISPER_DIR = os.path.join("models", "faster-whisper-large-v3")
DNSMOS_PATH = os.path.join("models", "dnsmos", "sig_bak_ovr.onnx")
AUDIO_EXTENSIONS = (".m4a", ".ogg", ".wav")
MODEL_SAMPLE_RATE = 16000  # DNSMOS·ERes2NetV2·Whisper 모두 16kHz
# Whisper는 후보 하나에 약 0.3초라, 깨끗함·목소리 닮음 점수 상위만 받아 적는다
WHISPER_CANDIDATES = 10
# DNSMOS 입력 길이와 점수 보정식 (Microsoft DNS-Challenge dnsmos_local.py 그대로)
DNSMOS_INPUT_SECONDS = 9.01
DNSMOS_OVRL_POLY = np.poly1d([-0.06766283, 1.11546468, 0.04602535])


# 녹음 파일마다 말소리 구간을 잘라 5~10초 후보를 만들고, 소리 크기가 맞는 것만 남긴다 (파일을 넘나드는 후보는 없다)
def load_candidates(recordings_dir):
    candidates = []
    for file_name in sorted(os.listdir(recordings_dir)):
        if not file_name.endswith(AUDIO_EXTENSIONS):
            continue
        audio, sample_rate = librosa.load(os.path.join(recordings_dir, file_name), sr=None, mono=True)
        segments = reference_clip.find_speech_segments(audio, sample_rate)
        for start, end in reference_clip.make_candidates(segments, len(audio) / sample_rate):
            clip = audio[int(start * sample_rate) : int(end * sample_rate)]
            if reference_clip.has_usable_level(clip):
                candidates.append(
                    {
                        "source": file_name,
                        "start": round(start, 2),
                        "end": round(end, 2),
                        "audio": clip,
                        "sample_rate": sample_rate,
                        "audio_16k": librosa.resample(clip, orig_sr=sample_rate, target_sr=MODEL_SAMPLE_RATE),
                    }
                )
    return candidates


def dnsmos_ovrl(session, audio_16k):
    length = int(DNSMOS_INPUT_SECONDS * MODEL_SAMPLE_RATE)
    repeated = np.tile(audio_16k, int(np.ceil(length / len(audio_16k))))[:length]
    _, _, ovrl = session.run(None, {"input_1": repeated.astype("float32")[np.newaxis, :]})[0][0]
    return float(DNSMOS_OVRL_POLY(ovrl))


# 후보마다 목소리 특징(임베딩)을 뽑아, 전체 후보의 평균 목소리와 얼마나 닮았는지(코사인 유사도)
# 웃음·속삭임·다른 사람 목소리가 섞인 토막은 평균에서 멀어 낮게 나온다
def speaker_similarities(candidates):
    import torch
    from sv import SV

    speaker_model = SV("cuda", True)
    embeddings = []
    for candidate in candidates:
        audio = torch.from_numpy(candidate["audio_16k"]).unsqueeze(0).cuda()
        embedding = speaker_model.compute_embedding3(audio)[0].float()
        embeddings.append(embedding / embedding.norm())
    embeddings = torch.stack(embeddings)
    average = embeddings.mean(dim=0)
    average = average / average.norm()
    return (embeddings @ average).tolist()


def transcribe(whisper_model, audio_16k):
    segments, info = whisper_model.transcribe(audio_16k, beam_size=5)
    segments = list(segments)
    text = " ".join(segment.text.strip() for segment in segments).strip()
    confidence = reference_clip.transcript_confidence(
        [segment.avg_logprob for segment in segments], [segment.end - segment.start for segment in segments]
    )
    return text, info.language, confidence


def score_candidates(candidates):
    import onnxruntime
    from faster_whisper import WhisperModel

    dnsmos = onnxruntime.InferenceSession(DNSMOS_PATH, providers=["CPUExecutionProvider"])
    for candidate, similarity in zip(candidates, speaker_similarities(candidates)):
        candidate["dnsmos"] = round(dnsmos_ovrl(dnsmos, candidate["audio_16k"]), 3)
        candidate["speaker_similarity"] = round(similarity, 3)

    shortlist = sorted(
        candidates,
        key=lambda c: reference_clip.prescore(c["dnsmos"], c["speaker_similarity"]),
        reverse=True,
    )[:WHISPER_CANDIDATES]

    whisper_model = WhisperModel(WHISPER_DIR, device="cuda", compute_type="float16")
    scored = []
    for candidate in shortlist:
        text, language, confidence = transcribe(whisper_model, candidate["audio_16k"])
        if not text or language not in reference_clip.SUPPORTED_LANGUAGES:
            continue
        candidate.update(
            text=text,
            language=language,
            confidence=round(confidence, 3),
            score=round(
                reference_clip.combined_score(candidate["dnsmos"], candidate["speaker_similarity"], confidence), 3
            ),
        )
        scored.append(candidate)
    return reference_clip.rank_clips(scored)


def save_clips(output_dir, clips):
    os.makedirs(output_dir, exist_ok=True)
    for file_name in os.listdir(output_dir):
        os.remove(os.path.join(output_dir, file_name))  # 다시 학습하면 이전 토막을 지운다
    saved = []
    for rank, clip in enumerate(clips, start=1):
        file_name = f"ref_{rank}.wav"
        sf.write(os.path.join(output_dir, file_name), clip["audio"], clip["sample_rate"])
        saved.append({"file": file_name, **{k: v for k, v in clip.items() if not k.startswith("audio")}})
    reference_clip.write_reference_clips(output_dir, saved)
    return saved


def main(recordings_dir, output_dir):
    sys.stdout.reconfigure(encoding="utf-8")  # 학습 워커가 출력을 UTF-8로 읽는다 (command.run_command)
    add_cuda_dll_dirs()
    candidates = load_candidates(recordings_dir)
    print(f"후보 {len(candidates)}개", flush=True)
    clips = score_candidates(candidates) if candidates else []
    for clip in save_clips(output_dir, clips):
        print(
            f"{clip['file']} 점수 {clip['score']} (깨끗함 {clip['dnsmos']}, 목소리 닮음 {clip['speaker_similarity']}, "
            f"또렷함 {clip['confidence']}) {clip['source']} {clip['start']}~{clip['end']}초: {clip['text']}",
            flush=True,
        )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
