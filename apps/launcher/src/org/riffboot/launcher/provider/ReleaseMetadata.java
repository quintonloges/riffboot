package org.riffboot.launcher.provider;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Collections;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/** Immutable metadata whose values are copied from the named official source page. */
public final class ReleaseMetadata {
    private final String versionName;
    private final String packageName;
    private final String downloadUrl;
    private final String sourcePageUrl;
    private final String eulaUrl;
    private final String checksumAlgorithm;
    private final String checksum;
    private final String checksumProvenance;
    private final String sha256Status;
    private final String capturedDate;
    private final Set<String> downloadHosts;

    public ReleaseMetadata(
            String versionName,
            String packageName,
            String downloadUrl,
            String sourcePageUrl,
            String eulaUrl,
            String checksumAlgorithm,
            String checksum,
            String checksumProvenance,
            String sha256Status,
            String capturedDate,
            String... downloadHosts) {
        this.versionName = requireText(versionName, "versionName");
        this.packageName = requireText(packageName, "packageName");
        this.downloadUrl = requireHttps(downloadUrl, "downloadUrl");
        this.sourcePageUrl = requireHttps(sourcePageUrl, "sourcePageUrl");
        this.eulaUrl = requireHttps(eulaUrl, "eulaUrl");
        this.checksumAlgorithm = requireText(checksumAlgorithm, "checksumAlgorithm");
        this.checksum = requireText(checksum, "checksum").toLowerCase(Locale.US);
        this.checksumProvenance = requireText(checksumProvenance, "checksumProvenance");
        this.sha256Status = requireText(sha256Status, "sha256Status");
        this.capturedDate = requireText(capturedDate, "capturedDate");
        int checksumLength;
        if ("SHA-1".equalsIgnoreCase(this.checksumAlgorithm)) {
            checksumLength = 40;
            if (!"not_published".equals(this.sha256Status)) {
                throw new IllegalArgumentException(
                        "sha256Status must be not_published when only SHA-1 is recorded");
            }
        } else if ("SHA-256".equalsIgnoreCase(this.checksumAlgorithm)) {
            checksumLength = 64;
        } else {
            throw new IllegalArgumentException("Unsupported checksum algorithm");
        }
        if (this.checksum.length() != checksumLength
                || !this.checksum.matches("[0-9a-f]+")) {
            throw new IllegalArgumentException("Checksum does not match its algorithm");
        }
        HashSet<String> hosts = new HashSet<>();
        for (String host : downloadHosts) {
            hosts.add(requireText(host, "downloadHost").toLowerCase(Locale.US));
        }
        if (hosts.isEmpty()) {
            throw new IllegalArgumentException("At least one download host is required");
        }
        this.downloadHosts = Collections.unmodifiableSet(hosts);
        if (!isAllowedDownloadUrl(downloadUrl)) {
            throw new IllegalArgumentException("Initial URL host is not allowlisted");
        }
    }

    public String versionName() { return versionName; }
    public String packageName() { return packageName; }
    public String downloadUrl() { return downloadUrl; }
    public String sourcePageUrl() { return sourcePageUrl; }
    public String eulaUrl() { return eulaUrl; }
    public String checksumAlgorithm() { return checksumAlgorithm; }
    public String checksum() { return checksum; }
    public String checksumProvenance() { return checksumProvenance; }
    public String sha256Status() { return sha256Status; }
    public String capturedDate() { return capturedDate; }

    public boolean isAllowedDownloadUrl(String value) {
        try {
            URI uri = new URI(value);
            return "https".equalsIgnoreCase(uri.getScheme())
                    && uri.getHost() != null
                    && uri.getUserInfo() == null
                    && (uri.getPort() == -1 || uri.getPort() == 443)
                    && downloadHosts.contains(uri.getHost().toLowerCase(Locale.US));
        } catch (URISyntaxException e) {
            return false;
        }
    }

    private static String requireHttps(String value, String label) {
        String result = requireText(value, label);
        try {
            URI uri = new URI(result);
            if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost() == null) {
                throw new IllegalArgumentException(label + " must be an absolute HTTPS URL");
            }
        } catch (URISyntaxException e) {
            throw new IllegalArgumentException(label + " is not a valid URL", e);
        }
        return result;
    }

    private static String requireText(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + " is required");
        }
        return value;
    }
}
