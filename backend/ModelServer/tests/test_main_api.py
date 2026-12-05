# Model 서버의 녹음·사용자 삭제 API가 상태 코드를 바르게 답하는지 확인한다 (#123)
# 녹음·모델 폴더(./user, ./logs)는 지금 폴더 기준이라, 테스트마다 빈 임시 폴더로 옮겨서 실행한다
import os

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return TestClient(main.app)


def save_recording(user_uuid, file_name):
    raw_folder = os.path.join("user", user_uuid, "raw")
    os.makedirs(raw_folder, exist_ok=True)
    with open(os.path.join(raw_folder, file_name), "wb") as f:
        f.write(b"fake-audio")
    return os.path.join(raw_folder, file_name)


def test_없는_녹음을_지우면_404(api):
    response = api.delete("/user/userA/raw/none.m4a")

    assert response.status_code == 404


def test_있는_녹음을_지우면_파일이_사라진다(api):
    recording_path = save_recording("userA", "voice.m4a")

    response = api.delete("/user/userA/raw/voice.m4a")

    assert response.status_code == 200
    assert not os.path.exists(recording_path)


def test_녹음이_없는_사용자를_지워도_성공한다(api):
    # 가입만 하고 녹음을 올리지 않은 사용자도 Main DB에는 있다. 지울 폴더가 없는 건 실패가 아니다
    response = api.delete("/user/userA")

    assert response.status_code == 200
