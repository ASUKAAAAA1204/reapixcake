$ErrorActionPreference = 'Continue'
$work = 'D:\programss\REA'
$projDir = Get-ChildItem $work -Directory | Where-Object { $_.Name -notin @('tools', 'REA', '.screenshots') } | Select-Object -First 1
$root = Join-Path $projDir.FullName 'pixcake_2'
$out = 'D:\programss\REA\REA\artifacts\00-baseline'

# 1) Process tree and command lines (only executables under install dir)
$procs = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like "*$root*" } | Sort-Object ProcessId
$procs | Select-Object ProcessId, ParentProcessId, Name, ExecutablePath, CommandLine |
  Format-List | Out-File -LiteralPath "$out\proctree.txt" -Encoding UTF8 -Width 400

# 2) Loaded modules of main processes
foreach ($p in $procs) {
  $short = ($p.Name -replace '\.exe$', '')
  $path = "$out\modules-$short-$($p.ProcessId).txt"
  $proc = Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
  if ($null -eq $proc) { "Process gone" | Out-File -LiteralPath $path -Encoding UTF8; continue }
  $mods = $proc.Modules | Select-Object ModuleName, FileName, FileVersionInfo
  $mods | ForEach-Object { "{0}`t{1}`t{2}`t{3}" -f $_.ModuleName, $_.FileVersionInfo.FileVersion, [int]($_.ModuleMemorySize / 1024), $_.FileName } |
    Sort-Object | Out-File -LiteralPath $path -Encoding UTF8 -Width 300
}

# 3) Ports / connections / named pipes owned by these processes
$pids = $procs.ProcessId
$lines = @()
$lines += '=== TCP connections owned by PixCake processes ==='
$conns = Get-NetTCPConnection -ErrorAction SilentlyContinue | Where-Object { $pids -contains $_.OwningProcess }
$lines += ($conns | ForEach-Object { "{0,-12} {1,-22} {2,-22} PID={3}" -f $_.State, "$($_.LocalAddress):$($_.LocalPort)", "$($_.RemoteAddress):$($_.RemotePort)", $_.OwningProcess })
$lines += ''
$lines += '=== UDP endpoints ==='
$udp = Get-NetUDPEndpoint -ErrorAction SilentlyContinue | Where-Object { $pids -contains $_.OwningProcess }
$lines += ($udp | ForEach-Object { "{0,-22} PID={1}" -f "$($_.LocalAddress):$($_.LocalPort)", $_.OwningProcess })
$lines += ''
$lines += '=== netstat -ano (filtered) ==='
$lines += (netstat -ano | Select-String -Pattern ('\s(' + ($pids -join '|') + ')$') | ForEach-Object { $_.Line })
$lines += ''
$lines += '=== named pipes matching Pix/pix ==='
$lines += (Get-ChildItem '\\.\pipe\' | Where-Object { $_.Name -match 'Pix|pix' } | ForEach-Object { $_.Name })
$lines | Out-File -LiteralPath "$out\ports.txt" -Encoding UTF8 -Width 400

Write-Output "written: $out"
