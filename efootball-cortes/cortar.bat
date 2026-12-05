@echo off
rem Arraste videos (ou uma pasta) para cima deste arquivo.
rem Se existir a pasta "memes" aqui do lado, cada corte ganha um meme no momento do lance.
rem Para mudar o padrao, edite a linha do python (ex.: --formato ambos --cenas --assinatura "@seucanal").
chcp 65001 >nul
set MEMES=
if exist "%~dp0memes\" set MEMES=--memes "%~dp0memes"
python "%~dp0cortes.py" %* --formato vertical --max 10 %MEMES%
echo.
pause
