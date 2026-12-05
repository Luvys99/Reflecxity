# #123 없는 사용자를 지워도 성공, 없는 녹음 파일을 지우면 500으로 답한다

- 이슈: #123 · 작성일: 2026-12-05

## 한 줄 요약

삭제 API 두 개가 실패를 다른 결과로 바꿔 답하던 것을 고쳤다. 없는 사용자는 404, 없는 녹음은 404로 답한다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| API | `DELETE /users/{uuid}` — DB에 없으면 404 (Model은 부르지 않음) |
| API | `DELETE /users/{uuid}/recordings/{filename}` — Model의 404를 404로 넘김 |
| 바뀐 것 | Model `delete_file`: 404를 삼키던 `except Exception` 삭제 |
| 앱 | `RetrainActivity`·`TaskStatusActivity`의 사용자 삭제: 404도 성공처럼 처리 |
| 새 테스트 | Main `tests/test_delete_api.py`(4개), Model `tests/test_main_api.py`(3개, Model 첫 API 테스트) |
| 문서 | `manual.txt` 두 API 응답, Model `requirements-dev.txt`·`requirements-ci.txt`에 `httpx`(TestClient용) |

## 흐름

```
앱 "다시 학습하기" → Main DELETE /users/{uuid}
  ① DB에서 사용자 찾기 — 없으면 404 (Model 안 부름)
  ② Model DELETE /user/{uuid} — 폴더가 없어도 200 (녹음을 안 올린 사용자)
  ③ DB에서 지움 → 200
  (Model 연결·삭제 실패 → 500)
앱: 200이나 404면 "삭제됨", 그 밖은 오류 스낵바. 어느 쪽이든 폰의 UUID는 지우고 처음 화면으로

Main DELETE /users/{uuid}/recordings/{name} → Model DELETE /user/{uuid}/raw/{name}
  파일 없음 → Model 404 → Main 404
  지우다 오류 → Model 500(FastAPI 기본) → Main 500
```

## 핵심

### 사용자가 있는지는 Main DB가 기준

- 하는 일: `delete_user`가 Model을 부르기 전에 `db_manager.get_user_by_uuid`로 확인한다.
- 왜: 처음에는 Model이 폴더가 없으면 404를 주게 하려 했다. 그런데 가입만 하고 녹음을 안 올린 사용자는 DB에는 있고 Model 폴더는 없어서, 진짜 있는 사용자를 지워도 404가 된다. 폴더는 "사용자의 짐"일 뿐이고 사용자 명부는 DB다.

```python
if not db_manager.get_user_by_uuid(user_uuid):
    raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다.")
```

### Model `delete_file`의 넓은 `except` 삭제

- 하는 일: 파일이 없으면 404, 지우다 생긴 오류는 잡지 않고 FastAPI가 500으로 답하게 둔다.
- 왜: `HTTPException(404)`도 `Exception`의 한 종류라서, 바로 바깥의 `except Exception`이 404를 잡아 500으로 바꿨다. Main도 Model의 모든 오류를 500으로 바꿔서 두 번 겹쳐 500이 됐다.

## 측정

| 경우 | 고치기 전 | 고친 뒤 |
| --- | --- | --- |
| 없는 사용자 삭제 (Main) | 200 "사용자 삭제 성공" | 404, Model 호출 없음 |
| 없는 녹음 삭제 (Main) | 500 | 404 |
| 없는 녹음 삭제 (Model) | 500 | 404 |

- 고치기 전 재현 테스트 3개 실패 → 고친 뒤 통과. 전체 Main 52, Model 54 통과

## 헷갈리기 쉬운 것

- FastAPI의 `HTTPException`도 Python 예외라 `except Exception`에 잡힌다. 상태 코드를 직접 정한 뒤에는 넓은 `except`로 감싸지 않는다.
- 앱이 404를 성공처럼 보는 이유: 사용자 초기화의 목적은 "서버에 이 사용자가 없게 하기"라서, 이미 없으면 목적을 이룬 것이다.

## 한계·다음 이슈

- 앱에서 실제로 삭제해 보지는 않았다. 앱은 삭제 전에 Model 서버가 켜져 있는지 확인하는데, Windows가 꺼져 있었다. 앱 변경은 빌드·린트로만 확인했다.
- #119(구글 로그인)에서 이 API들에 출입증 검사가 붙는다.
