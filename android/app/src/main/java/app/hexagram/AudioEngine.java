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
        engine.onFrames((uid,mode,device,frames) -> {
            if(mode!=StreamMode.PLAYBACK || device!=StreamDevice.CAMERA)return;
            for(io.github.pytgcalls.models.Frame f:frames) {
                io.github.pytgcalls.models.FrameData info=f.frame_data;
                callback.callAttr("frame",uid,f.ssrc,info.width,info.height,info.rotation.name(),f.data);
            }
        });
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

    private void begin() {
        if (app.checkSelfPermission("android.permission.RECORD_AUDIO") != PackageManager.PERMISSION_GRANTED)
            throw new SecurityException("Microphone permission required");
        previousMode = audio.getMode();
        audio.setMode(AudioManager.MODE_IN_COMMUNICATION);
        changed = true;
    }
    public void camera(long uid,boolean enabled){
        MediaDevices devices=NTgCalls.getMediaDevices();
        if(enabled && (devices.camera.isEmpty() || app.checkSelfPermission("android.permission.CAMERA")!=PackageManager.PERMISSION_GRANTED))
            throw new SecurityException("Camera unavailable");
        VideoDescription cam=enabled?new VideoDescription(MediaSource.DEVICE,640,480,24,devices.camera.get(0).metadata,false):null;
        engine.setStreamSources(uid,StreamMode.CAPTURE,new MediaDescription(device(devices.microphone),null,cam,null));
    }
    private void setup(long uid,boolean video){
        camera(uid,video);
        MediaDevices devices=NTgCalls.getMediaDevices();
        VideoDescription remote=video?new VideoDescription(MediaSource.EXTERNAL,320,240,12,"",false):null;
        engine.setStreamSources(uid,StreamMode.PLAYBACK,new MediaDescription(null,device(devices.speaker),remote,null));
    }
    public String createGroup(long uid,boolean video){
        begin();
        String params=engine.createCall(uid);
        setup(uid,video);
        return params;
    }
    public void groupConnect(long uid,String params){engine.connect(uid,params,false);}
    public void mappings(long uid,String json)throws Exception{
        JSONArray data=new JSONArray(json);
        List<io.github.pytgcalls.models.SsrcMapping> rows=new ArrayList<>();
        for(int i=0;i<data.length();i++){
            JSONArray pair=data.getJSONArray(i);
            rows.add(new io.github.pytgcalls.models.SsrcMapping(pair.getLong(0),pair.getInt(1)));
        }
        engine.updateAudioSsrcMappings(uid,rows);
    }
    public void subscribe(long uid,long user,String endpoint,String json)throws Exception{
        JSONArray rows=new JSONArray(json);
        List<io.github.pytgcalls.models.SsrcGroup> groups=new ArrayList<>();
        for(int i=0;i<rows.length();i++){
            JSONArray row=rows.getJSONArray(i),ssrc=row.getJSONArray(1);
            List<Integer> sources=new ArrayList<>();
            for(int j=0;j<ssrc.length();j++)sources.add(ssrc.getInt(j));
            groups.add(new io.github.pytgcalls.models.SsrcGroup(row.getString(0),sources));
        }
        engine.addIncomingVideo(uid,user,endpoint,groups);
    }
    public void removeVideo(long uid,String endpoint){engine.removeIncomingVideo(uid,endpoint);}
    public byte[] prepare(long uid, int g, byte[] p, byte[] rand, byte[] hash,boolean video) {
        begin();
        engine.createP2pCall(uid);
        setup(uid,video);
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
