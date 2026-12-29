<#
Installs the Store package, uses it as a person would, uninstalls it, and checks what Windows let it do.

    powershell -File tools\check_package.ps1 -Package SummitWallpapers.msix [-Report check]

A folder of the same files is no test of the package: an installed one finds its DLLs, its own files and the registry
differently. For CI's throwaway machines (the job `installed` in .github/workflows/windows.yml): it changes the
wallpaper, the accent colour and the taskbar, and it needs Developer Mode, a package whose certificate Windows trusts,
and a PC that has never had Summit, because the first start is a check of its own.

The report (REPORT\check.md, and pictures of the gallery) says what was checked; one failure makes the script fail.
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

Add-Type -AssemblyName System.Drawing, System.Windows.Forms
$library = Join-Path ([Environment]::GetFolderPath("MyPictures")) "Wallpapers"
# a picture of its own in the library, moved in when it is finished
function Draw([string]$name, [int]$r, [int]$g, [int]$b) {
    $area = New-Object System.Drawing.Rectangle 0, 0, 3840, 2160
    $picture = New-Object System.Drawing.Bitmap $area.Width, $area.Height
    $canvas = [System.Drawing.Graphics]::FromImage($picture)
    $canvas.FillRectangle((New-Object System.Drawing.Drawing2D.LinearGradientBrush $area,
            ([System.Drawing.Color]::FromArgb($r, $g, $b)), ([System.Drawing.Color]::FromArgb(25, 25, 32)), 90), $area)
    $picture.Save("$work\$name.jpg", [System.Drawing.Imaging.ImageFormat]::Jpeg)
    $canvas.Dispose(); $picture.Dispose()
    Move-Item "$work\$name.jpg" $library -Force
}
# the screen as it is now, for the report
function Photo([string]$name) {
    try {
        $area = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
        $shot = New-Object System.Drawing.Bitmap $area.Width, $area.Height
        [System.Drawing.Graphics]::FromImage($shot).CopyFromScreen($area.Location, [System.Drawing.Point]::Empty, $area.Size)
        $shot.Save("$Report\$name.png")
    } catch { Write-Host "no picture ${name}: $_" }
}
Add-Type @'
using System;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
public static class Desktop {
    [StructLayout(LayoutKind.Sequential)] public struct Rect { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)] struct Bar { public int Size; public IntPtr Window; public uint Message, Edge; public Rect Area; public IntPtr Param; }
    [DllImport("shell32.dll")] static extern IntPtr SHAppBarMessage(uint message, ref Bar bar);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindowW(string type, string title);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Rect area);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    static Bar New() { var b = new Bar(); b.Size = Marshal.SizeOf(typeof(Bar)); b.Window = FindWindowW("Shell_TrayWnd", null); return b; }
    // the switch "Automatically hide the taskbar" in Settings
    public static void HideTaskbar(bool on) { var b = New(); b.Param = (IntPtr)(on ? 1 : 2); SHAppBarMessage(0xA, ref b); }
    public static bool TaskbarHides() { var b = New(); return ((long)SHAppBarMessage(0x4, ref b) & 1) == 1; }
    public static Rect Taskbar() { var b = New(); SHAppBarMessage(0x5, ref b); return b.Area; }
    public static Rect Gallery() { Rect r; GetWindowRect(FindWindowW(null, "Summit Wallpapers"), out r); return r; }

    [StructLayout(LayoutKind.Sequential)] struct IconId { public int Size; public IntPtr Window; public uint Id; public Guid Guid; }
    delegate bool Each(IntPtr window, IntPtr param);
    [DllImport("shell32.dll")] static extern int Shell_NotifyIconGetRect(ref IconId id, out Rect area);
    [DllImport("user32.dll")] static extern bool EnumWindows(Each each, IntPtr param);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassNameW(IntPtr window, StringBuilder name, int size);
    [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] static extern void mouse_event(uint what, int x, int y, int turn, UIntPtr extra);
    public static Rect TrayIcon() {
        var id = new IconId(); id.Size = Marshal.SizeOf(typeof(IconId)); Rect r;
        EnumWindows((w, p) => { var n = new StringBuilder(128); GetClassNameW(w, n, 128);
            if (!n.ToString().Contains("TrayIconMessageWindow")) return true; id.Window = w; return false; }, IntPtr.Zero);
        int answer = Shell_NotifyIconGetRect(ref id, out r);
        if (answer != 0) throw new Exception("Windows does not say where the icon is: 0x" + answer.ToString("x"));
        return r;
    }
    // rests the pointer on a spot
    public static void Point(double x, double y) { SetCursorPos((int)x, (int)y); Thread.Sleep(1500); }
    // and there turns the wheel by one notch, clicks, double-clicks or right-clicks
    public static void Mouse(string what) {
        if (what == "wheel") { mouse_event(0x0800, 0, 0, -120, UIntPtr.Zero); return; }
        uint down = what == "right click" ? 8u : 2u;
        for (int i = 0; i < (what == "double click" ? 2 : 1); i++) {
            mouse_event(down, 0, 0, 0, UIntPtr.Zero); Thread.Sleep(60);
            mouse_event(down * 2, 0, 0, 0, UIntPtr.Zero); Thread.Sleep(90);
        }
    }
    public static bool Shows(string title) { var w = FindWindowW(null, title); return w != IntPtr.Zero && IsWindowVisible(w); }
}
'@

