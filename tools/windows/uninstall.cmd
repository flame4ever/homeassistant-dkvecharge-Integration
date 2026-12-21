@echo off
rem DKV eCharge fuer Home Assistant - Anmelde-Helfer entfernen
reg delete "HKCU\Software\Classes\com.dkv-mobility.app" /f >nul 2>&1
rmdir /S /Q "%LOCALAPPDATA%\DKV-eCharge-HA" >nul 2>&1
echo Der DKV-Anmelde-Helfer wurde entfernt.
pause
