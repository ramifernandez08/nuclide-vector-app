"""Wrapper que inicia Streamlit como subprocess y abre el browser.

Este es el entry point del .exe (PyInstaller lo empaqueta).
NO usar directamente para dev — para dev usar `streamlit run streamlit_app.py`.
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _find_free_port(start: int = 8501, end: int = 8550) -> int:
    """Busca el primer puerto libre en [start, end]."""
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"No hay puertos libres en [{start}, {end}]")


def _open_browser(port: int, delay: float = 2.5) -> None:
    """Abre el browser después de un delay para dar tiempo a Streamlit a arrancar."""
    time.sleep(delay)
    webbrowser.open(f"http://localhost:{port}", new=2)


def main() -> None:
    # Cuando PyInstaller empaca con --onedir, los datos están en sys._MEIPASS
    # o en el directorio del exe. Asumimos que streamlit_app.py viaja al lado del exe.
    if getattr(sys, "frozen", False):
        # Ejecutando desde el .exe
        base = Path(sys._MEIPASS) if hasattr(sys, "_MEIPASS") else Path(sys.executable).parent
    else:
        base = Path(__file__).parent

    streamlit_script = base / "streamlit_app.py"
    if not streamlit_script.exists():
        # Fallback: buscar al lado del .exe (modo onedir)
        alt = Path(sys.executable).parent / "streamlit_app.py"
        if alt.exists():
            streamlit_script = alt
        else:
            print(f"ERROR: no se encontró streamlit_app.py en {base} ni en {alt}", file=sys.stderr)
            sys.exit(1)

    port = _find_free_port()

    # Setear argv como si llamáramos a la CLI de Streamlit.
    # `global.developmentMode=false` debe ir ANTES de `server.port` — Streamlit
    # valida que dev mode no se mezcle con override de puerto.
    sys.argv = [
        "streamlit",
        "run",
        str(streamlit_script),
        "--global.developmentMode=false",
        f"--server.port={port}",
        "--server.headless=true",
        "--server.runOnSave=false",
        "--browser.gatherUsageStats=false",
        "--server.fileWatcherType=none",
    ]

    # Lanzar el browser en background
    threading.Thread(target=_open_browser, args=(port,), daemon=True).start()

    print(f"Iniciando Nuclide Vector App en http://localhost:{port}")
    print("Cerrá esta ventana para terminar la aplicación.")

    # Importar y arrancar Streamlit directamente (no subprocess — evita doble proceso)
    from streamlit.web import cli as stcli  # noqa: PLC0415

    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
