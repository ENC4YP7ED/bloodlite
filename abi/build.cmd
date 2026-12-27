@echo off
setlocal
cd /d "%~dp0.."
if /i "%VSCMD_ARG_TGT_ARCH%"=="x64" goto tools
set "locator=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%locator%" exit /b 3
for /f "usebackq tokens=*" %%V in (`"%locator%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "vspath=%%V"
if not defined vspath exit /b 4
call "%vspath%\Common7\Tools\VsDevCmd.bat" -no_logo -arch=amd64 -host_arch=amd64 || exit /b 5
:tools
if not exist "build" mkdir "build"
cl.exe /nologo /std:c11 /O2 /MT /utf-8 /W3 /c abi\compat.c /Fo:build\compat.obj || exit /b 6
lib.exe /nologo /machine:x64 /out:build\bloodlite_compat.lib compat-engine.obj build\compat.obj || exit /b 7
cl.exe /nologo /std:c11 /O2 /MT /utf-8 /W3 /Iabi tests\abi_probe.c /Fo:build\probe.obj /Fe:build\probe.exe /link /stack:8388608 /implib:build\probe-exports.lib build\bloodlite_compat.lib kernel32.lib synchronization.lib bcrypt.lib ws2_32.lib legacy_stdio_definitions.lib || exit /b 8
build\probe.exe build\probe.db >build\probe.out 2>build\probe.err || exit /b 9
cl.exe /nologo /std:c11 /O2 /MT /utf-8 /W3 /Iabi tests\bound_probe.c /Fo:build\bound.obj /Fe:build\bound.exe /link /stack:8388608 /implib:build\bound-exports.lib build\bloodlite_compat.lib kernel32.lib synchronization.lib bcrypt.lib ws2_32.lib legacy_stdio_definitions.lib || exit /b 11
build\bound.exe build\bound.db >build\bound.out 2>build\bound.err || exit /b 12
cl.exe /nologo /std:c11 /O2 /MT /utf-8 /W3 /Iabi tests\wide_probe.c /Fo:build\wide.obj /Fe:build\wide.exe /link /stack:8388608 /implib:build\wide-exports.lib build\bloodlite_compat.lib kernel32.lib synchronization.lib bcrypt.lib ws2_32.lib legacy_stdio_definitions.lib || exit /b 13
build\wide.exe build\wide.db >build\wide.out 2>build\wide.err || exit /b 14
cl.exe /nologo /std:c11 /O2 /MT /utf-8 /W3 /Iabi tests\prepared_insert_probe.c /Fo:build\prepared.obj /Fe:build\prepared.exe /link /stack:8388608 /implib:build\prepared-exports.lib build\bloodlite_compat.lib kernel32.lib synchronization.lib bcrypt.lib ws2_32.lib legacy_stdio_definitions.lib || exit /b 15
build\prepared.exe build\prepared.db >build\prepared.out 2>build\prepared.err || exit /b 16
exit /b 0
