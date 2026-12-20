@echo off
rem Para o servidor do Curiozera (que roda sem janela)
powershell -NoProfile -Command "$c = Get-NetTCPConnection -LocalPort 8813 -State Listen -ErrorAction SilentlyContinue; if ($c) { Stop-Process -Id $c.OwningProcess -Force; Write-Host 'Curiozera parado.' } else { Write-Host 'O Curiozera nao estava rodando.' }"
timeout /t 3 >nul
