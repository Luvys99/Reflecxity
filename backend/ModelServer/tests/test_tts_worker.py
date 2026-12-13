# tts_worker.py의 TTS 전용 규칙을 실제 Redis(테스트용 DB 15번, conftest.py)로 확인한다. 엔진·읽기는 가짜로 바꾼다
# 꺼내기·재시도 같은 공통 동작은 test_train_worker.py가 확인한다
# 실행: cd backend/ModelServer && .venv/bin/python -m pytest tests  (Mac Redis가 켜져 있어야 함)
import os

import pytest

import tts_worker

CLIPS = [{"file": "ref_1.wav", "text": "안녕하세요", "language": "ko"}]


ENGINE = object()  # 가짜 엔진: 읽기 함수를 가짜로 바꾸므로 넘겨지기만 하면 된다


def write_user_model(model_server_dir, user_uuid):
    path = os.path.join(model_server_dir, "user", user_uuid, "model")
    os.makedirs(path, exist_ok=True)
    for name in tts_worker.MODEL_FILES.values():
        open(os.path.join(path, name), "w").close()


@pytest.fixture
def tts_job_worker(test_redis, monkeypatch, tmp_path):
    # 테스트 Redis로 TTS 워커를 만든다. 기본은 참고 토막과 학습한 모델이 있는 상태
    monkeypatch.setattr(tts_worker, "MODEL_SERVER_DIR", str(tmp_path))
    monkeypatch.setattr(tts_worker, "read_reference_clips", lambda reference_dir: CLIPS)
    write_user_model(str(tmp_path), "user1")
    job_worker = tts_worker.create_tts_worker(test_redis, ENGINE)
    job_worker.wait_for_job_ms = 100
    job_worker.create_group_if_missing()
    return job_worker


def enqueue_tts_job(test_redis, job_id="job1", **fields):
    # Main이 할 일 (④): 작업 정보를 queued로 만들고 목록에 job_id를 넣는다
    job = {"type": "tts", "user": "user1", "text": "Hello", "status": "queued", "attempts": 0}
    job.update(fields)
    test_redis.hset(f"job:{job_id}", mapping=job)
    test_redis.xadd(tts_worker.TTS_STREAM, {"job_id": job_id})
    return f"job:{job_id}"


FAKE_AUDIO = b"fake-wav"


def fake_tts_results(monkeypatch, *results):
    # 가짜 GPT-SoVITS: 부를 때마다 results를 앞에서부터 하나씩 쓴다. 예외면 던지고, None이면 FAKE_AUDIO를 돌려준다
    calls = []

    def fake_read_with_my_voice(engine, text, clips, reference_dir, model_dir):
        calls.append((engine, text, clips, reference_dir, model_dir))
        result = results[len(calls) - 1]
        if result is not None:
            raise result
        return FAKE_AUDIO

    monkeypatch.setattr(tts_worker, "read_with_my_voice", fake_read_with_my_voice)
    return calls


def count_unfinished_jobs(test_redis):
    # 꺼냈지만 아직 XACK 안 된 작업 수
    return test_redis.xpending(tts_worker.TTS_STREAM, tts_worker.TTS_WORKER_GROUP)["pending"]


def test_성공하면_success로_기록하고_문장과_참고_토막을_넘긴다(test_redis, tts_job_worker, monkeypatch):
    calls = fake_tts_results(monkeypatch, None)
    job = enqueue_tts_job(test_redis, text="Nice to meet you")

    tts_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "success"
    assert test_redis.hget(job, "attempts") == "1"
    engine, text, clips, reference_dir, model_dir = calls[0]
    assert (engine, text, clips) == (ENGINE, "Nice to meet you", CLIPS)
    assert reference_dir == os.path.join(tts_worker.MODEL_SERVER_DIR, "user", "user1", "reference")
    assert model_dir == os.path.join(tts_worker.MODEL_SERVER_DIR, "user", "user1", "model")
    assert count_unfinished_jobs(test_redis) == 0


