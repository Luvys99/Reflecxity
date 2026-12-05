package com.log.reflecxity;

import android.Manifest;
import android.content.*;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.media.MediaPlayer;
import android.os.*;
import android.speech.RecognitionListener;
import android.text.Editable;
import android.text.TextWatcher;
import android.util.Log;
import android.view.*;
import android.view.animation.Animation;
import android.view.animation.AnimationUtils;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;
import android.speech.SpeechRecognizer;
import android.speech.RecognizerIntent;

import androidx.activity.OnBackPressedCallback;
import androidx.annotation.NonNull;
import androidx.appcompat.app.AppCompatActivity;
import androidx.appcompat.widget.Toolbar;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;

import com.log.reflecxity.utils.*;
import com.google.android.material.snackbar.Snackbar;

import okhttp3.FormBody;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;

public class MainActivity extends AppCompatActivity {

    private EditText inputText;
    private TextView translatedText;
    private TextView selectTv;
    private TextView selectTv2;
    private TextView targetTv;
    private TextView targetTv2;
    private TextView ttsStartGuide;
    private Button recognizeButton;
    private View tts;
    private ImageButton switchLanguage;
    private SpeechRecognizer speechRecognizer;
    private Intent speechRecognizerIntent;
    private final Handler debounceHandler = new Handler(Looper.getMainLooper());
    private Runnable debounceRunnable;

    private ProgressBar progressBarTtsLoading;

    private boolean isKoreanToEnglish = true; // 한국어 -> 영어 여부 상태
    private boolean isListening = false;  // 음성 인식 중인지 여부

    private File cachedTtsFile; // 캐시된 TTS 파일을 저장할 변수
    private String targetLanguage = "en"; // 영어
    private String previousTtsText = ""; // 이전 TTS 텍스트를 저장할 변수
    private String ttsText;
    private String uuid;
    private String cacheTextTranslated;
    private int ttsPitch;
    private int previousPitch = 0;
    private boolean isFirstTts;

    private MediaPlayer mediaPlayer;

    private static final String MAIN_API_URL = BuildConfig.MAIN_API_URL;
    private static final String USERS_URL = MAIN_API_URL + "/users/";
    private static final int REQUEST_AUDIO_PERMISSION_CODE = 200;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // 앱의 첫 실행 여부를 SharedPreferences로 확인
        SharedPreferences sharedPreferences = getSharedPreferences("AppPreferences", MODE_PRIVATE);
        boolean isFirstRun = sharedPreferences.getBoolean("isFirstRun", true);
        boolean isUserCreated = sharedPreferences.getBoolean("isUserCreated", false);
        boolean isTermConfirm = sharedPreferences.getBoolean("isTermConfirm", false);

        isFirstTts = sharedPreferences.getBoolean("isFirst_tts", true);

        // 구글 로그인(#119) 뒤에 약관 → 녹음 → 학습 순서로 간다
        boolean isFilesUploaded = sharedPreferences.getBoolean("isFilesUploaded", false);
        if (!isUserCreated && isFirstRun) {
            // 처음 실행: 소개부터
            Intent introIntent = new Intent(MainActivity.this, IntroActivity.class);
            startActivity(introIntent);
            finish();
            Log.d("MainActivity", "Intro 진입");
            return; // finish()는 화면을 닫겠다는 예약일 뿐이라, 여기서 끝내지 않으면 아래에서 레이아웃 없이 툴바를 찾다가 죽는다 (#68)
        } else if (!isUserCreated) {
            // 로그인 전: 시작(구글 로그인) 화면
            Intent welcomeIntent = new Intent(MainActivity.this, WelcomeActivity.class);
            startActivity(welcomeIntent);
            finish();
            Log.d("MainActivity", "Welcome 진입");
            return;
        } else if (!isTermConfirm) {
            // 로그인했지만 약관 동의 전
            startActivity(new Intent(MainActivity.this, TermsActivity.class));
            finish();
            return;
        } else if (!isFilesUploaded) {
            // 약관 동의 뒤 녹음을 아직 올리지 않음
            Intent dataLearningIntent = new Intent(MainActivity.this, DataLearningActivity.class);
            startActivity(dataLearningIntent);
            finish();
            return;
        } else {
            // 녹음을 올린 사용자: 메인 화면 (학습 중이면 메인에서 안내한다)
            setContentView(R.layout.activity_main);
            Log.d("MainActivity", "Main 진입");
            registerDoubleBackToExit();
        }

