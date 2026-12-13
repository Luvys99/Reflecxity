# train_worker.py가 지켜야 할 규칙을 실제 Redis(테스트용 DB 15번, conftest.py)로 확인한다. 학습은 가짜 함수로 바꾼다
# 실행: cd backend/ModelServer && .venv/bin/python -m pytest tests  (Mac Redis가 켜져 있어야 함)
import asyncio
import threading
import time

import pytest

import train_worker
from training import NoReferenceClip, NotEnoughSpeech


@pytest.fixture
def train_job_worker(test_redis, monkeypatch):
    # 테스트 Redis로 학습 워커를 만든다. 기본은 녹음이 있는 상태
    monkeypatch.setattr(train_worker, "prepare_training", lambda user_uuid: ("raw", ["voice.m4a"]))

    async def no_fine_tune(*args):  # 미세 학습(수 분)은 따로 확인한다 (test_training.py)
        return None

    monkeypatch.setattr(train_worker, "fine_tune", no_fine_tune)
    job_worker = train_worker.create_train_worker(test_redis)
    job_worker.wait_for_job_ms = 100
    job_worker.create_group_if_missing()
    return job_worker


def enqueue_train_job(test_redis, job_id="job1"):
    # Main이 할 일 (④): 작업 정보를 queued로 만들고 목록에 job_id를 넣는다
    test_redis.hset(f"job:{job_id}", mapping={"type": "train", "user": "user1", "status": "queued", "attempts": 0})
    test_redis.xadd(train_worker.TRAIN_STREAM, {"job_id": job_id})
    return f"job:{job_id}"


def fake_training_results(monkeypatch, *results):
    # 가짜 학습: 부를 때마다 results를 앞에서부터 하나씩 쓴다. 예외면 던지고, None이면 성공
    calls = []

    async def fake_train_model(*args):
        calls.append(args)
        result = results[len(calls) - 1]
        if result is not None:
            raise result

    monkeypatch.setattr(train_worker, "make_reference_clips", fake_train_model)
    return calls


def count_unfinished_jobs(test_redis):
    # 꺼냈지만 아직 XACK 안 된 작업 수
    return test_redis.xpending(train_worker.TRAIN_STREAM, train_worker.TRAIN_WORKER_GROUP)["pending"]


def test_성공하면_success로_기록하고_목록에서_끝낸다(test_redis, train_job_worker, monkeypatch):
    fake_training_results(monkeypatch, None)
    job = enqueue_train_job(test_redis)

    train_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "success"
    assert test_redis.hget(job, "attempts") == "1"
    assert count_unfinished_jobs(test_redis) == 0


