@echo off
cd /d "%~dp0"
call "C:\Program Files (x86)\Microsoft Visual Studio\2019\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" x86 >nul
cl /nologo /O1 /MT /GS- /W3 /LD version.c /link /DEF:version.def /OUT:version.dll user32.lib kernel32.lib
