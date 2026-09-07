package org.riffboot.songs;

import java.io.File;
import java.io.IOException;
import java.net.InetAddress;
import java.nio.file.Files;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Socket;
import java.net.SocketException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public final class TestRunner {
    private static int assertions;

    public static void main(String[] args) throws Exception {
        acceptsNestedSongPaths();
        rejectsTraversalAndAmbiguousPaths();
        confinesCanonicalPaths();
        classifiesLanAddresses();
        validatesBrowserAuthority();
        parsesStrictHttpFraming();
        commitsAndDiscardsStoreBatches();
        browserMutationTests();
        rejectsSymlinkedStorageRoot();
        System.out.println("songs: " + assertions + " assertions passed");
    }

    private static void acceptsNestedSongPaths() {
        equal("Album/Song/song.ini", PathPolicy.normalizeRelative("Album/Song/song.ini"));
        equal("Beyoncé/track.ogg", PathPolicy.normalizeRelative("Beyoncé/track.ogg"));
    }

    private static void rejectsTraversalAndAmbiguousPaths() {
        rejects(() -> PathPolicy.normalizeRelative("../secret"));
        rejects(() -> PathPolicy.normalizeRelative("songs/../../secret"));
        rejects(() -> PathPolicy.normalizeRelative("/absolute/song.ini"));
        rejects(() -> PathPolicy.normalizeRelative("folder\\song.ini"));
        rejects(() -> PathPolicy.normalizeRelative("folder//song.ini"));
        rejects(() -> PathPolicy.normalizeRelative("folder/./song.ini"));
        StringBuilder deep = new StringBuilder();
        for (int i = 0; i <= ImportLimits.MAX_DEPTH; i++) {
            if (i > 0) deep.append('/');
            deep.append('x');
        }
        rejects(() -> PathPolicy.normalizeRelative(deep.toString()));
    }

    private static void confinesCanonicalPaths() throws Exception {
        File root = Files.createTempDirectory("riffboot-path-test").toFile();
        File outside = Files.createTempDirectory("riffboot-outside-test").toFile();
        try {
            equal(new File(root, "Artist/Song/notes.chart").getCanonicalPath(),
                    PathPolicy.resolveUnder(root, "Artist/Song/notes.chart").getCanonicalPath());
            try {
                Files.createSymbolicLink(new File(root, "escape").toPath(), outside.toPath());
                rejectsIo(() -> PathPolicy.resolveUnder(root, "escape/song.ini"));
            } catch (UnsupportedOperationException | IOException e) {
                // Some host filesystems disable symlinks; lexical traversal is still tested above.
            }
        } finally {
            try {
                Files.deleteIfExists(new File(root, "escape").toPath());
            } catch (IOException ignored) {
            }
            root.delete();
            outside.delete();
        }
    }

    private static void classifiesLanAddresses() throws Exception {
        truth(PrivateNetwork.isPrivateIpv4(InetAddress.getByName("10.0.0.5")));
        truth(PrivateNetwork.isPrivateIpv4(InetAddress.getByName("172.16.2.3")));
        truth(PrivateNetwork.isPrivateIpv4(InetAddress.getByName("172.31.255.254")));
        truth(PrivateNetwork.isPrivateIpv4(InetAddress.getByName("192.168.1.2")));
        falsity(PrivateNetwork.isPrivateIpv4(InetAddress.getByName("172.32.0.1")));
        falsity(PrivateNetwork.isPrivateIpv4(InetAddress.getByName("8.8.8.8")));
        falsity(PrivateNetwork.isPrivateIpv4(InetAddress.getByName("127.0.0.1")));
        falsity(PrivateNetwork.isPrivateIpv4(InetAddress.getByName("169.254.1.2")));
        falsity(PrivateNetwork.isPrivateIpv4(InetAddress.getByName("::1")));
    }

    private static void validatesBrowserAuthority() {
        String authority = "192.168.1.7:32000";
        truth(PrivateNetwork.hostAllowed("192.168.1.7:32000", authority));
        falsity(PrivateNetwork.hostAllowed("attacker.example", authority));
        falsity(PrivateNetwork.hostAllowed("192.168.1.7", authority));
        truth(PrivateNetwork.originAllowed(null, authority));
        truth(PrivateNetwork.originAllowed("http://192.168.1.7:32000", authority));
        falsity(PrivateNetwork.originAllowed("https://attacker.example", authority));
        falsity(PrivateNetwork.originAllowed("null", authority));
    }

    private static void parsesStrictHttpFraming() throws Exception {
        LanHttpServer.Request request = request("POST /token/file?path=Song%2Fsong.ini HTTP/1.1\r\n"
                + "Host: 192.168.1.7:32000\r\nContent-Length: 12\r\n"
                + "Content-Type: application/octet-stream\r\n\r\n");
        equal("POST", request.method);
        equal("/token/file?path=Song%2Fsong.ini", request.target);
        truth(request.contentLength() == 12);
        rejectsIo(() -> request("GET /token/ HTTP/1.1\r\nHost: one\r\nHost: two\r\n\r\n"));
        rejectsIo(() -> request("POST /token/file?path=x HTTP/1.1\r\nHost: one\r\n"
                + "Transfer-Encoding: chunked\r\n\r\n"));
        StringBuilder oversized = new StringBuilder("GET / HTTP/1.1\r\nX: ");
        for (int i = 0; i < ImportLimits.MAX_HTTP_HEADER_BYTES; i++) oversized.append('a');
        rejectsIo(() -> request(oversized.append("\r\n\r\n").toString()));
    }

    private static LanHttpServer.Request request(String value) throws IOException {
        return LanHttpServer.Request.read(new ByteArrayInputStream(
                value.getBytes(StandardCharsets.ISO_8859_1)));
    }

    private static void browserMutationTests() throws Exception {
        try {
            commitsBrowserBatchAfterClientDisconnect();
            discardsFailedBrowserBatch();
        } catch (SocketException e) {
            if (e.getMessage() != null && e.getMessage().contains("Operation not permitted")) {
                System.out.println("songs: SKIP loopback mutation tests (sandbox blocks sockets)");
                return;
            }
            throw e;
        }
    }

    private static void commitsAndDiscardsStoreBatches() throws Exception {
        File temp = Files.createTempDirectory("riffboot-store-test").toFile();
        try {
            SongStore store = new SongStore(new File(temp, "RiffBoot"));
            File first = store.prepareStage();
            File source = new File(first, "Pack/Song/song.ini");
            truth(source.getParentFile().mkdirs());
            Files.write(source.toPath(), "[Song]\nname = Test\n".getBytes(StandardCharsets.UTF_8));
            File keep = new File(temp, "RiffBoot/Songs/Existing/song.ini");
            truth(keep.getParentFile().mkdirs());
            Files.write(keep.toPath(), "keep".getBytes(StandardCharsets.UTF_8));

            File committed = store.commit(first, "USB Import");
            truth(new File(committed, "Imported/Pack/Song/song.ini").isFile());
            equal("keep", new String(Files.readAllBytes(keep.toPath()), StandardCharsets.UTF_8));
            truth(!first.exists());

            File failed = store.prepareStage();
            File partial = new File(failed, "Song/.part");
            truth(partial.getParentFile().mkdirs());
            Files.write(partial.toPath(), new byte[] {1, 2, 3});
            store.discard(failed);
            truth(!failed.exists());
            truth(keep.isFile());
        } finally {
            deleteTestTree(temp);
        }
    }

    private static void commitsBrowserBatchAfterClientDisconnect() throws Exception {
        File temp = Files.createTempDirectory("riffboot-lan-test").toFile();
        try {
            SongStore store = new SongStore(new File(temp, "RiffBoot"));
            File stage = store.prepareStage();
            RecordingListener listener = new RecordingListener();
            LanHttpServer server = LanHttpServer.forLoopbackTest(store, stage, listener);
            URI url = URI.create(server.start());
            String authority = "127.0.0.1:" + url.getPort();
            String base = url.getRawPath();

            contains(exchange(url.getPort(), "GET", "/wrong/", authority, null, null), "404");
            contains(exchange(url.getPort(), "GET", base, "attacker.example", null, null), "421");
            contains(exchange(url.getPort(), "GET", base, authority,
                    "http://attacker.example", null), "403");

            byte[] ini = "[Song]\nname = Test\n".getBytes(StandardCharsets.UTF_8);
            byte[] chart = "[Song]\n{\n}\n".getBytes(StandardCharsets.UTF_8);
            contains(exchange(url.getPort(), "POST", base + "file?path=Pack%2FSong%2Fsong.ini",
                    authority, "http://" + authority, ini), "201");
            contains(exchange(url.getPort(), "POST", base + "file?path=Pack%2FSong%2Fnotes.chart",
                    authority, "http://" + authority, chart), "201");

            Socket commit = new Socket("127.0.0.1", url.getPort());
            commit.setSoLinger(true, 0);
            OutputStream output = commit.getOutputStream();
            output.write(requestBytes("POST", base + "commit", authority,
                    "http://" + authority, new byte[0]));
            output.flush();
            commit.close();

            truth(listener.committed.await(5, TimeUnit.SECONDS));
            truth(listener.destination != null);
            truth(listener.files == 2);
            truth(listener.bytes == ini.length + chart.length);
            File imported = new File(listener.destination, "Imported/Pack/Song/song.ini");
            truth(imported.isFile());
            equal("[Song]\nname = Test\n",
                    new String(Files.readAllBytes(imported.toPath()), StandardCharsets.UTF_8));
            truth(!stage.exists());
            rejectsIo(() -> {
                try (Socket ignored = new Socket("127.0.0.1", url.getPort())) {
                }
            });
        } finally {
            deleteTestTree(temp);
        }
    }

    private static void discardsFailedBrowserBatch() throws Exception {
        File temp = Files.createTempDirectory("riffboot-lan-partial-test").toFile();
        try {
            SongStore store = new SongStore(new File(temp, "RiffBoot"));
            File stage = store.prepareStage();
            RecordingListener listener = new RecordingListener();
            LanHttpServer server = LanHttpServer.forLoopbackTest(store, stage, listener);
            URI url = URI.create(server.start());
            String authority = "127.0.0.1:" + url.getPort();
            Socket partial = new Socket("127.0.0.1", url.getPort());
            OutputStream output = partial.getOutputStream();
            String headers = "POST " + url.getRawPath() + "file?path=Song%2Fnotes.chart HTTP/1.1\r\n"
                    + "Host: " + authority + "\r\nOrigin: http://" + authority + "\r\n"
                    + "Content-Type: application/octet-stream\r\nContent-Length: 100\r\n\r\n";
            output.write(headers.getBytes(StandardCharsets.ISO_8859_1));
            output.write("short".getBytes(StandardCharsets.UTF_8));
            output.flush();
            partial.close();
            server.stop("test stop");
            truth(listener.stopped.await(2, TimeUnit.SECONDS));
            truth(!stage.exists());
            File[] playable = new File(temp, "RiffBoot/Songs").listFiles();
            truth(playable != null && playable.length == 0);
        } finally {
            deleteTestTree(temp);
        }
    }

    private static void rejectsSymlinkedStorageRoot() throws Exception {
        File temp = Files.createTempDirectory("riffboot-store-link-test").toFile();
        try {
            File actual = new File(temp, "actual");
            truth(actual.mkdir());
            File link = new File(temp, "RiffBoot");
            try {
                Files.createSymbolicLink(link.toPath(), actual.toPath());
                SongStore store = new SongStore(link);
                rejectsIo(store::prepareStage);
            } catch (UnsupportedOperationException e) {
                // The storage confinement test requires host symlink support.
            }
        } finally {
            deleteTestTree(temp);
        }
    }

    private static String exchange(int port, String method, String target, String host,
            String origin, byte[] body) throws IOException {
        try (Socket socket = new Socket("127.0.0.1", port)) {
            socket.setSoTimeout(5000);
            OutputStream output = socket.getOutputStream();
            output.write(requestBytes(method, target, host, origin, body));
            output.flush();
            InputStream input = socket.getInputStream();
            ByteArrayOutputStream response = new ByteArrayOutputStream();
            byte[] buffer = new byte[4096];
            int count;
            while ((count = input.read(buffer)) != -1) {
                response.write(buffer, 0, count);
            }
            return response.toString(StandardCharsets.UTF_8.name());
        }
    }

    private static byte[] requestBytes(String method, String target, String host,
            String origin, byte[] body) {
        byte[] content = body == null ? new byte[0] : body;
        String headers = method + " " + target + " HTTP/1.1\r\nHost: " + host + "\r\n"
                + (origin == null ? "" : "Origin: " + origin + "\r\n")
                + ("POST".equals(method) ? "Content-Type: application/octet-stream\r\n"
                        + "Content-Length: " + content.length + "\r\n" : "")
                + "Connection: close\r\n\r\n";
        byte[] prefix = headers.getBytes(StandardCharsets.ISO_8859_1);
        byte[] result = new byte[prefix.length + content.length];
        System.arraycopy(prefix, 0, result, 0, prefix.length);
        System.arraycopy(content, 0, result, prefix.length, content.length);
        return result;
    }

    private static void contains(String value, String expected) {
        assertions++;
        if (!value.contains(expected)) {
            throw new AssertionError("Expected response to contain " + expected + ": " + value);
        }
    }

    private static void deleteTestTree(File file) throws IOException {
        if (!Files.isSymbolicLink(file.toPath()) && file.isDirectory()) {
            File[] children = file.listFiles();
            if (children != null) {
                for (File child : children) deleteTestTree(child);
            }
        }
        Files.deleteIfExists(file.toPath());
    }

    private static final class RecordingListener implements LanHttpServer.Listener {
        final CountDownLatch stopped = new CountDownLatch(1);
        final CountDownLatch committed = new CountDownLatch(1);
        volatile File destination;
        volatile int files;
        volatile long bytes;

        @Override
        public void onStopped(String message) {
            stopped.countDown();
        }

        @Override
        public void onCommitted(File result, int count, long total) {
            destination = result;
            files = count;
            bytes = total;
            committed.countDown();
        }
    }

    private static void equal(String expected, String actual) {
        assertions++;
        if (!expected.equals(actual)) {
            throw new AssertionError("Expected " + expected + ", got " + actual);
        }
    }

    private static void truth(boolean value) {
        assertions++;
        if (!value) throw new AssertionError("Expected true");
    }

    private static void falsity(boolean value) {
        assertions++;
        if (value) throw new AssertionError("Expected false");
    }

    private static void rejects(Throwing action) {
        assertions++;
        try {
            action.run();
            throw new AssertionError("Expected IllegalArgumentException");
        } catch (IllegalArgumentException expected) {
        } catch (Exception e) {
            throw new AssertionError("Unexpected exception", e);
        }
    }

    private static void rejectsIo(Throwing action) {
        assertions++;
        try {
            action.run();
            throw new AssertionError("Expected IOException");
        } catch (IOException expected) {
        } catch (Exception e) {
            throw new AssertionError("Unexpected exception", e);
        }
    }

    private interface Throwing {
        void run() throws Exception;
    }
}
