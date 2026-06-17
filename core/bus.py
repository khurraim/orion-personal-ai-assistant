"""A tiny thread-safe pub/sub bus that fans events out to SSE subscribers.

The voice loop, telemetry loop and tool runs publish events here; every
connected HUD browser holds one subscriber queue and streams them live.
"""
import queue
import threading
import time


class EventBus:
    def __init__(self) -> None:
        self._subscribers: "set[queue.Queue]" = set()
        self._lock = threading.Lock()

    def subscribe(self) -> "queue.Queue":
        q: "queue.Queue" = queue.Queue(maxsize=2000)
        with self._lock:
            self._subscribers.add(q)
        return q

    def unsubscribe(self, q: "queue.Queue") -> None:
        with self._lock:
            self._subscribers.discard(q)

    def publish(self, event_type: str, data) -> None:
        message = {"type": event_type, "data": data, "ts": time.time()}
        with self._lock:
            subscribers = list(self._subscribers)
        for q in subscribers:
            try:
                q.put_nowait(message)
            except queue.Full:
                # Slow consumer — drop the oldest event to make room.
                try:
                    q.get_nowait()
                    q.put_nowait(message)
                except queue.Empty:
                    pass

    def log(self, message: str, level: str = "info") -> None:
        """Publish a console-style log line (and echo to stdout)."""
        print(f"[ORION] {message}", flush=True)
        self.publish("log", {"message": message, "level": level})


# Shared singleton used across the whole app.
bus = EventBus()
