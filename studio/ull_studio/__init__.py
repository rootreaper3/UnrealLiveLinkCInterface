"""Animation studio toolkit for the Unreal Live Link C Interface.

Records and plays back multi-subject takes (skeletons, cameras, lights, transforms and
generic properties) to Unreal Live Link with SMPTE timecode and slate metadata.
"""

from .timecode import FrameRate, Timecode
from .take import Subject, Take, TakeError, ROLES
from .player import TakePlayer
from .recorder import TakeRecorder
from .binary import TakeBinary
from .live_recorder import TakeLiveRecorder

__all__ = ["FrameRate", "Timecode", "Subject", "Take", "TakeError", "ROLES", "TakePlayer", "TakeRecorder", "TakeBinary", "TakeLiveRecorder"]
__version__ = "1.0.0"
