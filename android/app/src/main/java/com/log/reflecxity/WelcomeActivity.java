package com.log.reflecxity;

import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.os.Handler;
import android.util.Log;
import android.view.View;

import androidx.annotation.NonNull;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.content.ContextCompat;
import androidx.credentials.Credential;
import androidx.credentials.CredentialManager;
import androidx.credentials.CredentialManagerCallback;
import androidx.credentials.CustomCredential;
import androidx.credentials.GetCredentialRequest;
import androidx.credentials.GetCredentialResponse;
import androidx.credentials.exceptions.GetCredentialCancellationException;
import androidx.credentials.exceptions.GetCredentialException;
import androidx.credentials.exceptions.NoCredentialException;

import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption;
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential;
import com.google.android.material.snackbar.Snackbar;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;

import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.MediaType;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import okhttp3.ResponseBody;

// 시작 화면: 구글 계정으로 로그인한다 (#119)
// 구글이 준 ID 토큰을 Main(POST /auth/google)에 보내면 UUID와 출입증을 받는다. 같은 구글 계정이면 앱을 다시 깔아도 같은 UUID
public class WelcomeActivity extends AppCompatActivity {

    private static final MediaType JSON = MediaType.get("application/json; charset=utf-8");

    private View googleLoginButton;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_welcome);

        googleLoginButton = findViewById(R.id.googleLogin);
        googleLoginButton.setOnClickListener(v -> signInWithGoogle());
    }

    private void signInWithGoogle() {
        googleLoginButton.setEnabled(false);
        GetSignInWithGoogleOption googleOption = new GetSignInWithGoogleOption.Builder(BuildConfig.GOOGLE_WEB_CLIENT_ID).build();
        GetCredentialRequest request = new GetCredentialRequest.Builder().addCredentialOption(googleOption).build();

        CredentialManager.create(this).getCredentialAsync(this, request, new CancellationSignal(), ContextCompat.getMainExecutor(this),
                new CredentialManagerCallback<GetCredentialResponse, GetCredentialException>() {
                    @Override
                    public void onResult(GetCredentialResponse result) {
                        Credential credential = result.getCredential();
                        if (credential instanceof CustomCredential
                                && GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL.equals(credential.getType())) {
                            loginToMainServer(GoogleIdTokenCredential.createFrom(credential.getData()).getIdToken());
                        } else {
                            Log.e("WelcomeActivity", "구글 로그인 결과가 ID 토큰이 아님: " + credential.getType());
                            showLoginError(R.string.welcome_login_failed);
                        }
                    }

                    @Override
                    public void onError(@NonNull GetCredentialException e) {
                        if (e instanceof GetCredentialCancellationException) {
                            googleLoginButton.setEnabled(true); // 사용자가 창을 닫았다
                            return;
                        }
                        Log.e("WelcomeActivity", "구글 로그인 실패", e);
                        showLoginError(e instanceof NoCredentialException ? R.string.welcome_no_account : R.string.welcome_login_failed);
                    }
                });
    }

    // POST /auth/google → UUID·출입증 저장 → 이미 학습한 사용자면 메인, 아니면 약관부터
    private void loginToMainServer(String googleIdToken) {
        MainApi.clearLogin(); // 이전 로그인의 출입증이 남아 있으면 401 처리(교환권 사용)가 끼어든다
        JSONObject body = new JSONObject();
        try {
            body.put("id_token", googleIdToken);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        Request request = new Request.Builder()
                .url(BuildConfig.MAIN_API_URL + "/auth/google")
                .post(RequestBody.create(body.toString(), JSON))
                .build();

        MainApi.newClient().newCall(request).enqueue(new Callback() {
            @Override
            public void onFailure(@NonNull Call call, @NonNull IOException e) {
                Log.e("WelcomeActivity", "Main 로그인 요청 실패", e);
                runOnUiThread(() -> showLoginError(R.string.welcome_login_failed));
            }

            @Override
            public void onResponse(@NonNull Call call, @NonNull Response response) {
                try (ResponseBody responseBody = response.body()) {
                    if (!response.isSuccessful() || responseBody == null) {
                        Log.e("WelcomeActivity", "Main 로그인 거절: " + response.code());
                        runOnUiThread(() -> showLoginError(R.string.welcome_login_failed));
                        return;
                    }
                    JSONObject loginResponse = new JSONObject(responseBody.string());
                    MainApi.saveLogin(loginResponse);
                    openNextScreen(loginResponse.getString("uuid"));
                } catch (IOException | JSONException e) {
                    Log.e("WelcomeActivity", "Main 로그인 응답 읽기 실패", e);
                    runOnUiThread(() -> showLoginError(R.string.welcome_login_failed));
                }
            }
        });
    }

    // 같은 구글 계정으로 다시 깐 사용자는 서버에 학습이 끝난 모델이 있다 → 녹음·학습을 건너뛰고 메인으로
    private void openNextScreen(String userUuid) {
        Request request = new Request.Builder().url(BuildConfig.MAIN_API_URL + "/users/" + userUuid + "/training").build();
        MainApi.newClient().newCall(request).enqueue(new Callback() {
            @Override
            public void onFailure(@NonNull Call call, @NonNull IOException e) {
                runOnUiThread(() -> openTerms());
            }

            @Override
            public void onResponse(@NonNull Call call, @NonNull Response response) {
                boolean isTrained = false;
                try (ResponseBody responseBody = response.body()) {
                    if (response.isSuccessful() && responseBody != null) {
                        isTrained = "success".equals(new JSONObject(responseBody.string()).getString("status"));
                    }
                } catch (IOException | JSONException e) {
                    Log.e("WelcomeActivity", "학습 상태 읽기 실패", e);
                }
                boolean openMain = isTrained;
                runOnUiThread(() -> {
                    if (openMain) {
                        openMain();
                    } else {
                        openTerms();
                    }
                });
            }
        });
    }

    private void openMain() {
        SharedPreferences.Editor editor = getSharedPreferences("AppPreferences", MODE_PRIVATE).edit();
        editor.putBoolean("isFirstRun", false);
        editor.putBoolean("isTermConfirm", true);
        editor.putBoolean("isFilesUploaded", true);
        editor.putBoolean("isModelRequest", true);
        editor.putBoolean("isModelCreated", true);
        editor.apply();

        Intent intent = new Intent(this, MainActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        startActivity(intent);
    }

    private void openTerms() {
        startActivity(new Intent(this, TermsActivity.class));
        googleLoginButton.setEnabled(true);
    }

    private void showLoginError(int messageId) {
        googleLoginButton.setEnabled(true);
        Snackbar.make(findViewById(R.id.full), messageId, Snackbar.LENGTH_LONG).show();
    }

    private boolean backPressedOnce = false;
    @Override
    public void onBackPressed() {
        if (backPressedOnce) {
            super.onBackPressed();
            finishAffinity();
        } else {
            this.backPressedOnce = true;
            Snackbar.make(findViewById(R.id.full), "뒤로 가기 버튼을 한 번 더 누르면 앱이 종료됩니다.", Snackbar.LENGTH_SHORT).show();
            new Handler().postDelayed(() -> backPressedOnce = false, 2000);
        }
    }

}
