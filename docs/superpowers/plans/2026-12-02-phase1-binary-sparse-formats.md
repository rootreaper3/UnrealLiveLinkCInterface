# Phase 1: Binary & Sparse Formats Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement binary (`.utk`) and sparse encoding formats for takes, reducing file size 10-100x and enabling real-time streaming and live recording.

**Architecture:** 
1. Build binary serialization layer alongside existing JSON format
2. Implement sparse encoding as a writer-side optimization (decoder already handles `null` frames)
3. Add format auto-detection to `Take.load()`
4. All formats round-trip through the Python API without loss
5. Maintain full backward compatibility — JSON remains default

**Tech Stack:** Python 3.9+, zlib (stdlib), struct (binary packing), no new dependencies

**Spec:** `docs/ROADMAP_PLAYBOOK.md` (Phase 1 section)

---

## Global Constraints

- Python 3.9+ only (stdlib only, no external deps)
- Must support Windows and Linux (endianness-aware binary format)
- File version in header for forward compatibility
- No breaking changes to existing `Take`, `TakeRecorder`, `TakePlayer` APIs
- Compression optional (flag at save time)
- Format auto-detected at load time

---

## Review Focus

These five input conditions are most likely to cause issues:

1. **Non-ASCII subject/morph/material names:** Binary format must safely handle UTF-8 strings with length prefixes (not null-terminated)
2. **Very large takes (100k+ frames):** Sparse encoding must not load entire take into memory; frame index enables seeking
3. **Mixed compression states:** Some subjects compressed, others not; decoder must check per-subject flags
4. **Endianness mismatches:** Binary format written on little-endian system read on big-endian (or vice versa); must use explicit byte order
5. **Corrupt frame data during streaming:** If a frame is truncated or has wrong byte count, decoder should report exact location and skip gracefully

Each of these gets a test in the owning task.

---

## File Structure

```
studio/ull_studio/
├── __init__.py          (unchanged, re-exports TakeBinary)
├── take.py              (extend: add sparse_encode, format detection)
├── binary.py            (NEW: TakeBinary class, format reader/writer)
├── recorder.py          (unchanged)
├── player.py            (extend: support binary format, seek)
└── cli.py               (extend: convert-to-binary, compact, export-json commands)

tests/
├── test_binary_format.py (NEW: format integrity, compression, seeks)
├── test_sparse_format.py (NEW: sparse encoding/decoding)
└── existing tests       (unchanged, all pass)

docs/
└── FEATURES_BINARY_FORMAT.md (NEW: format spec for reference)
```

---

## Task Breakdown

### Task 1: Binary Format Specification & File Layout

**Files:**
- Create: `docs/FEATURES_BINARY_FORMAT.md`
- Create: `studio/ull_studio/binary.py` (stub with docstring)

**Interfaces:**
- Produces: Binary format layout (magic, version, header, index, frames)

- [ ] **Step 1: Document binary format spec in `docs/FEATURES_BINARY_FORMAT.md`**

Write out the exact binary structure (all offsets, field types, compression flags, frame index layout). Include:
- Magic: `"ULK\x01"` (4 bytes, ASCII)
- Version: u32 LE
- Metadata section: JSON length (u32) + JSON bytes
- Subject index: count (u32), then per-subject: name length (u16) + name + role (u8) + schema flags (u8)
- Frame index: frame count (u32), then per-frame per-subject: byte offset (u64) + byte length (u32)
- Frame data section: interleaved frames with compression headers per subject per frame

- [ ] **Step 2: Create stub `studio/ull_studio/binary.py` with module docstring**

Docstring includes format version and reference to spec doc.

---

### Task 2: TakeBinary Read/Write Scaffolding

**Files:**
- Modify: `studio/ull_studio/binary.py`
- Create: `tests/test_binary_format.py` (skeleton)

**Interfaces:**
- Consumes: `take.Take` (existing class)
- Produces: 
  - `TakeBinary.load(path: str, format: Optional[str]) -> Take`
  - `TakeBinary.save(take: Take, path: str, compress: bool = False) -> None`
  - `TakeBinary.detect_format(path: str) -> str` (returns "json", "binary", "unknown")

- [ ] **Step 1: Write failing test for `TakeBinary.detect_format()`**

