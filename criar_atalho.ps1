# Cria o atalho "Curiozera (servidor)" na pasta Inicializar (roda o server.py sem janela ao ligar o PC)
$pasta = [Environment]::GetFolderPath('Startup')
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path $pasta 'Curiozera (servidor).lnk'))
$lnk.TargetPath = 'C:\Users\hydan\AppData\Local\Programs\Python\Python313\pythonw.exe'
$lnk.Arguments = '"D:\Loja\Programa\Curiozera\server.py"'
$lnk.WorkingDirectory = 'D:\Loja\Programa\Curiozera'
$lnk.Description = 'Curiozera: curiosidade de games do dia (servidor)'
$lnk.Save()
Write-Host "Atalho criado em $pasta"
