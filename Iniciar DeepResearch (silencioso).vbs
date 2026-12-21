' Inicia o Cosmovisao sem nenhuma janela: os servicos sobem ocultos e o navegador abre no fim.
' Uma falha aparece numa caixa de mensagem; o registro fica em logs\iniciador.log.
' Sem argumentos, reinicia os servicos. Com argumentos, usa a operacao informada.
Option Explicit
Dim shell, fso, here, exe, args, i
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
exe = "powershell.exe"
If shell.Run("cmd /c where pwsh >nul 2>nul", 0, True) = 0 Then exe = "pwsh.exe"
args = ""
For i = 0 To WScript.Arguments.Count - 1
    args = args & " " & WScript.Arguments(i)
Next
If WScript.Arguments.Count = 0 Then args = " -Restart"
shell.Run exe & " -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & here & "\DeepResearch.ps1"" -Silent" & args, 0, False
