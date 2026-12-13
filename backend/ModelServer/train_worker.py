# 학습 워커: stream:train에서 작업을 꺼내 학습하고, 결과를 job:{job_id}에 기록한다 (#17)
# 학습 = 참고 토막 고르기(빠름, 실패하면 미세 학습 전에 끝낸다) → GPT-SoVITS 미세 학습 (#150)
# 실행: env\python.exe train_worker.py [--number 2] (Model Server와 별개 프로세스, 번호는 한 컴퓨터에 여러 개 켤 때, #51)
# 꺼내기·기록·재시도는 job_worker.py, 여기는 학습 한 건을 하는 부분만
import asyncio
import os

from dotenv import load_dotenv

from job_worker import JobFailed, JobWorker, connect_redis, read_worker_number
from training import NoReferenceClip, NotEnoughSpeech, fine_tune, make_reference_clips, prepare_training

# 녹음·참고 토막을 user/ 아래에서, 고르는 스크립트를 scripts/ 아래에서 이 폴더 기준으로 찾는다
os.chdir(os.path.dirname(os.path.abspath(__file__)))
load_dotenv()

TRAIN_STREAM = "stream:train"
TRAIN_WORKER_GROUP = "train-workers"
MAX_ATTEMPTS = 2  # 처음 1번 + 재시도 1번
# 미세 학습은 수 분 걸리므로 30초마다 살아 있다고 알리고, 2분 넘게 소식 없는 학습은 죽은 것으로 보고 다른 워커가 가져간다 (#48)
RECLAIM_IDLE_MS = 120_000
HEARTBEAT_SECONDS = 30


def run_train_job(job):
    user_uuid = job["user"]

    # 녹음이 없으면 다시 해도 같으니 바로 실패
    try:
        dataset_path, voice_file_names = prepare_training(user_uuid)
    except FileNotFoundError:
        raise JobFailed("녹음 폴더 없음")
    if not voice_file_names:
        raise JobFailed("녹음 파일 없음")

    try:
        asyncio.run(make_reference_clips(user_uuid, dataset_path))
        asyncio.run(fine_tune(user_uuid, dataset_path))
    except (NoReferenceClip, NotEnoughSpeech) as e:
        raise JobFailed(str(e))


def create_train_worker(redis_client, worker_number=1):
    return JobWorker(
        redis_client,
        TRAIN_STREAM,
        TRAIN_WORKER_GROUP,
        MAX_ATTEMPTS,
        run_train_job,
        worker_number,
        reclaim_idle_ms=RECLAIM_IDLE_MS,
        heartbeat_seconds=HEARTBEAT_SECONDS,
    )


if __name__ == "__main__":
    create_train_worker(connect_redis(), read_worker_number()).run_forever()
