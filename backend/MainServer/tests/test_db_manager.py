# DB 함수가 실패를 삼키지 않는지 확인한다 (#19)
# 실행: cd backend/MainServer && .venv/bin/python -m pytest tests (compose를 켜 둬야 한다)
import uuid
from datetime import datetime, timedelta

import mysql.connector
import pytest

import main
from db_manager import DBManager

# 아무것도 듣지 않는 포트 → 연결이 바로 실패한다
UNREACHABLE_DB_CONFIG = {**main.DB_CONFIG, "host": "127.0.0.1", "port": 1, "connection_timeout": 2}


@pytest.fixture
def broken_db():
    return DBManager(UNREACHABLE_DB_CONFIG)


def test_DB에_못_붙으면_테이블_생성이_에러를_올린다(broken_db):
    # 예전에는 print만 하고 넘어가서 서버가 테이블 없이 정상처럼 떴다
    with pytest.raises(mysql.connector.Error):
        broken_db.create_table()


def test_DB에_못_붙으면_사용자_저장_조회_삭제가_에러를_올린다(broken_db):
    # 예전에는 삭제가 실패해도 API가 "사용자 삭제 성공"이라고 답했다
    with pytest.raises(mysql.connector.Error):
        broken_db.save_user("test-user", "test-google-sub")
    with pytest.raises(mysql.connector.Error):
        broken_db.get_user_by_uuid("test-user")
    with pytest.raises(mysql.connector.Error):
        broken_db.delete_user_metadata("test-user")


def test_테이블_생성은_여러_번_해도_된다():
    # 서버를 켤 때마다 부른다 (CREATE TABLE IF NOT EXISTS)
    main.db_manager.create_table()
    main.db_manager.create_table()


@pytest.fixture
def saved_user():
    # 실제 DB에 시험용 사용자를 만들고 끝나면 지운다 (리프레시 토큰은 ON DELETE CASCADE로 같이 지워진다)
    main.db_manager.create_table()
    user_uuid = f"test-{uuid.uuid4()}"
    google_sub = f"test-sub-{uuid.uuid4()}"
    main.db_manager.save_user(user_uuid, google_sub)
    yield user_uuid, google_sub
    main.db_manager.delete_user_metadata(user_uuid)


def test_구글_계정_번호로_사용자를_찾는다(saved_user):
    user_uuid, google_sub = saved_user
    assert main.db_manager.get_user_by_google_sub(google_sub)["uuid"] == user_uuid
    assert main.db_manager.get_user_by_google_sub("없는-계정") == {}


def test_같은_구글_계정으로_사용자를_두_번_만들_수_없다(saved_user):
    _, google_sub = saved_user
    with pytest.raises(mysql.connector.IntegrityError):
        main.db_manager.save_user(f"test-{uuid.uuid4()}", google_sub)


def test_리프레시_토큰은_한_번만_꺼낼_수_있다(saved_user):
    user_uuid, _ = saved_user
    token_hash = uuid.uuid4().hex * 2  # 64글자
    expires_at = datetime.now().replace(microsecond=0) + timedelta(days=30)
    main.db_manager.save_refresh_token(user_uuid, token_hash, expires_at)

    token = main.db_manager.pop_refresh_token(token_hash)
    assert token == {"user_uuid": user_uuid, "expires_at": expires_at}
    assert main.db_manager.pop_refresh_token(token_hash) == {}
