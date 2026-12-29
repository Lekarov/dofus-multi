@echo off
setlocal
cd /d "%~dp0"

echo == 1/4 : installation de PyInstaller ==
python -m pip install --quiet pyinstaller
if errorlevel 1 goto :error

echo == 2/4 : compilation (peut prendre 1-2 minutes) ==
pyinstaller --noconfirm DofusMulti.spec
if errorlevel 1 goto :error

set "DIST=%~dp0dist\DofusMulti"
if not exist "%DIST%" (
    echo ECHEC : %DIST% n'existe pas, la compilation a probablement échoué plus haut.
    goto :error
)

echo == 3/4 : copie des images et du fichier de config a cote de l'exe ==
for %%F in (accept_button.png pret_button.png popup_levelup.png appdata_org.local.txt) do (
    if exist "%~dp0%%F" (
        copy /y "%~dp0%%F" "%DIST%\" >nul
        echo   copie : %%F
    ) else (
        echo   absent ^(ignore^) : %%F
    )
)

echo == 4/4 : creation du raccourci sur le Bureau ==
set "VBS=%TEMP%\dofusmulti_shortcut.vbs"
> "%VBS%" echo Set oWS = WScript.CreateObject("WScript.Shell")
>> "%VBS%" echo sDesktop = oWS.SpecialFolders("Desktop")
>> "%VBS%" echo Set oLink = oWS.CreateShortcut(sDesktop ^& "\DofusMulti.lnk")
>> "%VBS%" echo oLink.TargetPath = "%DIST%\DofusMulti.exe"
>> "%VBS%" echo oLink.WorkingDirectory = "%DIST%"
>> "%VBS%" echo oLink.IconLocation = "%DIST%\DofusMulti.exe"
>> "%VBS%" echo oLink.Save
cscript //nologo "%VBS%"
del "%VBS%"

echo.
echo Termine : raccourci cree sur le Bureau (DofusMulti).
echo Exe : %DIST%\DofusMulti.exe
goto :end

:error
echo.
echo Une etape a echoue, regarde le message ci-dessus.
exit /b 1

:end
pause
