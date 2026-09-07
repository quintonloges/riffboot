package org.riffboot.launcher;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.os.Build;

public final class InstallResultReceiver extends BroadcastReceiver {
    static final String ACTION_INSTALL_RESULT = "org.riffboot.launcher.INSTALL_RESULT";
    static final String PREFS = "riffboot";
    static final String KEY_INSTALL_MESSAGE = "install_message";
    static final String KEY_INSTALL_CODE = "install_code";
    static final String KEY_INSTALL_NEEDS_CONFIRMATION = "install_needs_confirmation";
    static final String KEY_INSTALL_SESSION = "install_session";
    static final String KEY_INSTALL_COMMITTED = "install_committed";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (!ACTION_INSTALL_RESULT.equals(intent.getAction())) {
            return;
        }
        int callbackSession = intent.getIntExtra(PackageInstaller.EXTRA_SESSION_ID, -1);
        int expectedSession = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getInt(KEY_INSTALL_SESSION, -1);
        if (callbackSession >= 0 && callbackSession != expectedSession) {
            // A replaced/abandoned session must not clear a newer install's recovery state.
            return;
        }
        int status = intent.getIntExtra(
                PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirmation = getConfirmationIntent(intent);
            if (confirmation == null) {
                String message = "Installer requested confirmation but supplied no screen";
                if (!save(context, PackageInstaller.STATUS_FAILURE, message, false, -1)) {
                    message += "; RiffBoot could not save the result";
                }
                InstallEventStore.offer(new InstallEventStore.Event(
                        PackageInstaller.STATUS_FAILURE, message, null, -1));
                wakeLauncher(context);
                return;
            }
            confirmation.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            int sessionId = callbackSession;
            if (sessionId < 0) {
                sessionId = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                        .getInt(KEY_INSTALL_SESSION, -1);
            }
            String message = "Clone Hero needs your install confirmation";
            if (!save(context, status, message, true, sessionId)) {
                message += "; keep this screen open because recovery state could not be saved";
            }
            InstallEventStore.offer(new InstallEventStore.Event(
                    status, message, confirmation, sessionId));
            wakeLauncher(context);
            return;
        }

        String detail = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        if (status == PackageInstaller.STATUS_SUCCESS) {
            detail = "Clone Hero installed successfully";
        } else {
            detail = "Clone Hero install failed (" + status + "): "
                    + (detail == null ? "no detail from Android" : detail);
        }
        String visible = detail;
        if (!save(context, status, detail, false, -1)) {
            visible += "; RiffBoot could not save the result";
        }
        InstallEventStore.offer(new InstallEventStore.Event(status, visible, null, -1));
        wakeLauncher(context);
    }

    private static boolean save(
            Context context, int code, String value, boolean needsConfirmation, int sessionId) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit()
                .putString(KEY_INSTALL_MESSAGE, value)
                .putInt(KEY_INSTALL_CODE, code)
                .putBoolean(KEY_INSTALL_NEEDS_CONFIRMATION, needsConfirmation)
                .putInt(KEY_INSTALL_SESSION, sessionId)
                .putBoolean(KEY_INSTALL_COMMITTED,
                        code == PackageInstaller.STATUS_PENDING_USER_ACTION)
                .commit();
    }

    private static void wakeLauncher(Context context) {
        Intent launcher = new Intent(context, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        try {
            context.startActivity(launcher);
        } catch (RuntimeException ignored) {
            // Background starts may be restricted. HOME consumes the persisted result on return.
        }
    }

    @SuppressWarnings("deprecation")
    private static Intent getConfirmationIntent(Intent intent) {
        if (Build.VERSION.SDK_INT >= 33) {
            return intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class);
        }
        return intent.getParcelableExtra(Intent.EXTRA_INTENT);
    }

}
