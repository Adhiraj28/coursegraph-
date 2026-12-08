"""Pack the app into one zip to copy to a Mac: python pack_for_mac.py

Includes the built index, the cached answers, the outlines (only used if the Mac has to
rebuild the index) and .env with the API keys. The zip holds the keys, so delete it from the
other computer after the demo.
"""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "CourseGraph-mac.zip"

INCLUDE = ["app.py", "pyproject.toml", "requirements-app.txt", "setup_mac.command",
           "start_mac.command", "MAC_SETUP.md", ".env", ".streamlit", "assets", "static",
           "coursegraph", "data", "outlines"]
EXECUTABLE = {"setup_mac.command", "start_mac.command"}


def files():
    for name in INCLUDE:
        path = ROOT / name
        if path.is_file():
            yield path
        elif path.is_dir():
            for f in sorted(path.rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts:
                    yield f


def main() -> None:
    count = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files():
            rel = f.relative_to(ROOT).as_posix()
            info = zipfile.ZipInfo.from_file(f, "CourseGraph/" + rel)
            info.create_system = 3  # Unix, so the Mac keeps the permission bits below
            mode = 0o755 if rel in EXECUTABLE else 0o644
            info.external_attr = (0o100000 | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            data = f.read_bytes()
            if rel in EXECUTABLE:
                data = data.replace(b"\r\n", b"\n")  # a Windows line ending breaks a shell script
            z.writestr(info, data)
            count += 1
    if not (ROOT / ".env").exists():
        print("Warning: no .env, so the zip has no API keys.")
    print(f"Wrote {OUT} ({count} files, {OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
