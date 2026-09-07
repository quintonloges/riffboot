package org.riffboot.songs;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** A deliberately small, single-session HTTP upload server. */
final class LanHttpServer {
    interface Listener {
        void onStopped(String message);
        void onCommitted(File destination, int files, long bytes);
    }

    private final InetAddress address;
    private final SongStore store;
    private final File stage;
    private final Listener listener;
    private final boolean allowLoopbackForTest;
    private final String token;
    private final Object stateLock = new Object();
    private final Set<String> reservedPaths = new HashSet<>();
    private final Set<String> stagedDirectories = new HashSet<>();
    private final Set<Socket> connections = new HashSet<>();
    private final ThreadPoolExecutor workers = new ThreadPoolExecutor(2, 2, 0L,
            TimeUnit.MILLISECONDS, new ArrayBlockingQueue<>(4));
    private volatile boolean running;
    private ServerSocket serverSocket;
    private Thread acceptThread;
    private long deadline;
    private long reservedBytes;
    private long completedBytes;
    private int activeUploads;
    private int completedFiles;

    LanHttpServer(InetAddress address, SongStore store, File stage, Listener listener) {
        this(address, store, stage, listener, false);
    }

    private LanHttpServer(InetAddress address, SongStore store, File stage, Listener listener,
            boolean allowLoopbackForTest) {
        if (!PrivateNetwork.isPrivateIpv4(address)
                && !(allowLoopbackForTest && address.isLoopbackAddress())) {
            throw new IllegalArgumentException("LAN upload requires a private IPv4 address");
        }
        this.address = address;
        this.store = store;
        this.stage = stage;
        this.listener = listener;
        this.allowLoopbackForTest = allowLoopbackForTest;
        byte[] random = new byte[16];
        new SecureRandom().nextBytes(random);
        StringBuilder value = new StringBuilder(32);
        for (byte item : random) {
            value.append(String.format(Locale.US, "%02x", item & 0xff));
        }
        token = value.toString();
    }

    static LanHttpServer forLoopbackTest(SongStore store, File stage, Listener listener)
            throws IOException {
        return new LanHttpServer(InetAddress.getByName("127.0.0.1"), store, stage, listener, true);
    }

    String start() throws IOException {
        serverSocket = new ServerSocket();
        try {
            serverSocket.setReuseAddress(false);
            serverSocket.bind(new InetSocketAddress(address, 0), 8);
            serverSocket.setSoTimeout(1000);
        } catch (IOException e) {
            closeServer();
            throw e;
        }
        running = true;
        deadline = System.currentTimeMillis() + ImportLimits.SESSION_TIMEOUT_MS;
        acceptThread = new Thread(this::acceptLoop, "RiffBoot-LAN-accept");
        acceptThread.start();
        return "http://" + authority() + "/" + token + "/";
    }

    int port() {
        ServerSocket socket = serverSocket;
        return socket == null ? -1 : socket.getLocalPort();
    }

    void stop(String message) {
        boolean notify;
        synchronized (stateLock) {
            notify = running;
            running = false;
            for (Socket connection : connections) {
                try {
                    connection.close();
                } catch (IOException ignored) {
                }
            }
        }
        closeServer();
        workers.shutdownNow();
        if (notify) {
            store.discard(stage);
            listener.onStopped(message);
        }
    }

    private void acceptLoop() {
        try {
            while (running) {
                if (System.currentTimeMillis() >= deadline) {
                    stop("LAN upload timed out after 15 minutes");
                    return;
                }
                try {
                    Socket socket = serverSocket.accept();
                    socket.setSoTimeout(ImportLimits.SOCKET_TIMEOUT_MS);
                    synchronized (stateLock) {
                        if (!running) {
                            socket.close();
                            continue;
                        }
                        connections.add(socket);
                    }
                    try {
                        workers.execute(() -> handle(socket));
                    } catch (RejectedExecutionException e) {
                        synchronized (stateLock) {
                            connections.remove(socket);
                        }
                        socket.close();
                    }
                } catch (SocketTimeoutException ignored) {
                }
            }
        } catch (IOException e) {
            if (running) {
                stop("LAN upload stopped: " + e.getMessage());
            }
        }
    }

