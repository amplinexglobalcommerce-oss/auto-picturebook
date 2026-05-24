from __future__ import annotations

"""Legacy scheduler helpers kept for compatibility.

The new web console uses `worker.py` and `services.py`.
"""

from .runtime import create_app


def run_once() -> dict:
    app = create_app()
    return app.service.run_due_work()


def run_daemon() -> None:
    app = create_app()
    app.worker.start()
    try:
        import time

        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        app.worker.stop()
