$ErrorActionPreference = 'Stop'
# 避免在脚本中出现中文路径字面量（Windows PowerShell 5.1 对无 BOM 的 UTF-8 脚本按 ANSI 解析）
$work = 'D:\programss\REA'
$projDir = Get-ChildItem $work -Directory | Where-Object { $_.Name -notin @('tools', 'REA', '.screenshots') } | Select-Object -First 1
$root = Join-Path $projDir.FullName 'pixcake_2'
$apkFile = Get-ChildItem $projDir.FullName -File | Where-Object { $_.Name -like '*.apk*' } | Select-Object -First 1
$out = 'D:\programss\REA\REA\artifacts\00-baseline\hashes.csv'

$targets = @(
  (Join-Path $root 'pixcake.exe'),
  (Join-Path $root 'pix-worker.exe'),
  (Join-Path $root 'pixcake-mcp.exe'),
  (Join-Path $root 'pix-camera-link.exe'),
  (Join-Path $root 'QtWebEngineProcess.exe'),
  (Join-Path $root 'Qt5WebEngineCore.dll'),
  (Join-Path $root 'python310.dll'),
  (Join-Path $root 'Resources\pixcook'),
  (Join-Path $root 'Resources\PixCakeMaterial.rcc'),
  (Join-Path $root 'Resources\PixCakeSequenceFrame.rcc'),
  $apkFile.FullName
)

$rows = foreach ($t in $targets) {
  if (-not (Test-Path -LiteralPath $t)) { Write-Warning "missing: $t"; continue }
  $f = Get-Item -LiteralPath $t
  $v = $null
  if ($f.Extension -eq '.exe' -or $f.Extension -eq '.dll') { $v = $f.VersionInfo.FileVersion }
  [pscustomobject]@{
    path         = $f.FullName
    size_bytes   = $f.Length
    sha256       = (Get-FileHash -LiteralPath $t -Algorithm SHA256).Hash
    file_version = $v
    last_write   = $f.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')
  }
}
$rows | Export-Csv -LiteralPath $out -NoTypeInformation -Encoding UTF8
$rows | Format-Table -AutoSize
