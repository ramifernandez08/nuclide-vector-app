# PyInstaller spec — Nuclide Vector App
# Build: uv run pyinstaller nuclide_vector_app.spec --clean --noconfirm
# Output: dist/NuclideVectorApp/NuclideVectorApp.exe (modo --onedir)

# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_submodules,
    copy_metadata,
)

# Streamlit precisa que ciertos paquetes lleven metadata + datos completos.
hidden_imports = []
datas = []

for pkg in ("streamlit", "altair", "plotly", "pandas", "numpy"):
    hidden_imports += collect_submodules(pkg)
    datas += collect_data_files(pkg)
    try:
        datas += copy_metadata(pkg)
    except Exception:
        pass

# La app la corre `run_app.py`, pero `streamlit_app.py` debe viajar como data
# para que `streamlit run` lo encuentre en runtime.
datas += [
    ("streamlit_app.py", "."),
    ("app", "app"),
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

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NuclideVectorApp",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,            # mantenemos consola para logs — el user puede ver si algo falla
    icon=None,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="NuclideVectorApp",
)
