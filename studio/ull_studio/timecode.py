"""SMPTE timecode for Live Link frame metadata, including 29.97 and 59.94 drop-frame."""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class FrameRate:
    """A frame rate and its matching `UnrealLiveLink_TimecodeFormat` enum value."""

    name: str
    rate: Fraction
    format_id: int
    drop_frame: bool = False

    @property
    def nominal(self) -> int:
        """Whole frames per timecode second (30 for 29.97)."""
        return round(self.rate)

    @property
    def frame_duration(self) -> float:
        return float(1 / self.rate)

    @classmethod
    def get(cls, value: str | int | float | "FrameRate") -> "FrameRate":
        if isinstance(value, FrameRate):
            return value
        key = str(value).lower().replace(".", "_").replace("fps", "").strip()
        if key in _ALIASES:
            key = _ALIASES[key]
        try:
            return RATES[key]
        except KeyError:
            raise ValueError(f"unsupported frame rate {value!r}; choose one of {', '.join(RATES)}") from None


# values follow the order of enum UnrealLiveLink_TimecodeFormat in UnrealLiveLinkCInterfaceTypes.h
RATES: dict[str, FrameRate] = {
    "23_98": FrameRate("23.98", Fraction(24000, 1001), 1),
    "24": FrameRate("24", Fraction(24), 2),
    "25": FrameRate("25", Fraction(25), 3),
    "29_97": FrameRate("29.97", Fraction(30000, 1001), 4),
    "29_97df": FrameRate("29.97df", Fraction(30000, 1001), 5, drop_frame=True),
    "30": FrameRate("30", Fraction(30), 6),
    "47_95": FrameRate("47.95", Fraction(48000, 1001), 7),
    "48": FrameRate("48", Fraction(48), 8),
    "50": FrameRate("50", Fraction(50), 9),
    "59_94": FrameRate("59.94", Fraction(60000, 1001), 10),
    "59_94df": FrameRate("59.94df", Fraction(60000, 1001), 11, drop_frame=True),
    "60": FrameRate("60", Fraction(60), 12),
    "72": FrameRate("72", Fraction(72), 13),
    "96": FrameRate("96", Fraction(96), 14),
    "100": FrameRate("100", Fraction(100), 15),
    "120": FrameRate("120", Fraction(120), 16),
}

_ALIASES = {"23_976": "23_98", "29_97_df": "29_97df", "59_94_df": "59_94df", "29_97ndf": "29_97", "59_94ndf": "59_94"}

_TC_RE = re.compile(r"^(\d{1,2}):(\d{2}):(\d{2})([:;.,])(\d{2,3})$")


@dataclass(frozen=True)
class Timecode:
    hours: int
    minutes: int
    seconds: int
    frames: int
    rate: FrameRate

    def __str__(self) -> str:
        sep = ";" if self.rate.drop_frame else ":"
        return f"{self.hours:02d}:{self.minutes:02d}:{self.seconds:02d}{sep}{self.frames:02d}"

    @classmethod
    def parse(cls, text: str, rate: FrameRate | str) -> "Timecode":
        rate = FrameRate.get(rate)
        match = _TC_RE.match(text.strip())
        if not match:
            raise ValueError(f"invalid timecode {text!r}, expected HH:MM:SS:FF")
        h, m, s, _, f = match.groups()
        tc = cls(int(h), int(m), int(s), int(f), rate)
        if tc.minutes > 59 or tc.seconds > 59 or tc.frames >= rate.nominal:
            raise ValueError(f"timecode {text!r} out of range for {rate.name} fps")
        if rate.drop_frame and tc.seconds == 0 and tc.minutes % 10 != 0 and tc.frames < _dropped(rate):
            raise ValueError(f"timecode {text!r} does not exist in drop-frame {rate.name}")
        return tc

    @classmethod
    def from_frames(cls, frame_number: int, rate: FrameRate | str) -> "Timecode":
        """Timecode for an absolute frame count since 00:00:00:00 (wraps at 24 hours)."""
        rate = FrameRate.get(rate)
        nominal = rate.nominal
        if rate.drop_frame:
            drop = _dropped(rate)
            per_10min = nominal * 600 - drop * 9
            per_min = nominal * 60 - drop
            frame_number %= per_10min * 6 * 24
            tens, rem = divmod(frame_number, per_10min)
            if rem >= drop:
                frame_number += drop * 9 * tens + drop * ((rem - drop) // per_min)
            else:
                frame_number += drop * 9 * tens
        else:
            frame_number %= nominal * 86400
        frames = frame_number % nominal
        total_seconds = frame_number // nominal
        return cls(total_seconds // 3600, (total_seconds // 60) % 60, total_seconds % 60, frames, rate)

    def to_frames(self) -> int:
        nominal = self.rate.nominal
        total_minutes = self.hours * 60 + self.minutes
        frames = (total_minutes * 60 + self.seconds) * nominal + self.frames
        if self.rate.drop_frame:
            frames -= _dropped(self.rate) * (total_minutes - total_minutes // 10)
        return frames

    def __add__(self, frames: int) -> "Timecode":
        return Timecode.from_frames(self.to_frames() + frames, self.rate)

    def as_tuple(self) -> tuple[int, int, int, int, int]:
        """`(hours, minutes, seconds, frames, format_id)` as carried in Live Link metadata."""
        return (self.hours, self.minutes, self.seconds, self.frames, self.rate.format_id)


def _dropped(rate: FrameRate) -> int:
    """Frame numbers skipped each non-tenth minute: 2 at 29.97, 4 at 59.94."""
    return rate.nominal // 15
