package org.riffboot.launcher;

import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.content.pm.SigningInfo;

import org.riffboot.launcher.provider.ReleaseMetadata;

import java.io.File;
import java.io.IOException;
import java.util.HashSet;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

final class ApkVerifier {
    static final String REQUIRED_ABI = "arm64-v8a";

    static final class Result {
        final PackageInfo archive;
        final String description;

        Result(PackageInfo archive, String description) {
            this.archive = archive;
            this.description = description;
        }
    }

    private ApkVerifier() {}

    static Result verify(PackageManager packages, File apk, ReleaseMetadata release)
            throws IOException {
        int flags = PackageManager.GET_SIGNING_CERTIFICATES;
        PackageInfo archive = packages.getPackageArchiveInfo(apk.getAbsolutePath(), flags);
        if (archive == null || archive.applicationInfo == null) {
            throw new IOException("Android could not read the downloaded APK");
        }
        archive.applicationInfo.sourceDir = apk.getAbsolutePath();
        archive.applicationInfo.publicSourceDir = apk.getAbsolutePath();
        if (!release.packageName().equals(archive.packageName)) {
            throw new IOException("APK package is " + archive.packageName + ", expected "
                    + release.packageName());
        }

        Set<String> nativeAbis = nativeAbis(apk);
        if (!nativeAbis.contains(REQUIRED_ABI)) {
            throw new IOException("APK does not contain required Pi 5 ABI " + REQUIRED_ABI
                    + "; found " + nativeAbis);
        }

        PackageInfo installed = null;
        try {
            installed = packages.getPackageInfo(release.packageName(), flags);
        } catch (PackageManager.NameNotFoundException ignored) {
            // A first install has no installed signer or version to compare.
        }
        if (installed != null) {
            long newVersion = archive.getLongVersionCode();
            long oldVersion = installed.getLongVersionCode();
            if (newVersion < oldVersion) {
                throw new IOException("Refusing to downgrade from version code " + oldVersion
                        + " to " + newVersion);
            }
            if (newVersion == oldVersion) {
                throw new IOException("This Clone Hero version is already installed");
            }
            if (!sharesSigner(installed.signingInfo, archive.signingInfo)) {
                throw new IOException("Update signer does not match the installed app");
            }
        }

        ApplicationInfo app = archive.applicationInfo;
        return new Result(archive, "Verified " + archive.packageName + " version code "
                + archive.getLongVersionCode() + ", target SDK " + app.targetSdkVersion
                + ", ABI " + REQUIRED_ABI);
    }

    private static Set<String> nativeAbis(File apk) throws IOException {
        HashSet<String> result = new HashSet<>();
        try (ZipFile zip = new ZipFile(apk)) {
            java.util.Enumeration<? extends ZipEntry> entries = zip.entries();
            while (entries.hasMoreElements()) {
                String name = entries.nextElement().getName();
                if (!name.startsWith("lib/")) {
                    continue;
                }
                int end = name.indexOf('/', 4);
                if (end > 4) {
                    result.add(name.substring(4, end));
                }
            }
        }
        return result;
    }

    private static boolean sharesSigner(SigningInfo installed, SigningInfo archive) {
        if (installed == null || archive == null) {
            return false;
        }
        if (installed.hasMultipleSigners() || archive.hasMultipleSigners()) {
            Set<Signature> installedSet = signatureSet(installed.getApkContentsSigners());
            Set<Signature> archiveSet = signatureSet(archive.getApkContentsSigners());
            return !installedSet.isEmpty() && installedSet.equals(archiveSet);
        }
        Signature[] installedSignatures = installed.getSigningCertificateHistory();
        Signature[] archiveSignatures = archive.getApkContentsSigners();
        if (installedSignatures == null || archiveSignatures == null) {
            return false;
        }
        for (Signature candidate : archiveSignatures) {
            for (Signature trusted : installedSignatures) {
                if (candidate.equals(trusted)) {
                    return true;
                }
            }
        }
        return false;
    }

    private static Set<Signature> signatureSet(Signature[] values) {
        HashSet<Signature> result = new HashSet<>();
        if (values != null) {
            java.util.Collections.addAll(result, values);
        }
        return result;
    }
}
