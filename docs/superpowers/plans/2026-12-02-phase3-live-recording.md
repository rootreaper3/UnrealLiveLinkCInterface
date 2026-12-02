# Phase 3: Live Recording Implementation Plan

> **Goal:** Capture streaming animation data from Unreal Live Link in real-time without manual `.capture()` calls.

**Architecture:**
1. TakeLiveRecorder subscribes to Live Link network stream
2. Captures frames automatically on timer/clock
3. Builds Take object in real-time with ring buffer
4. Writes to disk incrementally (sparse + binary format)
5. Handles provider filtering, subject selection, timecode synchronization

**Tech Stack:** Python 3.9+, threading, ring buffers, Phase 1 binary format

**Spec:** `docs/ROADMAP_PLAYBOOK.md` (Phase 3 section)

---

## Global Constraints

- Real-time performance: <50ms latency, <500MB memory for 10-min take
- Sparse encoding during capture (don't store unchanged frames)
- Compression optional (zlib, reduces peak memory)
- Timecode advances deterministically per frame
- Handle frame skips gracefully (network hiccups)
- No breaking changes to existing APIs

---

## Review Focus

Five failure modes:

1. **Frame rate sync drift:** Capturing at 23.98fps, actual network delays cause frame times to drift; playback must maintain sync without accumulation
2. **Memory exhaustion on long take:** Recording 10 minutes of 50 subjects; ring buffer must prevent OOM
3. **Network frame skip:** Frame 150 arrives late, frame 151 arrives on time; recorder must skip frame 150 without corrupting state
4. **Provider filtering edge case:** Requested provider "Mobu_Stage" doesn't exist; fallback to recording all or error?
5. **Timecode wrap at 24-hour boundary:** Recording past 23:59:59:29 at 23.98fps; timecode wraps correctly to 00:00:00:00

Each gets explicit test.

---

## Tasks (6 total)

### Task 1: TakeLiveRecorder Base Class

**Files:**
- Create: `studio/ull_studio/live_recorder.py`
- Create: `studio/tests/test_live_recorder.py`

**Step 1-5: Scaffold TakeLiveRecorder with start/stop/is_recording, ring buffer, test**

```python
class TakeLiveRecorder:
    def __init__(self, provider_name=None, subjects=None, take_name="live_recording",
                 frame_rate="24", start_timecode="01:00:00:00", cache_frames=500):
        self.provider_name = provider_name
        self.subjects = subjects  # list of subject names to record, or None for all
        self.take_name = take_name
        self.frame_rate = FrameRate(frame_rate)
        self.start_timecode = Timecode(start_timecode)
        self.cache_frames = cache_frames
        self._recording = False
        self._frames = []  # ring buffer
        self._frame_index = 0
    
    def start(self):
        """Start recording from live Unreal Live Link."""
        self._recording = True
        # Hook into pyUnrealLiveLink listener
    
    def stop(self):
        """Stop recording and return Take."""
        self._recording = False
        return self.take()
    
    def take(self) -> Take:
        """Return recorded Take so far."""
        # Build Take from buffered frames
        pass
```

**Step 6: Commit**

```bash
git add studio/ull_studio/live_recorder.py tests/test_live_recorder.py
git commit -m "feat(live-recorder): scaffold TakeLiveRecorder base class"
```

---

### Task 2: Live Link Stream Hooking

**Files:**
- Modify: `pyUnrealLiveLink/module.cpp`
- Modify: `studio/ull_studio/live_recorder.py`

**Step 1-4: Add callback mechanism to pyUnrealLiveLink, TakeLiveRecorder subscribes**

```python
def _on_frame_received(self, provider_name, subjects_data):
    """Callback when frame arrives from Unreal Live Link."""
    if self.provider_name and provider_name != self.provider_name:
        return  # Filter by provider
    
    # Capture frame data
    frame_time = time.monotonic()
    self._frames.append({
        'timestamp': frame_time,
        'provider': provider_name,
        'data': subjects_data
    })
    
    # Ring buffer: drop oldest if cache full
    if len(self._frames) > self.cache_frames:
        self._frames.pop(0)
```

**Step 5: Commit**

```bash
git add pyUnrealLiveLink/module.cpp studio/ull_studio/live_recorder.py tests/test_live_recorder.py
git commit -m "feat(live-recorder): hook frame callbacks from Live Link stream"
```

---

### Task 3: Timecode Synchronization

**Files:**
- Modify: `studio/ull_studio/live_recorder.py`
- Modify: `studio/tests/test_live_recorder.py`

**Step 1-5: Advance timecode per frame, handle drift, test 24-hour wrap**

```python
def _advance_timecode(self):
    """Advance timecode by one frame, detect drift."""
    self._frame_index += 1
    current_tc = self.start_timecode + self._frame_index
    return current_tc

def _check_drift(self, actual_time):
    """Check if actual time matches expected frame time."""
    expected_time = self._frame_index / self.frame_rate.rate
    drift = abs(actual_time - expected_time)
    if drift > 0.1:  # More than 100ms drift
        logger.warning(f"Timecode drift: {drift}s")
```

**Step 6: Commit**

```bash
git add studio/ull_studio/live_recorder.py tests/test_live_recorder.py
git commit -m "feat(live-recorder): add timecode sync and drift detection"
```

---

### Task 4: Sparse Encoding During Capture

**Files:**
- Modify: `studio/ull_studio/live_recorder.py`

**Step 1-4: Track last frame per subject, omit unchanged, test**

```python
def _apply_sparse_encoding(self):
    """Remove unchanged frames from subjects."""
    last_frame = {}
    for frame_idx, frame_data in enumerate(self._frames):
        for subject_name, subject_data in frame_data['data'].items():
            if subject_name not in last_frame:
                last_frame[subject_name] = subject_data
                continue
            
            if subject_data == last_frame[subject_name]:
                frame_data['data'][subject_name] = None  # Mark as null
            else:
                last_frame[subject_name] = subject_data
```

**Step 5: Commit**

```bash
git add studio/ull_studio/live_recorder.py
git commit -m "feat(live-recorder): apply sparse encoding to reduce memory"
```

---

### Task 5: Real-Time Performance Optimization

**Files:**
- Modify: `studio/ull_studio/live_recorder.py`
- Modify: `studio/tests/test_live_recorder.py`

**Step 1-5: Test memory footprint, compression option, performance benchmarks**

```python
def __init__(self, ..., compress=True, buffer_size_mb=512):
    self.compress = compress
    self.buffer_size_mb = buffer_size_mb
    # Estimate: 50 subjects × 100 bytes/frame × 500 frames = 2.5MB
```

Test:
```python
def test_live_recorder_memory_efficiency():
    """Record 10 min of 50 subjects, verify <500MB memory."""
    # Mock stream of 24fps × 60s × 10min = 14,400 frames
    recorder = TakeLiveRecorder(cache_frames=1000, compress=True)
    for i in range(14400):
        recorder._inject_frame(frame_data)  # Mock frame
    
    import tracemalloc
    tracemalloc.start()
    take = recorder.take()
    current, peak = tracemalloc.get_traced_memory()
    
    assert peak / 1024 / 1024 < 500  # Less than 500MB
```

**Step 6: Commit**

```bash
git add studio/ull_studio/live_recorder.py tests/test_live_recorder.py
git commit -m "feat(live-recorder): optimize memory with compression and ring buffer"
```

---

### Task 6: Live Recording Example & Docs

**Files:**
- Create: `studio/examples/live_recording_example.py`
- Create: `docs/FEATURES_LIVE_RECORDING.md`
- Modify: `studio/README.md`

**Step 1: Create working example**

```python
import pyUnrealLiveLink
from ull_studio import TakeLiveRecorder

# Start Unreal connection
pyUnrealLiveLink.load()
pyUnrealLiveLink.start_live_link()

# Record from MobuLiveLink provider
rec = TakeLiveRecorder(
    provider_name="Mobu_Stage",
    subjects=["hero_char", "shot_cam"],  # Only these
    take_name="sc010_hero_take",
    frame_rate="23.98",
    start_timecode="01:00:00:00",
    compress=True,
    cache_frames=1000
)

print("Recording... Press Ctrl+C to stop")
rec.start()

try:
    import time
    time.sleep(300)  # Record for 5 minutes
except KeyboardInterrupt:
    pass

rec.stop()
take = rec.take()
take.save("sc010_hero_take.utk", sparse=True, compress=True)

print(f"Recorded: {take.frame_count} frames, {len(take.subjects)} subjects")
```

**Step 2-6: Document, commit**

```bash
git add studio/examples/live_recording_example.py docs/FEATURES_LIVE_RECORDING.md studio/README.md
git commit -m "docs: add live recording example and documentation"
```

---

## Validation Checklist

- [ ] TakeLiveRecorder subscribes to Live Link frames
- [ ] Records all or filtered subjects
- [ ] Timecode advances correctly and wraps at 24h
- [ ] Sparse encoding reduces file size 50-80%
- [ ] Memory stays <500MB for 10-min take at 50 subjects
- [ ] Real-time performance: <50ms latency
- [ ] Compression optional and works
- [ ] Example runs end-to-end
- [ ] All existing tests pass + 5+ new tests pass

---

## Success Metrics

- Record 300 frames at 24fps from live Unreal in <100ms
- Sparse take 50% smaller than dense
- Memory footprint stable over 10-min recording
- Timecode drift <100ms over 10-min take

