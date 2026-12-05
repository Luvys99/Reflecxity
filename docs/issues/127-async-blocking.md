# #127 async 함수 안에서 기다리는 호출이 서버 전체를 멈추게 한다

- 이슈: #127 · 작성일: 2026-12-05

## 한 줄 요약

Model 서버가 느릴 때 Main의 다른 요청까지 같이 멈추던 세 API를 고쳐서, 다른 요청이 기다리는 시간이 1.01초에서 0.002초로 줄었다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| 바뀐 것 | Main `upload_file`, `delete_file`, `check_online`: `async def` → `def` |
| 바뀐 것 | Main 녹음 업로드에 `timeout=MODEL_UPLOAD_TIMEOUT_SECONDS`(60초). 원래는 시간 제한이 없었다 |
| 바뀐 것 | Model `upload_file`, `delete_file`: `async def` → `def` |
| 지운 것 | `training.py`의 `logs/{uuid}/fail` 파일 쓰기·지우기. 읽던 `/status`가 #47에서 없어져서 아무도 읽지 않았다 |
| 새 테스트 | `MainServer/tests/test_blocking_api.py` — Model이 느릴 때 다른 요청 시간 재기 |
| 설정 | `backend/ruff.toml`에 `ASYNC` 규칙 켬 → 다시 생기면 검사에서 걸린다 |

## 흐름

```
고치기 전 (async def 안에서 requests)
앱 A → POST /users/{uuid}/recordings
       → 이벤트 루프가 requests.post를 붙잡고 Model 답을 기다림 (Model이 느리면 그만큼)
앱 B → GET /users/{uuid}/training   ← A가 끝날 때까지 시작도 못 함

고친 뒤 (def)
앱 A → POST /users/{uuid}/recordings
       → FastAPI가 다른 스레드(스레드 풀)에서 실행, 이벤트 루프는 비어 있음
앱 B → GET /users/{uuid}/training   ← 바로 처리
```

## 핵심

### `async def` → `def`

- 하는 일: FastAPI는 `async def`는 이벤트 루프(요청을 번갈아 처리하는 하나의 흐름)에서 바로 실행하고, `def`는 스레드 풀(여러 직원)에 맡긴다.
- 왜: `requests`와 파일 쓰기는 기다리는 동안 흐름을 놓아주지 않는다. `async def` 안에 두면 루프 전체가 멈춘다. 같은 파일의 사용자 삭제·녹음 목록이 이미 `def`라서 그 방식에 맞췄다. 번역(`/translations`)처럼 `run_in_threadpool`로 감싸는 방법도 있지만, 함수 전체가 기다리는 일뿐이면 `def`가 더 단순하다.

```python
# requests는 기다리는 동안 이벤트 루프를 멈추므로 async def가 아니라 def로 둔다 (#127)
def upload_file(user_uuid: str, file: UploadFile = File(...)):
    ...
    response = requests.post(..., timeout=MODEL_UPLOAD_TIMEOUT_SECONDS)
```

### 재현 테스트 `test_Model_서버가_느려도_다른_요청은_바로_답한다`

- 하는 일: 가짜 Model(`requests.get/post/delete`)이 1초 늦게 답하게 하고, 느린 요청을 다른 스레드에서 보낸 뒤 그동안 `GET /`에 걸리는 시간을 잰다. 0.3초를 넘으면 실패.
- 왜: "멈춘다"를 말로만 하지 않고 숫자로 확인하고, 다시 `async def`로 바뀌면 테스트가 잡게 한다.

## 측정

| API | 고치기 전 | 고친 뒤 |
| --- | --- | --- |
| 녹음 업로드 중 다른 요청 | 1.011초 | 0.002초 |
| 녹음 삭제 중 다른 요청 | 1.009초 | 0.002초 |
| `/online` 중 다른 요청 | 1.009초 | 0.002초 |

- 가짜 Model 지연 1초, Mac에서 `pytest tests/test_blocking_api.py -s`. 고치기 전에는 Model 지연만큼 그대로 기다렸다.

## 헷갈리기 쉬운 것

- `async def`를 붙인다고 빨라지지 않는다. 안에서 부르는 것도 `await` 하는 비동기 호출(`httpx.AsyncClient`, `redis.asyncio`)이어야 효과가 있다. 아니면 오히려 서버 전체를 멈춘다.
- 원래 팀 코드는 같은 `requests` 호출을 `async def`와 `def`에 섞어 썼다. 원본에서는 TTS도 `async def` 안에서 최대 60초를 기다렸는데, Redis 대기열로 바꾸면서(#38) 사라졌다.

## 한계·다음 이슈

- 진짜 Model 서버를 느리게 만들어 보는 실제 확인은 하지 않았다. 테스트는 Main 안의 `requests`를 가짜로 바꿔서 쟀다.
- 삭제 API 상태 코드와 Model의 `except Exception`은 #123.
