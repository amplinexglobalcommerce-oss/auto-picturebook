from __future__ import annotations

import threading
import time

from .services import AppService


class BackgroundWorker:
    def __init__(self, service: AppService) -> None:
        self.service = service
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="childrenbooks-worker")

    def start(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.service.run_due_work()
            time.sleep(5)
