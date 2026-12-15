package app.hexagram;

import android.content.Context;
import android.content.pm.PackageManager;
import android.media.AudioManager;
import android.util.Base64;
import com.chaquo.python.PyObject;
import io.github.pytgcalls.NTgCalls;
import io.github.pytgcalls.media.*;
import io.github.pytgcalls.p2p.*;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

public final class AudioEngine {
    private final NTgCalls engine = new NTgCalls();
    private final AudioManager audio;
    private final Context app;
    private int previousMode;
    private boolean changed;

    AudioEngine(Context context, PyObject callback) {
        app = context;
        audio = app.getSystemService(AudioManager.class);
        engine.onConnectionChange((id, info) -> callback.callAttr("state", id, info.state.name()));
        engine.onSignalingData((id, data) -> callback.callAttr("signal", id, data));
    }

    public String protocol() throws Exception {
        Protocol p = NTgCalls.getProtocol();
        return new JSONObject().put("min_layer", p.min_layer).put("max_layer", p.max_layer)
                .put("library_versions", new JSONArray(p.library_versions))
                .put("udp_p2p",p.udp_p2p).put("udp_reflector",p.udp_reflector).toString();
    }

    private AudioDescription device(List<DeviceInfo> devices) {
        String metadata = devices.isEmpty() ? "" : devices.get(0).metadata;
        return new AudioDescription(MediaSource.DEVICE,48000,1,metadata,false);
    }

    public byte[] prepare(long uid, int g, byte[] p, byte[] rand, byte[] hash) {
        if (app.checkSelfPermission("android.permission.RECORD_AUDIO") != PackageManager.PERMISSION_GRANTED)
            throw new SecurityException("Microphone permission required");
        previousMode = audio.getMode();
        audio.setMode(AudioManager.MODE_IN_COMMUNICATION);
        changed = true;
        engine.createP2pCall(uid);
        MediaDevices devices = NTgCalls.getMediaDevices();
        engine.setStreamSources(uid, StreamMode.CAPTURE, new MediaDescription(device(devices.microphone),null,null,null));
        engine.setStreamSources(uid, StreamMode.PLAYBACK, new MediaDescription(null,device(devices.speaker),null,null));
        return engine.initExchange(uid,new DhConfig(g,p,rand),hash);
    }

    public AuthParams exchange(long uid, byte[] key, long fingerprint) {
        return engine.exchangeKeys(uid,key,fingerprint);
    }
    public void connect(long uid,String endpoints,String protocols,boolean p2p,String custom) throws Exception {
        List<RTCServer> servers = new ArrayList<>();
        JSONArray data = new JSONArray(endpoints);
        for (int i=0;i<data.length();i++) {
            JSONArray a=data.getJSONArray(i);
            servers.add(new RTCServer(a.getLong(0),a.getString(1),a.getString(2),a.getInt(3),
                a.isNull(4)?null:a.getString(4),a.isNull(5)?null:a.getString(5),
                a.getBoolean(6),a.getBoolean(7),a.getBoolean(8),
                a.isNull(9)?null:Base64.decode(a.getString(9),Base64.NO_WRAP)));
        }
        List<String> versions = new ArrayList<>();
        JSONArray list=new JSONArray(protocols);
        for(int i=0;i<list.length();i++) versions.add(list.getString(i));
        engine.connectP2p(uid,servers,versions,p2p,custom);
    }
    public void send_signaling_data(long uid,byte[] data){ engine.sendSignalingData(uid,data); }
    public void mute(long uid){ engine.mute(uid); }
    public void unmute(long uid){ engine.unmute(uid); }
    public void stop(long uid) {
        try { engine.stop(uid); }
        finally {
            if(changed) audio.setMode(previousMode);
            changed=false;
        }
    }
}
