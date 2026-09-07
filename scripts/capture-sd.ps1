# Read the partitioned region of a RiffBoot compatibility SD card on Windows.
# SPDX-License-Identifier: Apache-2.0
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z]$')][string]$DriveLetter,
    [string]$OutputPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Assert-RiffBootCard {
    param($Disk, [object[]]$Partitions)
    if ($Disk.IsBoot -or $Disk.IsSystem) {
        throw 'Refusing to read a Windows boot/system disk.'
    }
    if ($Disk.PartitionStyle -ne 'MBR' -or $Disk.LogicalSectorSize -ne 512) {
        throw 'Expected the compatibility image MBR layout with 512-byte sectors.'
    }
    if ([long]$Disk.Size -lt 15360000000L) {
        throw 'Disk is smaller than the compatibility image.'
    }
    $expected = @(
        '1048576:134217728', '135266304:3644850176',
        '136314880:3221225472', '3358588928:402653184',
        '3762290688:16777216', '3780116480:11579883520'
    ) | Sort-Object
    $actual = @($Partitions | ForEach-Object {
        '{0}:{1}' -f [long]$_.Offset, [long]$_.Size
    } | Sort-Object)
    if (@(Compare-Object $expected $actual).Count -ne 0) {
        throw 'Partition offsets/sizes differ from the supported compatibility image; no capture made.'
    }
    $boot = @($Partitions | Where-Object { $_.Offset -eq 1048576L })
    if ($boot.Count -ne 1 -or -not $boot[0].IsActive) {
        throw 'Expected one active boot partition at byte 1048576.'
    }
}

function Assert-RiffBootMbr {
    param([byte[]]$Sector)
    if ($Sector.Length -ne 512 -or $Sector[510] -ne 0x55 -or $Sector[511] -ne 0xaa) {
        throw 'Missing raw MBR signature.'
    }
    $expected = @(@(12, 2048, 262144), @(5, 264192, 7118848), @(131, 7383040, 22616960))
    for ($i = 0; $i -lt 3; $i++) {
        $offset = 446 + 16 * $i
        $type = $Sector[$offset + 4]
        if ($i -eq 1 -and $type -eq 15) { $type = 5 }
        if ($type -ne $expected[$i][0] -or
            [BitConverter]::ToUInt32($Sector, $offset + 8) -ne $expected[$i][1] -or
            [BitConverter]::ToUInt32($Sector, $offset + 12) -ne $expected[$i][2]) {
            throw 'Raw MBR differs from the compatibility image layout.'
        }
    }
    if ($Sector[446] -ne 128 -or @($Sector[494..509] | Where-Object { $_ -ne 0 }).Count) {
        throw 'Unexpected MBR active flag or fourth partition.'
    }
}