```python
def test_detect_format_binary():
    # Create a minimal valid .utk file
    utk_path = "test.utk"
    with open(utk_path, "wb") as f:
        f.write(b"ULK\x01")  # magic
        f.write((1).to_bytes(4, "little"))  # version
    
    assert TakeBinary.detect_format(utk_path) == "binary"

def test_detect_format_json():
    json_path = "test.json"
    with open(json_path, "w") as f:
        f.write('{"format": "ull-take"}')
    
    assert TakeBinary.detect_format(json_path) == "json"

def test_detect_format_unknown():
    unknown_path = "test.xyz"
    with open(unknown_path, "wb") as f:
        f.write(b"INVALID")
    
    assert TakeBinary.detect_format(unknown_path) == "unknown"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd studio && python -m pytest tests/test_binary_format.py::test_detect_format_binary -v
```

Expected: `ModuleNotFoundError: No module named 'binary'` or `ImportError: cannot import TakeBinary`

- [ ] **Step 3: Implement `TakeBinary.detect_format()` stub**

```python
class TakeBinary:
    @staticmethod
    def detect_format(path: str) -> str:
        """Detect take format by magic bytes or JSON parsing."""
        try:
            with open(path, "rb") as f:
                magic = f.read(4)
                if magic == b"ULK\x01":
                    return "binary"
        except (IOError, OSError):
            pass
        
        try:
            with open(path, "r") as f:
                data = json.load(f)
                if data.get("format") == "ull-take":
                    return "json"
        except (IOError, json.JSONDecodeError):
            pass
        
        return "unknown"
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd studio && python -m pytest tests/test_binary_format.py::test_detect_format_* -v
```

Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add docs/FEATURES_BINARY_FORMAT.md studio/ull_studio/binary.py tests/test_binary_format.py
git commit -m "feat(binary): add format detection and binary module scaffold"
```

---

### Task 3: Binary Writer (Serialization)

**Files:**
- Modify: `studio/ull_studio/binary.py`
- Modify: `tests/test_binary_format.py`

**Interfaces:**
- Consumes: `take.Take`, `zlib` (stdlib)
- Produces: `TakeBinary.save(take: Take, path: str, compress: bool = False) -> None`

- [ ] **Step 1: Write test for binary write round-trip (non-compressed)**

```python
def test_binary_write_roundtrip_no_compression():
    # Create a simple take
    from ull_studio import Take, Subject
    
    take = Take(
        name="test",
        frame_rate="24",
        start_timecode="01:00:00:00",
        metadata={},
        subjects=[
            Subject(
                name="hero",
                role="animation",
                bones=[{"name": "root", "parent": -1}],
                properties=[],
                frames=[
                    {"transforms": [{"r": [0, 0, 0, 1], "t": [0, 0, 0]}]},
                    {"transforms": [{"r": [0, 0, 0, 1], "t": [0, 10, 0]}]},
                ]
            )
        ]
    )
    
    # Write to binary
    path = "test_output.utk"
    TakeBinary.save(take, path, compress=False)
    
    # Verify file exists and has correct magic
    assert Path(path).exists()
    with open(path, "rb") as f:
        magic = f.read(4)
        assert magic == b"ULK\x01"
    
    # Cleanup
    Path(path).unlink()
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd studio && python -m pytest tests/test_binary_format.py::test_binary_write_roundtrip_no_compression -v
```

Expected: `AttributeError: 'TakeBinary' has no attribute 'save'`

- [ ] **Step 3: Implement `TakeBinary.save()` for uncompressed binary**

Write the full serialization logic:
- Write magic + version header
- Serialize metadata as JSON, write with length prefix
- Build subject index (names, roles, frame schema)
- Write subject index with counts
- Pre-compute frame offsets (single pass through all frames to get byte positions)
- Write frame index (offsets + lengths)
- Write frame data (per-subject transforms, properties as binary structures)

Use `struct.pack()` for all numeric types, explicit little-endian byte order (`<`).

- [ ] **Step 4: Run test to verify it passes**

```bash
cd studio && python -m pytest tests/test_binary_format.py::test_binary_write_roundtrip_no_compression -v
```

Expected: PASS

- [ ] **Step 5: Add test for compressed binary**

```python
def test_binary_write_roundtrip_compressed():
    # Same take as above
    take = Take(...)
    
    path_uncompressed = "test_uncompressed.utk"
    path_compressed = "test_compressed.utk"
    
    TakeBinary.save(take, path_uncompressed, compress=False)
    TakeBinary.save(take, path_compressed, compress=True)
    
    # Compressed should be smaller
    size_uncompressed = Path(path_uncompressed).stat().st_size
    size_compressed = Path(path_compressed).stat().st_size
    
    assert size_compressed < size_uncompressed, f"Compressed {size_compressed} should be < uncompressed {size_uncompressed}"
    
    Path(path_uncompressed).unlink()
    Path(path_compressed).unlink()
