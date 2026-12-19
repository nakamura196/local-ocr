"""Reading must not be slowed down by App Nap (`core/awake.py`)."""

import sys

import pytest

from local_ocr.core import awake


@pytest.mark.skipif(sys.platform != "darwin", reason="App Nap is a macOS feature")
def test_the_activity_ends_even_when_reading_fails(monkeypatch):
    import Foundation

    calls = []

    class Info:
        def beginActivityWithOptions_reason_(self, options, reason):
            calls.append(("begin", options))
            return "token"

        def endActivity_(self, token):
            calls.append(("end", token))

    class ProcessInfo:
        processInfo = staticmethod(Info)

    monkeypatch.setattr(Foundation, "NSProcessInfo", ProcessInfo)
    with pytest.raises(ValueError), awake.working():
        raise ValueError
    assert calls == [
        ("begin", Foundation.NSActivityUserInitiatedAllowingIdleSystemSleep),
        ("end", "token"),
    ]


def test_a_function_can_be_wrapped_and_called_again():
    @awake.working()
    def double(n):
        return 2 * n

    assert [double(1), double(2)] == [2, 4]
