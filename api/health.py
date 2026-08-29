import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _lib.common import send_json  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        send_json(
            self,
            200,
            {"status": "ok", "fortyguard_configured": bool(os.getenv("FORTYGUARD_API_KEY"))},
        )
