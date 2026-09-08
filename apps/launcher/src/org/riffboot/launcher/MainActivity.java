package org.riffboot.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.InputDevice;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.riffboot.launcher.provider.CloneHeroProvider;
import org.riffboot.launcher.provider.ReleaseMetadata;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final String PREFS = InstallResultReceiver.PREFS;
    private static final String KEY_FIRST_RUN = "first_run_seen";
    private static final String KEY_AUTO_START = "auto_start_enabled";
    private static final String KEY_CONSUMED_BOOT = "auto_start_consumed_boot";
    private static final String KEY_EULA_ACCEPTED = "eula_accepted_release";
    private static final String KEY_VERIFIED_APK_PENDING = "verified_apk_pending";
    private static final String KEY_MANUAL_PLAY_PENDING = "manual_play_pending";
    private static final String KEY_MANUAL_PLAY_BOOT = "manual_play_boot";
    private static final String SONGS_PACKAGE = "org.riffboot.songs";

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private ReleaseMetadata release;
    private String releaseLoadError;
    private SharedPreferences preferences;
    private TextView status;
    private Button installButton;
    private SafeDownloader downloader;
    private File pendingInstallApk;
    private boolean awaitingInstallPermission;
    private final Object sessionLock = new Object();
    private volatile boolean installCancelRequested;
    private boolean installInProgress;
    private int activeSessionId = -1;
    private boolean activeSessionCommitted;
    private boolean confirmationRecoveryShown;
    private boolean manualLaunchPending;
    private boolean manualLaunchDeparted;
    private boolean playConfirmationShown;
    private boolean automaticLaunchPending;
    private boolean automaticLaunchDeparted;
    private boolean destroyed;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        preferences = getSharedPreferences(PREFS, MODE_PRIVATE);
        try (InputStream input = getAssets().open(CloneHeroProvider.ASSET_NAME)) {
            release = CloneHeroProvider.load(input);
        } catch (Exception error) {
            releaseLoadError = safeMessage(error);
        }
        setContentView(buildUi());
        updateInstallButton();
        status.setText(release == null
                ? "Official Clone Hero release metadata is unavailable: " + releaseLoadError
                : "Ready");
        restoreVerifiedApk();
        int persistedSession = preferences.getInt(InstallResultReceiver.KEY_INSTALL_SESSION, -1);
        if (persistedSession >= 0) {
            installInProgress = true;
            activeSessionId = persistedSession;
            activeSessionCommitted = preferences.getBoolean(
                    InstallResultReceiver.KEY_INSTALL_COMMITTED, false);
            installButton.setEnabled(false);
            if (activeSessionCommitted) {
                status.setText("Waiting for Android's install confirmation…");
                showConfirmationRetryButton();
            } else {
                status.setText("An interrupted install preparation can be retried safely");
                status.post(this::showInterruptedInstallRecovery);
            }
        }
        status.post(this::startHomeFlow);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (status == null) {
            return;
        }
        consumeInstallerState();
        boolean returnedFromManualLaunch = manualLaunchPending && manualLaunchDeparted;
        if (returnedFromManualLaunch) {
            manualLaunchPending = false;
            manualLaunchDeparted = false;
        }
        if (returnedFromManualLaunch || hasPendingManualPlayThisBoot()) {
            showPlayConfirmation();
        }
        if (automaticLaunchPending && automaticLaunchDeparted) {
            automaticLaunchPending = false;
            automaticLaunchDeparted = false;
            status.setText("Clone Hero returned. RiffBoot will not retry it during this boot.");
        }
        if (awaitingInstallPermission && pendingInstallApk != null
                && getPackageManager().canRequestPackageInstalls()) {
            awaitingInstallPermission = false;
            installDownloadedApk(pendingInstallApk);
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        consumeInstallerState();
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (manualLaunchPending) {
            manualLaunchDeparted = true;
        }
        if (automaticLaunchPending) {
            automaticLaunchDeparted = true;
        }
    }

    @Override
    protected void onDestroy() {
        destroyed = true;
        if (downloader != null) {
            downloader.cancel();
        }
        cancelUncommittedInstall(false);
        worker.shutdownNow();
        super.onDestroy();
    }

    private View buildUi() {
        ScrollView scroll = new ScrollView(this);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(40), dp(24), dp(40), dp(32));
        scroll.addView(content, new ScrollView.LayoutParams(
                ScrollView.LayoutParams.MATCH_PARENT, ScrollView.LayoutParams.WRAP_CONTENT));

        TextView title = new TextView(this);
        title.setText("RiffBoot");
        title.setTextSize(32);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        title.setGravity(Gravity.CENTER_HORIZONTAL);
        content.addView(title, matchWrap());

        TextView subtitle = new TextView(this);
        subtitle.setText("Choose what you want to do");
        subtitle.setTextSize(18);
        subtitle.setGravity(Gravity.CENTER_HORIZONTAL);
        content.addView(subtitle, matchWrap());

        content.addView(button("Play", v -> play(true)), matchWrap());
        installButton = button("Install Clone Hero", v -> confirmEulaAndDownload());
        content.addView(installButton, matchWrap());
        content.addView(button("Songs", v -> openSongs()), matchWrap());
        content.addView(button("Controllers", v -> showControllers()), matchWrap());
        content.addView(button("Network", v -> openNetwork()), matchWrap());
        content.addView(button("Display & audio", v -> showDisplayAudio()), matchWrap());
        content.addView(button("Startup behavior", v -> showStartupBehavior()), matchWrap());
        content.addView(button("Advanced Android settings",
                v -> openSettings(new Intent(Settings.ACTION_SETTINGS), "Android Settings")),
                matchWrap());
        content.addView(button("Restart or shut down", v -> showPowerMenu()), matchWrap());

        status = new TextView(this);
        status.setTextSize(16);
        status.setPadding(dp(8), dp(20), dp(8), dp(8));
        status.setGravity(Gravity.CENTER_HORIZONTAL);
        content.addView(status, matchWrap());
        return scroll;
    }

    private void startHomeFlow() {
        if (!installInProgress && pendingInstallApk == null) {
            maybeAutoLaunchOnceThisBoot();
        }
        if (!preferences.getBoolean(KEY_FIRST_RUN, false)) {
            preferences.edit().putBoolean(KEY_FIRST_RUN, true).apply();
            new AlertDialog.Builder(this)
                    .setTitle("Welcome to RiffBoot")
                    .setMessage("Connect a controller, set up the network, then install Clone Hero. "
                            + "Clone Hero is third-party software and is not included with RiffBoot.")
                    .setPositiveButton("Continue", null)
                    .show();
        }
    }

    private void maybeAutoLaunchOnceThisBoot() {
        if (!isGameInstalled()) {
            return;
        }
        long boot = currentBootCount();
        long consumed = preferences.getLong(KEY_CONSUMED_BOOT, BootPolicy.UNKNOWN_BOOT);
        if (!BootPolicy.shouldAttempt(
                preferences.getBoolean(KEY_AUTO_START, false), boot, consumed)) {
            return;
        }
        // Commit synchronously before crossing the process boundary. A crash or quick return
        // therefore cannot create an automatic launch loop during this boot.
        if (!preferences.edit().putLong(KEY_CONSUMED_BOOT, boot).commit()) {
            status.setText("Could not record the startup attempt; open Play manually");
            return;
        }
        status.setText("Starting Clone Hero once for this boot…");
        play(false);
    }

    private long currentBootCount() {
        try {
            return Settings.Global.getLong(
                    getContentResolver(), Settings.Global.BOOT_COUNT, BootPolicy.UNKNOWN_BOOT);
        } catch (RuntimeException e) {
            return BootPolicy.UNKNOWN_BOOT;
        }
    }

    private void play(boolean manual) {
        if (release == null) {
            status.setText("Clone Hero cannot be identified because reviewed metadata is unavailable");
            return;
        }
        Intent launch = getPackageManager().getLaunchIntentForPackage(release.packageName());
        if (launch == null) {
            status.setText("Clone Hero is not installed. Choose Install Clone Hero first.");
            return;
        }
        launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
        try {
            if (manual) {
                long boot = currentBootCount();
                if (boot >= 0) {
                    if (!preferences.edit()
                            .putBoolean(KEY_MANUAL_PLAY_PENDING, true)
                            .putLong(KEY_MANUAL_PLAY_BOOT, boot)
                            .commit()) {
                        status.setText("Could not record the test play safely; please try again");
                        return;
                    }
                }
                manualLaunchPending = true;
                manualLaunchDeparted = false;
            } else {
                automaticLaunchPending = true;
                automaticLaunchDeparted = false;
            }
            startActivity(launch);
        } catch (RuntimeException e) {
            manualLaunchPending = false;
            automaticLaunchPending = false;
            preferences.edit()
                    .remove(KEY_MANUAL_PLAY_PENDING)
                    .remove(KEY_MANUAL_PLAY_BOOT)
                    .apply();
            status.setText("Clone Hero could not start: " + safeMessage(e));
        }
    }

    private void showPlayConfirmation() {
        if (playConfirmationShown || isFinishing()) return;
        playConfirmationShown = true;
        new AlertDialog.Builder(this)
                .setTitle("Did Clone Hero work?")
                .setMessage("Enable launch on startup only after you reached the game and confirmed "
                        + "your display and controller work. RiffBoot will try once per boot.")
                .setPositiveButton("Game worked — enable", (dialog, which) -> {
                    playConfirmationShown = false;
                    long boot = currentBootCount();
                    if (boot < 0) {
                        boolean saved = preferences.edit()
                                .putBoolean(KEY_AUTO_START, false)
                                .remove(KEY_MANUAL_PLAY_PENDING)
                                .remove(KEY_MANUAL_PLAY_BOOT)
                                .commit();
                        status.setText(saved
                                ? "Could not identify this boot; automatic startup remains disabled"
                                : "Could not save startup behavior; return to RiffBoot and try again");
                        return;
                    }
                    // Consume this boot in the enabling commit so HOME recreation cannot launch early.
                    if (preferences.edit()
                            .putBoolean(KEY_AUTO_START, true)
                            .putLong(KEY_CONSUMED_BOOT, boot)
                            .remove(KEY_MANUAL_PLAY_PENDING)
                            .remove(KEY_MANUAL_PLAY_BOOT)
                            .commit()) {
                        status.setText("Clone Hero will be attempted once on the next boot");
                    } else {
                        status.setText("Could not save startup behavior; launcher startup remains");
                    }
                })
                .setNegativeButton("Keep launcher startup", (dialog, which) -> {
                    playConfirmationShown = false;
                    boolean saved = preferences.edit()
                            .putBoolean(KEY_AUTO_START, false)
                            .remove(KEY_MANUAL_PLAY_PENDING)
                            .remove(KEY_MANUAL_PLAY_BOOT)
                            .commit();
                    status.setText(saved
                            ? "RiffBoot will stay on this screen at startup"
                            : "Could not save startup behavior; you will be asked again");
                })
                .setOnCancelListener(dialog -> playConfirmationShown = false)
                .show();
    }

    private boolean hasPendingManualPlayThisBoot() {
        if (!preferences.getBoolean(KEY_MANUAL_PLAY_PENDING, false)) return false;
        long current = currentBootCount();
        long recorded = preferences.getLong(KEY_MANUAL_PLAY_BOOT, BootPolicy.UNKNOWN_BOOT);
        if (current >= 0 && current == recorded) return true;
        preferences.edit()
                .remove(KEY_MANUAL_PLAY_PENDING)
                .remove(KEY_MANUAL_PLAY_BOOT)
                .apply();
        return false;
    }

    private void confirmEulaAndDownload() {
        if (release == null) {
            status.setText("Install is unavailable because reviewed release metadata could not load");
            return;
        }
        if (isReviewedReleaseInstalled()) {
            status.setText("Installed Clone Hero " + release.versionName()
                    + " matches RiffBoot's reviewed release. Provider updates arrive through a reviewed RiffBoot launcher update.");
            return;
        }
        String message = "Clone Hero " + release.versionName() + " is third-party proprietary "
                + "software. RiffBoot will download it directly from the Clone Hero GitHub "
                + "release after you accept the Clone Hero EULA. RiffBoot checks the download "
                + "against the checksum published by Clone Hero before opening Android's installer.";
        new AlertDialog.Builder(this)
                .setTitle("Clone Hero license")
                .setMessage(message)
                .setNeutralButton("Read EULA", (dialog, which) -> startActivity(
                        new Intent(this, EulaActivity.class)))
                .setNegativeButton("Cancel", null)
                .setPositiveButton("I agree — download", (dialog, which) -> {
                    preferences.edit().putString(KEY_EULA_ACCEPTED, release.versionName()).apply();
                    startDownload();
                })
                .show();
    }

    private void startDownload() {
        if (!release.versionName().equals(preferences.getString(KEY_EULA_ACCEPTED, null))) {
            status.setText("Accept the Clone Hero EULA before downloading");
            return;
        }
        installButton.setEnabled(false);
        status.setText("Downloading Clone Hero from its official release…");
        downloader = new SafeDownloader();
        installButton.setText("Cancel download");
        installButton.setEnabled(true);
        installButton.setOnClickListener(v -> {
            downloader.cancel();
            installButton.setEnabled(false);
            status.setText("Cancelling download…");
        });
        File destination = new File(getCacheDir(), "clone-hero-" + release.versionName() + ".apk");
        worker.execute(() -> {
            try {
                File apk = downloader.download(release, destination, (done, total) -> {
                    if (done % (4 * 1024 * 1024) < 64 * 1024) {
                        mainHandler.post(() -> showDownloadProgress(done, total));
                    }
                });
                ApkVerifier.Result verified = ApkVerifier.verify(getPackageManager(), apk, release);
                mainHandler.post(() -> {
                    if (destroyed) return;
                    installButton.setEnabled(false);
                    status.setText(verified.description);
                    pendingInstallApk = apk;
                    preferences.edit().putBoolean(KEY_VERIFIED_APK_PENDING, true).commit();
                    installDownloadedApk(apk);
                });
            } catch (Exception e) {
                if (destination.exists()) destination.delete();
                preferences.edit().remove(KEY_VERIFIED_APK_PENDING).apply();
                mainHandler.post(() -> {
                    if (destroyed) return;
                    updateInstallButton();
                    status.setText("Download or verification failed: " + safeMessage(e));
                });
            }
        });
    }

    private void showDownloadProgress(long downloaded, long total) {
        if (destroyed) return;
        long mib = downloaded / (1024 * 1024);
        if (total > 0) {
            status.setText("Downloading… " + mib + " / " + total / (1024 * 1024) + " MiB");
        } else {
            status.setText("Downloading… " + mib + " MiB");
        }
    }

    private void installDownloadedApk(File apk) {
        if (!getPackageManager().canRequestPackageInstalls()) {
            awaitingInstallPermission = true;
            pendingInstallApk = apk;
            showResumeInstallButton();
            status.setText("Allow RiffBoot to install this downloaded app, then return here");
            Intent permission = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + getPackageName()));
            openSettings(permission, "Install unknown apps settings");
            return;
        }
        stageInstallAsync(apk);
    }

    private void stageInstallAsync(File apk) {
        if (installInProgress) {
            status.setText("An install is already in progress");
            return;
        }
        installInProgress = true;
        installCancelRequested = false;
        activeSessionId = -1;
        activeSessionCommitted = false;
        installButton.setText("Cancel install");
        installButton.setEnabled(true);
        installButton.setOnClickListener(view -> cancelUncommittedInstall(true));
        status.setText("Preparing Android's installer…");
        worker.execute(() -> writeAndCommitInstallSession(apk));
    }

    private void writeAndCommitInstallSession(File apk) {
        PackageInstaller installer = getPackageManager().getPackageInstaller();
        int sessionId = -1;
        boolean committedStateSaved = true;
        try {
            PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                    PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            params.setAppPackageName(release.packageName());
            if (Build.VERSION.SDK_INT >= 31) {
                params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_REQUIRED);
            }
            sessionId = installer.createSession(params);
            synchronized (sessionLock) {
                activeSessionId = sessionId;
                if (installCancelRequested) {
                    installer.abandonSession(sessionId);
                    throw new IOException("Install cancelled");
                }
            }
            if (!preferences.edit()
                    .putInt(InstallResultReceiver.KEY_INSTALL_SESSION, sessionId)
                    .putBoolean(InstallResultReceiver.KEY_INSTALL_COMMITTED, false)
                    .commit()) {
                throw new IOException("Could not save install recovery state");
            }
            try (PackageInstaller.Session session = installer.openSession(sessionId)) {
                try (FileInputStream input = new FileInputStream(apk);
                     OutputStream output = session.openWrite("clone-hero.apk", 0, apk.length())) {
                    byte[] buffer = new byte[64 * 1024];
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        if (installCancelRequested) throw new IOException("Install cancelled");
                        output.write(buffer, 0, count);
                    }
                    session.fsync(output);
                }
                Intent callback = new Intent(this, InstallResultReceiver.class)
                        .setAction(InstallResultReceiver.ACTION_INSTALL_RESULT);
                int pendingFlags = PendingIntent.FLAG_UPDATE_CURRENT;
                if (Build.VERSION.SDK_INT >= 31) {
                    // PackageInstaller adds status fields to this explicit, non-exported callback.
                    pendingFlags |= PendingIntent.FLAG_MUTABLE;
                }
                PendingIntent pending = PendingIntent.getBroadcast(
                        this, sessionId, callback, pendingFlags);
                synchronized (sessionLock) {
                    if (installCancelRequested) throw new IOException("Install cancelled");
                    session.commit(pending.getIntentSender());
                    activeSessionCommitted = true;
                }
                committedStateSaved = preferences.edit()
                        .putBoolean(InstallResultReceiver.KEY_INSTALL_COMMITTED, true)
                        .commit();
            }
            final String waitingMessage = committedStateSaved
                    ? "Waiting for Android's install confirmation…"
                    : "Install was submitted, but recovery state could not be saved; keep this screen open";
            mainHandler.post(() -> {
                if (destroyed || !installInProgress) return;
                if (preferences.contains(InstallResultReceiver.KEY_INSTALL_MESSAGE)) {
                    consumeInstallerState();
                    return;
                }
                installButton.setEnabled(false);
                status.setText(waitingMessage);
            });
        } catch (Exception e) {
            boolean committed;
            synchronized (sessionLock) {
                committed = activeSessionCommitted;
            }
            if (sessionId >= 0 && !committed) {
                try {
                    installer.abandonSession(sessionId);
                } catch (RuntimeException ignored) {
                    // Preserve the original actionable error below.
                }
            }
            clearActiveInstallState();
            mainHandler.post(() -> {
                if (destroyed) return;
                showResumeInstallButton();
                status.setText("Could not start the Android installer: " + safeMessage(e));
            });
        }
    }

    private void cancelUncommittedInstall(boolean updateUi) {
        installCancelRequested = true;
        int session;
        boolean committed;
        synchronized (sessionLock) {
            session = activeSessionId;
            committed = activeSessionCommitted;
        }
        if (session >= 0 && !committed) {
            try {
                getPackageManager().getPackageInstaller().abandonSession(session);
            } catch (RuntimeException ignored) {
                // The worker will observe cancellation or the session already ended.
            }
        }
        if (updateUi) {
            installButton.setEnabled(false);
            status.setText(committed
                    ? "Install was already submitted to Android"
                    : "Cancelling install preparation…");
        }
    }

    private void clearActiveInstallState() {
        synchronized (sessionLock) {
            activeSessionId = -1;
            activeSessionCommitted = false;
        }
        installInProgress = false;
        preferences.edit()
                .remove(InstallResultReceiver.KEY_INSTALL_SESSION)
                .remove(InstallResultReceiver.KEY_INSTALL_COMMITTED)
                .apply();
    }

    private void consumeInstallerState() {
        if (preferences == null || status == null) return;
        InstallEventStore.Event event = InstallEventStore.take();
        if (event != null) {
            if (event.code == PackageInstaller.STATUS_PENDING_USER_ACTION
                    && event.confirmation != null) {
                installInProgress = true;
                synchronized (sessionLock) {
                    activeSessionId = event.sessionId;
                    activeSessionCommitted = true;
                }
                status.setText(event.message);
                showConfirmationRetryButton();
                try {
                    startActivity(event.confirmation);
                } catch (RuntimeException error) {
                    status.setText("Could not open install confirmation: " + safeMessage(error));
                }
                return;
            }
            finishInstallResult(event.code, event.message);
            return;
        }
        String message = preferences.getString(InstallResultReceiver.KEY_INSTALL_MESSAGE, null);
        if (message == null) return;
        boolean needsConfirmation = preferences.getBoolean(
                InstallResultReceiver.KEY_INSTALL_NEEDS_CONFIRMATION, false);
        int code = preferences.getInt(
                InstallResultReceiver.KEY_INSTALL_CODE, PackageInstaller.STATUS_FAILURE);
        if (needsConfirmation) {
            status.setText(message);
            showConfirmationRetryButton();
            return;
        }

        if (code == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            status.setText("Waiting for your Android install decision…");
            showConfirmationRetryButton();
            return;
        }

        finishInstallResult(code, message);
    }

    private void finishInstallResult(int code, String message) {
        preferences.edit()
                .remove(InstallResultReceiver.KEY_INSTALL_MESSAGE)
                .remove(InstallResultReceiver.KEY_INSTALL_CODE)
                .remove(InstallResultReceiver.KEY_INSTALL_NEEDS_CONFIRMATION)
                .remove(InstallResultReceiver.KEY_INSTALL_SESSION)
                .remove(InstallResultReceiver.KEY_INSTALL_COMMITTED)
                .apply();
        clearActiveInstallState();
        awaitingInstallPermission = false;
        pendingInstallApk = null;
        preferences.edit().remove(KEY_VERIFIED_APK_PENDING).apply();
        deleteCachedApk();
        updateInstallButton();
        status.setText(message);
        if (code == PackageInstaller.STATUS_SUCCESS) {
            new AlertDialog.Builder(this)
                    .setTitle("Clone Hero installed")
                    .setMessage("You can test the game now. After you return, RiffBoot will ask "
                            + "whether startup launch should be enabled.")
                    .setNegativeButton("Later", null)
                    .setPositiveButton("Play now", (dialog, which) -> play(true))
                    .show();
        }
    }

    private void showConfirmationRetryButton() {
        installButton.setText("Retry install confirmation");
        installButton.setEnabled(true);
        installButton.setOnClickListener(view -> showConfirmationRecovery());
    }

    private void showConfirmationRecovery() {
        if (confirmationRecoveryShown || isFinishing()) return;
        confirmationRecoveryShown = true;
        new AlertDialog.Builder(this)
                .setTitle("Install confirmation needs retrying")
                .setMessage("Android's one-time confirmation screen is no longer available. "
                        + "RiffBoot can safely abandon that session and prepare it again.")
                .setNegativeButton("Later", (dialog, which) -> confirmationRecoveryShown = false)
                .setPositiveButton("Retry", (dialog, which) -> {
                    confirmationRecoveryShown = false;
                    retryPendingConfirmation();
                })
                .show();
    }

    private void showInterruptedInstallRecovery() {
        if (confirmationRecoveryShown || isFinishing()) return;
        confirmationRecoveryShown = true;
        new AlertDialog.Builder(this)
                .setTitle("Install preparation was interrupted")
                .setMessage("RiffBoot can abandon the incomplete Android session, recheck the "
                        + "cached APK, and prepare a new confirmation.")
                .setNegativeButton("Later", (dialog, which) -> confirmationRecoveryShown = false)
                .setPositiveButton("Retry", (dialog, which) -> {
                    confirmationRecoveryShown = false;
                    retryPendingConfirmation();
                })
                .show();
    }

    private void retryPendingConfirmation() {
        int session = preferences.getInt(InstallResultReceiver.KEY_INSTALL_SESSION, -1);
        if (session >= 0) {
            try {
                getPackageManager().getPackageInstaller().abandonSession(session);
            } catch (RuntimeException ignored) {
                // The prior one-time session may already have ended.
            }
        }
        preferences.edit()
                .remove(InstallResultReceiver.KEY_INSTALL_MESSAGE)
                .remove(InstallResultReceiver.KEY_INSTALL_CODE)
                .remove(InstallResultReceiver.KEY_INSTALL_NEEDS_CONFIRMATION)
                .remove(InstallResultReceiver.KEY_INSTALL_SESSION)
                .remove(InstallResultReceiver.KEY_INSTALL_COMMITTED)
                .apply();
        clearActiveInstallState();
        File cached = cachedApk();
        if (!cached.isFile() || release == null) {
            updateInstallButton();
            status.setText("The verified download is no longer available. Choose Install again.");
            return;
        }
        installButton.setEnabled(false);
        status.setText("Rechecking the downloaded APK…");
        worker.execute(() -> {
            try {
                ApkVerifier.verify(getPackageManager(), cached, release);
                mainHandler.post(() -> {
                    if (destroyed) return;
                    pendingInstallApk = cached;
                    installDownloadedApk(cached);
                });
            } catch (Exception error) {
                cached.delete();
                preferences.edit().remove(KEY_VERIFIED_APK_PENDING).apply();
                mainHandler.post(() -> {
                    if (destroyed) return;
                    updateInstallButton();
                    status.setText("Could not retry install: " + safeMessage(error));
                });
            }
        });
    }

    private File cachedApk() {
        String version = release == null ? "unavailable" : release.versionName();
        return new File(getCacheDir(), "clone-hero-" + version + ".apk");
    }

    private void deleteCachedApk() {
        File cached = cachedApk();
        if (cached.isFile()) cached.delete();
    }

    private void restoreVerifiedApk() {
        if (release == null || !preferences.getBoolean(KEY_VERIFIED_APK_PENDING, false)) return;
        File cached = cachedApk();
        if (!cached.isFile() || isReviewedReleaseInstalled()) {
            preferences.edit().remove(KEY_VERIFIED_APK_PENDING).apply();
            if (cached.isFile()) cached.delete();
            return;
        }
        pendingInstallApk = cached;
        awaitingInstallPermission = true;
        showResumeInstallButton();
        status.setText("A verified Clone Hero download is ready to install");
    }

    private void showResumeInstallButton() {
        if (installButton == null || pendingInstallApk == null) return;
        installButton.setText("Resume Clone Hero install");
        installButton.setEnabled(true);
        installButton.setOnClickListener(view -> installDownloadedApk(pendingInstallApk));
    }

    private void openSongs() {
        Intent launch = getPackageManager().getLaunchIntentForPackage(SONGS_PACKAGE);
        if (launch == null) {
            new AlertDialog.Builder(this)
                    .setTitle("Song manager unavailable")
                    .setMessage("The RiffBoot song manager (org.riffboot.songs) is not installed. "
                            + "Your existing song data has not been changed.")
                    .setPositiveButton("OK", null)
                    .show();
            return;
        }
        try {
            startActivity(launch);
        } catch (RuntimeException e) {
            status.setText("Could not open Songs: " + safeMessage(e));
        }
    }

    private void showControllers() {
        List<String> devices = new ArrayList<>();
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice device = InputDevice.getDevice(id);
            if (device == null) continue;
            int sources = device.getSources();
            if ((sources & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD
                    || (sources & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK) {
                devices.add("• " + device.getName());
            }
        }
        String message = devices.isEmpty()
                ? "No game controllers are currently visible. Connect a USB controller or pair a Bluetooth controller."
                : "Detected controllers:\n\n" + join(devices);
        new AlertDialog.Builder(this)
                .setTitle("Controllers")
                .setMessage(message)
                .setNegativeButton("Close", null)
                .setPositiveButton("Bluetooth settings", (dialog, which) -> openSettings(
                        new Intent(Settings.ACTION_BLUETOOTH_SETTINGS), "Bluetooth settings"))
                .show();
    }

    private void openNetwork() {
        Intent primary = Build.VERSION.SDK_INT >= 29
                ? new Intent(Settings.Panel.ACTION_INTERNET_CONNECTIVITY)
                : new Intent(Settings.ACTION_WIFI_SETTINGS);
        try {
            startActivity(primary);
        } catch (RuntimeException e) {
            openSettings(new Intent(Settings.ACTION_WIFI_SETTINGS), "Wi-Fi settings");
        }
    }

    private void showDisplayAudio() {
        new AlertDialog.Builder(this)
                .setTitle("Display & audio")
                .setItems(new String[] {"Display settings", "Sound settings"}, (dialog, which) -> {
                    Intent intent = new Intent(which == 0
                            ? Settings.ACTION_DISPLAY_SETTINGS : Settings.ACTION_SOUND_SETTINGS);
                    openSettings(intent, which == 0 ? "Display settings" : "Sound settings");
                })
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void showStartupBehavior() {
        boolean enabled = preferences.getBoolean(KEY_AUTO_START, false);
        String message = enabled
                ? "Clone Hero is attempted once after each boot. If it exits or fails, RiffBoot stays available."
                : "RiffBoot currently opens to this launcher after boot.";
        new AlertDialog.Builder(this)
                .setTitle("Startup behavior")
                .setMessage(message)
                .setNegativeButton("Close", null)
                .setPositiveButton(enabled ? "Disable game startup" : "Enable after a test play",
                        (dialog, which) -> {
                            if (enabled) {
                                preferences.edit().putBoolean(KEY_AUTO_START, false).apply();
                                status.setText("Automatic game startup disabled");
                            } else {
                                status.setText("Choose Play, then confirm the game worked when you return");
                                play(true);
                            }
                        })
                .show();
    }

    private void showPowerMenu() {
        new AlertDialog.Builder(this)
                .setTitle("Power")
                .setItems(new String[] {"Restart", "Shut down"}, (dialog, which) -> {
                    Intent request = new Intent(which == 0
                            ? "android.intent.action.REBOOT"
                            : "com.android.internal.intent.action.REQUEST_SHUTDOWN");
                    request.putExtra("android.intent.extra.KEY_CONFIRM", true);
                    try {
                        startActivity(request);
                    } catch (RuntimeException e) {
                        new AlertDialog.Builder(this)
                                .setTitle("Power control unavailable")
                                .setMessage("Android did not provide a system confirmation screen. "
                                        + "Use the device's physical power control or Advanced Android settings.")
                                .setPositiveButton("OK", null)
                                .show();
                    }
                })
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void openSettings(Intent intent, String label) {
        try {
            startActivity(intent);
        } catch (ActivityNotFoundException | SecurityException e) {
            status.setText(label + " is unavailable on this Android build");
        }
    }

    private boolean isGameInstalled() {
        if (release == null) return false;
        try {
            getPackageManager().getPackageInfo(release.packageName(), 0);
            return true;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    private boolean isReviewedReleaseInstalled() {
        if (release == null) return false;
        try {
            android.content.pm.PackageInfo installed = getPackageManager()
                    .getPackageInfo(release.packageName(), 0);
            return ReleaseVersion.matches(installed.versionName, release.versionName());
        } catch (PackageManager.NameNotFoundException error) {
            return false;
        }
    }

    private void updateInstallButton() {
        if (installButton != null) {
            if (release == null) {
                installButton.setText("Clone Hero install unavailable");
                installButton.setEnabled(false);
                return;
            }
            installButton.setText(isGameInstalled() ? "Check for Clone Hero update" : "Install Clone Hero");
            installButton.setEnabled(true);
            installButton.setOnClickListener(v -> confirmEulaAndDownload());
        }
    }

    private Button button(String label, View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(label);
        button.setTextSize(18);
        button.setMinHeight(dp(56));
        button.setOnClickListener(listener);
        return button;
    }

    private LinearLayout.LayoutParams matchWrap() {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        params.setMargins(0, dp(6), 0, dp(6));
        return params;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private static String join(List<String> values) {
        StringBuilder result = new StringBuilder();
        for (String value : values) {
            if (result.length() > 0) result.append('\n');
            result.append(value);
        }
        return result.toString();
    }

    private static String safeMessage(Throwable error) {
        return error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage();
    }
}
