' launcher.vbs for Libretto
' Resolves pythonw.exe (bundled Python first, then venv, then PATH) and
' launches run.py silently.

Option Explicit

Dim WshShell, FSO, AppDir, PythonExe, Args, VenvPython, VenvPythonExe
Dim BundledPython, BundledPythonExe

Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")

AppDir = FSO.GetParentFolderName(WScript.ScriptFullName)

VenvPython = FSO.BuildPath(AppDir, "venv\Scripts\pythonw.exe")
VenvPythonExe = FSO.BuildPath(AppDir, "venv\Scripts\python.exe")
BundledPython = FSO.BuildPath(AppDir, "python\pythonw.exe")
BundledPythonExe = FSO.BuildPath(AppDir, "python\python.exe")

' Prefer the Python bundled by the installer, then the venv, then PATH.
If FSO.FileExists(BundledPython) Then
    PythonExe = BundledPython
ElseIf FSO.FileExists(BundledPythonExe) Then
    PythonExe = BundledPythonExe
ElseIf FSO.FileExists(VenvPython) Then
    PythonExe = VenvPython
ElseIf FSO.FileExists(VenvPythonExe) Then
    PythonExe = VenvPythonExe
Else
    PythonExe = "pythonw.exe"
End If

Args = """" & FSO.BuildPath(AppDir, "run.py") & """"

On Error Resume Next
WshShell.CurrentDirectory = AppDir
Err.Clear
WshShell.Run """" & PythonExe & """ " & Args, 0, False
If Err.Number <> 0 And PythonExe = "pythonw.exe" Then
    Err.Clear
    WshShell.Run """python.exe"" " & Args, 0, False
End If

If Err.Number <> 0 Then
    On Error GoTo 0
    MsgBox "Libretto could not start because Python was not found." & vbCrLf & vbCrLf & _
           "Expected at:" & vbCrLf & VenvPython & vbCrLf & _
           "or:" & vbCrLf & BundledPython & vbCrLf & vbCrLf & _
           "Please reinstall Libretto.", vbCritical, "Libretto"
    WScript.Quit 1
End If
On Error GoTo 0
