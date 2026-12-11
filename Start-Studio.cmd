@echo off
setlocal
set "STUDIO_ROOT=%~dp0"
set "COMFY_ROOT=D:\AI\ComfyUI_windows_portable"
if exist "%STUDIO_ROOT%studio\comfy-root.txt" set /p "COMFY_ROOT=" < "%STUDIO_ROOT%studio\comfy-root.txt"
if not defined STUDIO_STABLE_AUDIO_RUNTIME for %%D in ("%COMFY_ROOT%\..\stable-audio-3") do set "STUDIO_STABLE_AUDIO_RUNTIME=%%~fD"
if not defined STUDIO_HOLOS_ROOT if exist "%COMFY_ROOT%\..\holos-tts\holos-model\" for %%D in ("%COMFY_ROOT%\..\holos-tts") do set "STUDIO_HOLOS_ROOT=%%~fD"
if not defined UV_PYTHON_INSTALL_DIR for %%D in ("%COMFY_ROOT%\..\python") do set "UV_PYTHON_INSTALL_DIR=%%~fD"
set "STORAGE_ROOT="
set /p "STORAGE_ROOT=" < "%STUDIO_ROOT%studio\storage-root.txt"
if not defined STORAGE_ROOT (
    echo Studio storage is not configured in studio\storage-root.txt.
    exit /b 1
)

set "TEMP=%STORAGE_ROOT%\temp\process"
set "TMP=%TEMP%"
set "TMPDIR=%TEMP%"
set "PYTHONPYCACHEPREFIX=%STORAGE_ROOT%\cache\python"
set "PIP_CACHE_DIR=%STORAGE_ROOT%\cache\pip"
set "HF_HUB_CACHE=%STORAGE_ROOT%\cache\huggingface\hub"
set "HF_XET_CACHE=%STORAGE_ROOT%\cache\huggingface\xet"
set "HF_ASSETS_CACHE=%STORAGE_ROOT%\cache\huggingface\assets"
set "HF_DATASETS_CACHE=%STORAGE_ROOT%\cache\huggingface\datasets"
set "TORCH_HOME=%STORAGE_ROOT%\cache\torch"
set "TORCH_EXTENSIONS_DIR=%TORCH_HOME%\extensions"
set "TRITON_CACHE_DIR=%STORAGE_ROOT%\cache\triton"
set "CUDA_CACHE_PATH=%STORAGE_ROOT%\cache\cuda"
set "NODE_COMPILE_CACHE=%STORAGE_ROOT%\cache\node"
set "NPM_CONFIG_CACHE=%STORAGE_ROOT%\cache\npm"

for %%D in ("%STORAGE_ROOT%\input" "%STORAGE_ROOT%\output" "%STORAGE_ROOT%\projects" "%STORAGE_ROOT%\temp\comfy" "%TEMP%" "%STUDIO_ROOT%media\user") do (
    if not exist "%%~D\" mkdir "%%~D"
    if not exist "%%~D\" (
        echo Cannot create studio directory "%%~D".
        exit /b 1
    )
)
if /i "%~1"=="--shell" (
    "%ComSpec%" /d /k cd /d "%STUDIO_ROOT%."
    exit /b
)
if not exist "%COMFY_ROOT%\python_embeded\python.exe" (
    echo ComfyUI runtime missing: "%COMFY_ROOT%"
    exit /b 1
)
set "EXTRA_MODELS="
if exist "%STUDIO_ROOT%studio\extra_model_paths.yaml" set EXTRA_MODELS=--extra-model-paths-config "%STUDIO_ROOT%studio\extra_model_paths.yaml"
pushd "%COMFY_ROOT%"
".\python_embeded\python.exe" -s -B ".\ComfyUI\main.py" --windows-standalone-build --listen 127.0.0.1 --port 8188 --offline --disable-all-custom-nodes --disable-auto-launch --cache-none %EXTRA_MODELS% --input-directory "%STORAGE_ROOT%\input" --output-directory "%STORAGE_ROOT%\output" --temp-directory "%STORAGE_ROOT%\temp\comfy" --user-directory "%STUDIO_ROOT%media\user"
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
