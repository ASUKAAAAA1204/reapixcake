$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$apps = Join-Path $root 'apps'
$dl   = Join-Path $root 'downloads'
$bin  = Join-Path $root 'bin'
$log  = Join-Path $root 'install.log'
$venv = Join-Path $root 'pyenv'
$venvPy = Join-Path $venv 'Scripts\python.exe'
New-Item -ItemType Directory -Force -Path $apps, $dl, $bin | Out-Null
if (Test-Path $log) { Remove-Item $log -Force }

function Log([string]$m) {
  $line = "{0} {1}" -f (Get-Date -Format 'HH:mm:ss'), $m
  Write-Host $line
  Add-Content -Path $log -Value $line -Encoding UTF8
}
$script:results = @()
function Mark($name, $status, $path, $note) {
  $script:results += [pscustomobject]@{ name = $name; status = $status; path = $path; note = $note }
  Log ("[{0}] {1} -> {2} ({3})" -f $status, $name, $path, $note)
}

function Download($url, $file) {
  if (Test-Path $file) { Log "SKIP existing $file"; return $file }
  Log "GET $url"
  try {
    Invoke-WebRequest -Uri $url -OutFile $file -UseBasicParsing -TimeoutSec 1800
  } catch {
    Log ("IWR failed ({0}); fallback to curl" -f $_.Exception.Message)
    & curl.exe -L --retry 3 --retry-delay 5 -A 'Mozilla/5.0' -o $file $url
  }
  Log ("OK  {0} ({1:N1} MB)" -f $file, ((Get-Item $file).Length / 1MB))
  return $file
}

function GhAsset($repo, $pattern) {
  $h = @{ 'User-Agent' = 'rea-tools'; 'Accept' = 'application/vnd.github+json' }
  $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$repo/releases?per_page=30" -Headers $h -TimeoutSec 180
  foreach ($r in $rel) {
    foreach ($a in $r.assets) {
      if ($a.name -match $pattern) { return $a }
    }
  }
  throw "ASSET NOT FOUND: $repo / $pattern"
}

function Unzip($zip, $dest) {
  if (Test-Path $dest) {
    $n = (Get-ChildItem $dest -Force | Measure-Object).Count
    if ($n -gt 0) { Log "SKIP extract $dest"; return }
  }
  Log "EXTRACT $zip -> $dest"
  New-Item -ItemType Directory -Force -Path $dest | Out-Null
  Expand-Archive -Path $zip -DestinationPath $dest -Force
}

function Wrapper($name, $target) {
  $p = Join-Path $bin "$name.bat"
  $body = "@echo off`r`n`"$target`" %*`r`n"
  Set-Content -Path $p -Value $body -Encoding ASCII
}

function Find-One($dir, $filter) {
  $f = Get-ChildItem -Path $dir -Recurse -Filter $filter -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($f) { return $f.FullName } else { return $null }
}

# ---------------------------------------------------------------- 1. Python venv
Log '===== STEP 1: python venv ====='
try {
  $uv = (Get-Command uv -ErrorAction Stop).Source
  if (-not (Test-Path $venvPy)) {
    & $uv venv $venv --python 3.13
  }
  & $uv pip install --python $venvPy -r (Join-Path $root 'requirements.txt')
  Mark 'python-venv' 'ok' $venv ((& $venvPy -c "import sys;print(sys.version.split()[0])") -join '')
} catch {
  Mark 'python-venv' 'fail' $venv $_.Exception.Message
}

# ---------------------------------------------------------------- 2. Windows tools
Log '===== STEP 2: windows tools ====='

# jadx (gui, needs local JDK17+ which exists)
try {
  $a = GhAsset 'skylot/jadx' '^jadx-gui-.+-win\.zip$'
  $z = Download $a.browser_download_url (Join-Path $dl $a.name)
  Unzip $z (Join-Path $apps 'jadx')
  $gui = Find-One (Join-Path $apps 'jadx') 'jadx-gui.bat'
  if (-not $gui) { $gui = Find-One (Join-Path $apps 'jadx') 'jadx-gui*.exe' }
  if ($gui) { Wrapper 'jadx-gui' $gui }
  Mark 'jadx' 'ok' (Join-Path $apps 'jadx') $a.name
} catch { Mark 'jadx' 'fail' '' $_.Exception.Message }

# apktool
try {
  $a = GhAsset 'iBotPeaches/Apktool' '^apktool_.+\.jar$'
  $jar = Download $a.browser_download_url (Join-Path $dl $a.name)
  New-Item -ItemType Directory -Force -Path (Join-Path $apps 'apktool') | Out-Null
  Copy-Item $jar (Join-Path $apps 'apktool\apktool.jar') -Force
  $body = "@echo off`r`njava -jar `"%~dp0..\apps\apktool\apktool.jar`" %*`r`n"
  Set-Content -Path (Join-Path $bin 'apktool.bat') -Value $body -Encoding ASCII
  Mark 'apktool' 'ok' (Join-Path $apps 'apktool') $a.name
} catch { Mark 'apktool' 'fail' '' $_.Exception.Message }