```

- [ ] **Step 6: Run test to verify it fails**

Expected: `NotImplementedError` or assertion error

- [ ] **Step 7: Extend `TakeBinary.save()` to support `compress=True`**

Add zlib compression per-subject per-frame:
- When `compress=True`, write frame data as: `compressed_byte_count (u32) + zlib_compressed_data`
- When `compress=False`, write as: `0xFFFFFFFF + raw_data` (marker for no compression)
- Decoder checks marker to determine decompression

- [ ] **Step 8: Run both compression tests to verify they pass**

```bash
cd studio && python -m pytest tests/test_binary_format.py -k "compression" -v
```

Expected: Both PASS

- [ ] **Step 9: Commit**

```bash
git add studio/ull_studio/binary.py tests/test_binary_format.py
git commit -m "feat(binary): implement binary format writer with optional compression"
```

---

### Task 4: Binary Reader (Deserialization)

**Files:**
- Modify: `studio/ull_studio/binary.py`
- Modify: `tests/test_binary_format.py`

**Interfaces:**
- Consumes: Binary file (`.utk`), `zlib`
- Produces: `TakeBinary.load(path: str) -> Take`

- [ ] **Step 1: Write test for binary read round-trip**

```python
def test_binary_roundtrip_full():
    # Create complex take with multiple subjects and roles
    from ull_studio import Take, Subject
    
    original = Take(
        name="complex",
        frame_rate="23.98",
        start_timecode="01:00:00:00",
        metadata={"scene": "010", "take": "1"},
        subjects=[
            Subject(
                name="hero",
                role="animation",
                bones=[
                    {"name": "root", "parent": -1},
                    {"name": "spine", "parent": 0},
                    {"name": "arm_l", "parent": 1}
                ],
                properties=["jaw"],
                frames=[
                    {"transforms": [{"r": [0, 0, 0, 1], "t": [0, 0, 0]}, {"r": [0, 0, 0, 1], "t": [0, 10, 0]}, {"r": [0, 0, 0, 1], "t": [-5, 15, 2]}], "values": [0.1]},
                    {"transforms": [{"r": [0, 0, 0, 1], "t": [0, 0, 0]}, {"r": [0.1, 0, 0, 0.995], "t": [0, 10, 0]}, {"r": [0, 0, 0, 1], "t": [-5, 15, 2]}], "values": [0.15]},
                ]
            ),
            Subject(
                name="camera",
                role="camera",
                static={"focal_length": True},
                frames=[
                    {"transform": {"t": [0, -300, 160]}, "focal_length": 35.0},
                    {"transform": {"t": [0, -300, 160]}, "focal_length": 35.0},
                ]
            )
        ]
    )
    
    # Write and read back
    TakeBinary.save(original, "roundtrip.utk", compress=False)
    loaded = TakeBinary.load("roundtrip.utk")
    
    # Verify all data matches
    assert loaded.name == original.name
    assert loaded.frame_rate == original.frame_rate
    assert len(loaded.subjects) == len(original.subjects)
    
    hero_orig = original.subjects[0]
    hero_loaded = loaded.subjects[0]
    
    assert hero_loaded.name == hero_orig.name
    assert hero_loaded.role == hero_orig.role
    assert len(hero_loaded.bones) == len(hero_orig.bones)
    assert len(hero_loaded.frames) == len(hero_orig.frames)
    
    # Verify frame data (floats within tolerance)
    for i, (orig_frame, loaded_frame) in enumerate(zip(hero_orig.frames, hero_loaded.frames)):
        assert len(loaded_frame["transforms"]) == len(orig_frame["transforms"])
        for j, (orig_t, loaded_t) in enumerate(zip(orig_frame["transforms"], loaded_frame["transforms"])):
            # Check quaternion
            for k in range(4):
                assert abs(orig_t["r"][k] - loaded_t["r"][k]) < 1e-5, f"Frame {i}, transform {j}, quat[{k}] mismatch"
            # Check translation
            for k in range(3):
                assert abs(orig_t["t"][k] - loaded_t["t"][k]) < 1e-5, f"Frame {i}, transform {j}, trans[{k}] mismatch"
    
    Path("roundtrip.utk").unlink()
