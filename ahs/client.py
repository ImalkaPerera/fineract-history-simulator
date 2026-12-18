"""A minimal Fineract REST client (Python standard library only)."""
import base64
import http.client
import json
import ssl
import threading
from urllib.parse import urlparse

# Fineract wants these on every request that carries dates or amounts.
LOCALE = {"locale": "en", "dateFormat": "yyyy-MM-dd"}


class Fineract:
    """Talks to one Fineract server. Keeps one HTTPS connection per thread and counts calls."""

    def __init__(self, base_url="https://localhost:8443", user="mifos", password="password", tenant="default"):
        url = urlparse(base_url)
        self.host = url.hostname
        self.port = url.port or 443
        self.calls = 0
        self._local = threading.local()
        self._tls = ssl._create_unverified_context()  # local test server with a self-signed certificate
        token = base64.b64encode(f"{user}:{password}".encode()).decode()
        self._headers = {
            "Content-Type": "application/json",
            "Fineract-Platform-TenantId": tenant,
            "Authorization": "Basic " + token,
        }

    def request(self, method, path, body=None):
        """Send a request to /fineract-provider/api/v1<path>; return (HTTP status, parsed JSON)."""
        self.calls += 1
        payload = json.dumps(body) if body is not None else None
        for attempt in range(3):
            reused = getattr(self._local, "conn", None) is not None
            try:
                if not reused:
                    self._local.conn = http.client.HTTPSConnection(self.host, self.port, context=self._tls, timeout=90)
                self._local.conn.request(method, "/fineract-provider/api/v1" + path, payload, self._headers)
                response = self._local.conn.getresponse()
                raw = response.read()
                try:
                    data = json.loads(raw) if raw else {}
                except ValueError:
                    data = {"raw": raw[:300].decode("utf8", "replace")}
                return response.status, data
            except (http.client.HTTPException, OSError) as error:
                self._local.conn = None
                # Reads are safe to repeat. A write is repeated only when a kept-alive connection had been
                # closed by the server, so the request never reached it. After a timeout the server may
                # still have done it, and sending it again would add a step the history does not know about.
                stale = reused and isinstance(error, (ConnectionResetError, BrokenPipeError, http.client.RemoteDisconnected))
                if attempt == 2 or not (method == "GET" or stale):
                    raise

    def ok(self, method, path, body=None):
        """Like request(), but raise if the server did not answer 2xx. Used for setup, not for history steps."""
        status, data = self.request(method, path, body)
        if status >= 300:
            raise RuntimeError(f"{method} {path} -> {status}: {json.dumps(data)[:900]}")
        return data

    def set_business_date(self, iso_date):
        """BUSINESS_DATE is tenant-wide, so histories that move it must run one at a time."""
        self.ok("POST", "/businessdate", dict(LOCALE, type="BUSINESS_DATE", date=iso_date))
