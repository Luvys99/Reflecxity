# 삭제 API가 실패를 다른 결과로 바꾸지 않는지 확인한다 (#123)
# 사용자가 있는지는 Main DB가 기준이고, 녹음 파일이 있는지는 Model 서버가 기준이다
# Model 서버는 가짜로 바꾼다 (requests.delete). DB는 진짜 (compose를 켜 둬야 한다)
import uuid

import pytest
import requests

import main


def make_model_response(status_code):
    response = requests.Response()
    response.status_code = status_code
    response.url = "http://model-server/fake"
    return response


@pytest.fixture
def model_delete(monkeypatch):
    # Model 서버에 보낸 삭제 요청 주소를 모으고, 정해 둔 상태 코드로 답한다
    state = {"urls": [], "status_code": 200}

    def fake_delete(url, timeout):
        state["urls"].append(url)
        return make_model_response(state["status_code"])

    monkeypatch.setattr(main.requests, "delete", fake_delete)
    return state


@pytest.fixture
def saved_user_uuid():
    user_uuid = f"test-{uuid.uuid4()}"
    main.db_manager.save_user(user_uuid, f"test-sub-{uuid.uuid4()}")
    yield user_uuid
    main.db_manager.delete_user_metadata(user_uuid)


def test_없는_사용자를_지우면_404이고_Model_서버를_부르지_않는다(api, model_delete):
    response = api.delete(f"/users/test-{uuid.uuid4()}")

    assert response.status_code == 404
    assert model_delete["urls"] == []


def test_있는_사용자를_지우면_Model_폴더와_DB에서_지운다(api, model_delete, saved_user_uuid):
    response = api.delete(f"/users/{saved_user_uuid}")

    assert response.status_code == 200
    assert model_delete["urls"] == [f"{main.MODEL_SERVER_API_URL}/user/{saved_user_uuid}"]
    assert main.db_manager.get_user_by_uuid(saved_user_uuid) == {}


def test_Model_서버에_없는_녹음을_지우면_404(api, model_delete):
    model_delete["status_code"] = 404

    response = api.delete("/users/userA/recordings/none.m4a")

    assert response.status_code == 404


def test_Model_서버가_실패하면_녹음_삭제는_500(api, model_delete):
    model_delete["status_code"] = 500

    response = api.delete("/users/userA/recordings/voice.m4a")

    assert response.status_code == 500
