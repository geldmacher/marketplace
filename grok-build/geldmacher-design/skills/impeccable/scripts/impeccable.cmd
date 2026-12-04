@echo off
setlocal EnableExtensions
rem Do not set PLUGIN_ROOT here; that env var selects the Codex host in resolveHost.
rem cmd searches the working directory before PATH. Resolve node from PATH only,
rem then clear the guard when this launcher set it so the engine does not inherit it.
for %%I in ("%~dp0..\..\..") do set "DESIGN_LAUNCHER_ROOT=%%~fI"
set "cwd_guard="
if not defined NoDefaultCurrentDirectoryInExePath set "cwd_guard=1"& set "NoDefaultCurrentDirectoryInExePath=1"
set "node_bin="
for /f "delims=" %%c in ('where $PATH:node 2^>nul') do if not defined node_bin for %%k in (.exe .com .cmd .bat) do if /I "%%~xc"=="%%k" set "node_bin=%%c"
if not defined node_bin (
  echo impeccable: node was not found on PATH. Design requires Node.js 22 or newer. 1>&2
  exit /b 127
)
if defined cwd_guard set "NoDefaultCurrentDirectoryInExePath="
"%node_bin%" "%DESIGN_LAUNCHER_ROOT%\src\impeccable-launcher.mjs" %*
exit /b %errorlevel%