        // Toolbar 설정
        Toolbar toolbar = findViewById(R.id.custom_toolbar);
        ImageView toolbarTitle = findViewById(R.id.toolbar_title);
        setSupportActionBar(toolbar);

        // 앱 이름 중앙 정렬
        if (getSupportActionBar() != null) {
            getSupportActionBar().setDisplayShowTitleEnabled(true);
            getSupportActionBar().setTitle("");
        }

        inputText = findViewById(R.id.inputText);
        translatedText = findViewById(R.id.translatedText);
        selectTv = findViewById(R.id.selectTv1);
        selectTv2 = findViewById(R.id.selectTv2);
        targetTv = findViewById(R.id.targetTv1);
        targetTv2 = findViewById(R.id.targetTv2);
        ttsStartGuide = findViewById(R.id.ttsstart_guide);
        tts = findViewById(R.id.tts);
        progressBarTtsLoading = findViewById(R.id.progressBar_ttsloading);
        recognizeButton = findViewById(R.id.recognizeButton);
        switchLanguage = findViewById(R.id.switchLanguage);

        speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this);
        speechRecognizerIntent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        speechRecognizerIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        speechRecognizerIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ko-KR"); // STT 기본값으로 한국어 설정

        Animation switchAnim = AnimationUtils.loadAnimation(getApplicationContext(),R.anim.switch_anim);

        if (!isFirstTts) {
            ttsStartGuide.setVisibility(View.GONE);
        }

        // 버튼 클릭 시 음성 인식 시작
        recognizeButton.setOnClickListener(v -> {
            if (isListening) {
                stopListening();
                Log.d("GoogleSTT Module", "stopListening");
            } else {
                startListening();
                Log.d("GoogleSTT Module", "startListening");
            }
        });

        // tts 버튼 클릭 시 tts 출력
        tts.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                uuid = sharedPreferences.getString("UUID", null);
                ttsText = translatedText.getText().toString();
                ttsPitch = sharedPreferences.getInt("tts_pitch", SettingsActivity.PITCH_NOT_SET);

                if (ttsText != null && !ttsText.trim().isEmpty()) {
                    if (ttsText.equals(previousTtsText) && cachedTtsFile != null && cachedTtsFile.exists() && ttsPitch == previousPitch) {
                        // 텍스트가 이전과 같고 캐시된 파일이 있다면 재생
                        playTTS(cachedTtsFile);
                        Log.d("TTS Module", "Play Cached TTS");
                    } else {
                        // 텍스트가 변경되었거나 캐시된 파일이 없으면 새로 요청
                        previousTtsText = ttsText; // 이전 텍스트 업데이트
                        previousPitch = ttsPitch;
                        tts.setVisibility(View.GONE); // 버튼 비활성화
                        progressBarTtsLoading.setVisibility(View.VISIBLE);
                        requestTTS(uuid, ttsText, ttsPitch);
                        Log.d("TTS Module", "request TTS");
                    }
                } else {
                    Snackbar.make(findViewById(R.id.full), R.string.translate_enter_first, Snackbar.LENGTH_SHORT).setAction("확인", new View.OnClickListener() { @Override public void onClick(View v) {}}).show();
                }
            }
        });

        // 번역 언어 전환 버튼 클릭 리스너
        switchLanguage.setOnClickListener(v -> {
            switchLanguage.startAnimation(switchAnim);
            inputText.setText(cacheTextTranslated);
            if (isKoreanToEnglish) {
                targetLanguage = "ko"; // 한국어로 번역
                selectTv.setText(R.string.eng);
                selectTv2.setText(R.string.eng);
                targetTv.setText(R.string.kor);
                targetTv2.setText(R.string.kor);
                tts.setVisibility(View.INVISIBLE);
                // 영어 → 한국어가 되므로 영어로 말한다 (#75: 원래는 반대 언어였다)
                speechRecognizerIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-US");
                speechRecognizerIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "en-US");
                speechRecognizerIntent.putExtra(RecognizerIntent.EXTRA_ONLY_RETURN_LANGUAGE_PREFERENCE, true);
                Log.d("Translation Activity", "STT Language : en-US");
            } else {
                targetLanguage = "en"; // 영어로 번역
                selectTv.setText(R.string.kor);
                selectTv2.setText(R.string.kor);
                targetTv.setText(R.string.eng);
                targetTv2.setText(R.string.eng);
                tts.setVisibility(View.VISIBLE);
                // 한국어 → 영어가 되므로 한국어로 말한다 (#75)
                speechRecognizerIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ko-KR");
                speechRecognizerIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "ko-KR");
                speechRecognizerIntent.putExtra(RecognizerIntent.EXTRA_ONLY_RETURN_LANGUAGE_PREFERENCE, true);
                Log.d("Translation Activity", "STT Language : ko-KR");
            }
            isKoreanToEnglish = !isKoreanToEnglish; // 상태 변경

            // 텍스트 다시 번역
            translateText(inputText.getText().toString());
        });

        inputText.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_DONE || actionId == EditorInfo.IME_ACTION_GO || (event != null && event.getKeyCode() == KeyEvent.KEYCODE_ENTER)) {
                InputMethodManager imm = (InputMethodManager)getSystemService(INPUT_METHOD_SERVICE);
                imm.hideSoftInputFromWindow(this.getCurrentFocus().getWindowToken(),0);  // 키보드를 내리는 메서드 호출
                inputText.clearFocus();  // 입력 후 EditText에서 포커스를 제거
                return true;
            }
            return false;
        });

        inputText.addTextChangedListener(new TextWatcher() {
        @Override
        public void beforeTextChanged(CharSequence s, int start, int count, int after) {
            // 텍스트가 변경되기 전 동작
        }

        @Override
        public void onTextChanged(CharSequence s, int start, int before, int count) {
            // 텍스트가 변경될 때마다 호출됨
            if (debounceRunnable != null) {
                // 이전 요청이 있다면 취소
                debounceHandler.removeCallbacks(debounceRunnable);
            }

            // 일정 시간 후(500ms) 번역 요청을 보냄 (debouncing)
            debounceRunnable = new Runnable() {
                @Override
                public void run() {
                    translateText(s.toString());
                }
            };
            debounceHandler.postDelayed(debounceRunnable, 250);  // 500ms 대기 후 실행
        }

        @Override
        public void afterTextChanged(Editable s) {
            // 텍스트 변경 후 동작
        }

    });

    speechRecognizer.setRecognitionListener(new RecognitionListener() {
        @Override
        public void onReadyForSpeech(Bundle params) { recognizeButton.setText(R.string.translate_speak_stop); }

        @Override
        public void onBeginningOfSpeech() {}

        @Override
        public void onRmsChanged(float rmsdB) {}

        @Override
        public void onBufferReceived(byte[] buffer) {}

        @Override
        public void onEndOfSpeech() { recognizeButton.setText(R.string.translate_speak); }

        @Override
        public void onError(int error) {
            recognizeButton.setText(R.string.translate_speak);

            String message;

            switch (error) {
                case SpeechRecognizer.ERROR_AUDIO:
                    message = "음성 오류";
                    break;
                case SpeechRecognizer.ERROR_CLIENT:
                    message = "클라이언트 오류 (너무 빠르게 요청하고 있지않나요?)";
                    break;
                case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                    message = "마이크 권한 거부됨";
                    break;
                case SpeechRecognizer.ERROR_NETWORK:
                    message = "인터넷 오류";
                    break;
                case SpeechRecognizer.ERROR_NETWORK_TIMEOUT:
                    message = "연결 타임아웃";
                    break;
                case SpeechRecognizer.ERROR_NO_MATCH:
                    message = "단어를 찾을 수 없음";
                    break;
                case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                    message = "음성인식이 바쁨";
                    break;
                case SpeechRecognizer.ERROR_SERVER:
                    message = "서버 오류";
                    break;
                case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                    message = "서버 타임아웃";
                    break;
                default:
                    message = "알 수 없는 오류";
                    break;
            }
            Snackbar.make(findViewById(R.id.full), "오류: " + message, Snackbar.LENGTH_SHORT).setAction("확인", new View.OnClickListener() { @Override public void onClick(View v) {}}).show();
            Log.e("GoogleSTT Module", "Error : " + message);
        }

        @Override
        public void onResults(Bundle results) {
            recognizeButton.setText(R.string.translate_speak);

            ArrayList<String> matches = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            if (matches != null) {
                // STT로 변환된 텍스트 표시
                inputText.setText(matches.get(0));
            }
        }

        @Override
        public void onPartialResults(Bundle partialResults) {}

        @Override
        public void onEvent(int eventType, Bundle params) {}

    });
}

