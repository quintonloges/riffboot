package org.riffboot.songs;

import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

/** Copies a user-granted Storage Access Framework tree into one isolated stage. */
final class UsbImporter {
    interface Progress {
        void update(int files, long bytes, String currentName);
    }

    static final class Result {
        final int files;
        final long bytes;

        Result(int files, long bytes) {
            this.files = files;
            this.bytes = bytes;
        }
    }

    private static final String[] COLUMNS = {
            DocumentsContract.Document.COLUMN_DOCUMENT_ID,
            DocumentsContract.Document.COLUMN_DISPLAY_NAME,
            DocumentsContract.Document.COLUMN_MIME_TYPE,
            DocumentsContract.Document.COLUMN_SIZE
    };

    private final ContentResolver resolver;
    private final AtomicBoolean cancelled = new AtomicBoolean();
    private volatile InputStream activeInput;
    private int entries;
    private int files;
    private long bytes;
    private final Set<String> visited = new HashSet<>();

    UsbImporter(ContentResolver resolver) {
        this.resolver = resolver;
    }

    void cancel() {
        cancelled.set(true);
        InputStream input = activeInput;
        if (input != null) {
            try {
                input.close();
            } catch (IOException ignored) {
            }
        }
    }

    Result copyTree(Uri treeUri, File stage, Progress progress) throws IOException {
        String rootId;
        try {
            rootId = DocumentsContract.getTreeDocumentId(treeUri);
        } catch (RuntimeException e) {
            throw new IOException("The selected folder is not a valid document tree", e);
        }
        copyDirectory(treeUri, rootId, stage, 0, progress);
        if (files == 0) {
            throw new IOException("The selected folder contains no files");
        }
        return new Result(files, bytes);
    }

    void ensureNotCancelled() throws IOException {
        checkCancelled();
    }

    private void copyDirectory(Uri treeUri, String documentId, File target, int depth,
            Progress progress) throws IOException {
        checkCancelled();
        if (depth > ImportLimits.MAX_DEPTH) {
            throw new IOException("The selected folder is nested more than "
                    + ImportLimits.MAX_DEPTH + " levels");
        }
        if (!visited.add(documentId)) {
            throw new IOException("The selected document tree contains a directory cycle");
        }
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, documentId);
        try (Cursor cursor = resolver.query(children, COLUMNS, null, null, null)) {
            if (cursor == null) {
                throw new IOException("The document provider did not return the selected folder");
            }
            while (cursor.moveToNext()) {
                checkCancelled();
                if (depth + 1 > ImportLimits.MAX_DEPTH) {
                    throw new IOException("The selected folder is nested more than "
                            + ImportLimits.MAX_DEPTH + " levels");
                }
                if (++entries > ImportLimits.MAX_ENTRIES) {
                    throw new IOException("The import contains too many folders and files");
                }
                String childId = cursor.getString(0);
                String name = cursor.getString(1);
                String mime = cursor.getString(2);
                long declaredSize = cursor.isNull(3) ? -1 : cursor.getLong(3);
                try {
                    PathPolicy.validateName(name);
                } catch (IllegalArgumentException e) {
                    throw new IOException(e.getMessage(), e);
                }
                File output;
                try {
                    output = PathPolicy.resolveUnder(target, name);
                } catch (IllegalArgumentException e) {
                    throw new IOException(e.getMessage(), e);
                }
                if (output.exists()) {
                    throw new IOException("Two source items use the same name: " + name);
                }
                if (DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)) {
                    if (!output.mkdir()) {
                        throw new IOException("Could not stage folder " + name);
                    }
                    copyDirectory(treeUri, childId, output, depth + 1, progress);
                } else {
                    if (++files > ImportLimits.MAX_FILES) {
                        throw new IOException("The import exceeds " + ImportLimits.MAX_FILES + " files");
                    }
                    if (declaredSize > ImportLimits.MAX_FILE_BYTES
                            || (declaredSize >= 0 && bytes + declaredSize > ImportLimits.MAX_BATCH_BYTES)) {
                        throw new IOException("The import exceeds its size limit");
                    }
                    Uri document = DocumentsContract.buildDocumentUriUsingTree(treeUri, childId);
                    copyFile(document, output, progress, name);
                }
            }
        } catch (SecurityException e) {
            throw new IOException("Access to the selected folder was revoked", e);
        }
    }

    private void copyFile(Uri source, File destination, Progress progress, String name)
            throws IOException {
        File partial = new File(destination.getParentFile(), destination.getName() + ".part");
        if (!partial.createNewFile()) {
            throw new IOException("A staged file already exists: " + name);
        }
        long fileBytes = 0;
        try (InputStream input = resolver.openInputStream(source);
             FileOutputStream output = new FileOutputStream(partial)) {
            if (input == null) {
                throw new IOException("Could not open " + name);
            }
            activeInput = input;
            byte[] buffer = new byte[64 * 1024];
            int count;
            while ((count = input.read(buffer)) != -1) {
                checkCancelled();
                fileBytes += count;
                if (fileBytes > ImportLimits.MAX_FILE_BYTES
                        || bytes + fileBytes > ImportLimits.MAX_BATCH_BYTES) {
                    throw new IOException("The import exceeds its size limit");
                }
                output.write(buffer, 0, count);
                progress.update(files, bytes + fileBytes, name);
            }
            output.getFD().sync();
        } finally {
            activeInput = null;
        }
        if (!partial.renameTo(destination)) {
            partial.delete();
            throw new IOException("Could not finalize staged file " + name);
        }
        bytes += fileBytes;
    }

    private void checkCancelled() throws IOException {
        if (cancelled.get() || Thread.currentThread().isInterrupted()) {
            throw new IOException("Import cancelled");
        }
    }
}