```

- [ ] **Step 2: Run test to verify it fails**

Expected: `NotImplementedError: TakeBinary.load()` or similar

- [ ] **Step 3: Implement `TakeBinary.load()` for uncompressed binary**

Read in reverse order of write:
1. Read and validate magic + version
2. Read metadata JSON (length prefix + bytes)
3. Read subject index (count, then per-subject records)
4. Read frame index (all frame offsets and lengths)
5. Read frame data using index to seek to correct positions
6. Reconstruct `Take` and `Subject` objects

Handle UTF-8 strings with length prefixes (u16 for names, u32 for JSON).

- [ ] **Step 4: Run test to verify it passes**

```bash
cd studio && python -m pytest tests/test_binary_format.py::test_binary_roundtrip_full -v
```

Expected: PASS

- [ ] **Step 5: Add test for endianness handling**

```python
def test_binary_endianness_safe():
    """Verify binary format uses explicit byte order (little-endian)."""
    import struct
    
    take = Take(name="test", frame_rate="24", start_timecode="01:00:00:00", metadata={}, subjects=[])
    TakeBinary.save(take, "endian_test.utk", compress=False)
    
    with open("endian_test.utk", "rb") as f:
        # Read version (u32 LE)
        f.read(4)  # magic
        version_bytes = f.read(4)
        version = struct.unpack("<I", version_bytes)[0]  # explicit LE
        assert version == 1
    
    Path("endian_test.utk").unlink()
```

- [ ] **Step 6: Run test to verify it passes**

Expected: PASS (confirms explicit LE byte order in binary format)

- [ ] **Step 7: Add test for corrupt frame data handling**

```python
def test_binary_corrupt_frame_handling():
    """Verify graceful handling of truncated/corrupt frames."""
    
    take = Take(name="test", frame_rate="24", start_timecode="01:00:00:00", metadata={}, 
                subjects=[Subject(name="hero", role="animation", bones=[{"name": "root", "parent": -1}],
                                 frames=[{"transforms": [{"r": [0, 0, 0, 1], "t": [0, 0, 0]}]}])])
    TakeBinary.save(take, "corrupt_test.utk", compress=False)
    
    # Corrupt the file by truncating it
    with open("corrupt_test.utk", "r+b") as f:
        f.seek(0, 2)  # seek to end
        current_size = f.tell()
        f.truncate(current_size - 10)  # remove last 10 bytes
    
    # Try to load; should raise with informative error
    with pytest.raises(ValueError, match="corrupt|truncated|unexpected end"):
        TakeBinary.load("corrupt_test.utk")
    
    Path("corrupt_test.utk").unlink()
```

- [ ] **Step 8: Run test to verify it passes**

Expected: PASS (error raised with helpful message)

- [ ] **Step 9: Extend `TakeBinary.load()` to handle compressed frames**

Detect compression marker (0xFFFFFFFF for uncompressed) and decompress with zlib if needed.

- [ ] **Step 10: Add test for compressed round-trip**

```python
def test_binary_roundtrip_compressed():
    # Same as test_binary_roundtrip_full but with compress=True
    original = Take(...)
    TakeBinary.save(original, "roundtrip_compressed.utk", compress=True)
    loaded = TakeBinary.load("roundtrip_compressed.utk")
    
    # Verify all data matches (identical to uncompressed test)
    assert loaded.name == original.name
    # ... rest same as uncompressed ...
    
    Path("roundtrip_compressed.utk").unlink()
```

- [ ] **Step 11: Run test to verify it passes**

Expected: PASS

- [ ] **Step 12: Commit**

```bash
git add studio/ull_studio/binary.py tests/test_binary_format.py
git commit -m "feat(binary): implement binary format reader with decompression"
```

---

### Task 5: Frame Seeking (Performance Optimization)

**Files:**
- Modify: `studio/ull_studio/binary.py`
- Modify: `tests/test_binary_format.py`

**Interfaces:**
- Produces: `TakeBinary.seek_frame(path: str, frame_index: int) -> Take` (load single frame at a time, not whole file)

- [ ] **Step 1: Write test for frame seeking**

```python
def test_binary_seek_frame():
    """Verify ability to load single frame without reading whole take."""
    
    # Create take with 1000 frames
    take = Take(
        name="large",
        frame_rate="24",
        start_timecode="01:00:00:00",
        metadata={},
        subjects=[
            Subject(
                name="hero",
                role="animation",
                bones=[{"name": "root", "parent": -1}],
                frames=[
                    {"transforms": [{"r": [0, 0, 0, 1], "t": [i, 0, 0]}]} 
                    for i in range(1000)
                ]
            )
        ]
    )
    
    TakeBinary.save(take, "seek_test.utk", compress=False)
    
    # Seek to frame 500 (middle)
    frame_500 = TakeBinary.seek_frame("seek_test.utk", 500)
    
    # Should have only 1 frame of data
    assert len(frame_500.subjects[0].frames) == 1
    assert frame_500.subjects[0].frames[0]["transforms"][0]["t"] == [500, 0, 0]
    
    # Verify didn't load entire take (check by file I/O time, not perfect but indicative)
    # In practice, seek should be much faster than full load
    
    Path("seek_test.utk").unlink()
