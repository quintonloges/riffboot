package org.riffboot.songs;

import java.io.File;
import java.io.IOException;
import java.text.SimpleDateFormat;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.Date;
import java.util.Locale;
import java.util.UUID;

/** Owns staging and promotion into the stable shared song directory. */
public final class SongStore {
    public static final String SONGS_PATH = "/storage/emulated/0/RiffBoot/Songs";
    private final File riffbootRoot;
    private final File incomingRoot;
    private final File songsRoot;

    public SongStore() {
        this(new File("/storage/emulated/0/RiffBoot"));
    }

    SongStore(File root) {
        riffbootRoot = root.getAbsoluteFile();
        incomingRoot = new File(riffbootRoot, ".incoming");
        songsRoot = new File(riffbootRoot, "Songs");
    }

    public File prepareStage() throws IOException {
        requireDirectories();
        File stage = new File(incomingRoot, UUID.randomUUID().toString());
        if (!stage.mkdir()) {
            throw new IOException("Could not create the import staging directory");
        }
        return stage;
    }

    public File commit(File stage, String sourceLabel) throws IOException {
        requireOwnedStage(stage);
        requireDirectories();
        String cleanLabel = cleanLabel(sourceLabel);
        String timestamp = new SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(new Date());
        String nonce = UUID.randomUUID().toString().substring(0, 8);
        File destination = null;
        for (int suffix = 0; suffix < 100; suffix++) {
            String name = cleanLabel + " " + timestamp + "-" + nonce
                    + (suffix == 0 ? "" : "-" + suffix);
            File candidate = new File(songsRoot, name);
            if (!candidate.exists()) {
                destination = candidate;
                break;
            }
        }
        if (destination == null) {
            throw new IOException("Could not choose a new song import folder");
        }
        // Reserve the visible wrapper first so promotion can never replace an existing entry.
        if (!destination.mkdir()) {
            throw new IOException("Could not reserve a new song import folder");
        }
        File content = new File(destination, "Imported");
        try {
            Files.move(stage.toPath(), content.toPath(), StandardCopyOption.ATOMIC_MOVE);
        } catch (IOException e) {
            destination.delete(); // succeeds only while the reservation is still empty
            throw new IOException("Could not atomically finalize the import; staged files remain "
                    + "outside Songs", e);
        }
        return destination;
    }

    public void discard(File stage) {
        try {
            requireOwnedStage(stage);
            deleteTree(stage);
        } catch (IOException ignored) {
            // A failed cleanup remains under the hidden incoming directory, never in Songs.
        }
    }

    private void requireOwnedStage(File stage) throws IOException {
        if (stage == null) {
            throw new IOException("No import is staged");
        }
        File parent = stage.getCanonicalFile().getParentFile();
        if (parent == null || !parent.equals(incomingRoot.getCanonicalFile())) {
            throw new IOException("Refusing to operate on a directory outside import staging");
        }
    }

    private void requireDirectories() throws IOException {
        requireDirectory(riffbootRoot);
        File canonicalRoot = riffbootRoot.getCanonicalFile();
        if (!canonicalRoot.equals(riffbootRoot.toPath().normalize().toFile())) {
            throw new IOException("RiffBoot storage root must not be a symbolic link");
        }
        requireDirectory(incomingRoot);
        requireDirectChild(canonicalRoot, incomingRoot);
        requireDirectory(songsRoot);
        requireDirectChild(canonicalRoot, songsRoot);
    }

    private static void requireDirectChild(File canonicalRoot, File child) throws IOException {
        if (Files.isSymbolicLink(child.toPath())
                || !canonicalRoot.equals(child.getCanonicalFile().getParentFile())) {
            throw new IOException("RiffBoot storage directory escaped its expected root");
        }
    }

    private static void requireDirectory(File directory) throws IOException {
        if ((!directory.exists() && !directory.mkdirs()) || !directory.isDirectory()) {
            throw new IOException("Could not access " + directory.getPath());
        }
    }

    private static String cleanLabel(String value) {
        String label = value == null ? "Import" : value.replaceAll("[^A-Za-z0-9 _-]", " ")
                .replaceAll(" +", " ").trim();
        if (label.isEmpty()) {
            label = "Import";
        }
        return label.substring(0, Math.min(label.length(), 40));
    }

    private static void deleteTree(File file) {
        if (!Files.isSymbolicLink(file.toPath())) {
            File[] children = file.listFiles();
            if (children != null) {
                for (File child : children) {
                    deleteTree(child);
                }
            }
        }
        file.delete();
    }
}
