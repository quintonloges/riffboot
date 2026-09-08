# Using RiffBoot

RiffBoot is still a development project. There is no published appliance image
to download yet. The user has confirmed that native Android Clone Hero plays
through cleanly on the Pi 5. The full appliance experience still needs testing.
These instructions are for
testing a development image;
the [compatibility record](COMPATIBILITY.md) lists the open checks.

The `riffboot-compatibility-rpi5` build uses a microSD card and stock system
screens. The completed [short compatibility test](COMPATIBILITY.md#minimal-pi-side-gate)
used the working CMA diagnostic setup. Preserve that SD; test the appliance on
separate media. The instructions below describe the appliance product.

## Flash and boot

1. Obtain the Pi 5 image and its matching `.sha256` file from the person who
   built it. Choose the standard image for USB, or the explicitly named `-sd`
   image for a microSD card. The two images are not interchangeable.
2. Use Raspberry Pi Imager's **Use custom** option to select the `.img.xz` file,
   choose the intended drive, and write it. A raw image writer also works.
   **Flashing erases that entire drive. Back up anything you need first.**
3. Connect an HDMI display, suitable power supply and cooling, and a keyboard
   or controller. Use media of at least 16 GB; a larger drive is recommended.
4. Insert the boot drive and power on. USB boot requires the Pi's existing boot
   order to allow USB. RiffBoot does not change the Pi's bootloader settings.

For the first USB appliance test, power off and set the working diagnostic SD
aside before booting the USB drive. Keep that SD intact as your working fallback.

For the current USB development image, connect other USB storage **after the Pi
has booted**. The inherited storage configuration assumes the boot drive is the
first USB disk. Guitar receivers and ordinary controllers are not storage disks.

## First play

1. Choose **Network** if a network connection is needed. Ethernet is the simplest
   initial connection; the available Wi-Fi screen handles wireless setup.
2. Choose **Install Clone Hero**, read the EULA, and affirmatively agree if you
   accept it. RiffBoot fetches the reviewed version from the game's official
   distribution source, checks the published checksum, and opens the system's
   installation confirmation. Allow RiffBoot to install the game when prompted.
3. Choose **Play**. Connect a supported guitar/controller and map its buttons
   in Clone Hero. Keep the CRKD Les Paul on **PC / dial 8**. Manual mapping is
   accepted for the current milestone; automatic guitar presets are deferred.
   RiffBoot preserves generic controller support and does not require that brand.
4. After a successful play session, return to RiffBoot and confirm that the game
   worked to enable automatic startup. The next boot will attempt the game once.

If Clone Hero detects the guitar but the frets have incorrect bindings, open its
controller mapper with keyboard Space and select the guitar. Replace the fret
bindings in the Controller/Gamepad column by pressing the corresponding physical
frets. In the verified CRKD Green test, replacing `L2` recorded `Button 1` and
allowed Guest selection. Keep the current image; no reflash is needed for this
workaround. Whammy and tilt need separate checks and are not implied by working
frets. The proposed RiffBoot compatibility mode is future work, not a current
setting.

If the game exits or fails to start, RiffBoot stays available. Use **Startup
behavior** to disable automatic launching. Use the system Home control to return
to RiffBoot when necessary. **Advanced Android settings** is the escape hatch
for configuration and troubleshooting.

## Add your songs

Only import songs you have the right to use. RiffBoot does not include a song
collection or a service for finding songs.

Choose **Songs** and allow shared-storage access when prompted. The song folder
is shown there. Inside the game, add **Internal shared storage → RiffBoot → Songs**
as a song folder, then scan songs. Keep each song's chart, `song.ini` and audio
together in its folder. ZIP archives must be extracted on your computer first.
The exact game menu labels and scanning behavior remain part of development
testing.

For USB, insert your song drive after boot, choose **Import a folder from USB**,
and select the folder using the picker. Wait for the completed import message.
Imports receive a new folder and do not replace existing songs.

For upload from a computer, connect it to the same trusted private network and
choose **Start 15-minute LAN upload**. Enter the complete address shown on the
Songs screen in the computer's browser, select a song folder and upload it.
Leave the Songs screen open until completion. The upload session stops after
completion, when you leave the screen, or after 15 minutes. It is off at boot.

The current supported browser address is the numeric address displayed by the
device. Discovery may also show a RiffBoot HTTP service; `riffboot.local` is not
yet guaranteed. Use this HTTP upload only on a trusted home network: someone
able to observe that network traffic can see the address token and song files.

After either import, run **Scan Songs** in the game. Restarting the Pi preserves
imported songs. Imports are limited to 5,000 files, 2 GiB per file and 20 GiB per
batch; a small folder is best for the first test.

## Updates, storage and recovery

The launcher offers the game version reviewed for that RiffBoot build. New
official game releases must first be reviewed by the project; the install action
does not automatically trust an arbitrary upstream release.

An automatic OS updater is not implemented yet. **Do not reflash an existing
drive as an update unless your songs and other data have been backed up.** The
developer update procedure preserves userdata when replacing OS partitions;
it must be validated on hardware before becoming an ordinary-user workflow.

The initial image has a fixed approximately 15.36 GB layout. Larger media do not
automatically give the song folder extra space yet. Keep an original copy of
your songs on your computer or import drive. Songs can be inspected with the
system file manager through Advanced Settings if necessary.

If installation fails, reconnect the network, check free space and retry from
RiffBoot. Checksum failures must be reported, never bypassed. If the game is
missing, choose Install again. If it keeps failing to run, disable game startup
and report the image version, game version and visible error. A factory reset
erases the game, settings and songs; it is a last resort after backup.

Use **Restart or shut down** before disconnecting power. Normal use should not
require ADB or a shell.