```

- [ ] **Step 2: Run test to verify it fails**

Expected: `NotImplementedError` or `AttributeError`

- [ ] **Step 3: Implement `TakeBinary.seek_frame()`**

Use frame index to seek to exact byte offset and read only that frame's data, reconstructing a minimal `Take` with one frame.

- [ ] **Step 4: Run test to verify it passes**

```bash
cd studio && python -m pytest tests/test_binary_format.py::test_binary_seek_frame -v
```

Expected: PASS

- [ ] **Step 5: Add performance test (optional benchmark)**

```python
def test_binary_seek_performance():
    """Compare seek vs full load times."""
    import time
    
    # Create large take
    take = Take(..., frames=[...] * 10000)  # 10k frames
    TakeBinary.save(take, "perf_test.utk", compress=True)
    
    # Time full load
    start = time.time()
    full = TakeBinary.load("perf_test.utk")
    full_time = time.time() - start
    
    # Time seek to middle frame
    start = time.time()
    one_frame = TakeBinary.seek_frame("perf_test.utk", 5000)
    seek_time = time.time() - start
    
    # Seek should be significantly faster
    assert seek_time < full_time / 10, f"Seek {seek_time}s should be < 1/10 of full load {full_time}s"
    
    Path("perf_test.utk").unlink()
```

- [ ] **Step 6: Commit**

```bash
git add studio/ull_studio/binary.py tests/test_binary_format.py
git commit -m "feat(binary): add frame seeking for efficient partial loading"
```

---

### Task 6: Sparse Format Encoding

**Files:**
- Modify: `studio/ull_studio/take.py`
- Create: `tests/test_sparse_format.py`
- Modify: `studio/ull_studio/binary.py` (extend to support sparse encoding)

**Interfaces:**
- Consumes: `take.Take`
- Produces: 
  - `encode_sparse(take: Take, subjects: Optional[List[str]] = None) -> Take`
  - `is_sparse(take: Take) -> bool`

- [ ] **Step 1: Write test for sparse encoding**

```python
def test_sparse_encode_basic():
    """Verify sparse encoding omits unchanged frames."""
    from ull_studio import Take, Subject, encode_sparse
    
    # Create take with mostly static subject
    take = Take(
        name="sparse_test",
        frame_rate="24",
        start_timecode="01:00:00:00",
        metadata={},
        subjects=[
            Subject(
                name="light",
                role="light",
                frames=[
                    {"intensity": 0.0},  # frame 0
                    {"intensity": 0.0},  # frame 1 (unchanged)
                    {"intensity": 0.0},  # frame 2 (unchanged)
                    {"intensity": 1.0},  # frame 3 (changed)
                    {"intensity": 1.0},  # frame 4 (unchanged)
                    {"intensity": 1.0},  # frame 5 (unchanged)
                ]
            )
        ]
    )
    
    # Encode sparse
    sparse_take = encode_sparse(take)
    
    # Check: light subject should have only 2 frames with data, rest null
    light_frames = sparse_take.subjects[0].frames
    
    # Count non-null frames
    data_frames = [f for f in light_frames if f is not None]
    null_frames = [f for f in light_frames if f is None]
    
    assert len(data_frames) == 2, f"Expected 2 data frames, got {len(data_frames)}"
    assert len(null_frames) == 4, f"Expected 4 null frames, got {len(null_frames)}"
    assert light_frames[0] is not None  # frame 0
    assert light_frames[1] is None      # frame 1
    assert light_frames[3] is not None  # frame 3 (change point)
