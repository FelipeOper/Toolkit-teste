@echo off
rem Deixe aberto: toda vez que espetar o pen drive com as gravacoes do PS5,
rem os videos novos sao copiados para Videos\eFootball e cortados.
rem Para abrir sozinho ao ligar o PC: Win+R, digite shell:startup e coloque um atalho deste arquivo la.
chcp 65001 >nul
python "%~dp0coletar.py" pendrive --vigiar --cortar
pause
