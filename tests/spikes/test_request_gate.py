"""HTTP-Drosselung unterhalb zusammengesetzter yfinance-Endpunkte."""

import pytest

from spikes.yfinance.transport import RequestGate


def test_gate_spaces_internal_requests_and_waits_after_429():
    pauses = []
    current = [0.0]

    def sleep(seconds):
        pauses.append(seconds)
        current[0] += seconds

    gate = RequestGate(monotonic=lambda: current[0], sleep=sleep)
    response = type("Response", (), {"status_code": 429})()
    calls = []

    def request(method, url, **kwargs):
        calls.append(url)
        return response

    gate.request(request, "GET", "url")
    gate.request(request, "GET", "url")
    with pytest.raises(RuntimeError):
        gate.request(request, "GET", "url")
    assert calls == ["url", "url"]
    assert pauses == [30.0]
    gate.begin_endpoint()
    response.status_code = 200
    gate.request(request, "GET", "next")
    gate.request(request, "GET", "other")
    assert pauses == [30.0, 30.0, 1.0]


def test_gate_network_failures_have_one_retry_budget():
    pauses = []
    current = [0.0]

    def sleep(seconds):
        pauses.append(seconds)
        current[0] += seconds

    gate = RequestGate(monotonic=lambda: current[0], sleep=sleep)
    calls = []

    def request(*args, **kwargs):
        calls.append(1)
        raise TimeoutError()

    for _ in range(2):
        with pytest.raises(TimeoutError):
            gate.request(request, "GET", "url")
    with pytest.raises(RuntimeError):
        gate.request(request, "GET", "url")
    assert len(calls) == 2
    assert pauses == [30.0]
