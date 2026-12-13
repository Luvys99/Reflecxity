# 미세 학습 (#150). GPT-SoVITS WebUI의 순서·기본값 그대로: 자르기 → 받아 적기 → 1A·1B·1C 데이터 준비 → 1Ba SoVITS 학습 → 1Bb GPT 학습
# 학습 워커(training.fine_tune)가 GPT-SoVITS 폴더에서 runtime\python.exe로 부른다 (패키지 도구들이 현재 폴더 기준 경로를 쓴다)
#   runtime\python.exe <ModelServer>\scripts\gpt_sovits\finetune.py <녹음 폴더> <모델 폴더> <작업 이름>
# 결과: 모델 폴더에 gpt.ckpt, sovits.pth. 학습에 쓸 말소리가 없으면 모델 없이 끝난다 (부르는 쪽이 모델이 없는 것으로 판단)
import glob
import json
import os
import shutil
import subprocess
import sys
import time

import yaml

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
sys.path.insert(0, os.path.dirname(os.path.dirname(SCRIPT_DIR)))  # Model Server 폴더
from cuda_dlls import add_cuda_dll_dirs  # noqa: E402

from gpt_sovits import MODEL_FILES  # noqa: E402

VERSION = "v2ProPlus"
WHISPER_DIR = os.path.join("models", "faster-whisper-large-v3")  # install_gpt_sovits.ps1이 받는 위치
# WebUI 자르기 기본값: 음량 기준 -34dB, 한 조각 최소 4초, 최소 쉼 300ms, 음량 곡선 10ms, 남길 무음 500ms, 정규화 최대 0.9·섞는 비율 0.25
SLICE_ARGS = ["-34", "4000", "300", "10", "500", "0.9", "0.25", "0", "1"]
# WebUI 학습 기본값 (v2Pro 계열, GPU 12GB → 배치 6). 중간 저장은 끄고 마지막만 남긴다
SOVITS_EPOCHS = 8
GPT_EPOCHS = 15
BATCH_SIZE = 6
TEXT_LOW_LR_RATE = 0.4
PRETRAINED_S2G = "GPT_SoVITS/pretrained_models/v2Pro/s2Gv2ProPlus.pth"
PRETRAINED_S2D = "GPT_SoVITS/pretrained_models/v2Pro/s2Dv2ProPlus.pth"
PRETRAINED_S1 = "GPT_SoVITS/pretrained_models/s1v3.ckpt"
LANGUAGES = ("ko", "en", "ja", "zh", "yue")


def run_step(name, script, env, args=()):
    t = time.perf_counter()
    subprocess.run([sys.executable, "-s", script, *args], env={**os.environ, **env}, check=True)
    print(f"[미세 학습] {name} {time.perf_counter() - t:.1f}s", flush=True)


# 받아 적은 글을 WebUI 목록 형식(파일 이름|화자|언어|글)으로. 글이 없거나 GPT-SoVITS가 못 읽는 언어는 뺀다
def transcribe(sliced_dir, speaker):
    from faster_whisper import WhisperModel

    model = WhisperModel(WHISPER_DIR, device="cuda", compute_type="float16")
    lines = []
    for path in sorted(glob.glob(os.path.join(sliced_dir, "*.wav"))):
        segments, info = model.transcribe(path, beam_size=5)
        text = " ".join(s.text.strip() for s in segments).strip()
        if text and info.language in LANGUAGES:
            lines.append(f"{os.path.basename(path)}|{speaker}|{info.language}|{text}")
    return lines


def prepare_dataset(work, list_path, sliced_dir, exp_name):
    base = {
        "version": VERSION,
        "inp_text": list_path,
        "inp_wav_dir": sliced_dir,
        "exp_name": exp_name,
        "opt_dir": work,
        "i_part": "0",
        "all_parts": "1",
        "_CUDA_VISIBLE_DEVICES": "0",
        "is_half": "True",
    }
    ssl = {
        "cnhubert_base_dir": "GPT_SoVITS/pretrained_models/chinese-hubert-base",
        "sv_path": "GPT_SoVITS/pretrained_models/sv/pretrained_eres2netv2w24s4ep4.ckpt",
    }
    run_step(
        "1A 글",
        "GPT_SoVITS/prepare_datasets/1-get-text.py",
        {**base, "bert_pretrained_dir": "GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large"},
    )
    os.replace(f"{work}/2-name2text-0.txt", f"{work}/2-name2text.txt")
    run_step("1B 음성 특징", "GPT_SoVITS/prepare_datasets/2-get-hubert-wav32k.py", {**base, **ssl})
    run_step("1B 화자 특징", "GPT_SoVITS/prepare_datasets/2-get-sv.py", {**base, **ssl})
    run_step(
        "1C semantic",
        "GPT_SoVITS/prepare_datasets/3-get-semantic.py",
        {**base, "pretrained_s2G": PRETRAINED_S2G, "s2config_path": f"GPT_SoVITS/configs/s2{VERSION}.json"},
    )
    lines = open(f"{work}/6-name2semantic-0.tsv", encoding="utf8").read().strip("\n").split("\n")
    with open(f"{work}/6-name2semantic.tsv", "w", encoding="utf8") as f:
        f.write("\n".join(["item_name\tsemantic_audio", *lines]) + "\n")
    os.remove(f"{work}/6-name2semantic-0.tsv")


