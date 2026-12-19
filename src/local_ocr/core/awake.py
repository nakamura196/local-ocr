"""Keep macOS from slowing the app down while it reads.

Other tools use the app from a browser, so its window is behind theirs. After a while macOS
puts such an app into App Nap: lowest priority, and 3 to 5 times slower at anything computed
in our own process (the line detector of TongGuOCR, the NDL engines). An activity says
that the user is waiting. The Mac may still go to sleep.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def working(reason: str = "Reading a page") -> Iterator[None]:
    """No App Nap inside the block. Does nothing on other systems."""
    if sys.platform != "darwin":
        yield
        return
    from Foundation import NSActivityUserInitiatedAllowingIdleSystemSleep, NSProcessInfo

    info = NSProcessInfo.processInfo()
    activity = info.beginActivityWithOptions_reason_(
        NSActivityUserInitiatedAllowingIdleSystemSleep, reason
    )
    try:
        yield
    finally:
        info.endActivity_(activity)
