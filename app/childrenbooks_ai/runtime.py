from __future__ import annotations

from http.server import ThreadingHTTPServer

from .db import Database
from .services import AppService
from .web import ChildrenBooksRequestHandler
from .worker import BackgroundWorker


class Application:
    def __init__(self) -> None:
        self.db = Database()
        self.db.initialize()
        self.service = AppService(self.db)
        self.worker = BackgroundWorker(self.service)

    def run(self, host: str, port: int) -> None:
        self.worker.start()
        ChildrenBooksRequestHandler.app = self
        server = ThreadingHTTPServer((host, port), ChildrenBooksRequestHandler)
        print(f"ChildrenBooks local console running at http://{host}:{port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            self.worker.stop()
            server.server_close()

    def seed_demo_data(self) -> None:
        self.service.seed_demo_data()


def create_app() -> Application:
    return Application()
