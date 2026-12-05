# #122 규칙 문서와 PR·이슈 양식을 만들어 AI가 같은 방식으로 코드를 쓰게 한다

- 이슈: #122 · 작성일: 2026-12-05

## 한 줄 요약

흩어져 있던 코드 원칙과 Git 습관을 `docs/` 문서 두 개로 모으고, PR·이슈·이슈 정리 양식을 만들었다.

## 한 일

| 종류 | 내용 |
| --- | --- |
| 새 문서 | `docs/CLEAN_CODE.md` — 이름, 함수, 주석, 오류 처리, 외부 코드 경계, 설정값, 파일 책임, 중복, 테스트 |
| 새 문서 | `docs/CONVENTION.md` — Git(브랜치·type 7개·커밋·이슈·PR), 코드 모양(Python·Android), 하지 말 것 표 |
| 바뀐 것 | `AGENTS.md` — 이름 규칙을 CLEAN_CODE로 옮김, 두 문서 연결, 「PR을 올리기 전에」 추가, Android 빌드 명령 추가 |
| 양식 | `.github/pull_request_template.md`, `.github/ISSUE_TEMPLATE/task.md`(빈 이슈 막음) |
| 양식 | `docs/issues/README.md`(작성 규칙), `docs/issues/TEMPLATE.md` |
| 스킬 | `.claude/skills/issue-note/SKILL.md` — `/issue-note`로 이슈 정리 초안 작성 |
| 바뀐 것 | `.gitignore` — `.env`·`.env.*`·`local.properties`·서명 키(`*.jks`, `*.keystore`)를 어느 폴더에서든 막음 (`.env.example`은 허용) |
| 바뀐 것 | `backend/MainServer/manual.txt` — 원래 팀이 쓴 API 설명서를 지금 코드(11개 API, 앱 키, 요청 수 제한, 실패 상태 코드)에 맞게 다시 씀 |
| 저장소 설정 | GitHub Secret scanning + Push protection 켬 (GitHub가 아는 모양의 키가 들어간 push를 거절) |

## 흐름

```
이슈 만들기 (작업 이슈 템플릿: 문제 → 방법 → 할 일)
→ 브랜치 <type>/<번호>-<기능명>
→ 코드 작성 (AI는 AGENTS.md → CLEAN_CODE.md, CONVENTION.md를 읽고 따른다)
→ 커밋 <Type>: 내용 (#번호)
→ /issue-note → docs/issues/<번호>-<기능명>.md (직접 읽고 고치기)
→ PR (템플릿: 변경 내용 → 확인 결과 → 공유 사항 → Closes #번호)
→ CI 통과 후 merge (CI는 다음 이슈에서)
```

## 고른 방법과 이유

- **최종 프로젝트 문서를 그대로 복사하지 않았다.** 뼈대(클린 코드 장 구성, 하지 말 것 표, 이슈 정리 양식)만 가져오고, 규칙은 이 저장소가 이미 쓰는 방식을 옮겼다. 커밋은 대문자 `Feat:`, type에 `perf` 추가, 이슈 제목은 문장, merge 커밋 방식.
  - 왜: 문서와 기존 커밋 기록이 다르면 AI가 어느 쪽을 따라야 할지 헷갈린다.
- **원래 모델 코드(`rvc_cli.py`, `rvc/`, `uvr*`)는 고치지 않는다**를 하지 말 것 표와 외부 코드 경계 표에 적었다.
  - 왜: 바뀐 음질을 확인할 방법이 없고, 지금까지의 개선(#49, #76)도 감싸는 쪽만 바꿨다.
- **승인 1명 규칙은 뺐다.** 혼자 쓰는 저장소라 내 PR을 내가 승인할 수 없다. 대신 CI 통과를 필수로 둔다.
- 🔧 표시는 아직 자동 검사가 없는 규칙도 포함한다. 린트(ruff)·CI 이슈에서 실제로 막는다.

## 한계·다음 이슈

- 린트(ruff): `print` 금지, 안 쓰는 import, 예외 삼키기, 변명 주석 등 🔧 규칙을 자동으로 막는다. 원래 모델 코드는 검사에서 뺀다.
- CI(GitHub Actions): 이슈 정리 문서 확인, gitleaks(키처럼 생긴 문자열 검사), Main·Model 테스트, Android 빌드·린트, main 보호 규칙.
- manual.txt를 고치다 찾은 것: 없는 사용자를 지워도 "사용자 삭제 성공", 없는 녹음 파일을 지우면 404가 아니라 500. 문서는 지금 동작대로 적었다.
- 지금 코드에도 문서와 다른 곳이 있다: Model 서버와 워커는 로그를 `print`로 남기고(Main은 `logging`), `ModelServer/main.py`에 `except Exception`이 4곳 있다. 린트 이슈에서 개수를 보고 고칠지 정한다.
