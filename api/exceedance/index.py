import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from _lib.common import (  # noqa: E402
    fahrenheit_to_celsius,
    read_json_body,
    send_json,
    validate_exceedance_request,
)
from fortyguard import FortyGuardClient  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        # Stateless: there is no "last run" to report without an activity_id.
        # The dashboard only calls this on first load, expecting "not_run".
        send_json(self, 200, {"status": "not_run"})

    def do_POST(self) -> None:
        try:
            body = read_json_body(self)
            aoi, start_date, end_date, threshold_f = validate_exceedance_request(body)
            client = FortyGuardClient()
            activity_id = client.create_heatmap(
                polygon_aoi=aoi,
                start_date=start_date,
                end_date=end_date,
                filter_type=4,  # range of days
                analytic_type="exceedance",
                threshold=fahrenheit_to_celsius(threshold_f),  # API threshold is in °C
                direction="above",
                granularity=100,
                wait=False,
                verbose=False,
            )
            send_json(self, 202, {"activity_id": activity_id, "status": "processing", "threshold_f": threshold_f})
        except (ValueError, json.JSONDecodeError) as exc:
            send_json(self, 400, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            send_json(self, 502, {"error": f"FortyGuard request failed: {exc}"})
