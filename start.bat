@echo off
cd /d "%~dp0"
python -m actlabel doctor || goto fail
if not exist workspace\project.toml python -m actlabel init workspace
start "" http://localhost:8070
python -m actlabel serve workspace --annotator alice
:fail
pause
