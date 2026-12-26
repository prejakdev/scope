import asyncio
import inspect
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from scope.models import Outcome
from scope.providers.maigret import MaigretBatch, interpret, load_batch
from scope.providers.registry import Registry

maigret = pytest.importorskip("maigret")


class Profiles(BaseHTTPRequestHandler):
    pages = {"/known": (200, "profile-page"), "/limited": (429, "slow down")}

    def do_GET(self):
        status, body = self.pages.get(self.path, (404, "missing"))
        self.send_response(status)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *_):
        pass


def test_database_offers_enough_searchable_sites():
    batch = load_batch()
    merged = batch.merge(Registry.load())
    assert sum(batch.site_name(platform) is not None for platform in merged.filter()) >= 100


def test_search_accepts_the_arguments_scope_sends():
    parameters = inspect.signature(maigret.search).parameters
    expected = {"username", "site_dict", "logger", "timeout", "max_connections", "retries"}
    assert expected <= set(parameters)


def test_real_search_against_a_local_server():
    load_batch()
    from maigret.sites import MaigretSite

    server = ThreadingHTTPServer(("127.0.0.1", 0), Profiles)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    site = MaigretSite(
        "Local",
        {
            "url": address + "/{username}",
            "urlMain": address,
            "checkType": "message",
            "presenseStrs": ["profile-page"],
            "usernameClaimed": "known",
            "usernameUnclaimed": "nobody",
        },
    )
    batch = MaigretBatch({"Local": site}, maigret.search, 5)
    try:
        outcomes = [
            interpret(asyncio.run(batch._run(name, ["Local"])).get("Local"))[0]
            for name in ("known", "missing", "limited")
        ]
    finally:
        server.shutdown()
    assert outcomes == [Outcome.FOUND, Outcome.NOT_FOUND, Outcome.INCONCLUSIVE]