    private void handle(Socket socket) {
        try (Socket connection = socket;
             InputStream input = new BufferedInputStream(connection.getInputStream());
             OutputStream output = new BufferedOutputStream(connection.getOutputStream())) {
            Request request = Request.read(input);
            String authority = authority();
            if (!PrivateNetwork.hostAllowed(request.headers.get("host"), authority)) {
                respond(output, 421, "Misdirected Request", "Host is not allowed", "text/plain; charset=utf-8");
                return;
            }
            if (!PrivateNetwork.originAllowed(request.headers.get("origin"), authority)) {
                respond(output, 403, "Forbidden", "Origin is not allowed", "text/plain; charset=utf-8");
                return;
            }
            if (!running) {
                respond(output, 410, "Gone", "This upload session has ended", "text/plain; charset=utf-8");
                return;
            }
            if ("GET".equals(request.method) && request.target.equals("/" + token + "/")) {
                respond(output, 200, "OK", page(), "text/html; charset=utf-8");
                return;
            }
            if ("POST".equals(request.method)
                    && request.target.startsWith("/" + token + "/file?path=")) {
                upload(request, input, output);
                return;
            }
            if ("POST".equals(request.method)
                    && request.target.equals("/" + token + "/commit")) {
                commit(request, output, socket);
                return;
            }
            respond(output, 404, "Not Found", "Unknown session path", "text/plain; charset=utf-8");
        } catch (SocketTimeoutException e) {
            // The connection is closed; the session itself remains usable.
        } catch (Exception e) {
            // Malformed or interrupted connections affect only this request.
        } finally {
            synchronized (stateLock) {
                connections.remove(socket);
            }
        }
    }

    private void upload(Request request, InputStream input, OutputStream output) throws IOException {
        long length = request.contentLength();
        String type = request.headers.get("content-type");
        if (length < 0 || length > ImportLimits.MAX_FILE_BYTES
                || type == null || !type.toLowerCase(Locale.US).startsWith("application/octet-stream")) {
            respond(output, 400, "Bad Request", "A bounded application/octet-stream Content-Length is required",
                    "text/plain; charset=utf-8");
            return;
        }
        String encoded = request.target.substring(request.target.indexOf("?path=") + 6);
        if (encoded.indexOf('&') >= 0 || encoded.isEmpty()) {
            respond(output, 400, "Bad Request", "Exactly one file path is required", "text/plain; charset=utf-8");
            return;
        }
        String relative;
        try {
            relative = PathPolicy.normalizeRelative(
                    URLDecoder.decode(encoded, StandardCharsets.UTF_8.name()));
        } catch (IllegalArgumentException e) {
            respond(output, 400, "Bad Request", e.getMessage(), "text/plain; charset=utf-8");
            return;
        }
        File destination = PathPolicy.resolveUnder(stage, relative);
        File partial = null;
        String rejection = null;
        synchronized (stateLock) {
            Set<String> newDirectories = newDirectories(relative);
            if (!running || completedFiles + activeUploads >= ImportLimits.MAX_FILES
                    || reservedBytes + length > ImportLimits.MAX_BATCH_BYTES
                    || reservedPaths.size() + stagedDirectories.size()
                            + newDirectories.size() >= ImportLimits.MAX_ENTRIES
                    || pathConflicts(relative)) {
                rejection = "The path conflicts or the batch limit was reached";
            } else {
                File parent = destination.getParentFile();
                if ((!parent.exists() && !parent.mkdirs()) || !parent.isDirectory()
                        || destination.exists()) {
                    rejection = "The destination path already exists or is invalid";
                } else {
                    // Re-resolve after creating parents so an existing symlink cannot redirect output.
                    destination = PathPolicy.resolveUnder(stage, relative);
                    partial = new File(parent, ".riffboot-part-" + UUID.randomUUID());
                    if (!partial.createNewFile()) {
                        rejection = "Could not create a staging file";
                    } else {
                        stagedDirectories.addAll(newDirectories);
                        reservedPaths.add(relative);
                        reservedBytes += length;
                        activeUploads++;
                    }
                }
            }
        }
        if (rejection != null) {
            respond(output, 409, "Conflict", rejection, "text/plain; charset=utf-8");
            return;
        }

        boolean success = false;
        try (FileOutputStream file = new FileOutputStream(partial)) {
            byte[] buffer = new byte[64 * 1024];
            long remaining = length;
            while (remaining > 0) {
                if (!running) {
                    throw new IOException("Session stopped");
                }
                int count = input.read(buffer, 0, (int) Math.min(buffer.length, remaining));
                if (count < 0) {
                    throw new IOException("Upload ended before Content-Length");
                }
                file.write(buffer, 0, count);
                remaining -= count;
            }
            file.getFD().sync();
            if (!partial.renameTo(destination)) {
                throw new IOException("Could not finalize the staged file");
            }
            success = true;
        } finally {
            synchronized (stateLock) {
                activeUploads--;
                if (success) {
                    completedFiles++;
                    completedBytes += length;
                } else {
                    reservedPaths.remove(relative);
                    reservedBytes -= length;
                }
            }
            if (!success && partial != null) {
                partial.delete();
            }
        }
        respond(output, 201, "Created", "Staged " + relative, "text/plain; charset=utf-8");
    }

