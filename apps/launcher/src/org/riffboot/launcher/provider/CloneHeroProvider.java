package org.riffboot.launcher.provider;

import java.io.IOException;
import java.io.InputStream;
import java.util.Properties;

/**
 * Parser for the single reviewed release record in the launcher's assets.
 * Updating that record requires checking the official release and EULA pages.
 */
public final class CloneHeroProvider {
    public static final String ASSET_NAME = "clonehero-release.properties";

    private CloneHeroProvider() {}

    public static ReleaseMetadata load(InputStream input) throws IOException {
        Properties values = new Properties();
        values.load(input);
        return new ReleaseMetadata(
                required(values, "version_name"),
                required(values, "package_name"),
                required(values, "download_url"),
                required(values, "source_page_url"),
                required(values, "eula_url"),
                required(values, "checksum_algorithm"),
                required(values, "checksum"),
                required(values, "checksum_provenance"),
                required(values, "sha256_status"),
                required(values, "captured_date"),
                "github.com",
                "objects.githubusercontent.com",
                "release-assets.githubusercontent.com");
    }

    private static String required(Properties values, String key) throws IOException {
        String value = values.getProperty(key);
        if (value == null || value.trim().isEmpty()) {
            throw new IOException("Release metadata is missing " + key);
        }
        return value.trim();
    }
}
