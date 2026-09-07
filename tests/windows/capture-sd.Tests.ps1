# Self-contained tests: no administrator rights, physical disk, or Pester needed.
param([string]$TestOutputRoot = [IO.Path]::GetTempPath())
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
. (Join-Path $PSScriptRoot '../../scripts/capture-sd.ps1')
$script:checks = 0

function Assert-True {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) { throw $Message }
    $script:checks++
}
function Assert-Throws {
    param([scriptblock]$Action, [string]$Message)
    $failed = $false
    try { & $Action } catch { $failed = $true }
    Assert-True $failed $Message
}
function New-TestMbr {
    $b = New-Object byte[] 512
    $b[510] = 0x55
    $b[511] = 0xaa
    $b[446] = 128
    $entries = @(@(12,2048,262144), @(5,264192,7118848), @(131,7383040,22616960))
    for ($i = 0; $i -lt 3; $i++) {
        $o = 446 + $i * 16
        $b[$o + 4] = $entries[$i][0]
        [BitConverter]::GetBytes([uint32]$entries[$i][1]).CopyTo($b, $o + 8)
        [BitConverter]::GetBytes([uint32]$entries[$i][2]).CopyTo($b, $o + 12)
    }
    return ,$b
}

$directory = Join-Path $TestOutputRoot ('riffboot-capture-test-' + [Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($directory)
try {
    Assert-Throws { Assert-RiffBootOutputPath '\\localhost\D$\failed-card.img' 1 } 'UNC card aliases rejected'
    Assert-Throws { Assert-RiffBootOutputPath '\\.\D:\failed-card.img' 1 } 'Device paths rejected'
    # Mock disk identity; these destination checks never query or open real disks.
    function Get-Partition { param($DriveLetter) [pscustomobject]@{DiskNumber=9} }
    if ($directory -match '^[A-Za-z]:\\') {
        $hostPath = Join-Path $directory 'valid.img'
        Assert-True ((Assert-RiffBootOutputPath $hostPath 1) -eq $hostPath) 'Ordinary host output accepted'
        Assert-Throws { Assert-RiffBootOutputPath (Join-Path $directory 'NUL.img') 1 } 'Windows device aliases rejected'
        Assert-Throws { Assert-RiffBootOutputPath $hostPath 9 } 'Source disk rejected as destination'
        $targetDirectory = Join-Path $directory 'junction-target'
        $junction = Join-Path $directory 'junction'
        [void][IO.Directory]::CreateDirectory($targetDirectory)
        [void](New-Item -ItemType Junction -Path $junction -Target $targetDirectory)
        Assert-Throws { Assert-RiffBootOutputPath (Join-Path $junction 'blocked.img') 1 } 'Junction destination rejected'
        Assert-True (-not (Test-Path (Join-Path $targetDirectory 'blocked.img'))) 'Alias check creates no output'
        # Remove the junction itself before the fixture directory's recursive cleanup.
        [IO.Directory]::Delete($junction)
    } else {
        Write-Output 'SKIP: local-drive/junction cases require a local Windows test directory.'
    }
    $disk = [pscustomobject]@{IsBoot=$false; IsSystem=$false; PartitionStyle='MBR'; LogicalSectorSize=512; Size=31914983424L}
    $geometry = @(@(1048576L,134217728L), @(135266304L,3644850176L),
        @(136314880L,3221225472L), @(3358588928L,402653184L),
        @(3762290688L,16777216L), @(3780116480L,11579883520L))
    $partitions = @($geometry | ForEach-Object {
        [pscustomobject]@{Offset=$_[0]; Size=$_[1]; IsActive=($_[0] -eq 1048576L)}
    })
    Assert-RiffBootCard $disk $partitions
    Assert-True $true 'Valid Windows geometry'
    $disk.IsSystem = $true
    Assert-Throws { Assert-RiffBootCard $disk $partitions } 'Must refuse a system disk'
    $disk.IsSystem = $false
    $disk.IsBoot = $true
    Assert-Throws { Assert-RiffBootCard $disk $partitions } 'Must refuse a Windows boot disk'
    $disk.IsBoot = $false
    $disk.Size = 1000000L
    Assert-Throws { Assert-RiffBootCard $disk $partitions } 'Must refuse truncated media'
    $disk.Size = 31914983424L
    $disk.PartitionStyle = 'GPT'
    Assert-Throws { Assert-RiffBootCard $disk $partitions } 'Must refuse another disk layout'
    $disk.PartitionStyle = 'MBR'
    $disk.LogicalSectorSize = 4096
    Assert-Throws { Assert-RiffBootCard $disk $partitions } 'Must refuse incompatible sector size'
    $disk.LogicalSectorSize = 512
    $partitions[4].Offset++
    Assert-Throws { Assert-RiffBootCard $disk $partitions } 'Must refuse displaced partition'
    $partitions[4].Offset--
    Assert-Throws { Assert-RiffBootCard $disk $partitions[0..4] } 'Must refuse missing partition'
    $partitions[0].IsActive = $false
    Assert-Throws { Assert-RiffBootCard $disk $partitions } 'Must refuse inactive boot partition'
    $partitions[0].IsActive = $true

    $mbr = New-TestMbr
    Assert-RiffBootMbr $mbr
    Assert-True $true 'Valid raw MBR'
    $mbr[466] = 15
    Assert-RiffBootMbr $mbr
    Assert-True $true 'Alternative extended-partition type'
    $mbr[510] = 0
    Assert-Throws { Assert-RiffBootMbr $mbr } 'Must reject a missing MBR signature'
    $mbr = New-TestMbr
    $mbr[486] = 1
    Assert-Throws { Assert-RiffBootMbr $mbr } 'Must reject changed userdata geometry'
    $mbr = New-TestMbr
    $mbr[494] = 1
    Assert-Throws { Assert-RiffBootMbr $mbr } 'Must reject an unexpected partition'

    $count = 8 * 1024 * 1024 + 512
    $payload = New-Object byte[] ($count + 512)
    (New-Object System.Random(42)).NextBytes($payload)
    $source = New-Object System.IO.MemoryStream($payload, $false)
    $destination = Join-Path $directory 'copy.img'
    try {
        $result = Copy-RiffBootStream $source $destination $count
        Assert-True (-not $source.CanWrite) 'Source must remain read-only'
        Assert-True ((Get-Item -LiteralPath $destination).Length -eq $count) 'Exact requested byte count'
        $hash = [Security.Cryptography.SHA256]::Create()
        try {
            $expected = ([BitConverter]::ToString($hash.ComputeHash($payload, 0, $count))).Replace('-', '').ToLowerInvariant()
            $actual = ([BitConverter]::ToString($hash.ComputeHash([IO.File]::ReadAllBytes($destination)))).Replace('-', '').ToLowerInvariant()
        } finally { $hash.Dispose() }
        Assert-True ($expected -eq $actual -and $result -eq $expected) 'Copied contents and streamed SHA-256'
        Assert-Throws { Copy-RiffBootStream $source $destination $count } 'Existing output must not be overwritten'
        Assert-True ((Get-Item -LiteralPath $destination).Length -eq $count) 'Existing output preserved'
        Assert-Throws { Copy-RiffBootStream $source (Join-Path $directory 'zero.img') 0 } 'Zero capture rejected'
        Assert-True (-not (Test-Path (Join-Path $directory 'zero.img'))) 'Invalid capture creates no output'
        Assert-Throws { Copy-RiffBootStream $source (Join-Path $directory 'unaligned.img') 513 } 'Partial sector rejected'
    } finally { $source.Dispose() }
    $short = New-Object System.IO.MemoryStream((New-Object byte[] 512), $false)
    try {
        $partial = Join-Path $directory 'short.img.partial'
        Assert-Throws { Copy-RiffBootStream $short $partial 1024 } 'Short reads fail explicitly'
        Assert-True ((Get-Item -LiteralPath $partial).Length -eq 512) 'Only partial bytes retained after failure'
    } finally { $short.Dispose() }
    $note = Join-Path $directory 'note.txt'
    Write-RiffBootNewText $note "exact text`n"
    Assert-True ([IO.File]::ReadAllText($note) -ceq "exact text`n") 'Sidecar contents'
    Assert-True (([IO.File]::ReadAllBytes($note))[0] -eq [byte][char]'e') 'Sidecar has no BOM'
    Assert-Throws { Write-RiffBootNewText $note 'replacement' } 'Existing sidecar preserved'
    Assert-True ([IO.File]::ReadAllText($note) -ceq "exact text`n") 'Sidecar was not overwritten'
    Write-Output "PASS: $script:checks capture assertions using synthetic memory streams/files; no physical disk access."
} finally {
    Remove-Item -LiteralPath $directory -Recurse -Force
}
