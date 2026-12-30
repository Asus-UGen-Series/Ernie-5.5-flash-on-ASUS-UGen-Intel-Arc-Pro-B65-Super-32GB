@echo off
rem Run from cmd.exe. Override paths in the calling terminal if needed.
if not defined VS2022INSTALLDIR set "VS2022INSTALLDIR=%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools"
if not defined B65_ONEAPI set "B65_ONEAPI=%ProgramFiles(x86)%\Intel\oneAPI"
call "%VS2022INSTALLDIR%\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
call "%B65_ONEAPI%\setvars.bat" --force || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
if not defined ONEAPI_DEVICE_SELECTOR set "ONEAPI_DEVICE_SELECTOR=level_zero:0"
where icx || exit /b 1
where cmake || exit /b 1
where ninja || exit /b 1
sycl-ls
