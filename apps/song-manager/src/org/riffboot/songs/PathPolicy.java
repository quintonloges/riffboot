package org.riffboot.songs;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

/** Converts untrusted relative paths to safe descendants of a staging root. */
public final class PathPolicy {
    private PathPolicy() {}

    public static String normalizeRelative(String supplied) {
        if (supplied == null || supplied.isEmpty() || supplied.length() > 2048) {
            throw new IllegalArgumentException("A relative file path is required");
        }
        if (supplied.indexOf('\\') >= 0 || supplied.indexOf('\0') >= 0
                || supplied.startsWith("/") || supplied.endsWith("/")) {
            throw new IllegalArgumentException("The path is not a safe relative path");
        }
        String[] raw = supplied.split("/", -1);
        if (raw.length > ImportLimits.MAX_DEPTH) {
            throw new IllegalArgumentException("The folder nesting exceeds the limit");
        }
        List<String> clean = new ArrayList<>();
        for (String part : raw) {
            validateName(part);
            clean.add(part);
        }
        return String.join("/", clean);
    }

    public static void validateName(String name) {
        if (name == null || name.isEmpty() || name.length() > ImportLimits.MAX_NAME_CHARS
                || ".".equals(name) || "..".equals(name)
                || name.indexOf('/') >= 0 || name.indexOf('\\') >= 0
                || name.indexOf('\0') >= 0) {
            throw new IllegalArgumentException("An item has an unsafe or overlong name");
        }
        for (int i = 0; i < name.length(); i++) {
            char value = name.charAt(i);
            if (Character.isISOControl(value)) {
                throw new IllegalArgumentException("An item name contains control characters");
            }
        }
    }

    public static File resolveUnder(File root, String relative) throws IOException {
        String normalized = normalizeRelative(relative);
        File canonicalRoot = root.getCanonicalFile();
        File result = new File(canonicalRoot, normalized).getCanonicalFile();
        String prefix = canonicalRoot.getPath() + File.separator;
        if (!result.getPath().startsWith(prefix)) {
            throw new IOException("Path escaped the import staging directory");
        }
        return result;
    }
}
