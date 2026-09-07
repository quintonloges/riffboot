package org.riffboot.songs;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.net.InetAddress;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final int PICK_TREE = 20;
    private static final int STORAGE_PERMISSION = 21;
    private static final int LOCAL_NETWORK_PERMISSION = 22;
    private static final int NONE = 0;
    private static final int IMPORT = 1;
    private static final int LAN = 2;

    private final SongStore store = new SongStore();
    private ExecutorService importWorker;
    private UsbImporter importer;
    private LanHttpServer server;
    private NsdManager nsdManager;
    private NsdManager.RegistrationListener nsdRegistration;
    private TextView status;
    private Button importButton;
    private Button lanButton;
    private Button stopButton;
    private int pendingAction;
    private boolean openedPermissionScreen;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        importWorker = Executors.newSingleThreadExecutor();
        setContentView(buildUi());
        refreshStorageStatus();
    }

    private View buildUi() {
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(40), dp(28), dp(40), dp(28));

        TextView title = text("Songs", 34);
        content.addView(title);
        content.addView(text("Add personal song folders from USB storage or from another device "
                + "on your trusted home network. RiffBoot does not include or download songs.", 19));

        TextView path = text("Song folder\n" + SongStore.SONGS_PATH, 20);
        path.setTextIsSelectable(true);
        path.setPadding(0, dp(20), 0, dp(12));
        content.addView(path);

        Button access = button("Allow shared storage access", v -> requestStorageAccess(NONE));
        content.addView(access);
        importButton = button("Import a folder from USB", v -> beginWhenStorageReady(IMPORT));
        content.addView(importButton);
        lanButton = button("Start 15-minute LAN upload", v -> beginWhenStorageReady(LAN));
        content.addView(lanButton);
        stopButton = button("Stop LAN upload", v -> stopLan("LAN upload stopped"));
        stopButton.setEnabled(false);
        content.addView(stopButton);

        TextView help = text("After importing, open Clone Hero, add this folder to Song Folders, "
                + "then run Scan Songs:\n" + SongStore.SONGS_PATH, 17);
        help.setPadding(0, dp(18), 0, dp(18));
        content.addView(help);

        status = text("", 18);
        status.setTextIsSelectable(true);
        status.setPadding(0, dp(12), 0, dp(20));
        content.addView(status);
        content.addView(button("Back to RiffBoot", v -> finish()));

        ScrollView scroll = new ScrollView(this);
        scroll.addView(content);
        return scroll;
    }

    private void beginWhenStorageReady(int action) {
        if (!hasStorageAccess()) {
            requestStorageAccess(action);
            return;
        }
        if (action == IMPORT) {
            openTreePicker();
        } else if (action == LAN) {
            requestLanAccessOrStart();
        }
    }

    private void requestLanAccessOrStart() {
        if (Build.VERSION.SDK_INT >= 37
                && checkSelfPermission(Manifest.permission.ACCESS_LOCAL_NETWORK)
                != PackageManager.PERMISSION_GRANTED) {
            status.setText("Android requires Nearby devices permission while this foreground "
                    + "screen accepts connections from your local network.");
            requestPermissions(new String[] {Manifest.permission.ACCESS_LOCAL_NETWORK},
                    LOCAL_NETWORK_PERMISSION);
            return;
        }
        startLan();
    }

    private void requestStorageAccess(int afterAccess) {
        pendingAction = afterAccess;
        if (Build.VERSION.SDK_INT >= 30) {
            openedPermissionScreen = true;
            Intent intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                    Uri.parse("package:" + getPackageName()));
            try {
                startActivity(intent);
            } catch (ActivityNotFoundException e) {
                startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
            }
            status.setText("Android's all-files special access allows an app to see shared storage. "
                    + "RiffBoot Songs uses it only for " + SongStore.SONGS_PATH
                    + " and its isolated import staging folder.");
        } else {
            requestPermissions(new String[] {Manifest.permission.WRITE_EXTERNAL_STORAGE},
                    STORAGE_PERMISSION);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (openedPermissionScreen) {
            openedPermissionScreen = false;
            int action = pendingAction;
            pendingAction = NONE;
            refreshStorageStatus();
            if (hasStorageAccess() && action != NONE) {
                beginWhenStorageReady(action);
            }
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == STORAGE_PERMISSION) {
            int action = pendingAction;
            pendingAction = NONE;
            refreshStorageStatus();
            if (hasStorageAccess() && action != NONE) {
                beginWhenStorageReady(action);
            }
        } else if (requestCode == LOCAL_NETWORK_PERMISSION) {
            if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) {
                startLan();
            } else {
                status.setText("LAN upload was not started because local-network access was denied.");
            }
        }
    }

    private boolean hasStorageAccess() {
        if (Build.VERSION.SDK_INT >= 30) {
            return Environment.isExternalStorageManager();
        }
        return checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                == PackageManager.PERMISSION_GRANTED;
    }

    private void refreshStorageStatus() {
        if (status == null) {
            return;
        }
        status.setText(hasStorageAccess()
                ? "Ready. Imports are committed only after the whole selected folder succeeds."
                : "Shared storage access is required before importing. Use the button above to "
                        + "open Android's special-access screen.");
    }

    private void openTreePicker() {
        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        picker.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION
                | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
        try {
            startActivityForResult(picker, PICK_TREE);
        } catch (ActivityNotFoundException e) {
            status.setText("No Android document picker is available.");
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != PICK_TREE || resultCode != RESULT_OK || data == null
                || data.getData() == null) {
            if (requestCode == PICK_TREE) {
                status.setText("USB import cancelled.");
            }
            return;
        }
        Uri tree = data.getData();
        int granted = data.getFlags()
                & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        try {
            getContentResolver().takePersistableUriPermission(tree,
                    granted & Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } catch (SecurityException ignored) {
            // The one-shot grant remains valid for this foreground import.
        }
        importTree(tree);
    }

    private void importTree(Uri tree) {
        importButton.setEnabled(false);
        lanButton.setEnabled(false);
        status.setText("Preparing USB import…");
        importer = new UsbImporter(getContentResolver());
        UsbImporter active = importer;
        importWorker.execute(() -> {
            File stage = null;
            try {
                stage = store.prepareStage();
                UsbImporter.Result result = active.copyTree(tree, stage,
                        (files, bytes, name) -> showStatus("Copying " + name + " — " + files
                                + " files, " + formatBytes(bytes)));
                active.ensureNotCancelled();
                File destination = store.commit(stage, "USB Import");
                stage = null;
                showStatus("Imported " + result.files + " files (" + formatBytes(result.bytes)
                        + ") to " + destination.getPath());
            } catch (Exception e) {
                if (stage != null) {
                    store.discard(stage);
                }
                showStatus("USB import failed: " + friendly(e)
                        + ". No partial folder was added to Songs.");
            } finally {
                importer = null;
                runOnUiThread(() -> {
                    importButton.setEnabled(true);
                    lanButton.setEnabled(server == null);
                });
            }
        });
    }

    private void startLan() {
        if (server != null) {
            return;
        }
        InetAddress address = activePrivateLanAddress();
        if (address == null) {
            status.setText("Connect this Pi to a private IPv4 Wi-Fi or Ethernet network first. "
                    + "VPN and cellular networks are not used for uploads.");
            return;
        }
        File stage = null;
        try {
            stage = store.prepareStage();
            LanHttpServer created = new LanHttpServer(address, store, stage,
                    new LanHttpServer.Listener() {
                        @Override
                        public void onStopped(String message) {
                            runOnUiThread(() -> finishLan(message));
                        }

                        @Override
                        public void onCommitted(File destination, int files, long bytes) {
                            runOnUiThread(() -> finishLan("LAN import complete: " + files + " files ("
                                    + formatBytes(bytes) + ") in " + destination.getPath()));
                        }
                    });
            String url = created.start();
            server = created;
            registerNsd(created.port());
            importButton.setEnabled(false);
            lanButton.setEnabled(false);
            stopButton.setEnabled(true);
            status.setText("On another device connected to this trusted LAN, open:\n" + url
                    + "\n\nThe random address token is the session password. HTTP is unencrypted, "
                    + "so do not use this on a public or untrusted network. The session stops when "
                    + "you leave this screen or after 15 minutes. Devices with service discovery "
                    + "may also show ‘RiffBoot Songs’; this does not create riffboot.local.");
        } catch (Exception e) {
            if (stage != null) {
                store.discard(stage);
            }
            status.setText("Could not start LAN upload: " + friendly(e));
        }
    }

    private InetAddress activePrivateLanAddress() {
        ConnectivityManager manager = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
        Network network = manager.getActiveNetwork();
        if (network == null) {
            return null;
        }
        NetworkCapabilities capabilities = manager.getNetworkCapabilities(network);
        if (capabilities == null || capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
                || !(capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                || capabilities.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))) {
            return null;
        }
        LinkProperties properties = manager.getLinkProperties(network);
        if (properties == null) {
            return null;
        }
        for (LinkAddress link : properties.getLinkAddresses()) {
            if (PrivateNetwork.isPrivateIpv4(link.getAddress())) {
                return link.getAddress();
            }
        }
        return null;
    }

    private void registerNsd(int port) {
        nsdManager = (NsdManager) getSystemService(Context.NSD_SERVICE);
        NsdServiceInfo service = new NsdServiceInfo();
        service.setServiceName("RiffBoot Songs");
        service.setServiceType("_http._tcp.");
        service.setPort(port);
        if (Build.VERSION.SDK_INT >= 33) {
            ConnectivityManager connectivity = (ConnectivityManager)
                    getSystemService(Context.CONNECTIVITY_SERVICE);
            service.setNetwork(connectivity.getActiveNetwork());
        }
        nsdRegistration = new NsdManager.RegistrationListener() {
            @Override public void onRegistrationFailed(NsdServiceInfo info, int code) {}
            @Override public void onUnregistrationFailed(NsdServiceInfo info, int code) {}
            @Override public void onServiceRegistered(NsdServiceInfo info) {}
            @Override public void onServiceUnregistered(NsdServiceInfo info) {}
        };
        try {
            nsdManager.registerService(service, NsdManager.PROTOCOL_DNS_SD, nsdRegistration);
        } catch (RuntimeException ignored) {
            nsdRegistration = null;
        }
    }

    private void stopLan(String message) {
        LanHttpServer active = server;
        server = null;
        unregisterNsd();
        if (active != null) {
            active.stop(message);
        }
        finishLan(message);
    }

    private void finishLan(String message) {
        server = null;
        unregisterNsd();
        importButton.setEnabled(true);
        lanButton.setEnabled(true);
        stopButton.setEnabled(false);
        status.setText(message);
    }

    private void unregisterNsd() {
        if (nsdManager != null && nsdRegistration != null) {
            try {
                nsdManager.unregisterService(nsdRegistration);
            } catch (RuntimeException ignored) {
            }
        }
        nsdRegistration = null;
        nsdManager = null;
    }

    @Override
    protected void onStop() {
        super.onStop();
        if (server != null) {
            stopLan("LAN upload stopped because the Songs screen was left");
        }
        UsbImporter active = importer;
        if (active != null) {
            active.cancel();
        }
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        importWorker.shutdownNow();
    }

    private void showStatus(String message) {
        runOnUiThread(() -> status.setText(message));
    }

    private static String friendly(Exception error) {
        String message = error.getMessage();
        return message == null || message.trim().isEmpty()
                ? error.getClass().getSimpleName() : message;
    }

    private static String formatBytes(long bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return String.format(Locale.US, "%.1f KiB", bytes / 1024.0);
        if (bytes < 1024L * 1024 * 1024) {
            return String.format(Locale.US, "%.1f MiB", bytes / (1024.0 * 1024));
        }
        return String.format(Locale.US, "%.2f GiB", bytes / (1024.0 * 1024 * 1024));
    }

    private TextView text(String value, int sizeSp) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(sizeSp);
        view.setLineSpacing(0, 1.1f);
        return view;
    }

    private Button button(String value, View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(value);
        button.setTextSize(18);
        button.setAllCaps(false);
        button.setGravity(Gravity.CENTER_VERTICAL);
        button.setOnClickListener(listener);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(58));
        params.setMargins(0, dp(5), 0, dp(5));
        button.setLayoutParams(params);
        return button;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