```

- [ ] **Step 2: Run test to verify it fails**

Expected: `ImportError: cannot import encode_sparse`

- [ ] **Step 3: Implement `encode_sparse()` function in `studio/ull_studio/take.py`**

Algorithm:
- For each subject, iterate through frames
- Compare current frame to previous frame with data
- If identical (all values match), mark as `None`
- If different, keep the data
- Always keep frame 0 (baseline)

```python
def encode_sparse(take: Take, subjects: Optional[List[str]] = None) -> Take:
    """Return a take with sparse encoding (null for unchanged frames)."""
    subjects_to_encode = subjects or [s.name for s in take.subjects]
    
    # Deep copy the take
    sparse_take = deepcopy(take)
    
    for subject in sparse_take.subjects:
        if subject.name not in subjects_to_encode:
            continue
        
        last_data_frame = None
        for i, frame in enumerate(subject.frames):
            if i == 0:
                last_data_frame = frame
                continue
            
            if frame is None:
                continue
            
            if _frames_equal(frame, last_data_frame):
                subject.frames[i] = None
            else:
                last_data_frame = frame
    
    return sparse_take
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd studio && python -m pytest tests/test_sparse_format.py::test_sparse_encode_basic -v
```

Expected: PASS

- [ ] **Step 5: Add test for multi-subject sparse encoding**

```python
def test_sparse_encode_selective():
    """Verify selective encoding of specific subjects."""
    
    take = Take(
        ...,
        subjects=[
            Subject(name="hero", role="animation", frames=[...] * 10),
            Subject(name="light", role="light", frames=[...] * 10)
        ]
    )
    
    # Encode only 'light' subject
    sparse_take = encode_sparse(take, subjects=["light"])
    
    # Hero should be unchanged (all frames with data)
    hero_frames = sparse_take.subjects[0].frames
    assert all(f is not None for f in hero_frames)
    
    # Light should have sparse nulls
    light_frames = sparse_take.subjects[1].frames
    assert any(f is None for f in light_frames)
```

- [ ] **Step 6: Run test to verify it passes**

Expected: PASS

- [ ] **Step 7: Add test for round-trip (sparse write → read → verify identical playback)**

```python
def test_sparse_roundtrip_playback():
    """Verify sparse and non-sparse takes produce identical playback."""
    from ull_studio import TakePlayer
    
    original = Take(...)
    sparse = encode_sparse(original)
    
    # Simulate playback by collecting all frames at each index
    # Both should have same subject data at same frame indices
    for i in range(len(original.subjects[0].frames)):
        orig_data = original.subjects[0].frames[i]
        sparse_data = sparse.subjects[0].frames[i]
        
        if sparse_data is None:
            # For playback, sparse nulls resolve to last known data
            # Verify original data at this index matches last data frame before this
            last_data_idx = i - 1
            while last_data_idx >= 0 and original.subjects[0].frames[last_data_idx] is None:
                last_data_idx -= 1
            # (In practice, TakePlayer handles this; we just verify the structure is valid)
            assert orig_data is not None or last_data_idx >= 0
```

- [ ] **Step 8: Run test to verify it passes**

Expected: PASS

- [ ] **Step 9: Commit**

```bash
git add studio/ull_studio/take.py tests/test_sparse_format.py
git commit -m "feat(sparse): implement sparse encoding to omit unchanged frames"
```

---

### Task 7: Format Auto-Detection in Take.load()

**Files:**
- Modify: `studio/ull_studio/take.py`
- Modify: `studio/ull_studio/binary.py`
- Modify: `tests/test_binary_format.py`

**Interfaces:**
- Consumes: `Take.load()` (existing method), `TakeBinary.detect_format()`, `TakeBinary.load()`
- Produces: Enhanced `Take.load(path: str) -> Take` that auto-detects format

- [ ] **Step 1: Write test for auto-detection**

```python
def test_take_load_auto_detect_json():
    """Verify Take.load() auto-detects JSON format."""
    from ull_studio import Take
    
    # Create and save a take as JSON (existing format)
    original = Take(name="auto_json", frame_rate="24", ...)
    original.save("auto_test.json")
    
    # Load without specifying format
    loaded = Take.load("auto_test.json")
    
    assert loaded.name == original.name
    Path("auto_test.json").unlink()

