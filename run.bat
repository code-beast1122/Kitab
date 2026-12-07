@echo off
setlocal
cd /d "%~dp0"

if not exist "venv\" (
    echo Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo Failed to create virtual environment.
        pause
        exit /b 1
    )
)

call "venv\Scripts\activate.bat"
if errorlevel 1 (
    echo Failed to activate virtual environment.
    pause
    exit /b 1
)

pip install -r requirements.txt
if errorlevel 1 (
    echo Failed to install dependencies.
    pause
    exit /b 1
)

where node >nul 2>nul
if errorlevel 1 (
    echo Warning: Node.js is not installed. The frontend cannot be built and the UI will not load until Node.js is installed and the frontend is built manually.
) else (
    pushd frontend
    if not exist "node_modules\" (
        echo Installing frontend dependencies...
        call npm install
        if errorlevel 1 (
            popd
            echo Failed to install frontend dependencies.
            pause
            exit /b 1
        )
    )
    echo Building frontend...
    call npm run build
    if errorlevel 1 (
        popd
        echo Failed to build frontend.
        pause
        exit /b 1
    )
    popd
)

python main.py
if errorlevel 1 (
    echo Application exited with an error.
    pause
    exit /b 1
)
