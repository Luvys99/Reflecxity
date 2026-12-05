# #129 Android 린트 오류 2개: 없는 서비스 등록, 뒤로 가기 처리 방식

- 이슈: #129 · 작성일: 2026-12-05

## 한 줄 요약

Android 린트(`./gradlew lintDebug`) 오류 2개를 고쳐 0개로 만들었다. CI에서 린트 오류를 막기 위한 준비다. (경고 78개는 그대로)

## 한 일

| 종류 | 내용 |
| --- | --- |
| 지운 것 | `AndroidManifest.xml`의 `<service android:name=".BackgroundService" />` — 원본 코드부터 클래스가 없었다 (MissingClass) |
| 바뀐 것 | `MainActivity`: `onBackPressed()` 덮어쓰기 → `registerDoubleBackToExit()`에서 `OnBackPressedCallback` 등록 (MissingSuperCall) |

## 흐름

```
메인 화면(setContentView) → registerDoubleBackToExit()로 뒤로 가기 콜백 등록
뒤로 가기 1번 → backPressedOnce = true, 스낵바 "한 번 더 누르면 종료", 2초 뒤 false로 되돌림
2초 안에 1번 더 → finishAffinity()로 앱 종료
```

## 핵심

### `MainActivity.registerDoubleBackToExit()`

- 하는 일: 뒤로 가기를 androidx의 `OnBackPressedDispatcher`로 받는다.
- 왜: `onBackPressed()`를 덮어쓰고 `super.onBackPressed()`를 부르지 않으면 린트 오류다. 그렇다고 `super`를 부르면 첫 번째 누름에 바로 화면이 닫혀서 "두 번 눌러 종료"가 깨진다. 콜백 방식은 `super` 없이 뒤로 가기를 가로채는 공식 방법이다.
- 콜백은 메인 화면을 보여 줄 때(`setContentView` 뒤)만 등록한다. 소개·시작 화면으로 넘어가는 경우는 `finish()`로 바로 닫히므로 필요 없다.

```java
getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
    @Override
    public void handleOnBackPressed() { ... }
});
```

## 확인

- `lintDebug`: `2 errors, 78 warnings` → `0 errors, 78 warnings`, `assembleDebug` 성공
- 에뮬레이터(`Medium_Phone_API_37.0`): 1번 → 스낵바, 2초 안에 2번 → 앱 종료, 1번 누르고 3초 뒤 1번 → 다시 스낵바(종료 안 함)

## 한계·다음 이슈

- 경고 78개(하드코딩 문자열 12, 세로 고정 11, 겹쳐 그리기 10, 안 쓰는 리소스 9 등)는 실패로 치지 않는다. 같은 경고를 리뷰에서 두 번 지적하게 되면 그 규칙만 오류로 올린다.