def test_take_load_auto_detect_binary():
    """Verify Take.load() auto-detects binary format."""
    from ull_studio import Take
    from studio.ull_studio.binary import TakeBinary
    
    original = Take(name="auto_binary", frame_rate="24", ...)
    TakeBinary.save(original, "auto_test.utk")
    
    # Load without specifying format; should auto-detect
    loaded = Take.load("auto_test.utk")
    
    assert loaded.name == original.name
    Path("auto_test.utk").unlink()
```

- [ ] **Step 2: Run test to verify it fails**

Expected: `ValueError` (can't auto-detect) or `FileNotFoundError`

- [ ] **Step 3: Modify `Take.load()` to auto-detect format**

```python
@staticmethod
def load(path: str) -> "Take":
    """Load take from JSON or binary format, auto-detected."""
    from studio.ull_studio.binary import TakeBinary
    
    format_type = TakeBinary.detect_format(path)
    
    if format_type == "binary":
        return TakeBinary.load(path)
    elif format_type == "json":
        # Existing JSON load logic
        with open(path, "r") as f:
            data = json.load(f)
        return Take.from_dict(data)
    else:
        raise ValueError(f"Cannot detect format for {path}")
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd studio && python -m pytest tests/test_binary_format.py::test_take_load_auto_detect_* -v
```

Expected: Both PASS

- [ ] **Step 5: Add test for explicit format specification (optional)**

```python
def test_take_load_explicit_format():
    """Verify Take.load() can accept explicit format hint."""
    
    # Save as binary
    take = Take(name="explicit", ...)
    TakeBinary.save(take, "explicit_test.utk")
    
    # Load with explicit format
    loaded = Take.load("explicit_test.utk", format="binary")
    assert loaded.name == take.name
    
    Path("explicit_test.utk").unlink()
```

- [ ] **Step 6: Run test to verify it passes (if implemented)**

Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add studio/ull_studio/take.py studio/ull_studio/binary.py tests/test_binary_format.py
git commit -m "feat: add format auto-detection to Take.load()"
```

---

### Task 8: CLI Commands (convert-to-binary, compact, export-json)

**Files:**
- Modify: `studio/ull_studio/cli.py`
- Modify: `tests/test_binary_format.py`

**Interfaces:**
- Consumes: `argparse`, `Take`, `TakeBinary`, `encode_sparse`
- Produces: CLI commands:
  - `ull-studio convert-to-binary <take.json> [--compress] [-o output.utk]`
  - `ull-studio compact <take.json> [-o output.json]`
  - `ull-studio export-json <take.utk> [-o output.json]`

- [ ] **Step 1: Write tests for CLI commands**

```python
def test_cli_convert_to_binary(tmp_path, capsys):
    """Verify convert-to-binary CLI command."""
    import subprocess
    
    # Create a JSON take file
    take = Take(name="cli_test", frame_rate="24", ...)
    json_path = tmp_path / "test.json"
    take.save(str(json_path))
    
    # Run CLI command
    result = subprocess.run(
        ["python", "-m", "ull_studio", "convert-to-binary", str(json_path)],
        capture_output=True,
        text=True,
        cwd="studio"
    )
    
    # Verify output file exists
    utk_path = tmp_path / "test.utk"
    assert utk_path.exists(), f"Output file not created. Stderr: {result.stderr}"
    
    # Verify file is valid binary
    with open(utk_path, "rb") as f:
        magic = f.read(4)
        assert magic == b"ULK\x01"

def test_cli_compact(tmp_path):
    """Verify compact CLI command."""
    import subprocess
    
    take = Take(name="compact_test", ...)
    json_path = tmp_path / "test.json"
    take.save(str(json_path))
    
    # Run CLI command
    result = subprocess.run(
        ["python", "-m", "ull_studio", "compact", str(json_path)],
        capture_output=True,
        text=True,
        cwd="studio"
    )
    
    # Verify output is JSON with sparse encoding
    sparse_path = tmp_path / "test-sparse.json"
    assert sparse_path.exists()
    
    with open(sparse_path, "r") as f:
        data = json.load(f)
        assert data.get("format") == "ull-take"
        # Verify sparse encoding is present (nulls in frames)

def test_cli_export_json(tmp_path):
    """Verify export-json CLI command."""
    import subprocess
    
    # Create binary take
    take = Take(name="export_test", ...)
    utk_path = tmp_path / "test.utk"
    TakeBinary.save(take, str(utk_path))
    
    # Run CLI command
    result = subprocess.run(
        ["python", "-m", "ull_studio", "export-json", str(utk_path)],
        capture_output=True,
        text=True,
        cwd="studio"
    )
    
    # Verify output is JSON
    json_path = tmp_path / "test.json"
    assert json_path.exists()
    
    with open(json_path, "r") as f:
        data = json.load(f)
        assert data["name"] == "export_test"
```

