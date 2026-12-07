#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate
pip install -r requirements.txt

if command -v node >/dev/null 2>&1; then
    (
        cd frontend
        if [ ! -d "node_modules" ]; then
            echo "Installing frontend dependencies..."
            npm install
        fi
        echo "Building frontend..."
        npm run build
    )
else
    echo "Warning: Node.js is not installed. The frontend cannot be built and the UI will not load until Node.js is installed and the frontend is built manually."
fi

python main.py
