@echo off
cd /d "%~dp0"
start "church-schedule-server" /min py -3 serve.py
timeout /t 1 >nul
start "" "http://127.0.0.1:8765/code_artifact.html"
echo.
echo 로컬: http://127.0.0.1:8765/code_artifact.html
echo 같은 Wi-Fi의 다른 기기에서는 이 PC의 IP로 접속하세요.
echo 예: http://192.168.0.10:8765/code_artifact.html
echo.