private void startListening() {
    if (checkPermissions()) {
        speechRecognizer.startListening(speechRecognizerIntent);
        isListening = true;
    } else {
        requestPermissions();
    }

}

private void stopListening() {
    // 음성 인식 중지 및 상태 업데이트
    speechRecognizer.stopListening();
    isListening = false;
}


// 번역은 Main이 대신 Google을 부른다. 번역 키는 서버에만 있다 (#102)
private void translateText(String originalText) {
    // 빈 문장은 서버에 보내지 않고 결과만 비운다 (서버는 빈 문장에 400)
    if (originalText.trim().isEmpty()) {
        translatedText.setText("");
        cacheTextTranslated = "";
        return;
    }

    OkHttpClient client = MainApi.newClient();

    JSONObject body = new JSONObject();
    try {
        body.put("text", originalText);
        body.put("target", targetLanguage);
    } catch (JSONException e) {
        Log.e("TranslateError", "요청 만들기 실패", e);
        return;
    }

    Request request = new Request.Builder()
            .url(MAIN_API_URL + "/translations")
            .post(RequestBody.create(body.toString(), MediaType.parse("application/json; charset=utf-8")))
            .build();

    client.newCall(request).enqueue(new okhttp3.Callback() {
        @Override
        public void onFailure(okhttp3.Call call, IOException e) {
            Log.e("TranslateError", "API call failed", e);
        }

        @Override
        public void onResponse(okhttp3.Call call, okhttp3.Response response) throws IOException {
            try (okhttp3.ResponseBody responseBody = response.body()) {
                if (!response.isSuccessful() || responseBody == null) {
                    Log.e("TranslateError", "Translation failed: " + response.code());
                    return;
                }
                String translated = new JSONObject(responseBody.string()).getString("translated_text");
                runOnUiThread(() -> {
                    translatedText.setText(translated);
                    cacheTextTranslated = translated;
                });
            } catch (JSONException e) {
                Log.e("TranslateError", "응답 읽기 실패", e);
            }
        }
    });
}

    // 메뉴 생성
    @Override
    public boolean onCreateOptionsMenu(Menu menu) {
        getMenuInflater().inflate(R.menu.main_menu, menu);
        return true;
    }

    // 메뉴 아이템 클릭 리스너
    @Override
    public boolean onOptionsItemSelected(@NonNull MenuItem item) {
        if (item.getItemId() == R.id.action_settings) {
            // 환경설정 액티비티로 이동
            Intent intent = new Intent(MainActivity.this, SettingsActivity.class);

            startActivity(intent);
            return true;
        }
        return super.onOptionsItemSelected(item);
    }

    @Override
    protected void onResume() {
        super.onResume();
        checkUser();
    }

    private boolean checkPermissions() {
        int recordPermission = ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            int readAudioPermission = ContextCompat.checkSelfPermission(this, Manifest.permission.READ_MEDIA_AUDIO);
            int readNotificationPermission = ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS);
            return recordPermission == PackageManager.PERMISSION_GRANTED && readAudioPermission == PackageManager.PERMISSION_GRANTED && readNotificationPermission == PackageManager.PERMISSION_GRANTED;
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            int writePermission = ContextCompat.checkSelfPermission(this, Manifest.permission.WRITE_EXTERNAL_STORAGE);
            return recordPermission == PackageManager.PERMISSION_GRANTED && writePermission == PackageManager.PERMISSION_GRANTED;
        } else {
            return recordPermission == PackageManager.PERMISSION_GRANTED;
        }
    }

    private void requestPermissions() {
        List<String> permissionsNeeded = new ArrayList<>();
        permissionsNeeded.add(Manifest.permission.RECORD_AUDIO);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            permissionsNeeded.add(Manifest.permission.READ_MEDIA_AUDIO);
            permissionsNeeded.add(Manifest.permission.POST_NOTIFICATIONS);
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            permissionsNeeded.add(Manifest.permission.WRITE_EXTERNAL_STORAGE);
        }
        ActivityCompat.requestPermissions(this, permissionsNeeded.toArray(new String[0]), REQUEST_AUDIO_PERMISSION_CODE);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQUEST_AUDIO_PERMISSION_CODE) {
            Map<String, Integer> perms = new HashMap<>();
            perms.put(Manifest.permission.RECORD_AUDIO, PackageManager.PERMISSION_GRANTED);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                perms.put(Manifest.permission.READ_MEDIA_AUDIO, PackageManager.PERMISSION_GRANTED);
                perms.put(Manifest.permission.POST_NOTIFICATIONS, PackageManager.PERMISSION_GRANTED);
            } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
                perms.put(Manifest.permission.WRITE_EXTERNAL_STORAGE, PackageManager.PERMISSION_GRANTED);
            }
            boolean allPermissionsGranted = true;
            for (int permResult : perms.values()) {
                if (permResult != PackageManager.PERMISSION_GRANTED) {
                    allPermissionsGranted = false;
                    break;
                }
            }
            if (allPermissionsGranted) {
                Snackbar.make(findViewById(R.id.full), "권한이 허용되었습니다.", Snackbar.LENGTH_SHORT).setAction("확인", new View.OnClickListener() { @Override public void onClick(View v) {}}).show();
            } else {
                Snackbar.make(findViewById(R.id.full), "권한이 거부되었습니다.", Snackbar.LENGTH_SHORT).setAction("확인", new View.OnClickListener() { @Override public void onClick(View v) {}}).show();
            }
        }
    }

    private void checkUser() {
        SharedPreferences sharedPreferences = getSharedPreferences("AppPreferences", MODE_PRIVATE);
        String uuid = sharedPreferences.getString("UUID", null);
        boolean isModelCreated = sharedPreferences.getBoolean("isModelCreated", false);

        if (uuid == null || uuid.isEmpty()) {
            // UUID가 없는 경우 DataLearningActivity로 이동
            Intent dataLearningIntent = new Intent(MainActivity.this, DataLearningActivity.class);
            startActivity(dataLearningIntent);
            Log.d("CheckUser Module", "DataLearning 진입");
            finish();
        } else if ((uuid != null || !uuid.isEmpty()) && (isModelCreated == false || !isModelCreated)) {
            // Model이 없는 경우 TaskStatusActivity로 이동
            Intent taskStatusIntent = new Intent(MainActivity.this, TaskStatusActivity.class);
            startActivity(taskStatusIntent);
            Log.d("CheckUser Module", "TaskStatus 진입");
            finish();
        }
    }

    private void requestTTS(String userUuid, String ttsText, int ttsPitch) {
        OkHttpClient client = MainApi.newClientBuilder()
                .connectTimeout(30, TimeUnit.SECONDS)
                .writeTimeout(30, TimeUnit.SECONDS)
                .readTimeout(30, TimeUnit.SECONDS)
                .build();

        // FormBody를 사용하여 데이터를 보내기 위한 준비
        FormBody.Builder formBuilder = new FormBody.Builder()
                .add("tts_text", ttsText);
        // 피치를 저장한 적이 없으면 보내지 않는다 → 서버가 자동 피치를 쓴다 (#72)
        if (ttsPitch != SettingsActivity.PITCH_NOT_SET) {
            formBuilder.add("pitch", String.valueOf(ttsPitch));
        }
        RequestBody requestBody = formBuilder.build();

        // 요청 생성
        Request request = new Request.Builder()
                .url(USERS_URL + userUuid + "/tts")
                .post(requestBody) // JSON 대신 Form 데이터 전송
                .build();

        client.newCall(request).enqueue(new okhttp3.Callback() {
            @Override
            public void onFailure(okhttp3.Call call, IOException e) {
                e.printStackTrace();
                runOnUiThread(() -> {
                    tts.setVisibility(View.VISIBLE); // 버튼 활성화
                    progressBarTtsLoading.setVisibility(View.GONE);
                    showErrorSnackbar(findViewById(R.id.full));
                    Log.e("TTS Module", "1번 오류");
                });
            }

            @Override
            public void onResponse(okhttp3.Call call, okhttp3.Response response) throws IOException {
                if (!response.isSuccessful()) {
                    String errorMessage = response.body().string();
                    runOnUiThread(() -> {
                        tts.setVisibility(View.VISIBLE); // 버튼 활성화
                        progressBarTtsLoading.setVisibility(View.GONE);
                        showErrorSnackbar(findViewById(R.id.full));
                        Log.e("TTS Module", "2번 오류");
                    });
                } else {
                    // wav 파일로 응답 받음
                    byte[] wavData = response.body().bytes();

                    // 파일 저장 경로 설정
                    File outputDir = MainActivity.this.getCacheDir(); // 임시 파일 저장 디렉토리
                    File outputFile = new File(outputDir, "output_tts.wav"); // 확장자를 wav로 변경
                    cachedTtsFile = new File(outputDir, "output_tts.wav"); // 캐시 파일로 저장

                    // 파일에 데이터 쓰기
                    try (FileOutputStream fos = new FileOutputStream(outputFile)) {
                        fos.write(wavData);
                        runOnUiThread(() -> {
                            playTTS(outputFile);
                            tts.setVisibility(View.VISIBLE); // 버튼 활성화
                            progressBarTtsLoading.setVisibility(View.GONE);
                        });
                    } catch (IOException e) {
                        e.printStackTrace();
                        runOnUiThread(() -> {
                            tts.setVisibility(View.VISIBLE); // 버튼 활성화
                            progressBarTtsLoading.setVisibility(View.GONE);
                            showErrorSnackbar(findViewById(R.id.full));
                            Log.e("TTS Module", "3번 오류");
                        });
                    }
                }
                response.close();
            }
        });
    }

    private void playTTS(File wavFile) {
        SharedPreferences sharedPreferences = getSharedPreferences("AppPreferences", MODE_PRIVATE);

        if (mediaPlayer != null) {
            mediaPlayer.release(); // 기존의 MediaPlayer 해제
        }
        mediaPlayer = new MediaPlayer();

        try {
            // wav 파일을 설정
            mediaPlayer.setDataSource(wavFile.getAbsolutePath());

            mediaPlayer.prepareAsync();
            mediaPlayer.setOnPreparedListener(mp -> mediaPlayer.start());

            mediaPlayer.setOnCompletionListener(mp -> {
                mp.release();
                mediaPlayer = null; // 해제 후 null로 설정
                if(isFirstTts){
                    ttsStartGuide.setVisibility(View.GONE);
                    // 목소리 높이는 자동이라 처음 들은 뒤 높낮이 창을 띄우지 않는다 (#84)
                    isFirstTts = false;

                    SharedPreferences.Editor editor = sharedPreferences.edit();
                    editor.putBoolean("isFirst_tts", isFirstTts);
                    editor.apply();
                }
            });

        } catch (IOException e) {
            e.printStackTrace();
            Snackbar.make(findViewById(R.id.full), "오디오 파일 재생 중 오류 발생", Snackbar.LENGTH_SHORT).setAction("확인", new View.OnClickListener() { @Override public void onClick(View v) {}}).show();
            Log.e("TTS Module", "4번 오류");
        }
    }

    private void cleanupResources() {
        // 임시 파일이 존재하는지 확인 후 삭제
        if (cachedTtsFile != null && cachedTtsFile.exists()) {
            cachedTtsFile.delete();
            cachedTtsFile = null;
        }

        // MediaPlayer 해제
        if (mediaPlayer != null) {
            mediaPlayer.release();
            mediaPlayer = null;
        }
    }

    // 스낵바 표시 함수
    public static void showErrorSnackbar(View view) {
        Snackbar.make(view, "서버 통신이 원활하지 않습니다.\n문제가 지속되면 관리자에게 문의바랍니다.", Snackbar.LENGTH_SHORT).setAction("확인",new View.OnClickListener() { @Override public void onClick(View v) {}}).show();
    }

    private boolean backPressedOnce = false;

    // 뒤로 가기를 2초 안에 두 번 누르면 앱 종료 (#129)
    // onBackPressed를 덮어쓰는 옛 방식은 super를 부르지 않으면 린트 오류라서 androidx의 OnBackPressedCallback으로 받는다
    private void registerDoubleBackToExit() {
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (backPressedOnce) {
                    finishAffinity(); // 모든 Activity를 종료하여 앱을 완전히 종료
                    return;
                }

                backPressedOnce = true;
                Snackbar.make(findViewById(R.id.full), "뒤로 가기 버튼을 한 번 더 누르면 앱이 종료됩니다.", Snackbar.LENGTH_SHORT).show();

                // 2초 후에 backPressedOnce를 false로 설정하여 다시 누를 수 있도록 함
                new android.os.Handler().postDelayed(() -> backPressedOnce = false, 2000);
            }
        });
    }

    @Override
    public void onPause() {
        super.onPause();
        cleanupResources();  // 리소스 정리
    }

    @Override
    public void onDestroy() {
        super.onDestroy();
        cleanupResources();  // 리소스 정리
    }
}
