package app.hexagram;

import android.content.Context;
import android.content.pm.PackageManager;
import android.media.MediaRecorder;
import android.os.Build;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;

/** Local microphone recording only during an explicit foreground recording. */
public final class VoiceRecorder {
    private MediaRecorder recorder;
    private File draft;

    public synchronized void start(Context context) throws IOException {
        cancel();
        if (context.checkSelfPermission("android.permission.RECORD_AUDIO") != PackageManager.PERMISSION_GRANTED)
            throw new SecurityException("Microphone not granted");
        boolean opus = Build.VERSION.SDK_INT >= 29;
        draft = new File(context.getCacheDir(), "voice-draft");
        MediaRecorder r = recorder = new MediaRecorder();
        try {
            r.setAudioSource(MediaRecorder.AudioSource.MIC);
            r.setOutputFormat(opus ? MediaRecorder.OutputFormat.OGG : MediaRecorder.OutputFormat.MPEG_4);
            r.setAudioEncoder(opus ? MediaRecorder.AudioEncoder.OPUS : MediaRecorder.AudioEncoder.AAC);
            r.setAudioChannels(1);
            r.setAudioSamplingRate(48000);
            r.setAudioEncodingBitRate(48000);
            r.setMaxDuration(95000);
            r.setOutputFile(draft.getAbsolutePath());
            r.prepare();
            r.start();
        } catch (IOException | RuntimeException err) {
            cancel();
            throw err;
        }
    }

    public synchronized byte[] finish() throws IOException {
        if (recorder==null)throw new IOException("No recording");
        try {
            recorder.stop();
            return Files.readAllBytes(draft.toPath());
        } finally {
            cancel();
        }
    }

    public synchronized void cancel() {
        if (recorder!=null)recorder.release();
        recorder=null;
        if (draft!=null)draft.delete();
        draft=null;
    }
}
