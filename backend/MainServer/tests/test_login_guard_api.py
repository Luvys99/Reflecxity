# 출입증 검사를 확인한다 (#119). conftest의 api는 검사를 건너뛰므로, 여기서는 그 우회를 지우고 진짜로 검사한다
# 사용자별 API는 출입증 주인과 주소의 UUID가 같아야 하고, 번역은 로그인만 하면 된다
import time

import jwt
import pytest

import main
from auth import JWT_ALGORITHM, create_access_token

TEST_JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"
MY_UUID = "user-me"
OTHER_UUID = "user-other"


@pytest.fixture
def guarded_api(api, monkeypatch):
    main.app.dependency_overrides.clear()
    monkeypatch.setattr(main, "JWT_SECRET", TEST_JWT_SECRET)
    return api


def bearer(access_token):
    return {"Authorization": f"Bearer {access_token}"}


def my_token():
    return create_access_token(MY_UUID, TEST_JWT_SECRET)


def test_출입증이_없으면_401(guarded_api):
    response = guarded_api.get(f"/users/{MY_UUID}/training")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_다른_비밀값으로_만든_출입증은_401(guarded_api):
    forged = create_access_token(MY_UUID, "someone-elses-secret-that-is-long-enough")

    assert guarded_api.get(f"/users/{MY_UUID}/training", headers=bearer(forged)).status_code == 401


def test_만료된_출입증은_401(guarded_api):
    now = int(time.time())
    expired = jwt.encode({"sub": MY_UUID, "iat": now - 1000, "exp": now - 1}, TEST_JWT_SECRET, algorithm=JWT_ALGORITHM)

    assert guarded_api.get(f"/users/{MY_UUID}/training", headers=bearer(expired)).status_code == 401


def test_내_출입증이면_내_정보를_쓸_수_있다(guarded_api):
    response = guarded_api.get(f"/users/{MY_UUID}/training", headers=bearer(my_token()))

    assert response.status_code == 200
    assert response.json() == {"status": "none"}


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", f"/users/{OTHER_UUID}/training"),
        ("post", f"/users/{OTHER_UUID}/training"),
        ("get", f"/users/{OTHER_UUID}/recordings"),
        ("delete", f"/users/{OTHER_UUID}/recordings/voice.m4a"),
        ("delete", f"/users/{OTHER_UUID}"),
    ],
)
def test_남의_UUID로는_403(guarded_api, method, path):
    response = getattr(guarded_api, method)(path, headers=bearer(my_token()))

    assert response.status_code == 403


def test_남의_UUID로_녹음_업로드와_TTS는_403(guarded_api):
    upload = guarded_api.post(
        f"/users/{OTHER_UUID}/recordings", headers=bearer(my_token()), files={"file": ("voice.m4a", b"fake-audio")}
    )
    tts = guarded_api.post(f"/users/{OTHER_UUID}/tts", headers=bearer(my_token()), data={"tts_text": "안녕하세요"})

    assert upload.status_code == 403
    assert tts.status_code == 403


def test_번역은_로그인해야_한다(guarded_api, monkeypatch):
    monkeypatch.setattr(main, "GOOGLE_TRANSLATE_API_KEY", None)  # 출입증 검사를 통과하면 키가 없어서 503
    request_body = {"text": "안녕하세요", "target": "en"}

    assert guarded_api.post("/translations", json=request_body).status_code == 401
    assert guarded_api.post("/translations", json=request_body, headers=bearer(my_token())).status_code == 503


def test_대기열_크기는_로그인_없이_볼_수_있다(guarded_api):
    assert guarded_api.get("/training-queue").status_code == 200
