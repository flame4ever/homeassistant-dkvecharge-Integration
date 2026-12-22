@echo off
rem DKV eCharge fuer Home Assistant - Anmelde-Helfer installieren (ohne Adminrechte)
set "DIR=%LOCALAPPDATA%\DKV-eCharge-HA"
if not exist "%~dp0dkv-login.ps1" goto :unzip
if not exist "%DIR%" mkdir "%DIR%"
copy /Y "%~dp0dkv-login.ps1" "%DIR%\dkv-login.ps1" >nul || goto :fail
reg add "HKCU\Software\Classes\com.dkv-mobility.app" /ve /d "URL:DKV eCharge Home Assistant" /f >nul || goto :fail
reg add "HKCU\Software\Classes\com.dkv-mobility.app" /v "URL Protocol" /d "" /f >nul || goto :fail
reg add "HKCU\Software\Classes\com.dkv-mobility.app\shell\open\command" /ve /d "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"%DIR%\dkv-login.ps1\" \"%%1\"" /f >nul || goto :fail
echo.
echo Fertig. Der DKV-Anmelde-Helfer ist installiert.
echo Du kannst jetzt in Home Assistant "Anmelden wie in der DKV-App" waehlen.
echo.
pause
exit /b 0
:fail
echo.
echo Installation fehlgeschlagen.
pause
exit /b 1
:unzip
echo.
echo Die Datei dkv-login.ps1 fehlt neben install.cmd.
echo Bitte die ZIP-Datei zuerst entpacken: Rechtsklick, "Alle extrahieren".
echo Danach install.cmd im entpackten Ordner doppelklicken.
echo.
pause
exit /b 1
