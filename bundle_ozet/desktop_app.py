from __future__ import annotations

import argparse
import socket
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from bundle_ozet.config import load_config, resolve_data_dir, ui_base_url
from bundle_ozet.store import SeenStore
from bundle_ozet.web.app import create_app


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _wait_for_port(host: str, port: int, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.15)
    return False


def _is_port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _serve_ui_in_background(cfg_path: Path | None) -> tuple[str, SeenStore | None]:
    root = _project_root()
    cfg = load_config(cfg_path if cfg_path and cfg_path.is_file() else root / "config.yaml")
    if _is_port_open(cfg.ui.host, cfg.ui.port):
        return f"{ui_base_url(cfg)}/", None

    store = SeenStore(resolve_data_dir(cfg) / "state.sqlite3")
    app = create_app(store, cfg)

    def run() -> None:
        uvicorn.run(
            app,
            host=cfg.ui.host,
            port=cfg.ui.port,
            log_level="warning",
            access_log=False,
        )

    threading.Thread(target=run, daemon=True).start()
    if not _wait_for_port(cfg.ui.host, cfg.ui.port):
        store.close()
        raise RuntimeError(f"UI sunucusu açılamadı: {cfg.ui.host}:{cfg.ui.port}")
    return f"{ui_base_url(cfg)}/", store


def _open_native_window(url: str) -> bool:
    try:
        import webview

        window = webview.create_window("Bundle Ozet", url, width=1280, height=860)
        webview.start()
        return window is not None
    except Exception:
        return False


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Bundle Ozet masaustu arayuzu")
    parser.add_argument("-c", "--config", type=Path, default=None, help="config.yaml yolu")
    args = parser.parse_args(argv)

    url, store = _serve_ui_in_background(args.config)
    try:
        if not _open_native_window(url):
            webbrowser.open(url)
            # Tarayici acilip kapanmadan once sureci hemen kapatmayalim.
            while True:
                time.sleep(3600)
    finally:
        if store is not None:
            store.close()
