# Running CourseGraph on a Mac

Works on Apple Silicon Macs (M1 or newer). An Intel Mac may fail to install PyTorch.

1. **Python.** In Terminal, run `python3 --version`. If it says 3.10 or newer, skip this step.
   Otherwise install Python 3.13 from https://www.python.org/downloads/macos/.
2. **Unzip** `CourseGraph-mac.zip`, for example onto the Desktop.
3. **Set up once.** In Terminal:
   ```
   cd ~/Desktop/CourseGraph
   bash setup_mac.command
   ```
   It installs the packages (a few minutes, about 1 GB) and checks the index with a test
   question. It needs internet.
4. **Start the app** whenever you need it:
   ```
   cd ~/Desktop/CourseGraph
   bash start_mac.command
   ```
   The browser opens at http://localhost:8501. Keep the Terminal window open; press
   Ctrl+C there to stop.

Double-clicking the `.command` files also works. If macOS says it can't verify the
developer, right-click the file, choose Open, then Open again.

The folder holds the API keys in `.env`. Delete the folder after the demo.
