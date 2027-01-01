@echo off
rem Starts octoductai from this checkout, with its own settings in
rem %LOCALAPPDATA%\OctoductAI Dev, never the installed app's.
rem -P: without it, Python would look for the app's modules in the current folder first.
rem Set up the .venv first, as docs\development.md says.
"%~dp0.venv\Scripts\python.exe" -P -m octoductai %*
exit /b %errorlevel%