    private void commit(Request request, OutputStream output, Socket connection) throws IOException {
        if (request.contentLength() != 0) {
            respond(output, 400, "Bad Request", "Commit has no request body", "text/plain; charset=utf-8");
            return;
        }
        File destination;
        int files;
        long bytes;
        boolean ready;
        synchronized (stateLock) {
            ready = running && activeUploads == 0 && completedFiles > 0;
            if (ready) {
                destination = store.commit(stage, "LAN Upload");
                files = completedFiles;
                bytes = completedBytes;
                running = false;
            } else {
                destination = null;
                files = 0;
                bytes = 0;
            }
        }
        if (!ready) {
            respond(output, 409, "Conflict", "No complete batch is ready to commit",
                    "text/plain; charset=utf-8");
            return;
        }
        IOException responseFailure = null;
        try {
            respond(output, 200, "OK", "Import complete. You may close this page.",
                    "text/plain; charset=utf-8");
        } catch (IOException e) {
            responseFailure = e;
        } finally {
            closeServer();
            closeOtherConnections(connection);
            workers.shutdownNow();
            listener.onCommitted(destination, files, bytes);
        }
        if (responseFailure != null) {
            throw responseFailure;
        }
    }

    private boolean pathConflicts(String candidate) {
        for (String existing : reservedPaths) {
            if (existing.equals(candidate)
                    || existing.startsWith(candidate + "/")
                    || candidate.startsWith(existing + "/")) {
                return true;
            }
        }
        return false;
    }

    private Set<String> newDirectories(String path) {
        Set<String> result = new HashSet<>();
        int slash = path.indexOf('/');
        while (slash > 0) {
            String directory = path.substring(0, slash);
            if (!stagedDirectories.contains(directory)) {
                result.add(directory);
            }
            slash = path.indexOf('/', slash + 1);
        }
        return result;
    }

    private String authority() {
        if (allowLoopbackForTest) {
            return address.getHostAddress() + ":" + port();
        }
        return PrivateNetwork.authority(address, port());
    }

    private void closeServer() {
        ServerSocket socket = serverSocket;
        if (socket != null) {
            try {
                socket.close();
            } catch (IOException ignored) {
            }
        }
    }

    private void closeOtherConnections(Socket keep) {
        synchronized (stateLock) {
            for (Socket connection : connections) {
                if (connection != keep) {
                    try {
                        connection.close();
                    } catch (IOException ignored) {
                    }
                }
            }
        }
    }

