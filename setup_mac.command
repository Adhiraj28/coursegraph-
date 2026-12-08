#!/bin/bash
# One-time setup of CourseGraph on a Mac. Double-click it, or run: bash setup_mac.command
set -e
cd "$(dirname "$0")"

PY=""
for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && \
       "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
        PY="$candidate"
        break
    fi
done
if [ -z "$PY" ]; then
    echo "CourseGraph needs Python 3.10 or newer, and this Mac doesn't have it."
    echo "Install Python 3.13 from python.org (the page is opening), then run this again."
    open "https://www.python.org/downloads/macos/"
    exit 1
fi
echo "Using $($PY --version)"

if [ "$(uname -m)" != "arm64" ]; then
    echo "Note: this is an Intel Mac. PyTorch no longer ships for Intel Macs, so the install may fail."
fi

echo "Creating the environment in .venv ..."
"$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip --quiet
echo "Installing packages (a few minutes the first time) ..."
.venv/bin/python -m pip install -r requirements-app.txt

if [ ! -f .env ]; then
    echo "Warning: no .env file, so no API key. Copy .env from the Windows laptop into this folder."
fi

check_index() {
    .venv/bin/python - <<'EOF'
from coursegraph import rag
docs = rag.retrieve("What are the prerequisites for COMP-3710?")
assert any("COMP-3710" in d.page_content for d in docs), "COMP-3710 not retrieved"
print(f"Index OK: {len(docs)} sources retrieved for a test question.")
EOF
}

echo "Checking the index (downloads the small embedding model the first time) ..."
if ! check_index; then
    echo "The copied index didn't load, so rebuilding it from the PDFs (a minute or two) ..."
    .venv/bin/python -m coursegraph.build
    check_index
fi

chmod +x start_mac.command 2>/dev/null || true
echo
echo "Setup finished. To start the app: double-click start_mac.command, or run: bash start_mac.command"
