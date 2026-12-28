"""Reads text on still pictures with what this PC already has: Windows' own text recognition,
or Tesseract when it is installed. Nothing is downloaded or sent anywhere."""
from __future__ import annotations
import json
import os
import shutil
from pathlib import Path

MAX_LINES = 40

_SCRIPT = r"""param([string]$Folder)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-For($operation, [Type]$type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
  $null = $task.Wait(-1)
  $task.Result
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { exit 3 }
foreach ($file in (Get-ChildItem -LiteralPath $Folder -Filter 'still-*.jpg' | Sort-Object Name)) {
  $item = Wait-For ([Windows.Storage.StorageFile]::GetFileFromPathAsync($file.FullName)) ([Windows.Storage.StorageFile])
  $stream = Wait-For ($item.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  try {
    $decoder = Wait-For ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Wait-For ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result = Wait-For ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $lines = @($result.Lines | Select-Object -First 40 | ForEach-Object {
      $_.Text.Substring(0, [Math]::Min(120, $_.Text.Length)) })
    [Console]::WriteLine((ConvertTo-Json -Compress -InputObject @{ name = $file.Name; lines = $lines }))
  } finally { $stream.Dispose() }
}
"""


def engine():
    """The recognizer this PC has: ("windows"|"tesseract", program), or (None, why not)."""
    if os.name == "nt":
        shell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        if shell.is_file():
            return "windows", str(shell)
    found = shutil.which("tesseract")
    if found:
        return "tesseract", found
    return None, "This PC has no text recognition. Install Tesseract to search text on screen."


def read_stills(kind, program, folder, stills, process, check):
    """{still name: [lines]} for the stills of one folder."""
    result = {}
    if not stills:
        return result
    if kind == "windows":
        script = folder / "read.ps1"
        script.write_text(_SCRIPT, encoding="utf-8")

        def take(line):
            try:
                row = json.loads(line)
            except ValueError:
                return
            if isinstance(row, dict):
                result[str(row.get("name"))] = _lines(row.get("lines"))
        process([program, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                 str(script), "-Folder", str(folder)], check, on_line=take)
        return result
    for _, still in stills:
        rows = []
        process([program, str(still), "stdout", "--psm", "11"], check, on_line=rows.append)
        result[still.name] = _lines(rows)
    return result


def _lines(rows):
    if isinstance(rows, str):
        rows = [rows]
    clean = [" ".join(str(row).split())[:120] for row in rows or []]
    return [row for row in clean if sum(ch.isalnum() for ch in row) >= 2][:MAX_LINES]