def test_참고_토막이_없으면_TTS를_하지_않고_바로_실패한다(test_redis, tts_job_worker, monkeypatch):
    calls = fake_tts_results(monkeypatch, None)
    monkeypatch.setattr(tts_worker, "read_reference_clips", lambda reference_dir: [])
    job = enqueue_tts_job(test_redis)

    tts_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "fail"
    assert test_redis.hget(job, "error") == "참고 토막 없음"
    assert calls == []
    assert count_unfinished_jobs(test_redis) == 0


def test_학습한_모델이_없으면_TTS를_하지_않고_바로_실패한다(test_redis, tts_job_worker, monkeypatch):
    # #150 전에 학습한 사용자는 참고 토막만 있고 모델이 없다 → 다시 학습해야 한다
    calls = fake_tts_results(monkeypatch, None)
    job = enqueue_tts_job(test_redis, user="old-user")

    tts_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "fail"
    assert test_redis.hget(job, "error") == "학습한 모델 없음"
    assert calls == []


def test_문장이_없으면_바로_실패한다(test_redis, tts_job_worker, monkeypatch):
    calls = fake_tts_results(monkeypatch, None)
    job = enqueue_tts_job(test_redis, text="")

    tts_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "fail"
    assert test_redis.hget(job, "error") == "문장 없음"
    assert calls == []


def test_GPT_SoVITS가_실패하면_다시_해서_성공할_수_있다(test_redis, tts_job_worker, monkeypatch):
    no_output = RuntimeError("GPT-SoVITS 실패")
    calls = fake_tts_results(monkeypatch, no_output, None)
    job = enqueue_tts_job(test_redis)

    tts_job_worker.process_next_job()
    assert count_unfinished_jobs(test_redis) == 1  # XACK 안 함 → 다시 꺼낼 수 있게 남아 있다

    tts_job_worker.process_next_job()
    assert test_redis.hget(job, "status") == "success"
    assert test_redis.hget(job, "attempts") == "2"
    assert len(calls) == 2


def test_세_번_모두_실패하면_재시도_뒤_실패한다(test_redis, tts_job_worker, monkeypatch):
    no_output = RuntimeError("GPT-SoVITS 실패")
    calls = fake_tts_results(monkeypatch, no_output, no_output, no_output)
    job = enqueue_tts_job(test_redis)

    for _ in range(4):  # 4번째로 꺼냈을 때 포기
        tts_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "fail"
    assert test_redis.hget(job, "error").startswith("재시도 횟수 초과")
    assert len(calls) == 3
    assert count_unfinished_jobs(test_redis) == 0


def done_signals(test_redis, job):
    return test_redis.lrange(f"{job}:done", 0, -1)


def test_성공하면_결과를_Redis에_담고_끝_신호를_남긴다(test_redis, tts_job_worker, monkeypatch):
    fake_tts_results(monkeypatch, None)
    job = enqueue_tts_job(test_redis)

    tts_job_worker.process_next_job()

    assert test_redis.get(f"{job}:result") == FAKE_AUDIO.decode()
    assert test_redis.ttl(f"{job}:result") > 0  # 가져가지 않아도 시간이 지나면 지워진다
    assert done_signals(test_redis, job) == ["success"]


def test_재시도_중에는_끝_신호를_보내지_않는다(test_redis, tts_job_worker, monkeypatch):
    no_output = RuntimeError("GPT-SoVITS 실패")
    fake_tts_results(monkeypatch, no_output, None)
    job = enqueue_tts_job(test_redis)

    tts_job_worker.process_next_job()
    assert done_signals(test_redis, job) == []

    tts_job_worker.process_next_job()
    assert done_signals(test_redis, job) == ["success"]


def test_최종_실패하면_결과_없이_실패_신호를_남긴다(test_redis, tts_job_worker, monkeypatch):
    fake_tts_results(monkeypatch, None)
    job = enqueue_tts_job(test_redis, text="")

    tts_job_worker.process_next_job()

    assert done_signals(test_redis, job) == ["fail"]
    assert test_redis.get(f"{job}:result") is None