# JDK 25 (Ghidra 12.2 requires JDK 25+)
try {
  if (-not (Test-Path (Join-Path $apps 'jdk25\bin\java.exe'))) {
    $jdkZip = Download 'https://api.adoptium.net/v3/binary/latest/25/ga/windows/x64/jdk/hotspot/normal/eclipse' (Join-Path $dl 'temurin25-jdk-x64.zip')
    $tmp = Join-Path $dl 'jdk25-tmp'
    Unzip $jdkZip $tmp
    $inner = Get-ChildItem $tmp -Directory | Select-Object -First 1
    Move-Item $inner.FullName (Join-Path $apps 'jdk25')
    Remove-Item $tmp -Recurse -Force
  }
  $jv = (& (Join-Path $apps 'jdk25\bin\java.exe') -version 2>&1 | Out-String).Trim().Split("`n")[0]
  Mark 'jdk25' 'ok' (Join-Path $apps 'jdk25') $jv
} catch { Mark 'jdk25' 'fail' '' $_.Exception.Message }

# Ghidra
try {
  $a = GhAsset 'NationalSecurityAgency/ghidra' '^ghidra_.+_PUBLIC_.+\.zip$'
  $z = Download $a.browser_download_url (Join-Path $dl $a.name)
  Unzip $z (Join-Path $apps 'ghidra')
  $run = Find-One (Join-Path $apps 'ghidra') 'ghidraRun.bat'
  if ($run) {
    $body = "@echo off`r`nset JAVA_HOME=$apps\jdk25`r`ncall `"$run`" %*`r`n"
    Set-Content -Path (Join-Path $bin 'ghidra.bat') -Value $body -Encoding ASCII
  }
  Mark 'ghidra' 'ok' (Join-Path $apps 'ghidra') $a.name
} catch { Mark 'ghidra' 'fail' '' $_.Exception.Message }

# x64dbg snapshot
try {
  $a = GhAsset 'x64dbg/x64dbg' '^snapshot_.+\.zip$'
  $z = Download $a.browser_download_url (Join-Path $dl $a.name)
  Unzip $z (Join-Path $apps 'x64dbg')
  Mark 'x64dbg' 'ok' (Join-Path $apps 'x64dbg') $a.name
} catch { Mark 'x64dbg' 'fail' '' $_.Exception.Message }

# ScyllaHide
try {
  $a = GhAsset 'x64dbg/ScyllaHide' '\.zip$'
  $z = Download $a.browser_download_url (Join-Path $dl $a.name)
  Unzip $z (Join-Path $apps 'scyllahide')
  $x64plug = Join-Path $apps 'x64dbg\release\x64\plugins'
  $x86plug = Join-Path $apps 'x64dbg\release\x86\plugins'
  if (Test-Path $x64plug) {
    Get-ChildItem (Join-Path $apps 'scyllahide') -Recurse -Filter '*.dll' |
      Where-Object { $_.Name -match 'x64|HookLibrary' } |
      ForEach-Object { Copy-Item $_.FullName $x64plug -Force -ErrorAction SilentlyContinue }
    Get-ChildItem (Join-Path $apps 'scyllahide') -Recurse -Filter '*.dll' |
      Where-Object { $_.Name -match 'x86|HookLibrary' } |
      ForEach-Object { Copy-Item $_.FullName $x86plug -Force -ErrorAction SilentlyContinue }
    Get-ChildItem (Join-Path $apps 'scyllahide') -Recurse -Filter '*.exe' |
      ForEach-Object { Copy-Item $_.FullName $x64plug -Force -ErrorAction SilentlyContinue }
  }
  Mark 'scyllahide' 'ok' (Join-Path $apps 'scyllahide') $a.name
} catch { Mark 'scyllahide' 'fail' '' $_.Exception.Message }

# Detect It Easy (portable) - pick a release that actually has a portable win64 zip
try {
  $h = @{ 'User-Agent' = 'rea-tools'; 'Accept' = 'application/vnd.github+json' }
  $rel = Invoke-RestMethod -Uri 'https://api.github.com/repos/horsicq/Detect-It-Easy/releases?per_page=50' -Headers $h -TimeoutSec 180
  $asset = $null
  foreach ($r in $rel) {
    foreach ($x in $r.assets) {
      if ($x.name -match 'die_win64_portable.*\.zip$' -or $x.name -match 'die_win64.*\.zip$') { $asset = $x; break }
    }
    if ($asset) { break }
  }
  if (-not $asset) { throw 'no portable win64 asset in recent releases' }
  $z = Download $asset.browser_download_url (Join-Path $dl $asset.name)
  Unzip $z (Join-Path $apps 'die')
  Mark 'die' 'ok' (Join-Path $apps 'die') $asset.name
} catch { Mark 'die' 'fail' '' $_.Exception.Message }

# ImHex portable
try {
  $a = GhAsset 'WerWolv/ImHex' '^imhex-.+-Windows-Portable-x86_64\.zip$'
  $z = Download $a.browser_download_url (Join-Path $dl $a.name)
  Unzip $z (Join-Path $apps 'imhex')
  Mark 'imhex' 'ok' (Join-Path $apps 'imhex') $a.name
} catch { Mark 'imhex' 'fail' '' $_.Exception.Message }

# PE-sieve
try {
  $a = GhAsset 'hasherezade/pe-sieve' '^pe-sieve64\.zip$'
  $z = Download $a.browser_download_url (Join-Path $dl $a.name)
  Unzip $z (Join-Path $apps 'pe-sieve')
  Mark 'pe-sieve' 'ok' (Join-Path $apps 'pe-sieve') $a.name
} catch { Mark 'pe-sieve' 'fail' '' $_.Exception.Message }

# System Informer
try {
  $a = GhAsset 'winsiderss/systeminformer' '^systeminformer-.+-bin\.zip$'
  $z = Download $a.browser_download_url (Join-Path $dl $a.name)
  Unzip $z (Join-Path $apps 'systeminformer')
  Mark 'systeminformer' 'ok' (Join-Path $apps 'systeminformer') $a.name
} catch { Mark 'systeminformer' 'fail' '' $_.Exception.Message }

# Sysinternals Procmon / Procexp (portable)
try {
  $z = Download 'https://download.sysinternals.com/files/ProcessMonitor.zip' (Join-Path $dl 'ProcessMonitor.zip')
  Unzip $z (Join-Path $apps 'procmon')
  Mark 'procmon' 'ok' (Join-Path $apps 'procmon') 'ProcessMonitor.zip'
} catch { Mark 'procmon' 'fail' '' $_.Exception.Message }
try {
  $z = Download 'https://download.sysinternals.com/files/ProcessExplorer.zip' (Join-Path $dl 'ProcessExplorer.zip')
  Unzip $z (Join-Path $apps 'procexp')
  Mark 'procexp' 'ok' (Join-Path $apps 'procexp') 'ProcessExplorer.zip'
} catch { Mark 'procexp' 'fail' '' $_.Exception.Message }

# Netron (install silently into workspace)
try {
  $a = GhAsset 'lutzroeder/netron' '^Netron-Setup-.+\.exe$'
  $setup = Download $a.browser_download_url (Join-Path $dl $a.name)
  if (-not (Test-Path (Join-Path $apps 'netron'))) {
    Start-Process -FilePath $setup -ArgumentList '/S', "/D=$($apps)\netron" -Wait
  }
  Mark 'netron' 'ok' (Join-Path $apps 'netron') $a.name
} catch { Mark 'netron' 'fail' '' $_.Exception.Message }

# RenderDoc (download installer; install silently if possible)
try {
  $page = Invoke-WebRequest -Uri 'https://renderdoc.org/' -UseBasicParsing -TimeoutSec 120
  $m = [regex]::Match($page.Content, 'https://renderdoc\.org/stable/\d+\.\d+/RenderDoc_\d+\.\d+_64\.msi')
  if (-not $m.Success) {
    $m = [regex]::Match($page.Content, '/stable/\d+\.\d+/RenderDoc_\d+\.\d+_64\.msi')
    if ($m.Success) { $url = 'https://renderdoc.org' + $m.Value } else { throw 'stable msi link not found' }
  } else { $url = $m.Value }
  $msi = Download $url (Join-Path $dl 'RenderDoc_64.msi')
  Mark 'renderdoc' 'manual' $msi 'installer downloaded; needs manual install (MSI)'
} catch { Mark 'renderdoc' 'fail' '' $_.Exception.Message }

# ---------------------------------------------------------------- 3. Android tools
Log '===== STEP 3: android tools ====='

try {
  $z = Download 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip' (Join-Path $dl 'platform-tools.zip')
  Unzip $z (Join-Path $apps 'platform-tools')
  $adb = Find-One (Join-Path $apps 'platform-tools') 'adb.exe'
  if ($adb) { Wrapper 'adb' $adb }
  Mark 'platform-tools' 'ok' (Join-Path $apps 'platform-tools') 'platform-tools-latest'
} catch { Mark 'platform-tools' 'fail' '' $_.Exception.Message }

try {
  $a = GhAsset 'Genymobile/scrcpy' '^scrcpy-win64-.+\.zip$'
  $z = Download $a.browser_download_url (Join-Path $dl $a.name)
  Unzip $z (Join-Path $apps 'scrcpy')
  $exe = Find-One (Join-Path $apps 'scrcpy') 'scrcpy.exe'
  if ($exe) { Wrapper 'scrcpy' $exe }
  Mark 'scrcpy' 'ok' (Join-Path $apps 'scrcpy') $a.name
} catch { Mark 'scrcpy' 'fail' '' $_.Exception.Message }

try {
  $a = GhAsset 'frida/frida' 'frida-server-.*-android-arm64\.xz$'
  $xz = Download $a.browser_download_url (Join-Path $dl $a.name)
  New-Item -ItemType Directory -Force -Path (Join-Path $apps 'frida-server') | Out-Null
  $out = Join-Path $apps ('frida-server\' + ($a.name -replace '\.xz$', ''))
  if (-not (Test-Path $out)) {
    & $venvPy -c "import lzma,sys; open(sys.argv[2],'wb').write(lzma.open(sys.argv[1],'rb').read())" $xz $out
  }
  Mark 'frida-server' 'ok' $out $a.name
} catch { Mark 'frida-server' 'fail' '' $_.Exception.Message }

try {
  $a = GhAsset 'topjohnwu/Magisk' '^Magisk-v.+\.apk$'
  $apk = Download $a.browser_download_url (Join-Path $dl $a.name)
  New-Item -ItemType Directory -Force -Path (Join-Path $apps 'magisk') | Out-Null
  Copy-Item $apk (Join-Path $apps 'magisk\magisk.apk') -Force
  Mark 'magisk' 'ok' (Join-Path $apps 'magisk\magisk.apk') $a.name
} catch { Mark 'magisk' 'fail' '' $_.Exception.Message }

# ---------------------------------------------------------------- 4. Node tools
Log '===== STEP 4: node tools ====='
try {
  $npmDir = Join-Path $root 'npm'
  New-Item -ItemType Directory -Force -Path $npmDir | Out-Null
  if (-not (Test-Path (Join-Path $npmDir 'package.json'))) {
    '{ "name": "rea-tools", "private": true, "version": "1.0.0" }' | Set-Content -Path (Join-Path $npmDir 'package.json') -Encoding ASCII
  }
  & npm --prefix $npmDir install --no-audit --no-fund '@modelcontextprotocol/inspector' 'playwright'
  Mark 'mcp-inspector' 'ok' (Join-Path $npmDir 'node_modules') '@modelcontextprotocol/inspector'
  Mark 'playwright' 'ok' (Join-Path $npmDir 'node_modules') 'playwright (use channel=chrome, no bundled browser)'
} catch { Mark 'node-tools' 'fail' '' $_.Exception.Message }

# ---------------------------------------------------------------- 5. env + manifest
Log '===== STEP 5: env + manifest ====='
try {
  $envBody = @"
# 用法: . D:\programss\REA\tools\env.ps1
`$env:JAVA_HOME = "$apps\jdk25"
`$env:PATH = "$bin;$root\pyenv\Scripts;$apps\platform-tools\platform-tools;$apps\x64dbg\release\x64;$env:JAVA_HOME\bin;$env:PATH"
`$env:REA_TOOLS = "$root"
"@
  Set-Content -Path (Join-Path $root 'env.ps1') -Value $envBody -Encoding UTF8

  $manifest = [pscustomobject]@{
    generated = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
    root = $root
    python = $venvPy
    results = $script:results
  }
  $manifest | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $root 'manifest.json') -Encoding UTF8
  Log 'MANIFEST written'
} catch { Log ("manifest fail: " + $_.Exception.Message) }

Log '===== DONE ====='
$script:results | Format-Table -AutoSize
