@echo off
rem De dois cliques e cole os links do myinstants, um por vez.
chcp 65001 >nul
:pedir
set LINK=
set /p LINK=Cole o link do myinstants (ou so Enter para sair): 
if "%LINK%"=="" goto fim
python "%~dp0baixar_memes.py" "%LINK%" -o "%~dp0memes"
echo.
goto pedir
:fim
