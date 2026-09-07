package org.riffboot.songs;

/** Shared limits for untrusted USB and browser input. */
public final class ImportLimits {
    public static final int MAX_FILES = 5000;
    public static final int MAX_ENTRIES = 10000;
    public static final int MAX_DEPTH = 12;
    public static final int MAX_NAME_CHARS = 128;
    public static final long MAX_FILE_BYTES = 2L * 1024 * 1024 * 1024;
    public static final long MAX_BATCH_BYTES = 20L * 1024 * 1024 * 1024;
    public static final int MAX_HTTP_HEADER_BYTES = 16 * 1024;
    public static final int SOCKET_TIMEOUT_MS = 15_000;
    public static final long SESSION_TIMEOUT_MS = 15L * 60 * 1000;

    private ImportLimits() {}
}
