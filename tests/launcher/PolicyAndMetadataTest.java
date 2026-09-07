package org.riffboot.launcher;

import org.riffboot.launcher.provider.CloneHeroProvider;
import org.riffboot.launcher.provider.ReleaseMetadata;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.file.Files;
import java.security.MessageDigest;

public final class PolicyAndMetadataTest {
    public static void main(String[] args) throws Exception {
        check(!BootPolicy.shouldAttempt(false, 8, 7), "disabled startup must not run");
        check(!BootPolicy.shouldAttempt(true, BootPolicy.UNKNOWN_BOOT, 7),
                "unknown boot must fail safe");
        check(!BootPolicy.shouldAttempt(true, 8, 8), "consumed boot must not repeat");
        check(BootPolicy.shouldAttempt(true, 9, 8), "new boot should get one attempt");

        check(args.length == 1, "release metadata asset path required");
        ReleaseMetadata release;
        try (FileInputStream input = new FileInputStream(args[0])) {
            release = CloneHeroProvider.load(input);
        }
        check("com.srylain.CloneHero".equals(release.packageName()), "package identity");
        check("not_published".equals(release.sha256Status()), "honest SHA-256 status");
        check(release.isAllowedDownloadUrl(release.downloadUrl()), "official URL allowed");
        check(release.isAllowedDownloadUrl(
                "https://release-assets.githubusercontent.com/file"), "redirect host allowed");
        check(!release.isAllowedDownloadUrl("http://github.com/file"), "HTTP rejected");
        check(!release.isAllowedDownloadUrl("https://github.com.evil.invalid/file"),
                "host suffix attack rejected");
        check(!release.isAllowedDownloadUrl("https://attacker@github.com/file"),
                "userinfo URL rejected");
        check(!release.isAllowedDownloadUrl("https://github.com:8443/file"),
                "unexpected port rejected");
        check(!release.isAllowedDownloadUrl("https://example.com/file"),
                "unlisted host rejected");
        check(ReleaseVersion.matches("1.1.0.6142-final", "v1.1.0.6142"),
                "publisher and APK version forms match");
        check(!ReleaseVersion.matches("1.1.0.6135", "v1.1.0.6142"),
                "older release does not match");
        testMissingMetadataFailsClosed();

        testDownloadCancellation();
        testBadChecksumDeletesPartial();
        testUntrustedRedirectFailsClosed();
        System.out.println("PolicyAndMetadataTest: PASS");
    }

    private static void testMissingMetadataFailsClosed() throws Exception {
        try {
            CloneHeroProvider.load(new ByteArrayInputStream(
                    "version_name=v1\n".getBytes("ISO-8859-1")));
            throw new AssertionError("incomplete release metadata was accepted");
        } catch (IOException expected) {
            // expected
        }
    }

    private static void testDownloadCancellation() throws Exception {
        byte[] payload = "cancel me".getBytes("UTF-8");
        ReleaseMetadata metadata = testMetadata(sha1(payload));
        SafeDownloader downloader = new SafeDownloader(
                url -> new FakeConnection(url, 200, payload, null));
        downloader.cancel();
        File directory = Files.createTempDirectory("riffboot-cancel-").toFile();
        File destination = new File(directory, "game.apk");
        expectIOException(() -> downloader.download(metadata, destination, (done, total) -> {}),
                "cancelled download");
        check(!destination.exists(), "cancel leaves no completed artifact");
        check(!new File(directory, "game.apk.part").exists(), "cancel removes partial artifact");
        directory.delete();
    }

    private static void testBadChecksumDeletesPartial() throws Exception {
        byte[] payload = "untrusted bytes".getBytes("UTF-8");
        ReleaseMetadata metadata = testMetadata("0000000000000000000000000000000000000000");
        SafeDownloader downloader = new SafeDownloader(
                url -> new FakeConnection(url, 200, payload, null));
        File directory = Files.createTempDirectory("riffboot-checksum-").toFile();
        File destination = new File(directory, "game.apk");
        expectIOException(() -> downloader.download(metadata, destination, (done, total) -> {}),
                "checksum mismatch");
        check(!destination.exists(), "bad checksum leaves no completed artifact");
        check(!new File(directory, "game.apk.part").exists(), "bad checksum removes partial");
        directory.delete();
    }

    private static void testUntrustedRedirectFailsClosed() throws Exception {
        ReleaseMetadata metadata = testMetadata("0000000000000000000000000000000000000000");
        SafeDownloader downloader = new SafeDownloader(
                url -> new FakeConnection(url, 302, new byte[0], "https://example.com/game.apk"));
        File directory = Files.createTempDirectory("riffboot-redirect-").toFile();
        expectIOException(() -> downloader.download(
                metadata, new File(directory, "game.apk"), (done, total) -> {}),
                "untrusted redirect");
        directory.delete();
    }

    private static ReleaseMetadata testMetadata(String checksum) {
        return new ReleaseMetadata(
                "v1", "com.srylain.CloneHero", "https://github.com/game.apk",
                "https://clonehero.net/releases/v1/", "https://clonehero.net/eula/",
                "SHA-1", checksum, "test", "not_published", "2026-09-05",
                "github.com", "release-assets.githubusercontent.com");
    }

    private static String sha1(byte[] value) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-1").digest(value);
        StringBuilder result = new StringBuilder();
        for (byte item : digest) result.append(String.format("%02x", item & 0xff));
        return result.toString();
    }

    private static void expectIOException(ThrowingRunnable action, String message) throws Exception {
        try {
            action.run();
            throw new AssertionError("Expected IOException for " + message);
        } catch (IOException expected) {
            // expected
        }
    }

    private interface ThrowingRunnable {
        void run() throws Exception;
    }

    private static final class FakeConnection extends HttpURLConnection {
        private final int status;
        private final byte[] payload;
        private final String location;

        FakeConnection(URL url, int status, byte[] payload, String location) {
            super(url);
            this.status = status;
            this.payload = payload;
            this.location = location;
        }

        @Override public int getResponseCode() { return status; }
        @Override public String getHeaderField(String name) {
            return "Location".equalsIgnoreCase(name) ? location : null;
        }
        @Override public long getContentLengthLong() { return payload.length; }
        @Override public ByteArrayInputStream getInputStream() {
            return new ByteArrayInputStream(payload);
        }
        @Override public void disconnect() {}
        @Override public boolean usingProxy() { return false; }
        @Override public void connect() {}
    }

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
