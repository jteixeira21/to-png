@echo off
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw "%~dp0To Png.pyw" & exit /b)
where pyw >nul 2>nul && (start "" pyw "%~dp0To Png.pyw" & exit /b)
echo Python isn't installed. Get it from python.org and tick "Add python.exe to PATH".
pause
