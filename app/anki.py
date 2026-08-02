"""AnkiConnect client."""

import httpx

URL = "http://127.0.0.1:8765"
UNREACHABLE = f"AnkiConnect unreachable on {URL}. Start Anki with the AnkiConnect add-on."


def call(action, **params):
    try:
        response = httpx.post(
            URL, json={"action": action, "version": 6, "params": params}, timeout=10
        ).json()
    except httpx.RequestError as e:
        raise RuntimeError(UNREACHABLE) from e
    if response["error"]:
        raise RuntimeError(f"{action}: {response['error']}")
    return response["result"]
