"""Conservative idle verification for an explicitly dedicated llama-server."""

import time
from urllib.parse import urlsplit, urlunsplit

import requests


def confirm_dedicated_server_idle(endpoint: str, headers: dict[str, str], timeout: float) -> bool:
    """Poll /slots only when the administrator guarantees exclusive dispatch.

    An empty, malformed, inaccessible or busy slot report cannot confirm stop.
    Do not enable this on shared servers or resumable streaming sessions.
    """
    url = urlsplit(endpoint)
    suffix = "/v1/chat/completions"
    if not url.path.endswith(suffix):
        return False
    slots = urlunsplit((url.scheme, url.netloc, url.path[:-len(suffix)] + "/slots", "", ""))
    deadline = time.monotonic() + timeout
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            with requests.get(slots, headers=headers, timeout=min(2.0, remaining), allow_redirects=False) as response:
                if response.status_code != 200:
                    return False
                records = response.json()
                if not isinstance(records, list) or not records or any(
                    not isinstance(slot, dict) or type(slot.get("is_processing")) is not bool
                    for slot in records
                ):
                    return False
                if all(slot["is_processing"] is False for slot in records):
                    return True
        except (requests.RequestException, ValueError):
            return False
        time.sleep(min(0.25, max(0.0, deadline - time.monotonic())))
    return False
