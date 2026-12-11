"""Read-only readiness check for the separately deployed Rust Git host."""
import os
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def readiness():
    base = os.getenv("WALGIT_ENGINE_HEALTH_URL")
    if not base:
        return {"status": "unconfigured"}
    try:
        client = build_opener(ProxyHandler({}), NoRedirect())
        with client.open(base.rstrip("/") + "/_readyz", timeout=3) as response:
            if response.status == 200 and response.read(16) == b"ready\n":
                return {"status": "ready"}
    except (URLError, OSError, ValueError):
        pass
    return {"status": "unavailable"}