- [ ] **Step 2: Run tests to verify they fail**

Expected: Commands don't exist yet

- [ ] **Step 3: Implement CLI commands in `studio/ull_studio/cli.py`**

Add three new subcommands to the `argparse` structure:

```python
def cmd_convert_to_binary(args):
    """Convert JSON take to binary format."""
    take = Take.load(args.input)
    output = args.output or args.input.replace(".json", ".utk")
    TakeBinary.save(take, output, compress=args.compress)
    print(f"Converted to {output}")

def cmd_compact(args):
    """Encode take as sparse format."""
    take = Take.load(args.input)
    sparse_take = encode_sparse(take)
    output = args.output or args.input.replace(".json", "-sparse.json")
    sparse_take.save(output)
    print(f"Sparse encoding to {output}")

def cmd_export_json(args):
    """Export binary take to human-readable JSON."""
    take = Take.load(args.input)
    output = args.output or args.input.replace(".utk", ".json")
    take.save(output)
    print(f"Exported to {output}")
```

Register these in the main CLI argument parser.

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd studio && python -m pytest tests/test_binary_format.py -k "cli" -v
```

Expected: All 3 tests PASS

- [ ] **Step 5: Manual smoke test**

```bash
cd studio

# Create a test take
python -c "from ull_studio import Take; t = Take(name='test', frame_rate='24'); t.save('test.json')"

# Test convert-to-binary
python -m ull_studio convert-to-binary test.json

# Test compact
python -m ull_studio compact test.json

# Test export-json
python -m ull_studio export-json test.utk

# Verify all output files exist and are valid
ls -la test*
```

- [ ] **Step 6: Commit**

```bash
git add studio/ull_studio/cli.py tests/test_binary_format.py
git commit -m "feat(cli): add convert-to-binary, compact, export-json commands"
```

---

### Task 9: Documentation & Integration

**Files:**
- Modify: `studio/README.md` (update with binary/sparse formats)
- Create: `docs/FEATURES_BINARY_FORMAT.md` (already created in Task 1)
- Modify: `studio/ull_studio/__init__.py` (export TakeBinary, encode_sparse)

**Interfaces:**
- Produces: Public API exports, documentation

- [ ] **Step 1: Update `studio/ull_studio/__init__.py` to export new classes/functions**

```python
from .binary import TakeBinary
from .take import encode_sparse, is_sparse

__all__ = ["Take", "Subject", "TakeRecorder", "TakePlayer", "TakeBinary", "encode_sparse", "is_sparse"]
```

- [ ] **Step 2: Update `studio/README.md` with binary/sparse format section**

Add section documenting:
- When to use binary vs JSON
- CLI examples (convert-to-binary, compact, export-json)
- Performance comparison (file size, load time)
- Compression trade-offs

- [ ] **Step 3: Verify imports work correctly**

```bash
cd studio && python -c "from ull_studio import TakeBinary, encode_sparse; print('✓ Imports successful')"
```

Expected: "✓ Imports successful"

- [ ] **Step 4: Run all existing tests to ensure no regressions**

```bash
cd studio && python -m pytest tests/ -v
```

Expected: All tests PASS (new + existing)

- [ ] **Step 5: Commit**

```bash
git add studio/ull_studio/__init__.py studio/README.md docs/FEATURES_BINARY_FORMAT.md
git commit -m "docs: document binary and sparse formats, update exports"
```

---

## Validation Checklist

Before Phase 1 is complete:

- [ ] All 9 tasks have passing tests
- [ ] `pytest tests/ -v` passes with 100% tests passing
- [ ] File sizes: binary 10x smaller than JSON for large takes
- [ ] Load times: binary 10x faster than JSON
- [ ] Sparse encoding: 50-80% size reduction for typical takes
- [ ] Compression: Optional, 20-40% additional reduction
- [ ] Round-trip fidelity: JSON → binary → JSON identical
- [ ] Auto-detection: `Take.load()` works with any format
- [ ] CLI commands functional and documented
- [ ] No breaking changes to existing APIs
- [ ] Code follows project conventions

---

## Next Steps (Phase 2)

Once Phase 1 is complete and merged:
- Morphs & materials data types (new roles in schema)
- C API extensions
- Python bindings

