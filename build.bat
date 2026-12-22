@echo off
set BLENDER_EXE="C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"

echo Building Pulsar UV Extension...
%BLENDER_EXE% --command extension build --source-dir . --output-dir ..

echo Build complete!
pause
