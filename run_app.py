"""Wrapper que inicia Streamlit y abre el browser.

Entry point del .exe (PyInstaller lo empaqueta). NO usar para dev — usar
`uv run streamlit run streamlit_app.py`.

Con `console=False` en el spec, NO hay stdout/stderr visibles para el usuario.
Por eso logueamos a `%TEMP%\\NuclideVectorApp.log` — si la app no abre,
mirar ese archivo para entender qué pasó.
"""
from __future__ import annotations

import os
import socket
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
from pathlib import Path

# ---------- Logging a archivo ----------
LOG_PATH = Path(tempfile.gettempdir()) / "NuclideVectorApp.log"


def _log(msg: str) -> None:
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass  # Si ni siquiera podemos loggear, no hay nada más que hacer


# Redirigir stdout/stderr al log también (Streamlit usa ambos)
class _TeeToLog:
    """File-like que escribe al log y descarta lo demás."""

    def write(self, s: str) -> int:
        if s and s.strip():
            try:
                with LOG_PATH.open("a", encoding="utf-8") as f:
                    f.write(s if s.endswith("\n") else s + "\n")
            except Exception:
                pass
        return len(s)

    def flush(self) -> None:
        pass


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
    try:
        webbrowser.open(f"http://localhost:{port}", new=2)
        _log(f"Browser abierto en http://localhost:{port}")
    except Exception as err:
        _log(f"No se pudo abrir el browser: {err}")


def main() -> None:
    # Limpiamos el log entre runs para no acumular
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > 1_000_000:
            LOG_PATH.unlink()
    except Exception:
        pass

    _log("=" * 60)
    _log("NuclideVectorApp arrancando")
    _log(f"sys.frozen = {getattr(sys, 'frozen', False)}")
    _log(f"sys.executable = {sys.executable}")

    # Redirigir stdout/stderr al log (sin esto, prints de Streamlit se pierden)
    sys.stdout = _TeeToLog()
    sys.stderr = _TeeToLog()

    # Localizar streamlit_app.py dentro del bundle
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).parent

    streamlit_script = base / "streamlit_app.py"
    if not streamlit_script.exists():
        alt = Path(sys.executable).parent / "streamlit_app.py"
        if alt.exists():
            streamlit_script = alt
        else:
            _log(f"ERROR: no se encontró streamlit_app.py en {base} ni en {alt}")
            sys.exit(1)
    _log(f"streamlit_app.py = {streamlit_script}")

    # Apuntar a la config local del bundle (oculta toolbarMode, theme, etc.)
    config_dir = base / ".streamlit"
    if config_dir.exists():
        os.environ["STREAMLIT_CONFIG_DIR"] = str(config_dir)
        _log(f"STREAMLIT_CONFIG_DIR = {config_dir}")

    port = _find_free_port()
    _log(f"Puerto libre detectado: {port}")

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
        "--client.toolbarMode=viewer",
        "--client.showSidebarNavigation=false",
        "--client.showErrorDetails=false",
    ]

    threading.Thread(target=_open_browser, args=(port,), daemon=True).start()

    try:
        from streamlit.web import cli as stcli  # noqa: PLC0415

        _log(f"Lanzando Streamlit con argv = {sys.argv}")
        sys.exit(stcli.main())
    except SystemExit:
        raise
    except Exception:
        _log("ERROR fatal en stcli.main():")
        _log(traceback.format_exc())
        # Mostrar un dialog nativo si tkinter está disponible
        try:
            from tkinter import messagebox  # noqa: PLC0415
            import tkinter as tk  # noqa: PLC0415

            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(
                "NuclideVectorApp — Error",
                f"La app no pudo arrancar.\n\nLog completo en:\n{LOG_PATH}",
            )
        except Exception:
            pass
        sys.exit(1)


if __name__ == "__main__":
    main()
