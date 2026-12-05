# 구글 로그인(POST /auth/google)과 출입증 다시 받기(POST /auth/refresh)를 확인한다 (#119)
# 진짜 구글은 부를 수 없어서 ID 토큰 확인(verify_google_id_token)을 가짜로 바꾼다. DB는 진짜 (compose를 켜 둬야 한다)
import time
import uuid
from datetime import datetime, timedelta

import jwt
import pytest

import main
from auth import ACCESS_TOKEN_SECONDS, JWT_ALGORITHM, InvalidToken, hash_refresh_token

TEST_JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"


@pytest.fixture
def google_accounts(monkeypatch):
    # 가짜 구글: "valid-<계정>" 토큰은 그 계정의 sub로 확인되고, 그 밖은 거절한다
    monkeypatch.setattr(main, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(main, "JWT_SECRET", TEST_JWT_SECRET)
    created_user_uuids = []

    def fake_verify(google_id_token, client_id):
        if not google_id_token.startswith("valid-"):
            raise InvalidToken("가짜 토큰")
        return f"test-sub-{google_id_token}"

    monkeypatch.setattr(main, "verify_google_id_token", fake_verify)
    yield created_user_uuids
    for user_uuid in created_user_uuids:
        main.db_manager.delete_user_metadata(user_uuid)  # 교환권도 ON DELETE CASCADE로 같이 지워진다


@pytest.fixture
def login(api, google_accounts):
    def login_as(google_id_token):
        response = api.post("/auth/google", json={"id_token": google_id_token})
        if response.status_code == 200:
            google_accounts.append(response.json()["uuid"])
        return response

    return login_as


def test_처음_보는_구글_계정이면_새_UUID와_출입증을_준다(login):
    account = f"valid-{uuid.uuid4()}"

    response = login(account)

    assert response.status_code == 200
    body = response.json()
    assert main.db_manager.get_user_by_google_sub(f"test-sub-{account}")["uuid"] == body["uuid"]
    assert body["expires_in"] == ACCESS_TOKEN_SECONDS
    assert body["refresh_token"]


def test_출입증에는_UUID와_15분_만료가_들어_있다(login):
    body = login(f"valid-{uuid.uuid4()}").json()

    claims = jwt.decode(body["access_token"], TEST_JWT_SECRET, algorithms=[JWT_ALGORITHM])
    assert claims["sub"] == body["uuid"]
    assert claims["exp"] - claims["iat"] == ACCESS_TOKEN_SECONDS
    assert abs(claims["iat"] - time.time()) < 5


def test_같은_구글_계정으로_다시_로그인하면_같은_UUID(login):
    account = f"valid-{uuid.uuid4()}"

    first = login(account).json()
    second = login(account).json()

    assert second["uuid"] == first["uuid"]
    assert second["refresh_token"] != first["refresh_token"]


def test_확인되지_않는_구글_토큰은_401(login):
    assert login("forged-token").status_code == 401


def test_로그인_설정이_없으면_503(login, monkeypatch):
    monkeypatch.setattr(main, "GOOGLE_CLIENT_ID", None)

    assert login(f"valid-{uuid.uuid4()}").status_code == 503


def test_교환권으로_새_출입증과_새_교환권을_받는다(api, login):
    first = login(f"valid-{uuid.uuid4()}").json()

    response = api.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})

    assert response.status_code == 200
    refreshed = response.json()
    assert refreshed["uuid"] == first["uuid"]
    assert refreshed["refresh_token"] != first["refresh_token"]


def test_한_번_쓴_교환권은_다시_쓸_수_없다(api, login):
    first = login(f"valid-{uuid.uuid4()}").json()
    api.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})

    response = api.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})

    assert response.status_code == 401


def test_만료된_교환권은_401(api, login):
    user_uuid = login(f"valid-{uuid.uuid4()}").json()["uuid"]
    expired_token = f"expired-{uuid.uuid4()}"
    main.db_manager.save_refresh_token(
        user_uuid, hash_refresh_token(expired_token), datetime.now().replace(microsecond=0) - timedelta(seconds=1)
    )

    response = api.post("/auth/refresh", json={"refresh_token": expired_token})

    assert response.status_code == 401


def test_없는_교환권은_401(api, google_accounts):
    response = api.post("/auth/refresh", json={"refresh_token": "never-issued"})

    assert response.status_code == 401
