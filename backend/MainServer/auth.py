# 구글 로그인 확인과 우리 서버 출입증 (#119)
# 외부 라이브러리(google-auth, PyJWT)는 이 파일에서만 쓴다
import hashlib
import secrets
import time
from datetime import datetime, timedelta

import jwt
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

# 출입증(access token)은 도둑맞아도 오래 못 쓰게 짧게, 교환권(refresh token)은 30일마다 다시 로그인하게
ACCESS_TOKEN_SECONDS = 15 * 60
REFRESH_TOKEN_DAYS = 30
JWT_ALGORITHM = "HS256"
# 구글 서명 확인용 공개 키를 받아 올 때 기다리는 최대 시간 (google-auth 기본값은 120초)
GOOGLE_CERTS_TIMEOUT_SECONDS = 10
# 폰과 서버 시계가 조금 달라도 방금 받은 ID 토큰을 거절하지 않게
GOOGLE_CLOCK_SKEW_SECONDS = 10


class InvalidToken(Exception):
    """확인할 수 없는 토큰 (위조, 만료, 다른 앱용)"""


def verify_google_id_token(google_id_token, client_id):
    """앱이 보낸 구글 ID 토큰을 확인하고 구글 계정 번호(sub)를 돌려준다

    구글 서명, 발급자(accounts.google.com), 받는 쪽(aud = 우리 Web 클라이언트 ID), 만료를 확인한다.
    구글 공개 키를 HTTP로 받아 오므로 async def 안에서 부르지 않는다 (#127)
    """
    google_request = google_requests.Request()

    def request_with_timeout(url, method="GET", **kwargs):
        return google_request(url, method=method, timeout=GOOGLE_CERTS_TIMEOUT_SECONDS, **kwargs)

    try:
        claims = id_token.verify_oauth2_token(
            google_id_token, request_with_timeout, client_id, clock_skew_in_seconds=GOOGLE_CLOCK_SKEW_SECONDS
        )
    except ValueError as e:
        raise InvalidToken(f"구글 ID 토큰 확인 실패: {e}") from e
    return claims["sub"]


def create_access_token(user_uuid, jwt_secret):
    now = int(time.time())
    payload = {"sub": user_uuid, "iat": now, "exp": now + ACCESS_TOKEN_SECONDS}
    return jwt.encode(payload, jwt_secret, algorithm=JWT_ALGORITHM)


def read_access_token(access_token, jwt_secret):
    """출입증을 확인하고 주인 UUID를 돌려준다. 위조·만료면 InvalidToken"""
    try:
        claims = jwt.decode(access_token, jwt_secret, algorithms=[JWT_ALGORITHM], options={"require": ["sub", "exp"]})
    except jwt.InvalidTokenError as e:
        raise InvalidToken(f"출입증 확인 실패: {e}") from e
    return claims["sub"]


def create_refresh_token():
    """교환권 원본, DB에 저장할 해시, 만료 시각을 돌려준다. 원본은 앱에만 준다"""
    refresh_token = secrets.token_urlsafe(32)
    expires_at = datetime.now().replace(microsecond=0) + timedelta(days=REFRESH_TOKEN_DAYS)
    return refresh_token, hash_refresh_token(refresh_token), expires_at


def hash_refresh_token(refresh_token):
    return hashlib.sha256(refresh_token.encode()).hexdigest()
