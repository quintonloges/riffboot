package org.riffboot.launcher;

/** Pure boot-attempt policy. Persistence is deliberately owned by the caller. */
public final class BootPolicy {
    public static final long UNKNOWN_BOOT = -1L;

    private BootPolicy() {}

    public static boolean shouldAttempt(boolean enabled, long currentBoot, long consumedBoot) {
        return enabled && currentBoot >= 0 && currentBoot != consumedBoot;
    }
}
