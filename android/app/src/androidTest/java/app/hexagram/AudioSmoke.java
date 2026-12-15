package app.hexagram;

import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import com.chaquo.python.PyObject;

/** Offline JNI and Python bridge check. No microphone or Telegram connection. */
public class AudioSmoke extends Instrumentation {
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            if (!Python.isStarted()) Python.start(new AndroidPlatform(getTargetContext()));
            Python py = Python.getInstance();
            PyObject globals = py.getBuiltins().callAttr("dict");
            globals.callAttr("__setitem__","host", new MainActivity.Host(getTargetContext()));
            py.getBuiltins().callAttr("exec",
                "if str(host.provisioning()) == 'bundled':\n" +
                "    from engine import Client\n" +
                "    client = Client(host)\n" +
                "    assert client.provision() == 'bundled'\n" +
                "    assert len(client.credentials()['apiHash']) == 32\n" +
                "from voice import AndroidAudio\n" +
                "from os import urandom\n" +
                "from hashlib import sha256\n" +
                "from telethon import password\n" +
                "from java import jclass\n" +
                "from types import SimpleNamespace\n" +
                "callback=SimpleNamespace(signal=lambda *a:None,state=lambda *a:None)\n" +
                "audio=AndroidAudio(host,callback)\n" +
                "assert audio.protocol.library_versions\n" +
                "engine=jclass('io.github.pytgcalls.NTgCalls')\n" +
                "dh=jclass('io.github.pytgcalls.p2p.DhConfig')\n" +
                "a,b=engine(),engine()\n" +
                "p=bytes(next(c for c in password.check_prime_and_good.__code__.co_consts if type(c)==tuple and len(c)==256))\n"+
                "a.createP2pCall(2)\nb.createP2pCall(1)\n" +
                "h=bytes(a.initExchange(2,dh(3,p,urandom(256)),None))\n" +
                "gb=b.initExchange(1,dh(3,p,urandom(256)),h)\n" +
                "ga=a.exchangeKeys(2,gb,0)\n" +
                "assert sha256(bytes(ga.g_a_or_b)).digest()==h\n" +
                "assert b.exchangeKeys(1,ga.g_a_or_b,ga.key_fingerprint).key_fingerprint==ga.key_fingerprint\n" +
                "a.stop(2)\nb.stop(1)\n" +
                "import json\n" +
                "assert 'ssrc' in json.loads(str(a.createCall(-23)))\n" +
                "MediaDescription, VideoDescription, MediaSource, StreamMode = [jclass('io.github.pytgcalls.media.'+v) for v in ('MediaDescription','VideoDescription','MediaSource','StreamMode')]\n" +
                "a.setStreamSources(-23, StreamMode.PLAYBACK, MediaDescription(None,None,VideoDescription(MediaSource.EXTERNAL,320,240,12,'',False),None))\n" +
                "a.stop(-23)\n", globals);
            result.putString("result","Android NTgCalls native P2P keys, group offer and remote video OK");
            finish(Activity.RESULT_OK,result);
        } catch (Throwable ex) {
            result.putString("error", android.util.Log.getStackTraceString(ex));
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
