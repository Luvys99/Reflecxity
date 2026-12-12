# TTS 워커: stream:tts에서 작업을 꺼내 문장을 내 목소리 음성으로 만들고, 결과를 job:{job_id}에 기록한다 (#17)
# 실행: env\python.exe tts_worker.py [--number 2] (Model Server, 학습 워커와 별개 프로세스, 번호는 한 컴퓨터에 여러 개 켤 때, #51)
# 꺼내기·기록·재시도는 job_worker.py, 여기는 TTS 한 건을 하는 부분만
import os

from dotenv import load_dotenv

from gpt_sovits import read_with_my_voice
from job_worker import JobFailed, JobWorker, connect_redis, read_worker_number
from reference_clip import read_reference_clips, reference_dir

# 참고 토막을 user/ 아래에서 이 폴더 기준으로 찾는다
os.chdir(os.path.dirname(os.path.abspath(__file__)))
load_dotenv()

TTS_STREAM = "stream:tts"
TTS_WORKER_GROUP = "tts-workers"
MAX_ATTEMPTS = 3  # 처음 1번 + 재시도 2번 (GPT-SoVITS 서버가 잠깐 응답하지 않을 때)
# TTS는 몇 초면 끝나므로 살아 있다는 알림 없이, 60초 넘게 소식 없는 작업은 다른 워커가 가져간다 (#48)
RECLAIM_IDLE_MS = 60_000


# 작업의 pitch(목소리 높이)는 쓰지 않는다. RVC 때 기계 음성 높이를 내 목소리에 맞추던 값이고,
# GPT-SoVITS는 참고 토막의 높이를 그대로 따라 읽는다 (#139)
def run_tts_job(job):
    user_uuid = job["user"]

    # 문장이 없거나 참고 토막이 없으면 다시 해도 같으니 바로 실패
    if not job.get("text"):
        raise JobFailed("문장 없음")
    clips = read_reference_clips(reference_dir(user_uuid))
    if not clips:
        raise JobFailed("참고 토막 없음")

    return read_with_my_voice(user_uuid, job["text"], clips, reference_dir(user_uuid))


def create_tts_worker(redis_client, worker_number=1):
    return JobWorker(
        redis_client,
        TTS_STREAM,
        TTS_WORKER_GROUP,
        MAX_ATTEMPTS,
        run_tts_job,
        worker_number,
        reclaim_idle_ms=RECLAIM_IDLE_MS,
    )


if __name__ == "__main__":
    create_tts_worker(connect_redis(), read_worker_number()).run_forever()
