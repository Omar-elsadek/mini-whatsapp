"""
join_qr.py — Prints the link phones should open, plus a QR code, at startup.

Owner: Person 1

  - Finds the laptop's IP address on the current network by itself,
    so you don't need to run ipconfig after switching Wi-Fi / hotspot.
  - Prints  http://<laptop-ip>:<port>  and a QR code of it in the terminal.
    Phones scan it with the camera and open the chat directly.
"""

from __future__ import annotations

import socket
import sys

from server.config import PORT


def get_lan_ip() -> str:
    """
    IP address of this laptop on the local network.
    Trick: 'connecting' a UDP socket sends no data, but makes the OS choose the
    network interface it would use to reach the outside - that is our Wi-Fi IP.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def get_port() -> int:
    """The port given to uvicorn with --port (default: PORT from config.py)."""
    args = sys.argv
    for i, arg in enumerate(args):
        if arg == "--port" and i + 1 < len(args):
            return int(args[i + 1])
        if arg.startswith("--port="):
            return int(arg.split("=", 1)[1])
    return PORT


def print_join_info() -> None:
    url = f"http://{get_lan_ip()}:{get_port()}"
    line = "=" * 50
    print(f"\n{line}\n  Open on phones (same Wi-Fi / hotspot):\n  {url}")
    print(f"  Metrics dashboard: {url}/dashboard.html\n{line}")
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.print_ascii(invert=True)          # QR code made of text characters
    except ImportError:
        print("  (install 'qrcode' to also see a QR code:  pip install qrcode)")
    except Exception as e:
        print(f"  (could not draw the QR code: {e})")
    print(line + "\n")
