@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
if /i "%CONDA_DEFAULT_ENV%"=="torch311" goto active
set "runner=conda"
where conda >nul 2>&1 && goto run
for %%D in ("%USERPROFILE%\miniconda3" "%USERPROFILE%\anaconda3" "%ProgramData%\miniconda3" "%ProgramData%\anaconda3") do (
    if exist "%%~D\condabin\conda.bat" (
        set "runner=%%~D\condabin\conda.bat"
        goto run
    )
)
echo Conda not found. Open Anaconda Prompt and run start.bat in the extracted folder.
goto failed
:run
call "%runner%" run --no-capture-output -n torch311 python -I -X utf8 launcher.py %*
goto check
:active
"%CONDA_PREFIX%\python.exe" -I -X utf8 launcher.py %*
:check
if not errorlevel 1 exit /b 0
:failed
echo Check the error above and the installation guide in this folder.
pause
exit /b 1
