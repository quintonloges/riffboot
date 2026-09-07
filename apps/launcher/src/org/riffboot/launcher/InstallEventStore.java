package org.riffboot.launcher;

import android.content.Intent;

/** Process-local handoff for PackageInstaller's non-persistable confirmation intent. */
final class InstallEventStore {
    static final class Event {
        final int code;
        final String message;
        final Intent confirmation;
        final int sessionId;

        Event(int code, String message, Intent confirmation, int sessionId) {
            this.code = code;
            this.message = message;
            this.confirmation = confirmation;
            this.sessionId = sessionId;
        }
    }

    private static Event event;

    private InstallEventStore() {}

    static synchronized void offer(Event value) {
        event = value;
    }

    static synchronized Event take() {
        Event result = event;
        event = null;
        return result;
    }
}
