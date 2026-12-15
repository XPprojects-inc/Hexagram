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
    private ValueCallback<Uri[]> picker;

    public static final class Host {
        private final Context app;
        private final AtomicFile file;
        Host(Context app) {
            this.app=app;
            file = new AtomicFile(new File(app.getNoBackupFilesDir(), "accounts.hgv"));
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
        if (code==3 && view!=null)
            view.evaluateJavascript("window.micResult?.("+(result.length>0&&result[0]==PackageManager.PERMISSION_GRANTED)+")",null);
    }
    @Override public void onCreate(Bundle bundle) {
        super.onCreate(bundle);
        view = new WebView(this);
        view.setBackgroundColor(Color.rgb(27,24,25));
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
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
            @Override public boolean onShowFileChooser(WebView w, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (picker!=null) picker.onReceiveValue(null);
                picker=cb;
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);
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
        if (requestCode==1 && picker!=null) {
            Uri uri = code==RESULT_OK && data!=null ? data.getData() : null;
            picker.onReceiveValue(uri!=null && "content".equals(uri.getScheme()) ? new Uri[]{uri} : null);
            picker=null;
        }
    }
    @Override protected void onResume(){ super.onResume(); visible=true; }
    @Override protected void onPause(){ visible=false; super.onPause(); }
    @Override protected void onDestroy(){
        if(view!=null) { view.destroy(); view=null; }
        super.onDestroy();
    }
}
