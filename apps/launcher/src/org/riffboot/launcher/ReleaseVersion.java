package org.riffboot.launcher;

import java.util.Locale;

/** Conservative comparison between a publisher release label and an APK version name. */
public final class ReleaseVersion {
    private ReleaseVersion() {}

    public static boolean matches(String installed, String reviewed) {
        if (installed == null || reviewed == null) return false;
        return normalize(installed).equals(normalize(reviewed));
    }

    private static String normalize(String value) {
        String result = value.trim().toLowerCase(Locale.US);
        if (result.startsWith("v")) result = result.substring(1);
        if (result.endsWith("-final")) result = result.substring(0, result.length() - 6);
        return result;
    }
}
