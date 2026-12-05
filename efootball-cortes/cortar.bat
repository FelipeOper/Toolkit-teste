@echo off
rem Arraste videos (ou uma pasta) para cima deste arquivo.
rem Para mudar o padrao, edite a linha abaixo (ex.: --formato ambos --cenas --assinatura "@seucanal").
chcp 65001 >nul
python "%~dp0cortes.py" %* --formato vertical --max 10
echo.
pause
