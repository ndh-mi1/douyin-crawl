"""Ask Windows not to sleep while a long batch is running.

A channel batch is unattended by design: the machine sits idle from Windows'
point of view because nothing touches the keyboard, so Modern Standby kicks in
and freezes every worker mid-stage. The batch does not crash — it simply stops
for as long as the machine is asleep, which is how a 29-minute run turned into
a 426-minute one on 2026-08-30.

``SetThreadExecutionState`` is the documented way to say "I am busy". It needs
no dependency, no elevation, and it is released automatically when the process
exits, so a crash cannot leave the machine permanently awake.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from types import TracebackType

logger = logging.getLogger(__name__)

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
# Away mode keeps background work running with the screen off; it is ignored on
# systems that do not support it, which is a safe outcome either way.
ES_AWAYMODE_REQUIRED = 0x00000040

KEEP_AWAKE_FLAGS = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED
RELEASE_FLAGS = ES_CONTINUOUS

# Returns the previous state, or 0 on failure, mirroring the Win32 signature.
ExecutionStateSetter = Callable[[int], int]


def _windows_setter() -> ExecutionStateSetter | None:
    """The real Win32 entry point, or None when it is unavailable."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes

        return ctypes.windll.kernel32.SetThreadExecutionState  # type: ignore[attr-defined]
    except (ImportError, AttributeError, OSError) as exc:
        logger.debug("SetThreadExecutionState unavailable: %s", exc)
        return None


class KeepAwake:
    """
    Context manager that blocks idle sleep for the duration of the block.

    On any platform where the Win32 call is missing this is a no-op, and
    ``active`` stays False so a caller can warn the user that the run may be
    interrupted by sleep.
    """

    def __init__(self, *, setter: ExecutionStateSetter | None = None) -> None:
        self._setter = setter if setter is not None else _windows_setter()
        self.active = False

    def __enter__(self) -> KeepAwake:
        if self._setter is None:
            logger.info(
                "Không chặn được chế độ ngủ trên nền tảng này; "
                "lô dài có thể bị gián đoạn nếu máy tự ngủ."
            )
            return self
        try:
            previous = self._setter(KEEP_AWAKE_FLAGS)
        except Exception as exc:  # noqa: BLE001 — a failed hint must never stop a batch
            logger.warning("Không đặt được yêu cầu thức: %s", exc)
            return self
        if not previous:
            logger.warning(
                "Windows từ chối yêu cầu thức; máy vẫn có thể tự ngủ giữa lô."
            )
            return self
        self.active = True
        logger.info("Đã yêu cầu Windows không ngủ trong lúc chạy lô.")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if not self.active or self._setter is None:
            return
        try:
            self._setter(RELEASE_FLAGS)
        except Exception as error:  # noqa: BLE001
            logger.debug("Không nhả được yêu cầu thức: %s", error)
        self.active = False
        logger.info("Đã nhả yêu cầu thức; máy được phép ngủ lại.")
