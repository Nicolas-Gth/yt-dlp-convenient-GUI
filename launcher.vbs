' launcher.vbs for Libretto
' Resolves pythonw.exe (bundled Python first, then venv, then PATH) and
' launches run.py silently.

Option Explicit

Const LEGACY_APP_NAME = "yt-dlp Convenient GUI"
Const APP_DISPLAY_NAME = "Libretto"

Dim WshShell, FSO, AppDir, PythonExe, Args, VenvPython, VenvPythonExe
Dim BundledPython, BundledPythonExe

Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")

AppDir = FSO.GetParentFolderName(WScript.ScriptFullName)

' Rename shortcuts created by older versions before launching the app.
MigrateLegacyShortcuts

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
    PythonExe = FindPythonInPath()
End If

If PythonExe = "" Then
    ShowPythonMissingError
End If

Args = """" & FSO.BuildPath(AppDir, "run.py") & """"

On Error Resume Next
WshShell.CurrentDirectory = AppDir
Err.Clear
WshShell.Run """" & PythonExe & """ " & Args, 0, False

If Err.Number <> 0 Then
    On Error GoTo 0
    ShowPythonMissingError
End If
On Error GoTo 0

Function FindPythonInPath()
    Dim pathEnv, dirs, dir, candidate
    FindPythonInPath = ""
    pathEnv = WshShell.ExpandEnvironmentStrings("%PATH%")
    dirs = Split(pathEnv, ";")
    For Each dir In dirs
        dir = Trim(Replace(dir, """", ""))
        If Len(dir) > 0 Then
            ' Skip the Microsoft Store python.exe/pythonw.exe alias stub.
            If InStr(1, dir, "\WindowsApps", vbTextCompare) = 0 Then
                candidate = FSO.BuildPath(dir, "pythonw.exe")
                If FSO.FileExists(candidate) Then
                    FindPythonInPath = candidate
                    Exit Function
                End If
                candidate = FSO.BuildPath(dir, "python.exe")
                If FSO.FileExists(candidate) Then
                    FindPythonInPath = candidate
                    Exit Function
                End If
            End If
        End If
    Next
End Function

Sub ShowPythonMissingError()
    MsgBox "Libretto could not start because Python was not found." & vbCrLf & vbCrLf & _
           "Expected at:" & vbCrLf & VenvPython & vbCrLf & _
           "or:" & vbCrLf & BundledPython & vbCrLf & vbCrLf & _
           "Please reinstall Libretto.", vbCritical, "Libretto"
    WScript.Quit 1
End Sub

Sub MigrateLegacyShortcuts()
    Dim folders, i, folderPath

    On Error Resume Next

    folders = Array("Desktop", "AllUsersDesktop")
    For i = 0 To UBound(folders)
        folderPath = ""
        folderPath = WshShell.SpecialFolders(folders(i))
        If Len(folderPath) > 0 Then
            If FSO.FolderExists(folderPath) Then
                MigrateDesktopShortcut folderPath
            End If
        End If
        Err.Clear
    Next

    folders = Array("Programs", "AllUsersPrograms")
    For i = 0 To UBound(folders)
        folderPath = ""
        folderPath = WshShell.SpecialFolders(folders(i))
        If Len(folderPath) > 0 Then
            If FSO.FolderExists(folderPath) Then
                MigrateProgramsShortcuts folderPath
            End If
        End If
        Err.Clear
    Next

    On Error GoTo 0
End Sub

Sub MigrateDesktopShortcut(folderPath)
    Dim legacyPath, newPath
    legacyPath = FSO.BuildPath(folderPath, LEGACY_APP_NAME & ".lnk")
    newPath = FSO.BuildPath(folderPath, APP_DISPLAY_NAME & ".lnk")
    If Not FSO.FileExists(legacyPath) Then Exit Sub
    If FSO.FileExists(newPath) Then
        FSO.DeleteFile legacyPath, True
    Else
        FSO.MoveFile legacyPath, newPath
    End If
End Sub

Sub MigrateProgramsShortcuts(programsPath)
    Dim legacyShortcut, newShortcut, legacyGroup, newGroup
    legacyShortcut = FSO.BuildPath(programsPath, LEGACY_APP_NAME & ".lnk")
    newShortcut = FSO.BuildPath(programsPath, APP_DISPLAY_NAME & ".lnk")
    If FSO.FileExists(legacyShortcut) Then
        If FSO.FileExists(newShortcut) Then
            FSO.DeleteFile legacyShortcut, True
        Else
            FSO.MoveFile legacyShortcut, newShortcut
        End If
    End If

    legacyGroup = FSO.BuildPath(programsPath, LEGACY_APP_NAME)
    newGroup = FSO.BuildPath(programsPath, APP_DISPLAY_NAME)
    If FSO.FolderExists(legacyGroup) Then
        If FSO.FolderExists(newGroup) Then
            MergeFolder legacyGroup, newGroup
        Else
            FSO.MoveFolder legacyGroup, newGroup
        End If
    End If

    If FSO.FolderExists(newGroup) Then
        RenameLegacyFiles newGroup
    End If
End Sub

Sub MergeFolder(sourceFolder, targetFolder)
    Dim folder, file, names, i, count, newName, destPath
    Set folder = FSO.GetFolder(sourceFolder)
    count = folder.Files.Count
    If count > 0 Then
        ReDim names(count - 1)
        i = 0
        For Each file In folder.Files
            names(i) = file.Name
            i = i + 1
        Next
        For i = 0 To count - 1
            newName = Replace(names(i), LEGACY_APP_NAME, APP_DISPLAY_NAME)
            destPath = FSO.BuildPath(targetFolder, newName)
            If FSO.FileExists(destPath) Then
                FSO.DeleteFile FSO.BuildPath(sourceFolder, names(i)), True
            Else
                FSO.MoveFile FSO.BuildPath(sourceFolder, names(i)), destPath
            End If
        Next
    End If
    If folder.Files.Count = 0 And folder.SubFolders.Count = 0 Then
        FSO.DeleteFolder sourceFolder, True
    End If
End Sub

Sub RenameLegacyFiles(folderPath)
    Dim folder, file, names, i, count, newName, destPath
    Set folder = FSO.GetFolder(folderPath)
    count = folder.Files.Count
    If count = 0 Then Exit Sub
    ReDim names(count - 1)
    i = 0
    For Each file In folder.Files
        names(i) = file.Name
        i = i + 1
    Next
    For i = 0 To count - 1
        If InStr(1, names(i), LEGACY_APP_NAME, vbTextCompare) > 0 Then
            newName = Replace(names(i), LEGACY_APP_NAME, APP_DISPLAY_NAME)
            destPath = FSO.BuildPath(folderPath, newName)
            If FSO.FileExists(destPath) Then
                FSO.DeleteFile FSO.BuildPath(folderPath, names(i)), True
            Else
                FSO.MoveFile FSO.BuildPath(folderPath, names(i)), destPath
            End If
        End If
    Next
End Sub
