@echo off
echo Starting Pharos Reaper Terminal...
echo.

echo [1/2] Starting HTTP Server on port 8000...
start "HTTP Server" cmd /k "python -m http.server 8000"

timeout /t 2 /nobreak >nul

echo [2/2] Starting Proxy Server on port 8080...
start "Proxy Server" cmd /k "python proxy_server.py"

timeout /t 2 /nobreak >nul

echo.
echo ========================================
echo Servers started!
echo ========================================
echo HTTP Server: http://localhost:8000
echo Proxy Server: http://localhost:8080
echo.
echo Open http://localhost:8000/index.html in your browser
echo.
echo Press any key to exit...
pause >nul

