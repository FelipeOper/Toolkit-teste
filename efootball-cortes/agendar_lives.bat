@echo off
rem Cria uma tarefa no Windows que baixa e corta as lives novas todo dia as 4h.
rem (Configure o link do canal no baixar_lives.bat antes.) Para remover:
rem   schtasks /delete /tn "Cortes eFootball - lives" /f
schtasks /create /tn "Cortes eFootball - lives" /tr "\"%~dp0baixar_lives.bat\" agendado" /sc daily /st 04:00 /f
pause
