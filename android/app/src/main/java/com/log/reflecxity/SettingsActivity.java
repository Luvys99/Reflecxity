package com.log.reflecxity;

import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.util.Base64;
import android.view.View;
import android.widget.TextView;

import androidx.appcompat.app.AppCompatActivity;
import androidx.appcompat.widget.Toolbar;

import com.google.android.material.dialog.MaterialAlertDialogBuilder;
import com.google.android.material.snackbar.Snackbar;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;

// 설정 (#87): 다시 학습, 이 기기에서 로그아웃, 약관
public class SettingsActivity extends AppCompatActivity {
    public View buttonRetrain;
    public View deviceErase;
    private SharedPreferences sharedPreferences;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_settings);

        Toolbar toolbar = findViewById(R.id.settings_toolbar);
        toolbar.setNavigationOnClickListener(v -> finish());

        buttonRetrain = findViewById(R.id.button_retrain);
        deviceErase = findViewById(R.id.device_erase);

        ((TextView) findViewById(R.id.txt_version)).setText(getString(R.string.settings_version, BuildConfig.VERSION_NAME));
        findViewById(R.id.button_terms).setOnClickListener(v -> showTerms());

        buttonRetrain.setOnClickListener(v -> {
            Intent intent = new Intent(SettingsActivity.this, RetrainActivity.class);
            startActivity(intent);
        });

        sharedPreferences = getSharedPreferences("AppPreferences", MODE_PRIVATE);
        String uuid = sharedPreferences.getString("UUID", null);

        deviceErase.setOnClickListener(v -> {
            if (uuid == null) {
                Snackbar.make(findViewById(R.id.layout), R.string.settings_no_user, Snackbar.LENGTH_SHORT).setAction(R.string.ok, view -> {}).show();
                return;
            }

            // 로그아웃할지 묻고, 이 기기의 로그인 정보만 지운 뒤 시작 화면으로 (서버 데이터는 남는다)
            new MaterialAlertDialogBuilder(SettingsActivity.this)
                    .setTitle(R.string.settings_erase_title)
                    .setMessage(R.string.settings_erase_message)
                    .setPositiveButton(R.string.record_delete, (dialog, which) -> {
                        MainApi.clearLogin(); // 출입증·교환권도 지운다 = 이 기기에서 로그아웃 (#119)

                        Intent welcomeIntent = new Intent(SettingsActivity.this, WelcomeActivity.class);
                        startActivity(welcomeIntent);
                        finish();
                    })
                    .setNegativeButton(R.string.cancel, null)
                    .show();
        });

    }

    private void showTerms() {
        StringBuilder terms = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(getAssets().open("terms.txt")))) {
            String line;
            while ((line = reader.readLine()) != null) {
                terms.append(line).append('\n');
            }
        } catch (IOException e) {
            e.printStackTrace();
        }
        new MaterialAlertDialogBuilder(this)
                .setTitle(R.string.terms_full)
                .setMessage(terms.toString())
                .setPositiveButton(R.string.close, null)
                .show();
    }

    private String encryptUUID(String uuid) {
        // 단순한 Base64 인코딩을 예로 사용 (암호화 알고리즘 변경 가능)
        return Base64.encodeToString(uuid.getBytes(), Base64.DEFAULT);
    }
}