function Copy-RiffBootStream {
    param([System.IO.Stream]$Source, [string]$Destination, [long]$Count)
    if ($Count -le 0 -or $Count % 512 -ne 0) { throw 'Capture length must be positive whole sectors.' }
    # CreateNew refuses replacement, including a previous partial capture.
    $target = [System.IO.File]::Open($Destination, [System.IO.FileMode]::CreateNew,
        [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
    $hash = [System.Security.Cryptography.SHA256]::Create()
    try {
        $buffer = New-Object byte[] (4 * 1024 * 1024)
        [long]$copied = 0
        [void]$Source.Seek(0, [System.IO.SeekOrigin]::Begin)
        while ($copied -lt $Count) {
            $wanted = [int][Math]::Min([long]$buffer.Length, $Count - $copied)
            $n = $Source.Read($buffer, 0, $wanted)
            if ($n -le 0) { throw "Short source read after $copied bytes; partial capture retained." }
            $target.Write($buffer, 0, $n)
            [void]$hash.TransformBlock($buffer, 0, $n, $buffer, 0)
            $copied += $n
            Write-Progress -Activity 'Reading SD card (no card writes)' -Status "$copied / $Count bytes" `
                -PercentComplete ([int](100.0 * $copied / $Count))
        }
        [void]$hash.TransformFinalBlock((New-Object byte[] 0), 0, 0)
        $target.Flush($true)
        return ([BitConverter]::ToString($hash.Hash)).Replace('-', '').ToLowerInvariant()
    } finally {
        $target.Dispose()
        $hash.Dispose()
        Write-Progress -Activity 'Reading SD card (no card writes)' -Completed
    }
}

function Write-RiffBootNewText {
    param([string]$Path, [string]$Text)
    $stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::CreateNew,
        [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
    $writer = New-Object System.IO.StreamWriter($stream, (New-Object System.Text.UTF8Encoding($false)))
    try { $writer.Write($Text) } finally { $writer.Dispose() }
}

function Assert-RiffBootOutputPath {
    param([string]$Destination, [int]$SourceDiskNumber)
    $path = [IO.Path]::GetFullPath($Destination)
    if ($path -notmatch '^[A-Za-z]:\\') {
        throw 'Capture output must use a local Windows drive letter, not a UNC share or device path.'
    }
    if ([IO.Path]::GetFileName($path) -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*\.img$') {
        throw 'Use a simple output filename ending in .img.'
    }
    if ([IO.Path]::GetFileName($path) -match '^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)') {
        throw 'Output filename must not be a reserved Windows device name.'
    }
    $parent = Get-Item -LiteralPath ([IO.Path]::GetDirectoryName($path)) -Force -ErrorAction Stop
    if (-not $parent.PSIsContainer) { throw 'Output parent must be an existing host directory.' }
    # Reject aliases onto the card: junctions, directory symlinks and volume mount points.
    while ($null -ne $parent) {
        if ($parent.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'Output directory and its ancestors must not be reparse points (junctions/symlinks/mount points).'
        }
        $parent = $parent.Parent
    }
    $outputPartitions = @(Get-Partition -DriveLetter $path[0] -ErrorAction Stop)
    if ($outputPartitions.Count -ne 1 -or $outputPartitions[0].DiskNumber -eq $SourceDiskNumber) {
        throw 'Output must be on the host, not on any partition of the source card.'
    }
    return $path
}

function Invoke-RiffBootCapture {
    param([string]$Letter, [string]$Destination)
    if (-not $Letter -or -not $Destination) {
        throw 'Usage: capture-sd.ps1 -DriveLetter D -OutputPath <existing-host-folder>\failed-card.img'
    }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Windows requires an Administrator PowerShell window for read-only physical-disk access.'
    }
    $boot = @(Get-Partition -DriveLetter $Letter -ErrorAction Stop)
    if ($boot.Count -ne 1 -or $boot[0].Offset -ne 1048576L -or $boot[0].Size -ne 134217728L) {
        throw 'The selected letter does not identify the expected compatibility boot partition.'
    }
    $disk = Get-Disk -Number $boot[0].DiskNumber -ErrorAction Stop
    $partitions = @(Get-Partition -DiskNumber $disk.Number -ErrorAction Stop)
    Assert-RiffBootCard $disk $partitions
    $path = Assert-RiffBootOutputPath $Destination $disk.Number
    $outputDrive = New-Object System.IO.DriveInfo([IO.Path]::GetPathRoot($path))
    if ($outputDrive.AvailableFreeSpace -lt (15360000000L + 8 * 1024 * 1024)) {
        throw 'Output drive needs at least 15.36 GB plus space for evidence sidecars.'
    }
    foreach ($candidate in @($path, "$path.partial", "$path.sha256", "$path.capture.json",
            "$path.sha256.partial", "$path.capture.json.partial")) {
        if (Test-Path -LiteralPath $candidate) { throw "Refusing to overwrite $candidate" }
    }
    $device = '\\.\PhysicalDrive{0}' -f $disk.Number
    # Only the destination is writable. Never lock, dismount, repair or change the source.
    $source = [System.IO.File]::Open($device, [System.IO.FileMode]::Open,
        [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
    try {
        $sector = New-Object byte[] 512
        if ($source.Read($sector, 0, 512) -ne 512) { throw 'Short MBR read.' }
        Assert-RiffBootMbr $sector
        $digest = Copy-RiffBootStream $source "$path.partial" 15360000000L
    } finally { $source.Dispose() }
    Write-RiffBootNewText "$path.sha256.partial" ("$digest  " + [IO.Path]::GetFileName($path) + "`n")
    $record = [ordered]@{
        schema_version = 1
        captured_at_utc = [DateTime]::UtcNow.ToString('o')
        source_drive_letter = $Letter.ToUpperInvariant()
        source_disk_number = $disk.Number
        source_disk_bytes = [long]$disk.Size
        source_access = 'FileAccess.Read; no lock/dismount/repair or card writes'
        capture_bytes = 15360000000L
        capture_scope = 'All compatibility-image partitions; trailing unallocated card space omitted'
        sha256 = $digest
        partitions = @($partitions | Select-Object Offset,Size,IsActive,Type)
        caveat = 'An offline evidence snapshot, not a filesystem consistency or boot-success claim'
    }
    Write-RiffBootNewText "$path.capture.json.partial" (($record | ConvertTo-Json -Depth 4) + "`n")
    # Publish the image last. A sidecar failure keeps it explicitly partial.
    [System.IO.File]::Move("$path.sha256.partial", "$path.sha256")
    [System.IO.File]::Move("$path.capture.json.partial", "$path.capture.json")
    [System.IO.File]::Move("$path.partial", $path)
    Write-Output "Captured $path"
    Write-Output "SHA-256: $digest"
}

# Dot-sourcing loads the pure validation/copy functions for tests without disk access.
if ($MyInvocation.InvocationName -ne '.') {
    Invoke-RiffBootCapture $DriveLetter $OutputPath
}
