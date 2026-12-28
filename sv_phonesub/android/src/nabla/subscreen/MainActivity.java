package nabla.subscreen;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowManager;
import android.webkit.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

/**
 * Shows the mod's own page full screen. The page always lives at one made-up address and this class
 * fetches everything from wherever the PC is now, so the saved code and background survive address changes.
 */
public class MainActivity extends Activity {
    static final String HOME = "http://subscreen.local/";
    static final int PORT = 5730;
    WebView web;
    ValueCallback<Uri[]> picking;
    volatile String pc;              // where the mod answered last; null = look for it

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (Build.VERSION.SDK_INT >= 28)
            getWindow().getAttributes().layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        web = new WebView(this);
        web.setBackgroundColor(0xFF000000);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setTextZoom(100);          // the layout is fixed; the phone's font size must not break it
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return r.getUrl().toString().startsWith(HOME) ? fetch(r) : null;
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v, String url) { return !url.startsWith(HOME); }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> done, FileChooserParams p) {
                if (picking != null) picking.onReceiveValue(null);
                picking = done;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                        .putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"image/*", "video/mp4"});
                try { startActivityForResult(i, 1); }
                catch (RuntimeException e) { picking = null; done.onReceiveValue(null); }
                return true;
            }
        });
        setContentView(web);
        web.loadUrl(HOME);
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        if (picking == null) return;
        Uri u = result == RESULT_OK && data != null ? data.getData() : null;
        picking.onReceiveValue(u == null ? null : new Uri[] {u});
        picking = null;
    }

    @Override protected void onPause() { web.onPause(); super.onPause(); }
    @Override protected void onResume() { super.onResume(); web.onResume(); }
    @Override protected void onDestroy() { web.destroy(); super.onDestroy(); }

    @Override public void onWindowFocusChanged(boolean focus) {
        if (focus) web.setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }

    // ---- network; all of this runs on WebView's background threads ----

    WebResourceResponse fetch(WebResourceRequest r) {
        String host = find();
        if (host != null) try {
            Uri u = r.getUrl();
            String path = u.getEncodedPath() + (u.getEncodedQuery() == null ? "" : "?" + u.getEncodedQuery());
            HttpURLConnection c = open(host, path, 2500);
            c.setRequestMethod(r.getMethod());
            for (Map.Entry<String, String> h : r.getRequestHeaders().entrySet())
                if (h.getKey().equalsIgnoreCase("X-Code")) c.setRequestProperty("X-Code", h.getValue());
            int status = c.getResponseCode();
            byte[] body = read(status < 400 ? c.getInputStream() : c.getErrorStream());
            String type = String.valueOf(c.getContentType()).split(";")[0];
            return answer(status, type, body);
        } catch (IOException e) { pc = null; }
        if (!r.isForMainFrame()) return answer(503, "text/plain", new byte[0]);
        return answer(200, "text/html", ("<!DOCTYPE html><meta charset=utf-8><meta http-equiv=refresh content=2>"
                + "<body style='background:#000;color:#c0e070;font:20px sans-serif;text-align:center;padding-top:30vh'>"
                + "Looking for the game\u2026<p style='color:#aaa;font-size:15px'>Start SOUND VOLTEX on the PC. "
                + "Phone and PC must share Wi-Fi, a hotspot or USB tethering.").getBytes(StandardCharsets.UTF_8));
    }

    static WebResourceResponse answer(int status, String type, byte[] body) {
        Map<String, String> h = new HashMap<>();
        h.put("Cache-Control", "no-store");
        return new WebResourceResponse(type, type.startsWith("image") ? null : "utf-8", status,
                status < 400 ? "OK" : "Error", h, new ByteArrayInputStream(body));
    }

    static HttpURLConnection open(String host, String path, int ms) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL("http", host, PORT, path).openConnection(Proxy.NO_PROXY);
        c.setConnectTimeout(ms);
        c.setReadTimeout(ms);
        c.setUseCaches(false);
        c.setInstanceFollowRedirects(false);
        return c;
    }

    static byte[] read(InputStream in) throws IOException {
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        byte[] b = new byte[16384];
        if (in != null) try { for (int n; (n = in.read(b)) > 0; ) o.write(b, 0, n); } finally { in.close(); }
        return o.toByteArray();
    }

    /** The mod's page, not just anything on that port: the code is only ever sent to a host that passed this. */
    static boolean isMod(String host, int ms) {
        try { return new String(read(open(host, "/", ms).getInputStream()), StandardCharsets.UTF_8).contains("<title>NABLA subscreen</title>"); }
        catch (IOException e) { return false; }
    }

    synchronized String find() {
        if (pc != null) return pc;
        String last = getPreferences(0).getString("pc", null);
        if (isMod("127.0.0.1", 700)) return pc = "127.0.0.1";       // USB cable with "adb reverse"
        if (last != null && isMod(last, 700)) return pc = last;
        ExecutorService pool = Executors.newFixedThreadPool(48);
        CompletionService<String> found = new ExecutorCompletionService<>(pool);
        int n = 0;
        try {
            for (final String host : neighbours()) {
                n++;
                found.submit(new Callable<String>() { public String call() {
                    try (Socket s = new Socket()) { s.connect(new InetSocketAddress(host, PORT), 400); }
                    catch (IOException e) { return null; }
                    return isMod(host, 2000) ? host : null;
                } });
            }
            while (n-- > 0) {
                String host = found.take().get();
                if (host == null) continue;
                getPreferences(0).edit().putString("pc", host).apply();
                return pc = host;
            }
        } catch (IOException | InterruptedException | ExecutionException e) { /* not found; the page asks again */ }
        finally { pool.shutdownNow(); }
        return null;
    }

    /** Every address next to ours on Wi-Fi, hotspot, USB or Ethernet; never the mobile network or a VPN. */
    // ponytail: only the surrounding 254 addresses, which covers home routers and tethering
    Set<String> neighbours() throws IOException {
        Set<String> all = new LinkedHashSet<>();
        Enumeration<NetworkInterface> nets = NetworkInterface.getNetworkInterfaces();
        while (nets != null && nets.hasMoreElements()) {
            NetworkInterface i = nets.nextElement();
            if (!i.isUp() || !i.getName().matches("(wlan|swlan|ap|softap|rndis|usb|ncm|eth|bt-pan|br).*")) continue;
            for (InetAddress a : Collections.list(i.getInetAddresses())) {
                if (!(a instanceof Inet4Address) || !a.isSiteLocalAddress()) continue;
                String me = a.getHostAddress(), net = me.substring(0, me.lastIndexOf('.') + 1);
                for (int k = 1; k < 255; k++) if (!me.equals(net + k)) all.add(net + k);
            }
        }
        return all;
    }
}
