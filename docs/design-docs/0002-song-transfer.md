# 0002: Personal song storage and transfer

Status: accepted for the first appliance implementation; Raspberry Pi 5 behavior
remains an open compatibility gate.

## Decision

RiffBoot stores user-owned song content at the visible shared-storage path
`/storage/emulated/0/RiffBoot/Songs`. Imports enter a hidden sibling staging
directory and become playable only when one completed directory is atomically
renamed into a newly reserved wrapper under `Songs`. A fresh import always
receives a new `USB Import …` or `LAN Upload …` directory with an unpredictable
suffix; the atomically promoted tree is its `Imported` child. Existing files and
folders are never replaced.

The standalone `RiffBootSongManager` app uses only Android framework APIs. It
requests Android's `MANAGE_EXTERNAL_STORAGE` special access through the public
Settings screen on Android 11 and newer, and describes the breadth and purpose
of that grant before use. Android 10 uses the runtime
`WRITE_EXTERNAL_STORAGE` permission. The app itself limits direct filesystem
access to `RiffBoot/Songs` and `RiffBoot/.incoming`; no undocumented privileged
permission grant is assumed. This access must be tested on the Android 17 Pi 5
image, including the behavior of a preinstalled app and the Settings consent UI.

USB import launches `ACTION_OPEN_DOCUMENT_TREE`. The user chooses a personal
folder exposed by Android's document provider, normally on attached USB media.
RiffBoot retains a read grant when the provider permits it, but an import does
not depend on later access. Provider document IDs never become filesystem paths.
Every display-name segment is validated and copied beneath an app-created stage.
Directory IDs are tracked to reject cycles.

LAN upload is off at boot and starts only from the visible Songs screen. The
Activity owns the server: leaving the Activity, pressing Stop, completing a
batch, or reaching the 15-minute deadline stops it. It binds to one RFC1918 IPv4
address on Android's active Wi-Fi or Ethernet network. Cellular, VPN, loopback,
link-local, IPv6 and public addresses are rejected. It never requests router
configuration or port forwarding. On Android 17, pressing Start also requests
the platform's `ACCESS_LOCAL_NETWORK` runtime permission; denial leaves the
server stopped. This permission gates both incoming LAN sockets and NSD for an
app targeting API 37.

The shown URL contains a random 128-bit token. The server requires the exact
IP-and-port `Host` header to resist DNS rebinding and rejects a supplied `Origin`
unless it is the same HTTP origin. The token is capability access, but both the
token and songs travel as plain HTTP: users must enable this only on a trusted
private network. RiffBoot does not claim a `riffboot.local` hostname. It
advertises `_http._tcp` using Android NSD when available; the numeric URL always
remains the supported route.

The embedded page has no remote assets, analytics, catalog or download links.
It uses the browser's directory input and sends one fixed-length raw file per
POST with a URL-encoded relative path, followed by an explicit commit request.
Failed or interrupted sessions cannot expose partial songs because their stage
stays outside `Songs` and is cleaned up where possible.

## Bounds and failure behavior

Each import accepts at most 5,000 files, 10,000 total file/directory entries,
12 relative path segments, 128 characters per name, 2 GiB per file and 20 GiB
per batch. HTTP headers are capped at 16 KiB and socket reads time out after 15
seconds. Chunked requests, duplicate headers, unsupported methods, duplicate or
file/directory-conflicting paths, traversal, absolute paths, backslash paths and
control characters are rejected. Archives are never expanded, so archive bombs
cannot consume expanded storage. File bytes are synced before promotion.

A USB error or cancellation removes its owned stage when possible and reports
that no partial folder entered `Songs`. A LAN connection error affects that
request; the web page commits only after every selected file succeeds. Server
shutdown removes its uncommitted stage when possible. Cleanup is constrained to
a direct child of the fixed `.incoming` directory.

These limits intentionally support ordinary song folders without attempting to
be a media library. Empty imports fail. Nested folders and files such as
`song.ini`, charts and audio retain their relative structure. RiffBoot neither
ships songs nor helps locate copyrighted song packs; users are responsible for
the content they select.

## Game setup and verification

The intended on-device procedure after the first import is:

1. Open Clone Hero and choose **Settings > Gameplay > Custom Content > Song
   Folders > Add Folder**.
2. Select **Internal shared storage > RiffBoot > Songs**.
3. Return to Custom Content and run **Scan Songs**.

Those exact labels, recursive scanning through the per-import wrapper and
`Imported` directory,
and access to this non-app-owned shared path are provisional until exercised on
the current official Android game on an Android 17 Raspberry Pi 5. The hardware
gate must record the actual labels and revise this procedure if they differ.
It must also import a folder containing `song.ini`, chart and audio files through
both USB and LAN, scan and play it, then confirm persistence across the supported
OS update procedure. A fresh full-disk flash is data loss and is not such an
update.

## Threat model and residual risk

Untrusted inputs are document-provider metadata, filenames, byte streams, HTTP
framing and other hosts on the selected LAN. Controls prevent path escape,
symlink-based destination escape, overwrite, unbounded recursion/count/size,
partial publication, DNS-rebinding browser requests and accidental long-lived
exposure. The app does not execute, parse or decompress song content.

A device already able to read trusted-LAN traffic can observe the token and
uploaded content; HTTP does not provide confidentiality. A compromised Android
document provider can lie or stall until the read timeout/cancellation behavior
of that provider takes effect. Storage exhaustion can still occur within the
20 GiB batch cap or from many completed user-requested imports. Android and the
game remain responsible for safely parsing content after promotion.
