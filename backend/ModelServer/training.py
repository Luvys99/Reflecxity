# 학습: 녹음에서 참고 토막 고르기 (#139부터. GPT-SoVITS는 따로 학습하지 않고 참고 토막을 따라 읽는다)
# 결과(성공 / 실패) 기록은 부르는 쪽이 한다 (학습 워커 → Redis)
import os

from command import run_command
from reference_clip import read_reference_clips, reference_dir

# 참고 토막을 고르는 스크립트는 GPT-SoVITS Python(3.12)으로 돌린다 (Whisper·DNSMOS·ERes2NetV2가 거기 있다, #138)
DEFAULT_GPT_SOVITS_DIR = r"C:\dev\gpt-sovits"
PICK_REFERENCE_SCRIPT = os.path.join("scripts", "gpt_sovits", "pick_reference.py")


# 녹음에 참고 토막으로 쓸 5~10초 말소리가 없음. 다시 해도 같다
class NoReferenceClip(Exception):
    pass


# 학습 전 준비: 녹음 폴더와 녹음 파일 목록을 돌려준다
# 녹음 폴더가 없으면 FileNotFoundError
def prepare_training(user_uuid):
    dataset_path = os.path.join("user", user_uuid, "raw")
    voice_file_names = [
        f for f in os.listdir(dataset_path) if f.endswith(".m4a") or f.endswith(".ogg") or f.endswith(".wav")
    ]
    return dataset_path, voice_file_names


# 스크립트는 GPT-SoVITS 폴더에서 실행되므로 경로를 모두 절대 경로로 넘긴다
def pick_reference_command(gpt_sovits_dir, dataset_path, output_dir):
    return [
        os.path.join(gpt_sovits_dir, "runtime", "python.exe"),
        os.path.abspath(PICK_REFERENCE_SCRIPT),
        os.path.abspath(dataset_path),
        os.path.abspath(output_dir),
    ]


# 녹음에서 참고 토막(5~10초 + 그 토막의 글)을 골라 user/{uuid}/reference에 저장한다 (#138)
async def make_reference_clips(user_uuid, dataset_path):
    gpt_sovits_dir = os.environ.get("GPT_SOVITS_DIR", DEFAULT_GPT_SOVITS_DIR)
    command = pick_reference_command(gpt_sovits_dir, dataset_path, reference_dir(user_uuid))
    await run_command(command, user_uuid, "reference", cwd=gpt_sovits_dir)
    if not read_reference_clips(reference_dir(user_uuid)):
        raise NoReferenceClip("참고 토막으로 쓸 5~10초 말소리가 없습니다")
