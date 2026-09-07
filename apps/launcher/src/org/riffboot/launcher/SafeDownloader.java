package org.riffboot.launcher;

import org.riffboot.launcher.provider.ReleaseMetadata;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;

final class SafeDownloader {
    static final long MAX_BYTES = 1024L * 1024L * 1024L;
    static final long MAX_DURATION_NANOS = 15L * 60L * 1_000_000_000L;
    private static final int MAX_REDIRECTS = 5;
    private final AtomicBoolean cancelled = new AtomicBoolean();
    private final ConnectionFactory connections;

    interface ConnectionFactory {
        HttpURLConnection open(URL url) throws IOException;
    }

    SafeDownloader() {
        this(url -> (HttpURLConnection) url.openConnection());
    }

    SafeDownloader(ConnectionFactory connections) {
        this.connections = connections;
    }

    interface Progress {
        void onProgress(long downloaded, long total);
    }

    void cancel() {
        cancelled.set(true);
    }

    File download(ReleaseMetadata release, File destination, Progress progress)
            throws IOException {
        File partial = new File(destination.getParentFile(), destination.getName() + ".part");
        if (partial.exists() && !partial.delete()) {
            throw new IOException("Could not clear an earlier partial download");
        }
        if (destination.exists() && !destination.delete()) {
            throw new IOException("Could not clear an earlier downloaded artifact");
        }
        if (cancelled.get()) {
            throw new IOException("Download cancelled");
        }

        HttpURLConnection connection = null;
        long started = System.nanoTime();
        try {
            URL current = new URL(release.downloadUrl());
            for (int redirects = 0; ; redirects++) {
                checkTimeLimit(started);
                if (!release.isAllowedDownloadUrl(current.toString())) {
                    throw new IOException("Download redirected to a host RiffBoot does not trust");
                }
                connection = connections.open(current);
                connection.setInstanceFollowRedirects(false);
                connection.setConnectTimeout(15_000);
                connection.setReadTimeout(30_000);
                connection.setRequestProperty("Accept", "application/vnd.android.package-archive, application/octet-stream");
                connection.setRequestProperty("User-Agent", "RiffBoot/1");
                int status = connection.getResponseCode();
                if (status >= 300 && status <= 399) {
                    if (redirects >= MAX_REDIRECTS) {
                        throw new IOException("Too many download redirects");
                    }
                    String location = connection.getHeaderField("Location");
                    if (location == null) {
                        throw new IOException("Download redirect had no destination");
                    }
                    current = new URL(current, location);
                    connection.disconnect();
                    connection = null;
                    continue;
                }
                if (status != HttpURLConnection.HTTP_OK) {
                    throw new IOException("Official download returned HTTP " + status);
                }
                break;
            }

            long total = connection.getContentLengthLong();
            if (total > MAX_BYTES) {
                throw new IOException("Download is larger than the 1 GiB safety limit");
            }
            MessageDigest digest = digest(release.checksumAlgorithm());
            long downloaded = 0;
            byte[] buffer = new byte[64 * 1024];
            try (BufferedInputStream input = new BufferedInputStream(connection.getInputStream());
                 FileOutputStream output = new FileOutputStream(partial)) {
                int count;
                while ((count = input.read(buffer)) != -1) {
                    checkTimeLimit(started);
                    if (cancelled.get()) {
                        throw new IOException("Download cancelled");
                    }
                    downloaded += count;
                    if (downloaded > MAX_BYTES) {
                        throw new IOException("Download exceeded the 1 GiB safety limit");
                    }
                    output.write(buffer, 0, count);
                    digest.update(buffer, 0, count);
                    progress.onProgress(downloaded, total);
                }
                output.getFD().sync();
            }
            String actual = hex(digest.digest());
            if (!actual.equalsIgnoreCase(release.checksum())) {
                throw new IOException(release.checksumAlgorithm() + " integrity check failed");
            }
            if (!partial.renameTo(destination)) {
                throw new IOException("Could not finalize the verified download");
            }
            return destination;
        } finally {
            if (connection != null) {
                connection.disconnect();
            }
            if (partial.exists()) {
                // A failed or cancelled artifact must never be offered to PackageInstaller.
                partial.delete();
            }
        }
    }

    private static void checkTimeLimit(long started) throws IOException {
        if (System.nanoTime() - started > MAX_DURATION_NANOS) {
            throw new IOException("Download exceeded the 15 minute safety limit");
        }
    }

    private static MessageDigest digest(String name) throws IOException {
        try {
            return MessageDigest.getInstance(name);
        } catch (NoSuchAlgorithmException e) {
            throw new IOException("Unsupported checksum algorithm " + name, e);
        }
    }

    private static String hex(byte[] bytes) {
        StringBuilder result = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) {
            result.append(String.format(Locale.US, "%02x", value & 0xff));
        }
        return result.toString();
    }
}
