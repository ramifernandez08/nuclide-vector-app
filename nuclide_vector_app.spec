# PyInstaller spec — Nuclide Vector App (modo --onefile)
# Build:  uv run pyinstaller nuclide_vector_app.spec --clean --noconfirm
# Output: dist/NuclideVectorApp.exe  (un solo archivo, ~150-250 MB)
#
# Trade-off vs --onedir:
#   + Distribución: 1 solo archivo, doble-click y listo
#   - Arranque más lento la primera vez (8-15s extrayendo a %TEMP%)
#   - Antivirus puede flagueá heurísticamente (firma necesitaría code-signing)

# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_submodules,
    copy_metadata,
)

hidden_imports = []
datas = []

for pkg in ("streamlit", "altair", "plotly", "pandas", "numpy"):
    hidden_imports += collect_submodules(pkg)
    datas += collect_data_files(pkg)
    try:
        datas += copy_metadata(pkg)
    except Exception:
        pass

# La app la corre `run_app.py`, pero `streamlit_app.py`, `app/` y la config
# `.streamlit/` deben viajar como datas para que `streamlit run` los encuentre
# dentro del bundle.
datas += [
    ("streamlit_app.py", "."),
    ("app", "app"),
    (".streamlit", ".streamlit"),
]

block_cipher = None

a = Analysis(
    ["run_app.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "tkinter",
        "PyQt5",
        "PyQt6",
        "PySide2",
        "PySide6",
        "IPython",
        "jupyter",
    ],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# --onefile: incluimos binarios, zipfiles y datas DIRECTAMENTE en el EXE.
# No hay COLLECT — un solo archivo final.
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="NuclideVectorApp",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,          # SIN ventana negra — modo windowed nativo
    icon=None,
    disable_windowed_traceback=False,
)
