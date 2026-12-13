package com.log.reflecxity;

import android.media.MediaMetadataRetriever;

import java.util.Collection;

// 학습 시간 계산을 한곳에 모은다 (#82, #93). 녹음 화면(예상 시간)과 학습 중 화면(남은 시간)이 같이 쓴다
public final class TrainingTime {
    private TrainingTime() { }

    // 예상 학습 시간(초): 학습 = 녹음에서 참고 토막 고르기 (#139). 녹음 1분 → 28초, 5.7분 → 31초 측정 (Windows RTX 3060, #140)
    // 모델 불러오기가 대부분이라 녹음이 길어도 조금만 늘어난다. 학습 워커가 다른 사람 학습 중이면 더 걸린다
    public static long estimateSeconds(long recordingMs) {
        return Math.round(26 + recordingMs / 60_000.0);
    }

    // 녹음 파일들의 길이 합 (밀리초). 읽지 못한 파일은 건너뛴다
    public static long totalDurationMs(Collection<String> filePaths) {
        long total = 0;
        MediaMetadataRetriever retriever = new MediaMetadataRetriever();
        try {
            for (String path : filePaths) {
                try {
                    retriever.setDataSource(path);
                    String duration = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION);
                    total += Long.parseLong(duration);
                } catch (Exception e) {
                    e.printStackTrace();
                }
            }
        } finally {
            try {
                retriever.release();
            } catch (Exception e) {
                e.printStackTrace();
            }
        }
        return total;
    }
}
