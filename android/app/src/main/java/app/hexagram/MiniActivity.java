package app.hexagram;

import android.app.Activity;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import java.lang.ref.WeakReference;

/** No Telegram or file bridge is exposed in this browser. */
public final class MiniActivity extends Activity {
    private static volatile WeakReference<MiniActivity> current = new WeakReference<>(null);
    private WebView browser;
    static boolean open(){return current.get()!=null;}
    static void closeCurrent(){
        MiniActivity active=current.get();
        if(active!=null)active.runOnUiThread(active::finish);
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        String url=getIntent().getStringExtra("page");
        if(url==null || !"https".equals(Uri.parse(url).getScheme())){finish();return;}
        closeCurrent();
        current=new WeakReference<>(this);
        if(!getSharedPreferences("privacy",MODE_PRIVATE).getBoolean("screenshots",true))
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        LinearLayout page=new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(Color.rgb(35,31,32));
        page.setFitsSystemWindows(true);
        Button close=new Button(this);
        close.setAllCaps(false);
        close.setText("Закрыть  ·  "+Uri.parse(url).getHost());
        close.setOnClickListener(v -> finish());
        page.addView(close,-1,-2);
        browser=new WebView(this);
        page.addView(browser,new LinearLayout.LayoutParams(-1,0,1));
        setContentView(page);
        WebSettings s=browser.getSettings();
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setDomStorageEnabled(true);
        s.setJavaScriptEnabled(true);
        browser.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){
                return !"https".equals(r.getUrl().getScheme());
            }
            @Override public void onPageFinished(WebView w,String url){
                close.setText("Закрыть  ·  "+Uri.parse(url).getHost());
            }
        });
        browser.addJavascriptInterface(new MiniEvents(),"TelegramWebviewProxy");
        browser.loadUrl(url);
    }
    public class MiniEvents{
        @JavascriptInterface public void postEvent(String name,String data){
            if("web_app_close".equals(name))runOnUiThread(MiniActivity.this::finish);
        }
    }
    @Override protected void onDestroy(){
        if(current.get()==this)current.clear();
        if(browser!=null){browser.stopLoading();browser.destroy();browser=null;}
        super.onDestroy();
    }
}