# ---- install
$windows = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion"
$system = "$((Get-CimInstance Win32_OperatingSystem).Caption) $($windows.DisplayVersion), build $($windows.CurrentBuild).$($windows.UBR), $env:PROCESSOR_ARCHITECTURE"
Write-Host $system
if (Get-Process WWAHost -ErrorAction SilentlyContinue) {
    # A Windows 11 that was never set up: the page asking for that covers the screen, and the taskbar waits for it. Once it
    # is gone, Windows starts what starts at sign-in, for a minute or two; Summit is to be installed after that. The last
    # to come is a window about WSL, which would take the focus from the gallery and so close it.
    Get-Process WWAHost | Stop-Process -Force; Start-Sleep 75
    foreach ($i in 1..150) { if (Get-Process wsl -ErrorAction SilentlyContinue) { break }; Start-Sleep 1 }
    Get-Process wsl -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 3
    [System.Windows.Forms.SendKeys]::SendWait("{ESC}"); Start-Sleep 2
}
Add-AppxPackage -Path $Package
$app = Get-AppxPackage *SummitWallpapers*
$own = Join-Path $env:LOCALAPPDATA "Packages\$($app.PackageFamilyName)"
Check "It installs: $($app.Name) $($app.Version)" { $app.Status -eq "Ok" }

# ---- a new PC: there is no Wallpapers folder, and the Start menu starts the app in System32, among Windows' own pictures
if (Test-Path $library) { throw "$library is there already: this needs a PC that has never had Summit" }
$log = "$own\LocalCache\Local\Summit\Logs\summit-wallpapers.log"
function Log { Get-Content $log -Raw -ErrorAction SilentlyContinue }
# how many pictures the library had, each time the gallery opened
function Library { [regex]::Matches((Log), "gallery opens \((\d+) pictures") | ForEach-Object { [int]$_.Groups[1].Value } }
function StartIt { Start-Process "shell:AppsFolder\$($app.PackageFamilyName)!SummitWallpapers" }
function IsOpen { (Log) -match "(?s).*gallery (opens|closes)" -and $Matches[1] -eq "opens" }
# closed first if it is open; started again, the app opens the gallery of the copy that runs
function OpenAgain {
    if (IsOpen) { [System.Windows.Forms.SendKeys]::SendWait("{ESC}"); Start-Sleep 2 }
    StartIt; Start-Sleep 5
}
(New-Object -ComObject Shell.Application).MinimizeAll()
StartIt
Check "It starts from the Start menu" { (Log) -match "started \(installed\)" } 120
Check "... and opens the gallery with an empty library: none of Windows' own pictures" { @(Library).Count -ge 1 -and @(Library)[0] -eq 0 } 30
Check "... having made the Wallpapers folder in Pictures" { Test-Path $library }
Start-Sleep 6
Photo "first-start"
Draw "orange" 210 105 40
Start-Sleep 3
OpenAgain
Check "A picture put in that folder shows up without a restart" { @(Library).Count -ge 2 -and @(Library)[-1] -ge 1 } 10
Check "A second start does not start a second copy" { @(Get-Process pythonw -ErrorAction SilentlyContinue).Count -eq 1 }

# ---- a taskbar that hides itself comes up over whatever is there
[Desktop]::HideTaskbar($true); Start-Sleep 3
OpenAgain
$bar = [Desktop]::Taskbar(); $height = $bar.Bottom - $bar.Top
$bottom = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds.Bottom
Photo "hiding-taskbar"
Check "With a taskbar that hides itself, the gallery opens above where it comes up" {
    [Desktop]::TaskbarHides() -and $height -ge 30 -and [Desktop]::Gallery().Bottom -gt 0 -and [Desktop]::Gallery().Bottom -le $bottom - $height }
