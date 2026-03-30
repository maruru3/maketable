@echo off
echo === Maketable Deploy ===
echo Uploading files to Scaleway...

set KEY=C:\Users\15126\.ssh\id_rsa
set SERVER=root@151.115.81.43
set REMOTE=/opt/maketable

:: Create remote directory if not exists
ssh -i %KEY% %SERVER% "mkdir -p %REMOTE%"

:: Python files
scp -i %KEY% server.py cli.py requirements.txt %SERVER%:%REMOTE%/

:: Install dependencies on remote
ssh -i %KEY% %SERVER% "cd %REMOTE% && pip install -r requirements.txt -q"

:: Install Playwright browser on remote (first time only)
ssh -i %KEY% %SERVER% "playwright install chromium 2>/dev/null || echo 'Playwright already installed'"

:: Restart server (systemd)
ssh -i %KEY% %SERVER% "systemctl restart maketable 2>/dev/null || echo 'Service not yet created - see setup instructions'"

:: Wait for server to start
echo.
echo Waiting for server to start...
timeout /t 3 /nobreak >nul

:: Fetch log and check for errors
echo.
echo === Server Log ===
ssh -i %KEY% %SERVER% "journalctl -u maketable --no-pager -n 20 2>/dev/null || echo 'No systemd service yet'"

echo.
ssh -i %KEY% %SERVER% "curl -s -o /dev/null -w 'HTTP Status: %%{http_code}' http://localhost:8050/ 2>/dev/null || echo 'Server not responding'"

echo.
echo Deploy complete!
pause
