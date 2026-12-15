package app.hexagram;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.*;
import android.security.keystore.*;
import android.util.AtomicFile;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.concurrent.*;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private static final String ORIGIN = "https://hexagram.invalid/";
    private static final ExecutorService workers = Executors.newFixedThreadPool(4);
    private static volatile PyObject runtime;
    private static volatile boolean visible;
    private WebView view;
    private static final VoiceRecorder recorder = new VoiceRecorder();
    private static java.lang.ref.WeakReference<MainActivity> foreground=new java.lang.ref.WeakReference<>(null);
    private volatile byte[] pendingSave;
    private ValueCallback<Uri[]> picker;

    public static final class Host {
        private final Context app;
        private final AtomicFile file;
        Host(Context app) {
            this.app=app;
            file = new AtomicFile(new File(app.getNoBackupFilesDir(), "accounts.hgv"));
        }
        public boolean saveDownload(String name,byte[] bytes){
            MainActivity activity=foreground.get();
            if(activity==null || !visible || activity.pendingSave!=null)return false;
            activity.pendingSave=bytes;
            activity.runOnUiThread(() -> {
                Intent intent=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/octet-stream")
                    .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,name);
                try{activity.startActivityForResult(intent,4);}
                catch(ActivityNotFoundException error){activity.pendingSave=null;}
            });
            return true;
        }
        public void recordStart() throws IOException {
            if(!visible)throw new IOException();
            recorder.start(app);
        }
        public void recordCancel(){recorder.cancel();}
        public byte[] recordStop() throws IOException {return recorder.finish();}
        public String provisioning(){
            if (BuildConfig.BUNDLED_LOGIN) return "bundled";
            try (InputStream stream = app.getAssets().open("telegram.hga")) { return "android"; }
            catch(IOException absent){ return ""; }
        }
        private static native byte[] appConfig();
        public String credentials(String pin) throws Exception {
            if (BuildConfig.BUNDLED_LOGIN) {
                try {
                    System.loadLibrary("hexagram_config");
                    byte[] record = appConfig();
                    try {
                        return android.util.Base64.encodeToString(record, android.util.Base64.NO_WRAP);
                    } finally {
                        java.util.Arrays.fill(record, (byte)0);
                    }
                } catch (UnsatisfiedLinkError error) {
                    throw new IOException("Application configuration unavailable", error);
                }
            }
            if(!pin.matches("[0-9]{16}"))return "";
            try (DataInputStream stream = new DataInputStream(app.getAssets().open("telegram.hga"))) {
                byte[] salt = new byte[16], iv = new byte[12];
                stream.readFully(salt);
                stream.readFully(iv);
                byte[] sealed=new byte[stream.available()];
                stream.readFully(sealed);
                javax.crypto.spec.PBEKeySpec spec = new javax.crypto.spec.PBEKeySpec(pin.toCharArray(),salt,300000,256);
                byte[] raw = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
                Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
                cipher.init(Cipher.DECRYPT_MODE,new javax.crypto.spec.SecretKeySpec(raw,"AES"),new GCMParameterSpec(128,iv));
                return new String(cipher.doFinal(sealed),StandardCharsets.UTF_8);
            }
        }
        public String platform() { return "Android"; }
        public AudioEngine audio(PyObject callback) { return new AudioEngine(app,callback); }
        private SecretKey key() throws Exception {
            KeyStore store = KeyStore.getInstance("AndroidKeyStore");
            store.load(null);
            if (store.containsAlias("hexagram1")) return (SecretKey) store.getKey("hexagram1", null);
            KeyGenerator gen = KeyGenerator.getInstance("AES","AndroidKeyStore");
            gen.init(new KeyGenParameterSpec.Builder("hexagram1",
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build());
            return gen.generateKey();
        }
        public String read() throws Exception {
            if (!file.getBaseFile().exists()) return "";
            byte[] data = file.readFully();
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, data, 0, 12));
            return new String(cipher.doFinal(data,12,data.length-12), StandardCharsets.UTF_8);
        }
        public void save(String value) throws Exception {
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE,key());
            byte[] sealed = cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
            FileOutputStream stream = file.startWrite();
            try {
                stream.write(cipher.getIV());
                stream.write(sealed);
                file.finishWrite(stream);
            } catch (Exception ex) {
                file.failWrite(stream);
                throw ex;
            }
        }
        public void openMini(String url, String domain){
            MainActivity a = foreground.get();
            if (a==null || !visible) throw new IllegalStateException();
            a.runOnUiThread(() -> a.startActivity(new Intent(a,MiniActivity.class).putExtra("page",url)));
        }
        public boolean miniVisible(){ return MiniActivity.open(); }
        public void closeMini(){ MiniActivity.closeCurrent(); }
        public void link(String url) {
            app.startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        }
        public void notify(String title, String body) {
            if (visible) return;
            NotificationManager nm = app.getSystemService(NotificationManager.class);
            if (!nm.areNotificationsEnabled()) return;
            nm.createNotificationChannel(new NotificationChannel("messages","Сообщения",NotificationManager.IMPORTANCE_DEFAULT));
            PendingIntent open = PendingIntent.getActivity(app,0,new Intent(app,MainActivity.class),PendingIntent.FLAG_IMMUTABLE);
            nm.notify(title.hashCode(),new Notification.Builder(app,"messages")
                    .setSmallIcon(R.drawable.mark).setContentTitle(title).setContentText(body)
                    .setVisibility(Notification.VISIBILITY_PRIVATE).setContentIntent(open).setAutoCancel(true).build());
        }
    }

    private synchronized static PyObject service(Context app) {
        if (runtime == null) {
            if (!Python.isStarted()) Python.start(new AndroidPlatform(app));
            runtime = Python.getInstance().getModule("runtime").callAttr("Runtime",new Host(app));
        }
        return runtime;
    }

    private final class Bridge {
        @JavascriptInterface public void post(int id, String json) {
            workers.execute(() -> {
                String response;
                try { response = service(getApplicationContext()).callAttr("request",json).toString(); }
                catch (Throwable ex) {
                    android.util.Log.e("Hexagram","Runtime failure "+ex.getClass().getName());
                    response = "{\"error\":\"Не удалось запустить ядро Hexagram.\"}";
                }
                String js = "window.receive("+id+","+JSONObject.quote(response)+")";
                runOnUiThread(() -> { if(view!=null) view.evaluateJavascript(js,null); });
            });
        }
        @JavascriptInterface public boolean screenshots(){
            return getSharedPreferences("privacy",MODE_PRIVATE).getBoolean("screenshots",true);
        }
        @JavascriptInterface public void allowScreenshots(boolean allowed){
            getSharedPreferences("privacy",MODE_PRIVATE).edit().putBoolean("screenshots",allowed).apply();
            runOnUiThread(() -> applyCapturePolicy(allowed));
        }
        @JavascriptInterface public boolean camera() {
            if (checkSelfPermission("android.permission.CAMERA")==PackageManager.PERMISSION_GRANTED) return true;
            runOnUiThread(() -> requestPermissions(new String[]{"android.permission.CAMERA"},5));
            return false;
        }
        @JavascriptInterface public boolean microphone() {
            if (checkSelfPermission("android.permission.RECORD_AUDIO")==PackageManager.PERMISSION_GRANTED) return true;
            runOnUiThread(() -> requestPermissions(new String[]{"android.permission.RECORD_AUDIO"},3));
            return false;
        }
        @JavascriptInterface public void notifications() {
            if (Build.VERSION.SDK_INT>=33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED)
                runOnUiThread(() -> requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},2));
        }
    }

    @Override public void onRequestPermissionsResult(int code,String[] permissions,int[] result) {
        super.onRequestPermissionsResult(code,permissions,result);
        if (code==5 && view!=null)
            view.evaluateJavascript("window.camResult?.("+(result.length>0&&result[0]==PackageManager.PERMISSION_GRANTED)+")",null);
        if (code==3 && view!=null)
            view.evaluateJavascript("window.micResult?.("+(result.length>0&&result[0]==PackageManager.PERMISSION_GRANTED)+")",null);
    }
    private void applyCapturePolicy(boolean allowed){
        if(allowed)getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SECURE);
        else getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    }
    @Override public void onCreate(Bundle bundle) {
        super.onCreate(bundle);
        new File(getCacheDir(),"voice-draft").delete();
        view = new WebView(this);
        view.setBackgroundColor(Color.rgb(27,24,25));
        applyCapturePolicy(new Bridge().screenshots());
        FrameLayout root = new FrameLayout(this);
        root.addView(view);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets edges = insets.getInsets(WindowInsets.Type.systemBars() |
                    WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(edges.left,edges.top,edges.right,edges.bottom);
            }
            return insets;
        });
        root.setBackgroundColor(Color.rgb(27,24,25));
        setContentView(root);
        WebSettings settings = view.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setJavaScriptEnabled(true);
        settings.setBlockNetworkLoads(true);
        settings.setSaveFormData(false);
        view.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest r){ return true; }
        });
        view.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest p) {
                if (!"https://hexagram.invalid".equals(p.getOrigin().toString().replaceAll("/$",""))) {p.deny();return;}
                for(String kind:p.getResources()) {
                    String perm=kind.equals(PermissionRequest.RESOURCE_VIDEO_CAPTURE)?"android.permission.CAMERA":
                        kind.equals(PermissionRequest.RESOURCE_AUDIO_CAPTURE)?"android.permission.RECORD_AUDIO":null;
                    if(perm==null || checkSelfPermission(perm)!=PackageManager.PERMISSION_GRANTED){p.deny();return;}
                }
                p.grant(p.getResources());
            }
            @Override public boolean onShowFileChooser(WebView w, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (picker!=null) picker.onReceiveValue(null);
                picker=cb;
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);
                i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                startActivityForResult(i,1);
                return true;
            }
        });
        view.addJavascriptInterface(new Bridge(),"HexNative");
        try (InputStream input = getAssets().open("index.html")) {
            ByteArrayOutputStream data = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int len;
            while ((len=input.read(buf))!=-1) data.write(buf,0,len);
            String html = data.toString("UTF-8").replace(" 'unsafe-eval'", "");
            view.loadDataWithBaseURL(ORIGIN,html,"text/html","UTF-8",null);
        } catch (IOException e) { finish(); }
        if (Build.VERSION.SDK_INT>=33) getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0,this::back);
    }
    private void back() {
        view.evaluateJavascript("window.goBack && goBack()", r -> { if(!"true".equals(r)) moveTaskToBack(true); });
    }
    @Override public void onBackPressed(){ back(); }
    @Override protected void onActivityResult(int requestCode,int code,Intent data) {
        super.onActivityResult(requestCode,code,data);
        if(requestCode==4){
            byte[] content=pendingSave;
            pendingSave=null;
            Uri uri=code==RESULT_OK && data!=null ? data.getData():null;
            if(content!=null && uri!=null && "content".equals(uri.getScheme()))workers.execute(()->{
                try(OutputStream stream=getContentResolver().openOutputStream(uri,"wt")){
                    if(stream==null)throw new IOException();
                    stream.write(content);
                    runOnUiThread(()->Toast.makeText(this,"Файл сохранён",Toast.LENGTH_SHORT).show());
                }catch(Exception error){
                    runOnUiThread(()->Toast.makeText(this,"Не удалось сохранить файл",Toast.LENGTH_SHORT).show());
                }
            });
        }
        if (requestCode==1 && picker!=null) {
            Uri[] selection = null;
            if (code == RESULT_OK && data != null) {
                ClipData batch = data.getClipData();
                int count = batch == null ? 1 : batch.getItemCount();
                if (count > 10) {
                    android.widget.Toast.makeText(this, "Выберите до 10 вложений", android.widget.Toast.LENGTH_SHORT).show();
                } else if (count > 0) {
                    selection = new Uri[count];
                    for (int idx=0; idx<count; idx++) {
                        Uri uri = batch == null ? data.getData() : batch.getItemAt(idx).getUri();
                        if (uri == null || !"content".equals(uri.getScheme())) {
                            selection = null;
                            break;
                        }
                        selection[idx] = uri;
                    }
                }
            }
            picker.onReceiveValue(selection);
            picker=null;
        }
    }
    @Override protected void onResume(){ super.onResume(); foreground=new java.lang.ref.WeakReference<>(this);visible=true; }
    @Override protected void onPause(){ visible=false; recorder.cancel(); super.onPause(); }
    @Override protected void onDestroy(){
        if(view!=null) { view.destroy(); view=null; }
        super.onDestroy();
    }
}
