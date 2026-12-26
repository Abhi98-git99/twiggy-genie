"""Talk to a running Twiggy server over HTTP. Used by the CLI chat and the evals."""

import json
import time

import httpx


class GenieClient:
    """A fresh eval user with its own conversation."""

    def __init__(self, base_url: str, profile: dict):
        self.http = httpx.Client(base_url=base_url.rstrip("/"), timeout=180)
        response = self._post("/api/eval/token", profile)
        self.token = response.json()["token"]
        self.http.headers["Authorization"] = f"Bearer {self.token}"
        self.conversation_id = None

    def _post(self, path: str, body: dict) -> httpx.Response:
        for _ in range(5):
            response = self.http.post(path, json=body)
            if response.status_code != 429:
                response.raise_for_status()
                return response
            time.sleep(int(response.headers.get("retry-after", 30)))
        response.raise_for_status()
        return response

    def send(self, message: str, on_event=None) -> list[tuple[str, dict]]:
        """One turn. Returns every event the server streamed."""
        body = {"message": message, "conversation_id": self.conversation_id}
        for _ in range(5):
            events = []
            with self.http.stream("POST", "/api/chat", json=body) as response:
                if response.status_code == 429:
                    time.sleep(int(response.headers.get("retry-after", 30)))
                    continue
                response.raise_for_status()
                name = None
                for line in response.iter_lines():
                    if line.startswith("event: "):
                        name = line[7:]
                    elif line.startswith("data: "):
                        data = json.loads(line[6:])
                        events.append((name, data))
                        if on_event:
                            on_event(name, data)
                        if name == "done":
                            self.conversation_id = data["conversation_id"]
            return events
        raise RuntimeError("Chat is rate limited.")

    def get(self, path: str):
        response = self.http.get(path)
        response.raise_for_status()
        return response.json()