    private static void respond(OutputStream output, int code, String reason, String body,
            String contentType) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        String headers = "HTTP/1.1 " + code + " " + reason + "\r\n"
                + "Content-Type: " + contentType + "\r\n"
                + "Content-Length: " + bytes.length + "\r\n"
                + "Cache-Control: no-store\r\n"
                + "X-Content-Type-Options: nosniff\r\n"
                + "Content-Security-Policy: default-src 'self'; script-src 'unsafe-inline'; "
                + "style-src 'unsafe-inline'; base-uri 'none'; form-action 'self'\r\n"
                + "Connection: close\r\n\r\n";
        output.write(headers.getBytes(StandardCharsets.US_ASCII));
        output.write(bytes);
        output.flush();
    }

    private String page() {
        return "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                + "<title>RiffBoot song upload</title><style>body{font:18px sans-serif;max-width:48rem;"
                + "margin:3rem auto;padding:0 1rem}button,input{font:inherit;margin:.5rem 0}"
                + "#status{white-space:pre-wrap}</style><h1>Upload personal songs</h1>"
                + "<p>This private-LAN session lasts 15 minutes. Choose a folder you have the right "
                + "to use. Nothing is shared with RiffBoot or the internet.</p>"
                + "<input id=f type=file webkitdirectory multiple><br><button id=u>Upload folder</button>"
                + "<pre id=status>Waiting for a folder.</pre><script>"
                + "const f=document.querySelector('#f'),u=document.querySelector('#u'),s=document.querySelector('#status');"
                + "u.onclick=async()=>{u.disabled=true;try{if(!f.files.length)throw Error('Choose a folder first.');"
                + "let n=0;for(const file of f.files){const p=file.webkitRelativePath||file.name;"
                + "s.textContent=`Uploading ${++n}/${f.files.length}: ${p}`;"
                + "const r=await fetch('file?path='+encodeURIComponent(p),{method:'POST',"
                + "headers:{'Content-Type':'application/octet-stream'},body:file});"
                + "if(!r.ok)throw Error(await r.text());}s.textContent='Finalizing the complete folder…';"
                + "const r=await fetch('commit',{method:'POST',body:new Uint8Array(0)});"
                + "if(!r.ok)throw Error(await r.text());s.textContent=await r.text();}"
                + "catch(e){s.textContent='Upload failed: '+e.message+' No partial files were added to Songs.';}"
                + "finally{u.disabled=false;}};</script>";
    }

    static final class Request {
        final String method;
        final String target;
        final Map<String, String> headers;

        Request(String method, String target, Map<String, String> headers) {
            this.method = method;
            this.target = target;
            this.headers = headers;
        }

        long contentLength() {
            String value = headers.get("content-length");
            if (value == null) {
                return "GET".equals(method) ? 0 : -1;
            }
            try {
                return Long.parseLong(value);
            } catch (NumberFormatException e) {
                return -1;
            }
        }

        static Request read(InputStream input) throws IOException {
            ByteArrayOutputStream data = new ByteArrayOutputStream();
            int state = 0;
            while (data.size() < ImportLimits.MAX_HTTP_HEADER_BYTES) {
                int value = input.read();
                if (value < 0) {
                    throw new IOException("Request ended in headers");
                }
                data.write(value);
                state = value == (state == 0 || state == 2 ? '\r' : '\n') ? state + 1
                        : (value == '\r' ? 1 : 0);
                if (state == 4) {
                    break;
                }
            }
            if (state != 4) {
                throw new IOException("Request headers are too large");
            }
            String text = new String(data.toByteArray(), StandardCharsets.ISO_8859_1);
            String[] lines = text.substring(0, text.length() - 4).split("\\r\\n", -1);
            if (lines.length < 2) {
                throw new IOException("Missing request headers");
            }
            String[] first = lines[0].split(" ", -1);
            if (first.length != 3 || !"HTTP/1.1".equals(first[2])
                    || !("GET".equals(first[0]) || "POST".equals(first[0]))) {
                throw new IOException("Unsupported request line");
            }
            if (first[1].indexOf('#') >= 0 || first[1].indexOf(' ') >= 0) {
                throw new IOException("Invalid request target");
            }
            Map<String, String> headers = new HashMap<>();
            for (int i = 1; i < lines.length; i++) {
                int colon = lines[i].indexOf(':');
                if (colon <= 0) {
                    throw new IOException("Malformed request header");
                }
                String name = lines[i].substring(0, colon).trim().toLowerCase(Locale.US);
                String value = lines[i].substring(colon + 1).trim();
                if (headers.put(name, value) != null) {
                    throw new IOException("Duplicate request header");
                }
            }
            if (headers.containsKey("transfer-encoding") || headers.containsKey("expect")) {
                throw new IOException("Unsupported request framing");
            }
            return new Request(first[0], first[1], headers);
        }
    }
}
