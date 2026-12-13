# TTS 워커: stream:tts에서 작업을 꺼내 문장을 내 목소리 음성으로 만들고, 결과를 job:{job_id}에 기록한다 (#17)
# 실행 (#152): GPT-SoVITS Python으로, 번호는 한 컴퓨터에 여러 개 켤 때 (#51). 워커마다 엔진을 따로 들어 동시에 읽는다
#   C:\dev\gpt-sovits\runtime\python.exe C:\dev\Reflecxity\backend\ModelServer\tts_worker.py [--number 2]
# 꺼내기·기록·재시도는 job_worker.py, 여기는 TTS 한 건을 하는 부분만
import os
import sys

MODEL_SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, MODEL_SERVER_DIR)  # 엔진 때문에 GPT-SoVITS 폴더로 옮겨 가도 이 폴더의 모듈을 찾게

from dotenv import load_dotenv  # noqa: E402

from gpt_sovits import MODEL_FILES, read_with_my_voice  # noqa: E402
from job_worker import JobFailed, JobWorker, connect_redis, read_worker_number  # noqa: E402
from reference_clip import read_reference_clips, reference_dir  # noqa: E402
from training import DEFAULT_GPT_SOVITS_DIR, model_dir  # noqa: E402

load_dotenv(os.path.join(MODEL_SERVER_DIR, ".env"))

TTS_STREAM = "stream:tts"
TTS_WORKER_GROUP = "tts-workers"
MAX_ATTEMPTS = 3  # 처음 1번 + 재시도 2번 (반복 오류를 다시 만들어도 계속 날 때)
# TTS는 몇 초면 끝나므로 살아 있다는 알림 없이, 60초 넘게 소식 없는 작업은 다른 워커가 가져간다 (#48)
RECLAIM_IDLE_MS = 60_000


# 사용자 파일은 Model Server 폴더 아래 (워커는 GPT-SoVITS 폴더에서 실행된다)
def user_path(relative):
    return os.path.join(MODEL_SERVER_DIR, relative)


def has_user_model(path):
    return all(os.path.exists(os.path.join(path, name)) for name in MODEL_FILES.values())


def make_tts_job(engine):
    def run_tts_job(job):
        user_uuid = job["user"]

        # 문장·참고 토막·모델이 없으면 다시 해도 같으니 바로 실패
        if not job.get("text"):
            raise JobFailed("문장 없음")
        clips_dir = user_path(reference_dir(user_uuid))
        clips = read_reference_clips(clips_dir)
        if not clips:
            raise JobFailed("참고 토막 없음")
        user_model_dir = user_path(model_dir(user_uuid))
        if not has_user_model(user_model_dir):
            raise JobFailed("학습한 모델 없음")  # #150 전에 학습한 사용자는 다시 학습해야 한다

        return read_with_my_voice(engine, job["text"], clips, clips_dir, user_model_dir)

    return run_tts_job


def create_tts_worker(redis_client, engine, worker_number=1):
    return JobWorker(
        redis_client,
        TTS_STREAM,
        TTS_WORKER_GROUP,
        MAX_ATTEMPTS,
        make_tts_job(engine),
        worker_number,
        reclaim_idle_ms=RECLAIM_IDLE_MS,
    )


if __name__ == "__main__":
    from gpt_sovits import Engine

    worker_number = read_worker_number()
    os.chdir(os.environ.get("GPT_SOVITS_DIR", DEFAULT_GPT_SOVITS_DIR))
    engine = Engine()
    engine.warm_up()  # 작업을 받기 전에 (안 하면 첫 요청만 약 14초)
    create_tts_worker(connect_redis(), engine, worker_number).run_forever()
