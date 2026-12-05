@echo off
rem >>> Troque pelo link da aba de lives do SEU canal (YouTube ou Twitch) <<<
set CANAL=https://www.youtube.com/@SEUCANAL/streams
rem Twitch: set CANAL=https://www.twitch.tv/SEUCANAL/videos?filter=archives

chcp 65001 >nul
python "%~dp0coletar.py" live "%CANAL%" --cortar
if not "%1"=="agendado" pause
