# 학습: 녹음에서 참고 토막 고르기(#138) → GPT-SoVITS 미세 학습(#150)
# 결과(성공 / 실패) 기록은 부르는 쪽이 한다 (학습 워커 → Redis)
import os

from command import run_command
from gpt_sovits import MODEL_FILES as USER_MODEL_FILES
from reference_clip import read_reference_clips, reference_dir

# 참고 토막을 고르는 스크립트는 GPT-SoVITS Python(3.12)으로 돌린다 (Whisper·DNSMOS·ERes2NetV2가 거기 있다, #138)
DEFAULT_GPT_SOVITS_DIR = r"C:\dev\gpt-sovits"
PICK_REFERENCE_SCRIPT = os.path.join("scripts", "gpt_sovits", "pick_reference.py")
FINETUNE_SCRIPT = os.path.join("scripts", "gpt_sovits", "finetune.py")
MODEL_FILES = tuple(USER_MODEL_FILES.values())


# 녹음에 참고 토막으로 쓸 5~10초 말소리가 없음. 다시 해도 같다
class NoReferenceClip(Exception):
    pass


# 녹음을 잘라 받아 적어 보니 학습에 쓸 말소리가 없음. 다시 해도 같다
class NotEnoughSpeech(Exception):
    pass


# 학습 전 준비: 녹음 폴더와 녹음 파일 목록을 돌려준다
# 녹음 폴더가 없으면 FileNotFoundError
def prepare_training(user_uuid):
    dataset_path = os.path.join("user", user_uuid, "raw")
    voice_file_names = [
        f for f in os.listdir(dataset_path) if f.endswith(".m4a") or f.endswith(".ogg") or f.endswith(".wav")
    ]
    return dataset_path, voice_file_names


def model_dir(user_uuid):
    return os.path.join("user", user_uuid, "model")


def gpt_sovits_dir():
    return os.environ.get("GPT_SOVITS_DIR", DEFAULT_GPT_SOVITS_DIR)


# 스크립트는 GPT-SoVITS 폴더에서 실행되므로 경로를 모두 절대 경로로 넘긴다
def gpt_sovits_command(script, *args):
    return [
        os.path.join(gpt_sovits_dir(), "runtime", "python.exe"),
        os.path.abspath(script),
        *args,
    ]


def pick_reference_command(dataset_path, output_dir):
    return gpt_sovits_command(PICK_REFERENCE_SCRIPT, os.path.abspath(dataset_path), os.path.abspath(output_dir))


def finetune_command(user_uuid, dataset_path):
    return gpt_sovits_command(
        FINETUNE_SCRIPT, os.path.abspath(dataset_path), os.path.abspath(model_dir(user_uuid)), user_uuid
    )


def remove_model(user_uuid):
    for name in MODEL_FILES:
        path = os.path.join(model_dir(user_uuid), name)
        if os.path.exists(path):
            os.remove(path)


def has_model(user_uuid):
    return all(os.path.exists(os.path.join(model_dir(user_uuid), name)) for name in MODEL_FILES)


# 녹음에서 참고 토막(5~10초 + 그 토막의 글)을 골라 user/{uuid}/reference에 저장한다 (#138)
async def make_reference_clips(user_uuid, dataset_path):
    command = pick_reference_command(dataset_path, reference_dir(user_uuid))
    await run_command(command, user_uuid, "reference", cwd=gpt_sovits_dir())
    if not read_reference_clips(reference_dir(user_uuid)):
        raise NoReferenceClip("참고 토막으로 쓸 5~10초 말소리가 없습니다")


# 녹음으로 GPT-SoVITS를 미세 학습해 user/{uuid}/model에 저장한다 (#150, 3060에서 1분 녹음 약 6분)
# 다시 학습하면 이전 모델을 먼저 지운다 (학습이 실패했는데 옛 모델로 읽는 일이 없게)
async def fine_tune(user_uuid, dataset_path):
    remove_model(user_uuid)
    await run_command(finetune_command(user_uuid, dataset_path), user_uuid, "finetune", cwd=gpt_sovits_dir())
    if not has_model(user_uuid):
        raise NotEnoughSpeech("녹음에서 학습에 쓸 말소리를 찾지 못했습니다")
