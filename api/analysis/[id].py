import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from _lib.common import normalize_heatmap_result, send_json  # noqa: E402
from fortyguard import FortyGuardClient  # noqa: E402
from fortyguard.exceptions import ActivityNotReadyError, FortyGuardError, TaskFailedError  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        # Vercel injects the dynamic segment as a query param named after the
        # bracketed filename ("id"), alongside any real query params the
        # client also sent (e.g. ?start_date=...).
        activity_id = (query.get("id") or [None])[0]
        start_date = (query.get("start_date") or [None])[0]
        if not activity_id:
            send_json(self, 400, {"error": "Missing activity id"})
            return
        try:
            client = FortyGuardClient()
            data = client.get_status(activity_id)
        except ActivityNotReadyError:
            send_json(self, 200, {"status": "processing"})
            return
        except (FortyGuardError, TaskFailedError) as exc:
            send_json(self, 200, {"status": "failed", "error": str(exc)})
            return
        except Exception as exc:  # noqa: BLE001
            send_json(self, 502, {"error": f"FortyGuard request failed: {exc}"})
            return

        status = str(data.get("status", "")).lower()
        if status in {"succeeded", "completed"}:
            result = data.get("result", data)
            payload = {"mode": "live", "status": "completed", "activity_id": activity_id}
            if start_date:
                normalized = normalize_heatmap_result(result, start_date)
                if normalized:
                    payload.update(normalized)
            send_json(self, 200, payload)
        elif status in {"failed", "error"}:
            send_json(self, 200, {"status": "failed", "error": data.get("message") or "Analysis failed"})
        else:
            send_json(self, 200, {"status": "processing"})
