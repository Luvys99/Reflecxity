package com.log.reflecxity;

import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.os.Bundle;
import android.os.Handler;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.TextView;
import androidx.appcompat.app.AlertDialog;
import androidx.appcompat.app.AppCompatActivity;

import com.google.android.material.dialog.MaterialAlertDialogBuilder;
import androidx.core.content.ContextCompat;

import com.google.android.material.snackbar.Snackbar;

import org.json.JSONObject;

import java.io.IOException;
import java.util.concurrent.TimeUnit;

import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.ResponseBody;

public class RetrainActivity extends AppCompatActivity {

    private static final String MAIN_API_URL = BuildConfig.MAIN_API_URL;
    private static final String ONLINE_CHECK_URL = MAIN_API_URL + "/online";
    private static final String USERS_URL = BuildConfig.MAIN_API_URL + "/users/";

    private TextView remainingTimeText;
    private Handler handler = new Handler();
    private Runnable updateTimeRunnable;

    private boolean isMainServerOnline = false;
    private boolean isModelServerOnline = false;

    private static final int timelimit = 300000; //시간 제한 (밀리초)

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_retrain);

        Button resetButton = findViewById(R.id.button_reset);
        remainingTimeText = findViewById(R.id.remaining_time_text);

        // SharedPreferences에서 메인 화면에 진입한 시간 가져오기
        SharedPreferences sharedPreferences = getSharedPreferences("AppPreferences", MODE_PRIVATE);
        long mainEntryTime = sharedPreferences.getLong("mainEntryTime", 0);
        long currentTime = System.currentTimeMillis();

        // 5분(300,000 밀리초)이 지나지 않았으면 버튼 비활성화
        if (currentTime - mainEntryTime < timelimit) {
            remainingTimeText.setVisibility(View.VISIBLE);
            resetButton.setEnabled(false); // 버튼 비활성화
            long remainingTime = timelimit - (currentTime - mainEntryTime); // 남은 시간 계산

            // 1초마다 남은 시간을 업데이트하는 Runnable
            updateTimeRunnable = new Runnable() {
                @Override
                public void run() {
                    long currentTime = System.currentTimeMillis();
                    long timePassed = currentTime - mainEntryTime;
                    long timeLeft = timelimit - timePassed; // 남은 시간 계산

                    if (timeLeft > 0) {
                        int secondsLeft = (int) (timeLeft / 1000) % 60;
                        int minutesLeft = (int) (timeLeft / 1000) / 60;

                        // 남은 시간 업데이트
                        remainingTimeText.setText(getString(R.string.retrain_wait, minutesLeft, secondsLeft));
                        handler.postDelayed(this, 1000); // 1초마다 반복 실행
                    } else {
                        // 5분이 지나면 버튼 활성화 및 시간 표시 업데이트 중지
                        resetButton.setEnabled(true);
                        remainingTimeText.setVisibility(View.GONE);
                        handler.removeCallbacks(updateTimeRunnable); // 더 이상 반복하지 않도록 콜백 제거
                    }
                }
            };

            handler.post(updateTimeRunnable); // Runnable 실행 시작

        } else {
            remainingTimeText.setVisibility(View.GONE);
        }

        resetButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                // SharedPreferences에서 UUID 가져오기
                SharedPreferences sharedPreferences = getSharedPreferences("AppPreferences", MODE_PRIVATE);
                final String userUUID = sharedPreferences.getString("UUID", null);

                if (userUUID == null) {
                    Snackbar.make(findViewById(R.id.layout), "사용자 정보를 확인할 수 없습니다. 문제가 계속되면 재설치 해주세요.", Snackbar.LENGTH_SHORT).setAction("확인",new View.OnClickListener() { @Override public void onClick(View v) {}}).show();
                    return;
                }

                // 초기화 여부를 묻는 팝업 표시
                new MaterialAlertDialogBuilder(RetrainActivity.this)
                        .setTitle(R.string.retrain_confirm_title)
                        .setMessage(R.string.retrain_confirm_message)
                        .setPositiveButton(R.string.record_delete, new DialogInterface.OnClickListener() {
                            @Override
                            public void onClick(DialogInterface dialog, int which) {
                                // 서버 상태를 확인한 후 TaskStatusActivity로 넘어가는 로직 추가
                                checkServerStatus(() -> {
                                    if (isMainServerOnline && isModelServerOnline) {
                                        // 서버에서 사용자 삭제 요청
                                        deleteUserFromServer(userUUID);

                                        // SharedPreferences에서 UUID 삭제
                                        SharedPreferences.Editor editor = sharedPreferences.edit();
                                        editor.remove("UUID");
                                        editor.remove("isUserCreated");
                                        editor.remove("isFilesUploaded");
                                        editor.remove("isModelRequest");
                                        editor.remove("isModelCreated");
                                        editor.remove("isPushCreated");
                                        editor.apply();

                                        // UUID 삭제 후 WelcomeActivity로 이동
                                        Intent welcomeIntent = new Intent(RetrainActivity.this, WelcomeActivity.class);
                                        Intent dataLearningIntent = new Intent(RetrainActivity.this, DataLearningActivity.class);
                                        dataLearningIntent.putExtra("FROM", "ReTrain");
                                        startActivity(welcomeIntent);
                                        finish(); // 현재 Activity 종료
                                    } else {
                                        // 서버 상태가 정상적이지 않으면 사용자에게 알림
                                        showErrorSnackbar(findViewById(R.id.layout));
                                    }
                                });
                            }
                        })
                        .setNegativeButton(R.string.cancel, null) // 취소 버튼을 누르면 팝업만 닫힘
                        .show();
            }
        });
    }

    // OkHttp를 사용해 서버에 사용자 삭제 요청을 보내는 메서드
    private void deleteUserFromServer(String userUUID) {
        OkHttpClient client = MainApi.newClient();

        // 요청 생성 (DELETE 요청)
        Request request = new Request.Builder()
                .url(USERS_URL + userUUID)
                .delete()
                .build();

        // 비동기 요청 실행
        client.newCall(request).enqueue(new Callback() {
            @Override
            public void onFailure(Call call, IOException e) {
                // 서버 요청 실패 시 처리
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        showErrorSnackbar(findViewById(R.id.layout));
                    }
                });
            }

            @Override
            public void onResponse(Call call, Response response) throws IOException {
                // 서버 요청 성공 시 처리. 404는 서버에 이미 없는 사용자라 지운 것과 같다 (#123)
                if (response.isSuccessful() || response.code() == 404) {
                    // 응답 성공
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            Snackbar.make(findViewById(R.id.layout), "사용자 정보가 성공적으로 삭제되었습니다.", Snackbar.LENGTH_SHORT).setAction("확인",new View.OnClickListener() { @Override public void onClick(View v) {}}).show();
                        }
                    });
                } else {
                    // 응답 실패
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            showErrorSnackbar(findViewById(R.id.layout));
                        }
                    });
                }
            }
        });
    }

    private void checkServerStatus(Runnable onSuccess) {
        OkHttpClient client = MainApi.newClientBuilder()
                .connectTimeout(5, TimeUnit.SECONDS)
                .writeTimeout(5, TimeUnit.SECONDS)
                .readTimeout(5, TimeUnit.SECONDS)
                .build();

        Request request = new Request.Builder()
                .url(ONLINE_CHECK_URL)
                .get()
                .build();

        client.newCall(request).enqueue(new Callback() {
            @Override
            public void onFailure(Call call, IOException e) {
                e.printStackTrace();
                runOnUiThread(() -> showErrorSnackbar(findViewById(R.id.layout)));
            }

            @Override
            public void onResponse(Call call, Response response) throws IOException {
                if (response.isSuccessful()) {
                    try (ResponseBody responseBody = response.body()) {
                        String responseBodyString = responseBody.string();
                        JSONObject jsonResponse = new JSONObject(responseBodyString);
                        String status = jsonResponse.getString("status");
                        Boolean modelServer = jsonResponse.getBoolean("model_server");

                        runOnUiThread(() -> {
                            if ("online".equals(status)) {
                                isMainServerOnline = true;
                                isModelServerOnline = modelServer;
                            } else {
                                isMainServerOnline = false;
                            }

                            // 서버 상태 확인 후 성공 시 콜백 실행
                            if (isMainServerOnline && isModelServerOnline) {
                                onSuccess.run();
                            } else {
                                showErrorSnackbar(findViewById(R.id.layout));
                            }
                        });
                    } catch (Exception e) {
                        e.printStackTrace();
                        runOnUiThread(() -> showErrorSnackbar(findViewById(R.id.layout)));
                    }
                } else {
                    runOnUiThread(() -> showErrorSnackbar(findViewById(R.id.layout)));
                }
                response.close();
            }
        });
    }

    // 스낵바 표시 함수
    public static void showErrorSnackbar(View view) {
        Snackbar.make(view, "서버 통신이 원활하지 않습니다.\n문제가 지속되면 관리자에게 문의바랍니다.", Snackbar.LENGTH_SHORT).setAction("확인",new View.OnClickListener() { @Override public void onClick(View v) {}}).show();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        handler.removeCallbacks(updateTimeRunnable); // 액티비티가 파괴되면 핸들러의 콜백 제거
    }
}
