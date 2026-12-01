"""Test-suite guard: unmarked tests must not touch the network.

CI runs `pytest -m "not regression and not token"` as a hermetic unit job that has no
secrets (so it also works on fork PRs). Any test that needs live CMR/EDL/GitHub access
must be marked `regression` or `token`; otherwise it fails here immediately instead of
silently depending on external services.
"""
import socket

import pytest

_LOCAL = {"127.0.0.1", "::1", "localhost", None}


@pytest.fixture(autouse=True)
def _block_network_for_unit_tests(request, monkeypatch):
    if request.node.get_closest_marker("regression") or request.node.get_closest_marker("token"):
        return

    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo

    def guarded_connect(self, address, *args, **kwargs):
        host = address[0] if isinstance(address, tuple) else address
        if host not in _LOCAL and not str(host).startswith("/"):
            raise RuntimeError(
                f"Network access to {address!r} in an unmarked test. "
                "Mock it, or mark the test with @pytest.mark.regression."
            )
        return real_connect(self, address, *args, **kwargs)

    def guarded_getaddrinfo(host, *args, **kwargs):
        if host not in _LOCAL:
            raise RuntimeError(
                f"DNS lookup for {host!r} in an unmarked test. "
                "Mock it, or mark the test with @pytest.mark.regression."
            )
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
