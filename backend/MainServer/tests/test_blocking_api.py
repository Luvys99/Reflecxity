# Model 서버가 느려도 Main의 다른 요청은 바로 답하는지 확인한다 (#127)
# async def 안에서 requests를 부르면 기다리는 동안 이벤트 루프가 멈춰서, 다른 요청도 같이 기다린다
# 가짜 Model 서버(requests)가 MODEL_DELAY_SECONDS만큼 늦게 답하게 하고, 그동안 GET /에 걸리는 시간을 잰다
import threading
import time

import pytest

import main

MODEL_DELAY_SECONDS = 1.0
# 다른 요청은 Model을 기다리지 않아야 한다. 테스트 컴퓨터가 느려도 넘지 않을 만큼 넉넉하게
OTHER_REQUEST_LIMIT_SECONDS = 0.3


class FakeModelServerResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {"file_path": "./user/userA/raw/voice.m4a"}


@pytest.fixture
def slow_model_server(monkeypatch):
    model_called = threading.Event()

    def slow_request(*args, **kwargs):
        model_called.set()
        time.sleep(MODEL_DELAY_SECONDS)
        return FakeModelServerResponse()

    for method in ("get", "post", "delete"):
        monkeypatch.setattr(main.requests, method, slow_request)
    return model_called


def measure_other_request_seconds(api, model_called, send_slow_request):
    slow_request_thread = threading.Thread(target=send_slow_request)
    slow_request_thread.start()
    assert model_called.wait(timeout=5), "느린 요청이 Model 서버까지 가지 않았다"

    started = time.perf_counter()
    response = api.get("/")
    other_request_seconds = time.perf_counter() - started

    slow_request_thread.join()
    assert response.status_code == 200
    return other_request_seconds


@pytest.mark.parametrize(
    "send_slow_request",
    [
        pytest.param(
            lambda api: api.post("/users/userA/recordings", files={"file": ("voice.m4a", b"fake-audio")}),
            id="녹음_업로드",
        ),
        pytest.param(lambda api: api.delete("/users/userA/recordings/voice.m4a"), id="녹음_삭제"),
        pytest.param(lambda api: api.get("/online"), id="서버_상태"),
    ],
)
def test_Model_서버가_느려도_다른_요청은_바로_답한다(api, slow_model_server, send_slow_request):
    other_request_seconds = measure_other_request_seconds(api, slow_model_server, lambda: send_slow_request(api))

    print(f"다른 요청에 걸린 시간: {other_request_seconds:.3f}초")
    assert other_request_seconds < OTHER_REQUEST_LIMIT_SECONDS
