import socket
import threading
from contextlib import closing

from bundle_ozet.desktop_app import _is_port_open, _wait_for_port


def test_port_helpers_detect_listening_socket() -> None:
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        host, port = sock.getsockname()

        def accept_once() -> None:
            conn, _ = sock.accept()
            conn.close()

        threading.Thread(target=accept_once, daemon=True).start()

        assert _is_port_open(host, port) is True
        assert _wait_for_port(host, port, timeout=0.5) is True
