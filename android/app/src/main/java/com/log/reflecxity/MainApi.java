package com.log.reflecxity;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;

import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import okhttp3.ResponseBody;

// Main 서버로 보내는 요청을 만든다
// - 앱 전용 문구(X-App-Key, #103): 앱을 풀면 보이는 값이라 자물쇠가 아니라, 주소를 찔러 보는 봇을 막는 용도
// - 출입증(Authorization: Bearer, #119): 로그인한 사용자만 내 녹음·목소리를 쓰게 한다.
//   401이 오면 교환권(refresh token)으로 새 출입증을 받고 원래 요청을 한 번 더 보낸다. 교환권도 안 되면 다시 로그인 화면으로
public final class MainApi {
    private static final String PREFERENCES = "AppPreferences";
    private static final String KEY_ACCESS_TOKEN = "accessToken";
    private static final String KEY_REFRESH_TOKEN = "refreshToken";
    private static final MediaType JSON = MediaType.get("application/json; charset=utf-8");

    private static Context appContext;

    private MainApi() { }

    // ReflecxityApplication에서 한 번 부른다. 출입증을 SharedPreferences에서 읽고 쓰기 위해 앱 Context를 둔다
    public static void init(Context context) {
        appContext = context.getApplicationContext();
    }

    public static OkHttpClient.Builder newClientBuilder() {
        return new OkHttpClient.Builder()
                .addInterceptor(chain -> {
                    Request.Builder request = chain.request().newBuilder();
                    addAppKey(request);
                    String accessToken = preferences().getString(KEY_ACCESS_TOKEN, null);
                    if (accessToken != null) {
                        request.header("Authorization", "Bearer " + accessToken);
                    }
                    return chain.proceed(request.build());
                })
                .authenticator((route, response) -> retryWithNewAccessToken(response));
    }

    public static OkHttpClient newClient() {
        return newClientBuilder().build();
    }

    // POST /auth/google, /auth/refresh 응답(uuid, access_token, refresh_token)을 저장한다
    public static void saveLogin(JSONObject loginResponse) throws JSONException {
        preferences().edit()
                .putString("UUID", loginResponse.getString("uuid"))
                .putBoolean("isUserCreated", true)
                .putString(KEY_ACCESS_TOKEN, loginResponse.getString("access_token"))
                .putString(KEY_REFRESH_TOKEN, loginResponse.getString("refresh_token"))
                .apply();
    }

    // 이 기기에서 로그인 정보를 지운다 (서버의 녹음·모델은 그대로)
    public static void clearLogin() {
        preferences().edit()
                .remove("UUID")
                .remove("isUserCreated")
                .remove("isFilesUploaded")
                .remove("isModelRequest")
                .remove("isModelCreated")
                .remove(KEY_ACCESS_TOKEN)
                .remove(KEY_REFRESH_TOKEN)
                .apply();
    }

    private static void addAppKey(Request.Builder request) {
        if (!BuildConfig.APP_KEY.isEmpty()) {
            request.header("X-App-Key", BuildConfig.APP_KEY);
        }
    }

    // OkHttp가 401을 받으면 부른다. 새 출입증을 붙인 요청을 돌려주면 다시 보내고, null이면 401을 그대로 넘긴다
    // synchronized: 출입증이 만료된 순간 요청 여러 개가 동시에 401을 받아도 교환권은 한 번만 쓴다 (교환권은 한 번만 쓸 수 있다)
    private static synchronized Request retryWithNewAccessToken(Response unauthorized) throws IOException {
        if (unauthorized.priorResponse() != null) {
            return null; // 새 출입증으로 다시 보낸 요청도 401이면 더 시도하지 않는다
        }
        String sentAccessToken = bearerToken(unauthorized.request());
        String savedAccessToken = preferences().getString(KEY_ACCESS_TOKEN, null);
        if (savedAccessToken != null && !savedAccessToken.equals(sentAccessToken)) {
            // 기다리는 동안 다른 요청이 이미 새 출입증을 받아 왔다
            return withAccessToken(unauthorized.request(), savedAccessToken);
        }

        String refreshToken = preferences().getString(KEY_REFRESH_TOKEN, null);
        if (refreshToken == null) {
            return null;
        }
        String newAccessToken = refreshAccessToken(refreshToken);
        if (newAccessToken == null) {
            clearLogin();
            openWelcome();
            return null;
        }
        return withAccessToken(unauthorized.request(), newAccessToken);
    }

    // POST /auth/refresh. 성공하면 새 출입증·교환권을 저장하고 새 출입증을, 교환권이 안 되면 null
    private static String refreshAccessToken(String refreshToken) throws IOException {
        JSONObject body = new JSONObject();
        try {
            body.put("refresh_token", refreshToken);
        } catch (JSONException e) {
            throw new IOException("교환권 요청 만들기 실패", e);
        }
        Request.Builder request = new Request.Builder()
                .url(BuildConfig.MAIN_API_URL + "/auth/refresh")
                .post(RequestBody.create(body.toString(), JSON));
        addAppKey(request);

        // 출입증·재시도 없는 기본 클라이언트로 보낸다 (여기서 다시 401 처리가 돌지 않게)
        try (Response response = new OkHttpClient().newCall(request.build()).execute()) {
            if (response.code() == 401) {
                return null;
            }
            ResponseBody responseBody = response.body();
            if (!response.isSuccessful() || responseBody == null) {
                throw new IOException("출입증 다시 받기 실패: " + response.code());
            }
            JSONObject loginResponse = new JSONObject(responseBody.string());
            saveLogin(loginResponse);
            return loginResponse.getString("access_token");
        } catch (JSONException e) {
            throw new IOException("출입증 응답 읽기 실패", e);
        }
    }

    private static Request withAccessToken(Request request, String accessToken) {
        return request.newBuilder().header("Authorization", "Bearer " + accessToken).build();
    }

    private static String bearerToken(Request request) {
        String authorization = request.header("Authorization");
        return authorization == null ? null : authorization.replaceFirst("^Bearer ", "");
    }

    private static void openWelcome() {
        Intent intent = new Intent(appContext, WelcomeActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        appContext.startActivity(intent);
    }

    private static SharedPreferences preferences() {
        return appContext.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE);
    }
}
