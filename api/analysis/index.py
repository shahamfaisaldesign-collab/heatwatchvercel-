import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from _lib.common import cached_payload, read_json_body, send_json, validate_request  # noqa: E402
from fortyguard import FortyGuardClient  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        # Stateless by design: this always returns the bundled demo dataset.
        # A just-submitted live analysis is tracked client-side by activity_id
        # and checked via GET /api/analysis/<id>, not merged in here.
        send_json(self, 200, cached_payload())

    def do_POST(self) -> None:
        try:
            body = read_json_body(self)
            aoi, start_date, filter_type = validate_request(body)
            granularity = body.get("granularity", 100)
            client = FortyGuardClient()
            activity_id = client.create_heatmap(
                polygon_aoi=aoi,
                start_date=start_date,
                filter_type=filter_type,
                granularity=granularity,
                wait=False,
                verbose=False,
            )
            send_json(self, 202, {"mode": "live", "activity_id": activity_id, "status": "processing"})
        except (ValueError, json.JSONDecodeError) as exc:
            send_json(self, 400, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            send_json(self, 502, {"error": f"FortyGuard request failed: {exc}"})