[Desktop]::HideTaskbar($false); Start-Sleep 3
Check "... and where the taskbar stays, right above it" { OpenAgain; [Desktop]::Gallery().Bottom -eq [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea.Bottom }

# ---- its icon, on the taskbar as most people put it
Draw "purple" 110 60 170
Draw "teal" 30 140 130
foreach ($icon in Get-ChildItem "HKCU:\Control Panel\NotifyIconSettings" -ErrorAction SilentlyContinue) {
    if ((Get-ItemProperty $icon.PSPath).ExecutablePath -match "SummitWallpapers.*pythonw") { Set-ItemProperty $icon.PSPath IsPromoted 1 -Type DWord }
}
Start-Sleep 3
Check "Scrolling on its icon changes the wallpaper" {
    $was = Wall current; $r = [Desktop]::TrayIcon()
    [Desktop]::Point(($r.Left + $r.Right) / 2, ($r.Top + $r.Bottom) / 2); [Desktop]::Mouse("wheel")
    Start-Sleep 4; (Wall current) -ne $was } 30

# ---- its button on the taskbar. Windows 11 lets an app ask for one; Windows Server refuses, so there nothing is offered
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$UI = [System.Windows.Automation.AutomationElement]
function Find($in, $by, [string]$is) { $in.FindFirst("Descendants", (New-Object System.Windows.Automation.PropertyCondition($by, $is))) }
function Top($by, [string]$is) { $UI::RootElement.FindFirst("Children", (New-Object System.Windows.Automation.PropertyCondition($by, $is))) }
function Offer { $gallery = Top $UI::NameProperty "Summit Wallpapers"; if ($gallery) { Find $gallery $UI::NameProperty "Pin Summit to the taskbar" } }
function Button { Find (Top $UI::ClassNameProperty "Shell_TrayWnd") $UI::AutomationIdProperty "Appid: $($app.PackageFamilyName)!SummitWallpapers" }
function Use($element, [string]$what) {
    if (-not $element) { return }                              # the check it is for says that it is missing
    do {                                                       # buttons move when another app opens, on this machine at any time
        $r = $element.Current.BoundingRectangle; [Desktop]::Point($r.X + $r.Width / 2, $r.Y + $r.Height / 2)
    } while ($element.Current.BoundingRectangle.X -ne $r.X)
    [Desktop]::Mouse($what); Start-Sleep 4
}
# the button used on an open or on a closed gallery: is it open then? (Whatever else opens here can close the gallery, so
# the checks may try again. A fault of Summit's is there every time.)
function OpenAfter([string]$what, [bool]$on) {
    if ((IsOpen) -and -not $on) { [System.Windows.Forms.SendKeys]::SendWait("{ESC}"); Start-Sleep 2 }
    if ($on -and -not (IsOpen)) { OpenAgain }
    Use (Button) $what; IsOpen
}
if ($windows.InstallationType -eq "Client") {
    Check "The gallery offers a button on the taskbar" { if (-not (IsOpen)) { OpenAgain }; Offer } 60
    Check "... Windows asks, and a Yes puts it there" {
        if (-not (Button)) {
            if (-not (IsOpen)) { OpenAgain }
            Use (Offer) "click"
            Photo "windows-asks"
            $free = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
            [Desktop]::Point($free.Right - 284, $free.Bottom - 45); [Desktop]::Mouse("click")    # Yes, beside the clock
            Start-Sleep 5
            Photo "on-the-taskbar"
        }
        (Button) -and (Log) -match "the taskbar: yes" } 60
    Check "A click on the button opens the gallery" { OpenAfter "click" $false } 40
    Photo "gallery-from-button"
    Check "... and the next one closes it" { -not (OpenAfter "click" $true) } 40
    Check "A double click opens it too, and leaves it open" { OpenAfter "double click" $false } 40
    Check "... or closes it" { -not (OpenAfter "double click" $true) } 40
    Check "The wheel on it changes the wallpaper" { $was = Wall current; Use (Button) "wheel"; (Wall current) -ne $was } 40
    Check "Its menu opens Settings" {
        Use (Button) "right click"
        Photo "menu-of-the-button"
        # the third of the menu's five entries, 100 px above the taskbar (UI Automation does not see into this menu)
        $r = (Button).Current.BoundingRectangle
        [Desktop]::Point($r.X + $r.Width / 2 - 60, $r.Y - 100); [Desktop]::Mouse("click"); Start-Sleep 5
        [Desktop]::Shows("Summit Wallpapers settings") } 40
} else {
    OpenAgain
    Check "No button on the taskbar is offered where Windows lets no app ask for one" { -not (Offer) }
}
# What the photo site or the network does is not the package's doing. Nor is a new picture that the virus scanner holds for
# a moment: Qt notes that it cannot open it, and the gallery looks again a second later.
$others = "https://|Cannot open: file:///\S+/Wallpapers/"
Check "Not a single warning in its log so far" {
    -not ((Log) -split "`n" | Where-Object { $_ -match "WARNING|ERROR|CRITICAL" -and $_ -notmatch $others }) }
Copy-Item $log "$Report\summit-wallpapers.log"
Get-Process pythonw -ErrorAction SilentlyContinue | Stop-Process -Force      # the wall command is next, on its own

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

# ---- the accent colour, as its switch in Settings does it, over a colour chosen by hand: with Windows' own "from my
# background" on, Windows picks a new one for every wallpaper in between
Set-ItemProperty "HKCU:\Control Panel\Desktop" AutoColorization 0
$null = Wall set "$library\orange.jpg"
do { $before = Accent; Start-Sleep 5 } while ((Accent) -ne $before)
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

# ---- a later start, with pictures in the library
StartIt
Check "A later start opens the gallery on the library" { @(Library)[-1] -ge 3 -and (Log) -match "(?s)started \(installed\).*started \(installed\)" } 60
Start-Sleep 6
Photo "later-start"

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
