# #119 구글 로그인을 붙여 UUID만으로 사용자를 믿지 않게 한다

- 이슈: #119 · 작성일: 2026-12-06

## 한 줄 요약

UUID는 이름표로 남기고 열쇠 역할은 구글 로그인으로 옮겼다. 앱은 구글 ID 토큰으로 서버 출입증(JWT 15분)과 교환권(30일)을 받고, 서버는 요청마다 출입증 주인과 주소의 UUID가 같은지 확인한다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| DB | `users.google_sub`(UNIQUE), 새 테이블 `refresh_tokens`(해시만, `ON DELETE CASCADE`) |
| 새 파일 | `MainServer/auth.py` — 구글 ID 토큰 확인, 출입증 만들기·읽기, 교환권 만들기·해시. `google-auth`·`PyJWT`는 여기서만 |
| API | `POST /auth/google` 로그인, `POST /auth/refresh` 출입증 다시 받기 |
| API | `/users/{uuid}/...`·`DELETE /users/{uuid}`에 `require_owner`(401/403), `/translations`에 `require_login`(401) |
| 지운 것 | `POST /users`(로그인 없이 사용자 만들기), 앱 QR 옮기기 화면 2개와 zxing |
| 앱 | 시작 화면 = 구글 로그인(Credential Manager), `MainApi`가 출입증 자동 첨부·401이면 재발급, 설정 "이 기기에서 로그아웃" |
| 설정 | Main `.env` `GOOGLE_CLIENT_ID`(Web 클라이언트), `JWT_SECRET` / 앱 `local.properties` `google_web_client_id` |

## 흐름

```
[처음 로그인]
앱 "Google 계정으로 시작하기" → Credential Manager → 구글 ID 토큰
앱 → Main POST /auth/google { id_token }
  ① google-auth로 확인: 구글 서명, aud = Web 클라이언트 ID, 만료   (아니면 401)
  ② sub로 users 찾기 → 없으면 새 UUID 저장
  ③ 출입증(JWT, sub=UUID, 15분) + 교환권(무작위, DB엔 SHA-256 해시, 30일)
앱: 저장 → GET /users/{uuid}/training이 success면 메인, 아니면 약관 → 녹음 → 학습

[요청마다]
앱 MainApi → Authorization: Bearer <출입증>
Main require_owner: 출입증 없음·위조·만료 → 401 / 주인 ≠ 주소 UUID → 403
  (요청 수 제한보다 먼저 검사 → 남이 내 사용자별 횟수를 깎지 못함)

[출입증 만료]
401 → MainApi(OkHttp Authenticator) → POST /auth/refresh { refresh_token }
  Main: 해시로 찾자마자 지움(FOR UPDATE) → 없거나 만료면 401 → 앱은 로그인 화면으로
                                       → 있으면 새 출입증 + 새 교환권 → 원래 요청 한 번 다시
```

## 핵심 함수

### `auth.verify_google_id_token()`

- 하는 일: 앱이 보낸 ID 토큰이 진짜 구글이 우리 앱용으로 발급한 것인지 확인하고 `sub`(바뀌지 않는 계정 번호)를 돌려준다.
- 왜: `sub`만 비교하면 누구나 남의 `sub`를 지어내 보낼 수 있다. 서명·aud·만료 확인이 인증이고, `sub`는 그 뒤에 "우리 DB의 누구인가"를 찾는 데만 쓴다. 구글 공개 키를 HTTP로 받아 오므로 `/auth/google`은 `def`(#127), 시간 제한 10초(라이브러리 기본 120초).

### `db_manager.pop_refresh_token()`

- 하는 일: 교환권 해시로 찾자마자 지운다.
- 왜: 교환권은 한 번만 쓰게 해서(회전) 도둑맞은 교환권이 오래 살지 못하게 한다. `SELECT ... FOR UPDATE`로 같은 교환권 요청 두 개가 동시에 와도 하나만 성공한다.

```python
cursor.execute("SELECT user_uuid, expires_at FROM refresh_tokens WHERE token_hash = %s FOR UPDATE", (token_hash,))
token = cursor.fetchone()
if token:
    cursor.execute("DELETE FROM refresh_tokens WHERE token_hash = %s", (token_hash,))
```

### `MainApi.retryWithNewAccessToken()` (앱)

- 하는 일: OkHttp가 401을 받으면 교환권으로 새 출입증을 받아 원래 요청을 한 번 다시 보낸다. 교환권도 401이면 로그인 정보를 지우고 시작 화면으로.
- 왜: 사용자가 15분마다 로그인하지 않게. `synchronized` + "기다리는 동안 다른 요청이 이미 새 출입증을 받았으면 그걸 쓴다"로, 출입증이 만료된 순간 요청 여러 개가 동시에 401을 받아도 교환권은 한 번만 쓴다.

## 확인

- 테스트: Main 76개(로그인 9, 출입증 검사 12, DB 3 포함), Model 54개, ruff 통과. 앱 빌드 성공, 린트 오류 0
- 진짜 구글로 서버 확인: 엉터리 토큰·구글이 서명 안 한 토큰 → 둘 다 `InvalidToken`(0.2초)
- 에뮬레이터 + Windows 워커로 끝까지:
  - 구글 로그인 → 새 UUID, DB에 `sub`(21자리)와 교환권 해시만 저장
  - 약관 → 녹음 5개 업로드 → 학습 요청 → 학습 성공(5분 15초) — 모두 출입증 검사 통과
  - 출입증을 일부러 망가뜨림 → 번역 요청 401 → 앱이 재발급 → 번역 성공, 교환권 해시 `a7b9575b` → `b20c1ef3`(옛것 삭제)
  - TTS 성공 (edge-tts `NoAudioReceived` 2번 뒤 3번째 시도, #76의 재시도)
  - 앱 삭제 → 재설치 → 같은 계정 로그인 → 같은 UUID, 메인 화면으로 바로

## 헷갈리기 쉬운 것

- **OAuth 클라이언트가 두 개 필요하다.** Android 클라이언트(패키지 이름 + 서명 SHA-1로 "이 앱이 맞다"를 확인, 코드에 ID를 넣지 않음)와 Web 클라이언트(ID 토큰을 받을 서버, 앱의 `google_web_client_id`와 서버 `GOOGLE_CLIENT_ID`에 넣음). 처음에 Android 클라이언트 ID를 Web 자리에 넣어서 `[28444] Developer console is not set up correctly`가 났다.
- **access token vs refresh token**: 출입증은 서버가 DB 없이 서명만으로 확인(빠름, 대신 15분 동안은 취소 불가), 교환권은 DB에 있어서 지우면 바로 무효.
- 테스트의 `conftest`는 출입증 검사를 기본으로 건너뛴다(`dependency_overrides`). 출입증은 `test_login_guard_api.py`가 우회를 지우고 확인한다.
- 에뮬레이터에서 `adb shell input tap`으로 로그인 버튼을 누르면 재설치 직후 `NoCredentialException`이 났고, 손으로 누르면 정상이었다.

## 한계·다음 이슈

- 서버 로그아웃 API가 없다. "이 기기에서 로그아웃"은 앱의 토큰만 지우고, 서버의 교환권은 30일 뒤 만료된다.
- 같은 구글 계정으로 처음 로그인하는 요청이 동시에 두 번 오면 `users.google_sub` UNIQUE 때문에 하나가 500이 될 수 있다(드묾).
- 재설치한 사용자가 학습 중이면(`queued`/`progress`) 메인이 아니라 약관부터 다시 간다.
- `google-auth`가 Python 3.9 지원 종료 경고를 낸다 → Python 버전 올리기 후보.