def test_시작할_때_Redis_시계로_시작_시각을_적는다(test_redis, train_job_worker, monkeypatch):
    # Main이 이 값으로 학습 중 지난 시간을 잰다 (#148)
    started = []

    async def remember_started_ms(*args):
        started.append(int(test_redis.hget("job:job1", "started_ms")))

    monkeypatch.setattr(train_worker, "make_reference_clips", remember_started_ms)
    enqueue_train_job(test_redis)
    seconds, microseconds = test_redis.time()

    train_job_worker.process_next_job()

    assert abs(started[0] - (seconds * 1000 + microseconds // 1000)) < 5_000


def test_녹음이_없으면_학습하지_않고_바로_실패한다(test_redis, train_job_worker, monkeypatch):
    calls = fake_training_results(monkeypatch, None)
    monkeypatch.setattr(train_worker, "prepare_training", lambda user_uuid: ("raw", []))
    job = enqueue_train_job(test_redis)

    train_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "fail"
    assert test_redis.hget(job, "error") == "녹음 파일 없음"
    assert calls == []
    assert count_unfinished_jobs(test_redis) == 0


def test_녹음_폴더가_없으면_바로_실패한다(test_redis, train_job_worker, monkeypatch):
    def no_folder(user_uuid):
        raise FileNotFoundError(user_uuid)

    monkeypatch.setattr(train_worker, "prepare_training", no_folder)
    job = enqueue_train_job(test_redis)

    train_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "fail"
    assert test_redis.hget(job, "error") == "녹음 폴더 없음"
    assert count_unfinished_jobs(test_redis) == 0


def test_참고_토막으로_쓸_말소리가_없으면_재시도하지_않고_실패한다(test_redis, train_job_worker, monkeypatch):
    calls = fake_training_results(monkeypatch, NoReferenceClip("참고 토막으로 쓸 5~10초 말소리가 없습니다"))
    job = enqueue_train_job(test_redis)

    train_job_worker.process_next_job()
    train_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "fail"
    assert test_redis.hget(job, "error") == "참고 토막으로 쓸 5~10초 말소리가 없습니다"
    assert len(calls) == 1


def test_학습에_쓸_말소리가_없으면_재시도하지_않고_실패한다(test_redis, train_job_worker, monkeypatch):
    fake_training_results(monkeypatch, None)

    async def no_speech(*args):
        raise NotEnoughSpeech("녹음에서 학습에 쓸 말소리를 찾지 못했습니다")

    monkeypatch.setattr(train_worker, "fine_tune", no_speech)
    job = enqueue_train_job(test_redis)

    train_job_worker.process_next_job()
    train_job_worker.process_next_job()

    assert test_redis.hget(job, "status") == "fail"
    assert test_redis.hget(job, "error") == "녹음에서 학습에 쓸 말소리를 찾지 못했습니다"


def test_참고_토막을_못_고르면_미세_학습을_하지_않는다(test_redis, train_job_worker, monkeypatch):
    # 미세 학습(수 분)을 쓰기 전에 빠른 단계에서 끝낸다
    fake_training_results(monkeypatch, NoReferenceClip("참고 토막으로 쓸 5~10초 말소리가 없습니다"))
    fine_tune_calls = []

    async def remember_fine_tune(*args):
        fine_tune_calls.append(args)

    monkeypatch.setattr(train_worker, "fine_tune", remember_fine_tune)
    enqueue_train_job(test_redis)

    train_job_worker.process_next_job()

    assert fine_tune_calls == []


def test_원인_모를_에러는_한_번_다시_해서_성공할_수_있다(test_redis, train_job_worker, monkeypatch):
    calls = fake_training_results(monkeypatch, RuntimeError("GPU 메모리 부족"), None)
    job = enqueue_train_job(test_redis)

    train_job_worker.process_next_job()
    assert count_unfinished_jobs(test_redis) == 1  # XACK 안 함 → 다시 꺼낼 수 있게 남아 있다
    assert "GPU 메모리 부족" in test_redis.hget(job, "error")

    train_job_worker.process_next_job()
    assert test_redis.hget(job, "status") == "success"
    assert test_redis.hget(job, "attempts") == "2"
    assert len(calls) == 2
    assert count_unfinished_jobs(test_redis) == 0


def test_원인_모를_에러가_계속되면_재시도_뒤_실패한다(test_redis, train_job_worker, monkeypatch):
    calls = fake_training_results(monkeypatch, RuntimeError("1번째"), RuntimeError("2번째"))
    job = enqueue_train_job(test_redis)

    train_job_worker.process_next_job()
    train_job_worker.process_next_job()
    train_job_worker.process_next_job()  # 3번째로 꺼냈을 때 포기

    assert test_redis.hget(job, "status") == "fail"
    assert test_redis.hget(job, "error").startswith("재시도 횟수 초과")
    assert len(calls) == 2
    assert count_unfinished_jobs(test_redis) == 0


def test_꺼냈지만_못_끝낸_작업을_새_작업보다_먼저_한다(test_redis, train_job_worker, monkeypatch):
    fake_training_results(monkeypatch, None, None)
    first = enqueue_train_job(test_redis, "first")
    # 워커가 first를 꺼낸 뒤 학습 중에 꺼졌다 (XACK 없이 PEL에 남음)
    test_redis.xreadgroup(
        train_worker.TRAIN_WORKER_GROUP, train_job_worker.worker_name, {train_worker.TRAIN_STREAM: ">"}, count=1
    )
    second = enqueue_train_job(test_redis, "second")

    train_job_worker.process_next_job()

    assert test_redis.hget(first, "status") == "success"
    assert test_redis.hget(second, "status") == "queued"


def test_끝나면_성공이든_실패든_끝_신호를_남긴다(test_redis, train_job_worker, monkeypatch):
    fake_training_results(monkeypatch, None)
    succeeded = enqueue_train_job(test_redis, "job1")
    train_job_worker.process_next_job()

    monkeypatch.setattr(train_worker, "prepare_training", lambda user_uuid: ("raw", []))
    failed = enqueue_train_job(test_redis, "job2")
    train_job_worker.process_next_job()

    assert test_redis.lrange(f"{succeeded}:done", 0, -1) == ["success"]
    assert test_redis.lrange(f"{failed}:done", 0, -1) == ["fail"]
    assert test_redis.get(f"{succeeded}:result") is None  # 학습은 돌려주는 결과가 없다


def test_워커_이름은_컴퓨터_이름과_번호다(test_redis):
    import socket

    assert train_worker.create_train_worker(test_redis).worker_name == f"{socket.gethostname()}-1"
    assert train_worker.create_train_worker(test_redis, 2).worker_name == f"{socket.gethostname()}-2"


def test_다른_번호의_워커는_남이_못_끝낸_작업을_가져가지_않는다(test_redis, train_job_worker, monkeypatch):
    # 한 컴퓨터에 워커가 2개일 때, 1번이 학습 중인 작업을 2번이 "자기 PEL"로 꺼내 두 번 학습하면 안 된다 (#51)
    calls = fake_training_results(monkeypatch, None)
    working = enqueue_train_job(test_redis, "working")
    # 1번 워커가 꺼내 학습 중이다 (XACK 전이라 1번의 PEL에 있음)
    test_redis.xreadgroup(
        train_worker.TRAIN_WORKER_GROUP, train_job_worker.worker_name, {train_worker.TRAIN_STREAM: ">"}, count=1
    )
    second_worker = train_worker.create_train_worker(test_redis, 2)
    second_worker.wait_for_job_ms = 100

    second_worker.process_next_job()

    assert calls == []
    assert test_redis.hget(working, "status") == "queued"  # 2번은 손대지 않았다
    pending = test_redis.xpending_range(train_worker.TRAIN_STREAM, train_worker.TRAIN_WORKER_GROUP, "-", "+", 10)
    assert [entry["consumer"] for entry in pending] == [train_job_worker.worker_name]


def pending_owners(test_redis):
    pending = test_redis.xpending_range(train_worker.TRAIN_STREAM, train_worker.TRAIN_WORKER_GROUP, "-", "+", 10)
    return [entry["consumer"] for entry in pending]


def test_죽은_워커의_작업은_기준_시간이_지나면_다른_워커가_가져가_끝낸다(test_redis, train_job_worker, monkeypatch):
    # 1번 워커가 꺼낸 뒤 죽었다 (다시 켜지지 않음). 기준 시간을 0.2초로 줄여 확인한다 (실제는 2분, #48)
    fake_training_results(monkeypatch, None)
    job = enqueue_train_job(test_redis)
    test_redis.xreadgroup(
        train_worker.TRAIN_WORKER_GROUP, train_job_worker.worker_name, {train_worker.TRAIN_STREAM: ">"}, count=1
    )
    test_redis.hincrby(job, "attempts", 1)  # 죽은 워커가 1번째 시도를 시작했었다
    second_worker = train_worker.create_train_worker(test_redis, 2)
    second_worker.wait_for_job_ms = 100
    second_worker.reclaim_idle_ms = 200
    time.sleep(0.3)

    second_worker.process_next_job()

    assert test_redis.hget(job, "status") == "success"
    assert test_redis.hget(job, "worker") == second_worker.worker_name
    assert test_redis.hget(job, "attempts") == "2"
    assert count_unfinished_jobs(test_redis) == 0


def test_기준_시간이_안_지난_작업은_가져가지_않는다(test_redis, train_job_worker, monkeypatch):
    calls = fake_training_results(monkeypatch, None)
    job = enqueue_train_job(test_redis)
    test_redis.xreadgroup(
        train_worker.TRAIN_WORKER_GROUP, train_job_worker.worker_name, {train_worker.TRAIN_STREAM: ">"}, count=1
    )
    second_worker = train_worker.create_train_worker(test_redis, 2)
    second_worker.wait_for_job_ms = 100

    second_worker.process_next_job()  # 기준은 실제 값 2분

    assert calls == []
    assert test_redis.hget(job, "status") == "queued"
    assert pending_owners(test_redis) == [train_job_worker.worker_name]


def test_학습_중에는_살아_있다고_알려서_다른_워커가_가져가지_않는다(test_redis, train_job_worker, monkeypatch):
    # 1번 워커의 학습(0.8초)이 기준 시간(0.3초)보다 길다. 0.1초마다 알리므로 2번 워커는 가져가면 안 된다
    async def slow_training(*args):
        await asyncio.sleep(0.8)

    monkeypatch.setattr(train_worker, "make_reference_clips", slow_training)
    job = enqueue_train_job(test_redis)
    train_job_worker.heartbeat_seconds = 0.1
    second_worker = train_worker.create_train_worker(test_redis, 2)
    second_worker.wait_for_job_ms = 100
    second_worker.reclaim_idle_ms = 300

    first = threading.Thread(target=train_job_worker.process_next_job)
    first.start()
    time.sleep(0.5)  # 1번이 학습한 지 0.5초: 알리지 않았다면 기준 0.3초를 넘었다
    second_worker.process_next_job()
    first.join()

    assert test_redis.hget(job, "status") == "success"
    assert test_redis.hget(job, "worker") == train_job_worker.worker_name
    assert test_redis.hget(job, "attempts") == "1"


def test_TTS_워커도_멈춘_작업을_되찾는다():
    import tts_worker

    assert tts_worker.create_tts_worker(None, engine=None).reclaim_idle_ms == 60_000
    assert tts_worker.create_tts_worker(None, engine=None).heartbeat_seconds is None
