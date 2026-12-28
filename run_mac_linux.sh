#!/bin/bash
cd "$(dirname "$0")"

# Check Python
if ! command -v python3 &>/dev/null; then
    echo "Python 3 not found. Install from https://python.org"
    exit 1
fi

echo "Checking dependencies..."
python3 -m pip install -r requirements.txt -q

echo "Launching StegoVault..."
python3 main.py
