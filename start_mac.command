#!/bin/bash
# Start CourseGraph on a Mac. It opens in the browser at http://localhost:8501.
# Leave this window open while demoing; close it (or press Ctrl+C) to stop the app.
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    echo "Run setup_mac.command first."
    exit 1
fi
exec .venv/bin/python -m streamlit run app.py --server.port 8501
