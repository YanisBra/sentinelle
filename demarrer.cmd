@echo off
rem Demarre la version complete sous Windows. Pour arreter : Ctrl+C, puis arreter.cmd
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
if not exist donnees mkdir donnees

docker info >nul 2>&1
if not errorlevel 1 goto pret
echo Ouverture de Docker
start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
:attendre
ping -n 3 127.0.0.1 >nul
docker info >nul 2>&1
if errorlevel 1 goto attendre

:pret
rem En veille, Docker ne trouve plus ses images et les retelecharge : lancer un petit conteneur le reveille.
docker run --rm --pull never postgres:16-alpine true >nul 2>&1
if errorlevel 1 echo Premier lancement : telechargement des outils, plusieurs minutes
echo Demarrage d'Airflow, une minute environ (plusieurs au premier lancement)
docker compose up -d --wait
if errorlevel 1 goto erreur
python -u serveur.py
if errorlevel 1 goto erreur
exit /b 0

:erreur
echo Le demarrage a echoue : le message est juste au-dessus.
pause
exit /b 1