def train_sovits(work, exp_name):
    config = json.load(open(f"GPT_SoVITS/configs/s2{VERSION}.json"))
    config["train"].update(
        {
            "batch_size": BATCH_SIZE,
            "epochs": SOVITS_EPOCHS,
            "text_low_lr_rate": TEXT_LOW_LR_RATE,
            "pretrained_s2G": PRETRAINED_S2G,
            "pretrained_s2D": PRETRAINED_S2D,
            "if_save_latest": True,
            "if_save_every_weights": True,
            "save_every_epoch": SOVITS_EPOCHS,
            "gpu_numbers": "0",
            "grad_ckpt": False,
            "lora_rank": "32",
        }
    )
    config["model"]["version"] = VERSION
    config["data"]["exp_dir"] = config["s2_ckpt_dir"] = work
    config["save_weight_dir"] = f"SoVITS_weights_{VERSION}"
    config["version"] = VERSION
    config["name"] = exp_name
    os.makedirs(f"{work}/logs_s2_{VERSION}", exist_ok=True)
    os.makedirs(config["save_weight_dir"], exist_ok=True)
    path = f"{work}/s2.json"
    json.dump(config, open(path, "w"))
    run_step("1Ba SoVITS 학습", "GPT_SoVITS/s2_train.py", {}, ["--config", path])


def train_gpt(work, exp_name):
    config = yaml.load(open("GPT_SoVITS/configs/s1longer-v2.yaml"), Loader=yaml.FullLoader)
    config["train"].update(
        {
            "batch_size": BATCH_SIZE,
            "epochs": GPT_EPOCHS,
            "save_every_n_epoch": GPT_EPOCHS,
            "if_save_every_weights": True,
            "if_save_latest": True,
            "if_dpo": False,
            "half_weights_save_dir": f"GPT_weights_{VERSION}",
            "exp_name": exp_name,
        }
    )
    config["pretrained_s1"] = PRETRAINED_S1
    config["train_semantic_path"] = f"{work}/6-name2semantic.tsv"
    config["train_phoneme_path"] = f"{work}/2-name2text.txt"
    config["output_dir"] = f"{work}/logs_s1_{VERSION}"
    os.makedirs(config["train"]["half_weights_save_dir"], exist_ok=True)
    path = f"{work}/s1.yaml"
    yaml.dump(config, open(path, "w"), default_flow_style=False)
    run_step(
        "1Bb GPT 학습", "GPT_SoVITS/s1_train.py", {"hz": "25hz", "_CUDA_VISIBLE_DEVICES": "0"}, ["--config_file", path]
    )


# 학습 결과(WebUI가 weights 폴더에 남기는 작은 모델)를 모델 폴더로 옮기고, 학습 중간 파일은 지운다
def collect_model(work, exp_name, model_dir):
    os.makedirs(model_dir, exist_ok=True)
    sovits = sorted(glob.glob(f"SoVITS_weights_{VERSION}/{exp_name}_e{SOVITS_EPOCHS}_*.pth"))
    gpt = sorted(glob.glob(f"GPT_weights_{VERSION}/{exp_name}-e{GPT_EPOCHS}.ckpt"))
    if not sovits or not gpt:
        raise RuntimeError(f"학습 결과가 없습니다: SoVITS {sovits}, GPT {gpt}")
    shutil.move(sovits[-1], os.path.join(model_dir, MODEL_FILES["sovits"]))
    shutil.move(gpt[-1], os.path.join(model_dir, MODEL_FILES["gpt"]))
    for leftover in glob.glob(f"SoVITS_weights_{VERSION}/{exp_name}_*") + glob.glob(
        f"GPT_weights_{VERSION}/{exp_name}-*"
    ):
        os.remove(leftover)
    shutil.rmtree(work, ignore_errors=True)


def main(recordings_dir, model_dir, exp_name):
    sys.stdout.reconfigure(encoding="utf-8")  # 학습 워커가 출력을 UTF-8로 읽는다 (command.run_command)
    add_cuda_dll_dirs()
    t0 = time.perf_counter()
    work = os.path.join("logs", exp_name)
    shutil.rmtree(work, ignore_errors=True)
    sliced_dir = os.path.join(work, "sliced")
    run_step("자르기", "tools/slice_audio.py", {}, [recordings_dir, sliced_dir, *SLICE_ARGS])
    lines = transcribe(sliced_dir, exp_name)
    print(f"[미세 학습] 학습 문장 {len(lines)}개", flush=True)
    if not lines:
        shutil.rmtree(work, ignore_errors=True)
        return
    list_path = os.path.join(work, "list.txt")
    with open(list_path, "w", encoding="utf8") as f:
        f.write("\n".join(lines) + "\n")
    prepare_dataset(work, list_path, sliced_dir, exp_name)
    train_sovits(work, exp_name)
    train_gpt(work, exp_name)
    collect_model(work, exp_name, model_dir)
    print(f"[미세 학습] 전체 {time.perf_counter() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
