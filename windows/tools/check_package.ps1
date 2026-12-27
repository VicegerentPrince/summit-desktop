<#
Installs the Store package, uses it as a person would, uninstalls it, and checks what Windows let it do.

    powershell -File tools\check_package.ps1 -Package SummitWallpapers.msix [-Report check]

A folder of the same files is no test of the package: an installed one finds its DLLs, its own files and the registry
differently. For CI's throwaway machines (the job `installed` in .github/workflows/windows.yml): it changes the
wallpaper and the accent colour, and it needs Developer Mode and a package whose certificate Windows trusts.

The report (REPORT\check.md, and a picture of the gallery) says what was checked; one failure makes the script fail.
#>
param([Parameter(Mandatory)] [string]$Package, [string]$Report = "check")

$ErrorActionPreference = "Stop"
New-Item $Report -ItemType Directory -Force | Out-Null
$Report = (Resolve-Path $Report).Path
$work = Join-Path $env:PUBLIC "summit-check"
New-Item $work -ItemType Directory -Force | Out-Null
$rows = New-Object System.Collections.Generic.List[string]
$failed = 0

# WHAT holds within SECONDS, or it is a failure
function Check([string]$what, [scriptblock]$test, [int]$seconds = 0) {
    $end = (Get-Date).AddSeconds($seconds); $ok = $false; $why = ""
    while ($true) {
        try { $ok = [bool](& $test) } catch { $why = " ($_)" }
        if ($ok -or (Get-Date) -ge $end) { break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ok) { $script:failed++ }
    $rows.Add("| $what$(if (-not $ok) { $why }) | $(if ($ok) { 'yes' } else { '**NO**' }) |")
    Write-Host "$(if ($ok) { '  ok  ' } else { 'FAILED' })  $what$(if (-not $ok) { $why })"
}

$AccentKey = "Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"
$accentValues = @(@($AccentKey, "AccentPalette"), @($AccentKey, "AccentColorMenu"), @($AccentKey, "StartColorMenu"),
    @("Software\Microsoft\Windows\DWM", "AccentColor"), @("Software\Microsoft\Windows\DWM", "ColorizationColor"))
function Value($key, $name) {
    $v = (Get-ItemProperty -LiteralPath "HKCU:\$key" -Name $name -ErrorAction SilentlyContinue).$name
    if ($v -is [byte[]]) { [BitConverter]::ToString($v) } else { "$v" }
}
function Accent { ($accentValues | ForEach-Object { Value $_[0] $_[1] }) -join " " }
$null = [Windows.UI.ViewManagement.UISettings, Windows.UI.ViewManagement, ContentType = WindowsRuntime]
# the accent shades as Windows reports them to every app: #rrggbb
function Reported {
    $ui = New-Object Windows.UI.ViewManagement.UISettings
    foreach ($shade in "Accent", "AccentLight2", "AccentDark1") { $c = $ui.GetColorValue($shade); "#{0:x2}{1:x2}{2:x2}" -f $c.R, $c.G, $c.B }
}
$alias = Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps\wall.exe"
function Wall {
    $ErrorActionPreference = "Continue"                       # what wall says on stderr is an answer too
    (& $alias @args 2>&1 | Out-String).Trim()
}

# ---- three pictures of its own, so that nothing is downloaded
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
$library = Join-Path ([Environment]::GetFolderPath("MyPictures")) "Wallpapers"
New-Item $library -ItemType Directory -Force | Out-Null
foreach ($p in @("orange", 210, 105, 40), @("purple", 110, 60, 170), @("teal", 30, 140, 130)) {
    $area = New-Object System.Drawing.Rectangle 0, 0, 3840, 2160
    $picture = New-Object System.Drawing.Bitmap $area.Width, $area.Height
    $canvas = [System.Drawing.Graphics]::FromImage($picture)
    $canvas.FillRectangle((New-Object System.Drawing.Drawing2D.LinearGradientBrush $area,
            ([System.Drawing.Color]::FromArgb($p[1], $p[2], $p[3])), ([System.Drawing.Color]::FromArgb(25, 25, 32)), 90), $area)
    $picture.Save("$library\$($p[0]).jpg", [System.Drawing.Imaging.ImageFormat]::Jpeg)
    $canvas.Dispose(); $picture.Dispose()
}

# ---- install
$windows = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion"
$system = "$((Get-CimInstance Win32_OperatingSystem).Caption) $($windows.DisplayVersion), build $($windows.CurrentBuild).$($windows.UBR), $env:PROCESSOR_ARCHITECTURE"
Write-Host $system
Add-AppxPackage -Path $Package
$app = Get-AppxPackage *SummitWallpapers*
$own = Join-Path $env:LOCALAPPDATA "Packages\$($app.PackageFamilyName)"
Check "It installs: $($app.Name) $($app.Version)" { $app.Status -eq "Ok" }

# ---- what it can reach: written from inside the package, looked at from outside
$keys = $AccentKey, "Software\Microsoft\Windows\DWM", "Control Panel\Desktop", "Software\Microsoft\Windows\CurrentVersion\Run",
    "Software\Microsoft\Windows\CurrentVersion\Explorer\Wallpapers", "Software\SummitCheck"
$files = "$env:LOCALAPPDATA\SummitCheck.txt", "$env:APPDATA\SummitCheck.txt"
@{ keys = $keys; files = $files } | ConvertTo-Json | Set-Content "$work\job.json" -Encoding utf8
Copy-Item (Join-Path $PSScriptRoot "check_inside.py") $work -Force
Invoke-CommandInDesktopPackage -PackageFamilyName $app.PackageFamilyName -AppId SummitWallpapers `
    -Command "$($app.InstallLocation)\runtime\python.exe" -Args "$work\check_inside.py $work\job.json $work\done.txt"
Check "A program inside it can write to the registry and to AppData" { (Get-Content "$work\done.txt" -ErrorAction Stop) -eq "all written" } 60
Check "The accent colour's key is really Windows' own" { (Value $AccentKey "SummitCheck") -eq "inside" }
foreach ($key in $keys | Select-Object -Skip 1) { Check "Private to it: HKCU\$key" { (Value $key "SummitCheck") -eq "" } }
foreach ($file in $files) { Check "Private to it: a file in $(Split-Path (Split-Path $file) -Leaf) AppData" { -not (Test-Path $file) } }
Remove-ItemProperty "HKCU:\$AccentKey" -Name SummitCheck -ErrorAction SilentlyContinue

# ---- the wall command
Check "wall answers in a terminal" { (Wall) -match "wall next \| prev \| random" -and (Wall help) -eq (Wall) }
Set-Content "$work\next" "raise SystemExit('a file called next was run as a script')"
Push-Location $work
$shown = Wall next
Pop-Location
Check "wall next shows the next picture, whatever files lie around" { (Test-Path $shown) -and (Wall current) -eq $shown }

# ---- the accent colour, as its switch in Settings does it
$null = Wall set "$library\orange.jpg"; Start-Sleep 3
$before = Accent
$pick = Wall accent on
Check "Accent colour on: Windows reports $pick to every app" { (Reported) -contains $pick } 15
Check "... and brings its own copy for title bars in line" { (Accent) -ne $before -and (Value "Software\Microsoft\Windows\DWM" "AccentColor") -eq (Value $AccentKey "AccentColorMenu") } 15
$first = Accent
$null = Wall set "$library\teal.jpg"
Check "The next wallpaper brings its own accent" { (Accent) -ne $first } 30
$null = Wall accent off
Check "Accent colour off: every value is exactly as before" { (Accent) -eq $before } 15

# ---- Full quality: what Windows keeps of the wallpaper
$copy = Join-Path $env:APPDATA "Microsoft\Windows\Themes\TranscodedWallpaper"
function Kind { $b = [IO.File]::ReadAllBytes($copy); if ($b[0] -eq 0x89) { "PNG" } elseif ($b[0] -eq 0xFF) { "JPEG" } else { "?" } }
$null = Wall set "$library\purple.jpg"
Check "Full quality off: Windows recompresses the picture as a JPEG" { (Kind) -eq "JPEG" } 15
$settings = "$own\LocalCache\Roaming\Summit\wallpapers.json"
$json = Get-Content $settings -Raw | ConvertFrom-Json
$json.fullQuality = $true
[IO.File]::WriteAllText($settings, ($json | ConvertTo-Json))
$null = Wall set "$library\orange.jpg"
Check "Full quality on: it keeps a lossless PNG" { (Kind) -eq "PNG" } 15

# ---- started from the Start menu
(New-Object -ComObject Shell.Application).MinimizeAll()
$log = "$own\LocalCache\Local\Summit\Logs\summit-wallpapers.log"
Start-Process "shell:AppsFolder\$($app.PackageFamilyName)!SummitWallpapers"
Check "It starts from the Start menu" { (Get-Content $log -Raw -ErrorAction SilentlyContinue) -match "started \(installed\)" } 120
Check "... and opens the gallery" { (Get-Content $log -Raw) -match "gallery opens" } 30
Start-Sleep 6
$screen = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$shot = New-Object System.Drawing.Bitmap $screen.Width, $screen.Height
try { [System.Drawing.Graphics]::FromImage($shot).CopyFromScreen($screen.Location, [System.Drawing.Point]::Empty, $screen.Size); $shot.Save("$Report\gallery.png") } catch { Write-Host "no picture: $_" }
Check "... without a single warning in its log" { (Get-Content $log -Raw) -notmatch "WARNING|ERROR|CRITICAL" }
Start-Process "shell:AppsFolder\$($app.PackageFamilyName)!SummitWallpapers"; Start-Sleep 8
Check "A second start does not start a second copy" { @(Get-Process pythonw -ErrorAction SilentlyContinue).Count -eq 1 }
Copy-Item $log "$Report\summit-wallpapers.log"

# ---- uninstall
Get-Process pythonw -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-AppxPackage $app.PackageFullName
Check "Uninstalled: its settings, copies and logs are gone" { -not (Test-Path $own) } 20
Check "... and so is everything else it kept in AppData" { -not (Get-ChildItem $env:LOCALAPPDATA, $env:APPDATA -Filter "Summit*" -ErrorAction SilentlyContinue) }
Check "... and the accent colour is still as it was before" { (Accent) -eq $before }

@("### The Store package, installed on $system", "", "| Checked | |", "|---|---|") + $rows | Set-Content "$Report\check.md" -Encoding utf8
if ($env:GITHUB_STEP_SUMMARY) { Get-Content "$Report\check.md" | Add-Content $env:GITHUB_STEP_SUMMARY -Encoding utf8 }
if ($failed) { throw "$failed of $($rows.Count) checks failed" }
Write-Host "all $($rows.Count) checks passed"
