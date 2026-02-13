# Radio Controller Launcher
# Starts both the Python backend and the Chrome app window

# Configuration - update this path if your files are in a different location
$ControllerPath = "C:\ServerController"

# Start the Python backend server in a minimized window
Start-Process "python" -ArgumentList "$ControllerPath\pi-music-server.py" -WindowStyle Minimized

# Wait for server to start
Start-Sleep -Seconds 2

# Launch Chrome in app mode (no browser chrome)
Start-Process "chrome.exe" "--app=file:///$ControllerPath/pi-music-controller.html"

# Wait for window to appear
Start-Sleep -Seconds 2

# Position and size the window
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class Win32 {
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);
    [DllImport("user32.dll")] public static extern IntPtr FindWindow(string lpClassName, string lpWindowName);
}
"@
$hwnd = [Win32]::FindWindow($null, "Radio Controller")
[Win32]::SetWindowPos($hwnd, 0, 100, 100, 700, 900, 0x0040)
