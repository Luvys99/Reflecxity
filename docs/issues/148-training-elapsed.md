# #148 학습 중 남은 시간이 30초마다 되돌아간다

- 이슈: #148 · 작성일: 2026-12-13

## 한 줄 요약

앱 학습 중 화면의 "지난 시간"을 Redis의 "워커가 작업을 받은 뒤 지난 시간"으로 재던 것을, 워커가 Redis 시계로 적은 시작 시각으로 재게 바꿨다.

## 원인

```
Main GET /users/{uuid}/training (progress)
  elapsed_seconds = XPENDING의 time_since_delivered   ← #89
학습 워커는 30초마다 XCLAIM(나에게 다시 배정)으로 살아 있다고 알린다   ← #48
  → XCLAIM하면 time_since_delivered가 0으로 돌아간다
  → 앱: 남은 시간 "약 8초" → "약 24초"
```

time_since_delivered는 "마지막으로 소식을 준 뒤 지난 시간"이다. 워커가 죽었는지 판단(시간 초과)에는 맞고, "시작한 뒤 지난 시간"으로는 틀리다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| 워커 | `job_worker.process_job`이 progress로 바꿀 때 `started_ms` = Redis `TIME` (재시도하면 다시 씀) |
| Main | `train_queue.measure_elapsed_ms` = Redis `TIME` − `started_ms` → `elapsed_seconds`. 시간 초과는 `measure_idle_ms`(옛 `measure_working_ms`, 이름·주석을 실제 뜻으로) |
| 약속 | Redis `job:{id}`에 `started_ms` (AGENTS 표) |

## 고른 방법과 이유

- **Redis 시계를 쓴다.** 워커(Windows)와 Main(Mac)의 시계가 달라도, 둘 다 Redis `TIME`으로 재면 차이가 없다. 원래 XPENDING을 쓴 이유도 시계 차이였다(#89).
- **시간 초과 판단은 그대로 둔다.** 워커가 살아 있으면 알림으로 늦출 수 있어야 한다(#48).

## 확인

- Main `77 passed`(알림이 와도 지난 시간이 줄지 않는 테스트 추가: 40초 전 시작 + XCLAIM → 40초 이상), Model `41 passed`(시작할 때 Redis 시계로 적는지), ruff 통과
- Windows 실제 학습 (5.7분 녹음): 2초마다 `elapsed_seconds` 0, 2, 4 … 21 → 23초에 성공. 학습이 30초 안에 끝나 알림 뒤 되돌아가는 상황은 실제로는 못 봤고 위 테스트로 확인
