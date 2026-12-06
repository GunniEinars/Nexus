# SILENT (D93): log every NEW visible console-type window (classic console, Windows Terminal, pseudo console) with the
# owning process, its command line and its ancestry, so each one can be attributed to NEXUS or to other tooling.
# Read-only: enumerates windows and processes, changes nothing. One line per new window, on stdout.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File console_window_watch.ps1 [-Seconds 3600] [-IntervalMs 500]
param([int]$Seconds = 3600, [int]$IntervalMs = 500)
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text; using System.Collections.Generic;
public class NexusWin { public delegate bool EP(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumWindows(EP f, IntPtr l);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern int GetWindowThreadProcessId(IntPtr h, out int pid);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
 public static List<string> Consoles() { var r = new List<string>(); EnumWindows((h,l)=>{ if(IsWindowVisible(h)){
   var c=new StringBuilder(128); GetClassName(h,c,128); string cls=c.ToString();
   if(cls=="ConsoleWindowClass"||cls=="CASCADIA_HOSTING_WINDOW_CLASS"||cls=="PseudoConsoleWindow"){
     int p; GetWindowThreadProcessId(h,out p); var t=new StringBuilder(256); GetWindowText(h,t,256);
     r.Add(h.ToInt64()+"|"+p+"|"+cls+"|"+t);}} return true;}, IntPtr.Zero); return r; } }
"@
$seen = @{}
foreach ($w in [NexusWin]::Consoles()) { $seen[$w.Split('|')[0]] = $true }   # pre-existing windows are the baseline
"$((Get-Date).ToUniversalTime().ToString('HH:mm:ss')) baseline $($seen.Count) visible console window(s)"
$end = (Get-Date).AddSeconds($Seconds)
while ((Get-Date) -lt $end) {
  foreach ($w in [NexusWin]::Consoles()) {
    $h, $pid0, $cls, $title = $w.Split('|', 4)
    if ($seen.ContainsKey($h)) { continue }
    $seen[$h] = $true
    $procs = @{}; Get-CimInstance Win32_Process | ForEach-Object { $procs[[int]$_.ProcessId] = $_ }
    $fg = [NexusWin]::GetForegroundWindow().ToInt64() -eq [int64]$h
    $chain = @(); $cur = $procs[[int]$pid0]
    for ($i = 0; $i -lt 8 -and $cur; $i++) {
      $cl = ($cur.CommandLine + '') -replace '\s+', ' '
      $chain += ("{0}#{1}[{2}]" -f $cur.Name, $cur.ProcessId, $cl.Substring(0, [Math]::Min(110, $cl.Length)))
      $cur = $procs[[int]$cur.ParentProcessId]
    }
    "$((Get-Date).ToUniversalTime().ToString('HH:mm:ss')) NEW $cls focus=$fg title='$title' :: $($chain -join ' <- ')"
    # Windows Terminal hosts the console, so the window's owner is WT, not the program: list processes created in
    # the last 6 s with their ancestry (the console client is among them).
    $since = (Get-Date).AddSeconds(-6)
    foreach ($np in ($procs.Values | Where-Object { $_.CreationDate -and $_.CreationDate -gt $since -and $_.Name -notin @('WmiPrvSE.exe','conhost.exe') })) {
      $c2 = @(); $cur2 = $np
      for ($j = 0; $j -lt 6 -and $cur2; $j++) {
        $cl2 = ($cur2.CommandLine + '') -replace '\s+', ' '
        $c2 += ("{0}#{1}[{2}]" -f $cur2.Name, $cur2.ProcessId, $cl2.Substring(0, [Math]::Min(90, $cl2.Length)))
        $cur2 = $procs[[int]$cur2.ParentProcessId]
      }
      "    recent: $($c2 -join ' <- ')"
    }
  }
  Start-Sleep -Milliseconds $IntervalMs
}
