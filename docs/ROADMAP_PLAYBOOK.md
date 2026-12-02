# Unreal Live Link C Interface: Comprehensive Roadmap Playbook

## Executive Summary

This playbook integrates 6 major features into the Unreal Live Link C Interface over 4 phases:

1. **Phase 1: Binary & Sparse Formats** – Foundation for performance and live streaming
2. **Phase 2: Morphs & Materials** – New data types for facial and PBR workflows
3. **Phase 3: Live Recording** – Real-time capture from external tools
4. **Phase 4: Take Editing & Polish** – CLI tools for take manipulation and optimization

**Goals:** Minimal breaking changes, backward compatibility, maximum value per phase.

---

## Phase 1: Binary & Sparse Formats (Foundation)

### 1.1 Binary Take Format

**What:** A compact binary format for takes (`.utk` files) alongside existing JSON.

**Why:** 
- JSON takes are large (10-100 MB for feature film takes with 1000+ frames)
- Loading/parsing is slow for real-time playback
- Binary format enables streaming (read frames on-demand)

**Design:**

```
File structure (.utk):
  Magic: "ULK\x01" (4 bytes)
  Version: u32
  Take metadata (name, frame_rate, start_timecode, metadata JSON)
  Subject index (names, roles, schema per subject)
  Frame index (offsets for seeking)
  Frame data (interleaved, compressed per subject)
```

**Implementation:**
- New module: `studio/ull_studio/binary.py` (write/read)
- C struct for frame data (mirrors JSON schema)
- Zlib compression per subject per frame (optional, configured per take)
- Format version in header for forward compatibility

**Deliverables:**
- `TakeBinary` class: `load()`, `save()`, frame seeking
- CLI: `ull-studio convert-to-binary <take.json> <take.utk>`
- Tests: round-trip fidelity (JSON → binary → JSON identical)
- Perf benchmark: file size, load time

**Backward compatibility:** JSON remains default; binary is opt-in.

---

### 1.2 Sparse Take Format

**What:** Only store frames with actual data changes; interpolate/extrapolate static frames.

**Why:**
- Many subjects are static between frames (props, lights on specific cues)
- Sparse format can reduce file size 50-80% for typical shots
- Live recording bandwidth scales with active subjects, not total subjects

**Design:**

Both JSON and binary support sparse encoding:

```json
{
  "sparse": true,
  "subjects": [
    {
      "name": "hero",
      "frames": [
        0,           // frame index where data appears
        {"transforms": [...]},
        10,          // next frame with data
        {"transforms": [...]},
        null         // indicates frame 15-19 reuse frame 10
      ]
    }
  ]
}
```

**Implementation:**
- Encoder: `Serializer.encode_sparse(take, subjects_to_compact=[...])`
- Decoder: `TakePlayer` already handles `null` frames; no changes needed
- JSON: Array of [frame_index, data, frame_index, data, ...] per subject
- Binary: Index of frame offsets, then variable-length frame records

**Deliverables:**
- `encode_sparse()` / `decode_sparse()` functions
- CLI: `ull-studio compact <take.json> <take-sparse.json>`
- Validation: sparse and non-sparse takes play identically
- Benchmark: file size reduction for real takes

**Backward compatibility:** `null` frames already work; sparse is a writer optimization.

---

### 1.3 Integration: Binary + Sparse Combined

**Use case:** Live recording writes sparse binary (smallest real-time streams).

```
On-disk:
  Scenes/{scene}/takes/{take_name}.utk (binary, sparse)
  
In Python:
  take = Take.load("sc010.utk")  # auto-detect format
  take.save("sc010-sparse.utk", sparse=True, compress=True)
```

**Deliverables:**
- Format auto-detection in `Take.load()`
- CLI: `ull-studio info --format` shows format (json/binary), sparse (yes/no), compression
- Perf: Show before/after sizes and load times

---

## Phase 2: Morphs & Materials (Data Types)

### 2.1 Morph/Blend Shape Support

**What:** Add a 6th role for facial morphs, blend shapes, and other per-frame sculpt targets.

**Why:**
- Facial animation pipelines use blend shapes (smile, blink, etc.)
- Currently workaround: pack into animation properties (clunky)
- Need proper Unreal Live Link morph support

**Design:**

New role: `"morph"` (alongside animation, camera, light, transform, basic).

```json
{
  "subjects": [
    {
      "name": "hero_face",
      "role": "morph",
      "morphs": ["eyeBlink_L", "eyeBlink_R", "mouthOpen", "mouthSmile"],
      "frames": [
        {"values": [0.0, 0.0, 0.5, 0.8]},
        {"values": [1.0, 1.0, 0.0, 0.0]},
        null
      ]
    }
  ]
}
```

**C Interface Changes:**

New C struct in `UnrealLiveLinkCInterfaceTypes.h`:

```c
struct UnrealLiveLink_MorphStatic {
    UnrealLiveLink_Name *names;  // morph target names
    int nameCount;
};

struct UnrealLiveLink_Morph {
    float *values;  // morph weights [0, 1]
    int valueCount; // must == nameCount from static
};
```

New Python bindings:

```python
update_morph_frame(
    subject_name: str,
    morph_names: list[str],
    morph_values: list[float]
)
```

**Studio Toolkit Changes:**

```python
rec.add_subject("hero_face", "morph", morphs=["eyeBlink_L", "eyeBlink_R", ...])
rec.capture({"hero_face": {"values": [0.5, 0.0, ...]}})
```

**Deliverables:**
- C API extensions (3 new functions)
- Python module bindings
- Studio: `TakeRecorder.add_subject(..., role="morph", morphs=[...])`
- CLI: `ull-studio info` shows morph targets
- Tests: C API, Python, round-trip through studio

**Backward compatibility:** New role, fully optional.

---

### 2.2 Material Properties

**What:** New data type for PBR material parameters and texture/shader assignments.

**Why:**
- Procedural control of materials in Unreal (roughness, metallic, emissions)
- Virtual production workflows often drive material properties from external tools
- Currently unsupported; workaround is cumbersome

**Design:**

New role: `"material"` with per-frame scalar, vector, and reference values.

```json
{
  "subjects": [
    {
      "name": "hero_material",
      "role": "material",
      "static": {
        "parameters": [
          {"name": "roughness", "type": "scalar"},
          {"name": "baseColor", "type": "vector"},
          {"name": "emissiveIntensity", "type": "scalar"},
          {"name": "emissiveTexture", "type": "texture"}
        ]
      },
      "frames": [
        {
          "scalars": [0.5, 1.0],
          "vectors": [[0.8, 0.1, 0.05, 1.0]],
          "textures": ["Hero_Emissive_01"]
        }
      ]
    }
  ]
}
```

**C Interface Changes:**

```c
enum UnrealLiveLink_MaterialParameterType {
    UNREAL_LIVE_LINK_MATERIAL_SCALAR = 0,
    UNREAL_LIVE_LINK_MATERIAL_VECTOR = 1,
    UNREAL_LIVE_LINK_MATERIAL_TEXTURE = 2
};

struct UnrealLiveLink_MaterialParameter {
    UnrealLiveLink_Name name;
    enum UnrealLiveLink_MaterialParameterType type;
};

struct UnrealLiveLink_MaterialStatic {
    struct UnrealLiveLink_MaterialParameter *parameters;
    int parameterCount;
};

struct UnrealLiveLink_MaterialFrame {
    float *scalarValues;
    int scalarCount;
    
    float *vectorValues;  // packed as [x, y, z, w] per vector
    int vectorCount;
    
    UnrealLiveLink_Name *textureNames;
    int textureCount;
};
```

**Studio Toolkit:**

```python
rec.add_subject("hero_mat", "material", parameters=[
    {"name": "roughness", "type": "scalar"},
    {"name": "baseColor", "type": "vector"},
    {"name": "emissiveTexture", "type": "texture"}
])
rec.capture({"hero_mat": {
    "scalars": [0.5],
    "vectors": [[0.8, 0.1, 0.05, 1.0]],
    "textures": ["Hero_Emissive_01"]
}})
```

**Deliverables:**
- C API: material send/receive functions
- Python bindings
- Studio: `add_subject(..., role="material", parameters=[...])`
- Validation: parameter count/type checking
- Tests: type safety, round-trip

**Backward compatibility:** New role, fully optional.

---

### 2.3 Integration

Both morphs and materials extend the system orthogonally:
- No changes to animation, camera, light, or transform
- JSON schema grows by 2 new roles
- Binary format naturally handles new roles
- Sparse format applies to all roles equally

**Deliverables:**
- Updated `take.py`: ROLES tuple now has 7 entries (add morph, material)
- Schema validation extended
- Updated examples showing morphs and materials
- Tests for all role combinations

---

## Phase 3: Live Recording (Real-Time Capture)

### 3.1 TakeLiveRecorder

**What:** A recorder that captures from live Unreal Live Link data (not just manual calls).

**Why:**
- Current `TakeRecorder` requires manual `.capture()` calls
- Live workflows need to record whatever Unreal's sending (from MobuLiveLink, C tools, etc.)
- Need a "record" button that dumps a live stream to a take

**Design:**

New class `TakeLiveRecorder` that subscribes to live Live Link subjects.

```python
import pyUnrealLiveLink
from ull_studio import TakeLiveRecorder, Take

pyUnrealLiveLink.load()
pyUnrealLiveLink.start_live_link()

# Option 1: Record all subjects from a provider
rec = TakeLiveRecorder(
    provider_name="Mobu_Stage",  # filter by provider
    take_name="sc010_tk03",
    frame_rate="23.98",
    start_timecode="01:00:00:00"
)

rec.start()
# ... run for N frames ...
rec.stop()
take = rec.take()
take.save("sc010_tk03.utk", sparse=True)

# Option 2: Selective recording (only specific subjects)
rec = TakeLiveRecorder(
    subjects=["hero_char", "shot_cam"],  # only these
    take_name="...",
    ...
)
```

**Implementation:**

- New class in `studio/ull_studio/live_recorder.py`
- Hooks into Python module's internal Live Link listener (or extend it)
- Captures frame-by-frame via callback
- Builds a `Take` object in real-time
- Handles timecode sync, frame skips, provider filtering

**Architecture:**

```
Unreal Live Link (network)
    ↓
pyUnrealLiveLink (Python bindings)
    ↓
Live Link listener (new: frame callback)
    ↓
TakeLiveRecorder (buffers frames)
    ↓
Take (builds JSON/binary)
    ↓
.utk file (sparse, binary)
```

**Deliverables:**
- `TakeLiveRecorder` class: `start()`, `stop()`, `take()`, `is_recording()`
- Filtering by provider and subject names
- Frame rate locking (drop frames if behind, interpolate if ahead)
- Timecode advancement per frame
- Tests: mock provider scenario, frame capture
- Example: record a 30-second take from live Unreal

**Backward compatibility:** Additive, no changes to existing recording.

---

### 3.2 Real-Time Optimization

**Live recording is memory and I/O intensive.** Optimizations:

1. **Ring buffer:** Keep only last N frames in memory (stream to disk)
2. **Sparse encoding during capture:** Don't store unchanged subjects
3. **Compression:** Zlib on-the-fly for binary format
4. **Selective subjects:** Don't record subjects you don't need

**Implementation:**

```python
rec = TakeLiveRecorder(
    subjects=["hero_char", "shot_cam"],  # filter early
    take_name="...",
    cache_frames=500,  # ring buffer size
    sparse=True,       # write sparse frames
    compress=True      # zlib compression
)
```

**Deliverables:**
- Ring buffer logic in `TakeLiveRecorder`
- Memory/disk trade-off tuning
- Perf benchmark: memory footprint vs. capture duration

---

## Phase 4: Take Editing & Polish

### 4.1 Take Editing CLI

**What:** Command-line tools to merge, split, trim, and blend takes.

**Why:**
- Directors often want to composite best moments from multiple takes
- Need to trim leader/trailer from recordings
- Want to blend between takes for smooth transitions

**Design:**

New CLI commands in `studio/ull_studio/cli.py`:

```bash
# Trim take to specific frame range
ull-studio trim sc010_tk01.utk --frame-start 24 --frame-end 240 -o sc010_tk01_trimmed.utk

# Merge multiple takes into one (sequential)
ull-studio merge sc010_tk01.utk sc010_tk02.utk sc010_tk03.utk -o sc010_full.utk

# Split take at frame boundaries
ull-studio split sc010_full.utk --splits 100,200,300 -o sc010_part_{n}.utk

# Extract subjects from a take
ull-studio extract sc010_full.utk --subjects hero_char,shot_cam -o sc010_filtered.utk

# Blend between two takes (crossfade over N frames)
ull-studio blend sc010_tk01.utk sc010_tk02.utk --duration 24 --frame-start 200 -o sc010_blended.utk

# Retime (change frame rate)
ull-studio retime sc010_tk01.utk --from-rate 24 --to-rate 23.98 -o sc010_retime.utk
```

**Implementation:**

Each command is a function that:
1. Loads take(s) from disk
2. Manipulates `Take.frames` and subject data
3. Writes to new file
4. Preserves metadata (take name, timecode, etc.)

**Details:**

- **Trim:** Remove frame ranges, adjust timecode
- **Merge:** Concatenate subjects, adjust timecode for each take
- **Split:** Create N takes from one, each gets new timecode
- **Extract:** Filter to specified subjects, preserve frame structure
- **Blend:** Interpolate all subject transforms, properties over N frames at junction
- **Retime:** Resample frames (drop/repeat) to new frame rate

**Deliverables:**
- `studio/ull_studio/editing.py`: Core edit functions
- 6 new CLI commands (trim, merge, split, extract, blend, retime)
- Tests: each edit maintains take validity
- Examples: common workflows (cut between takes, blend transitions)

**Backward compatibility:** Fully additive.

---

### 4.2 Validation & Debugging Tools

**What:** Tools to validate, inspect, and debug takes.

**Design:**

Enhanced `ull-studio info` command:

```bash
ull-studio info sc010_tk01.utk
  # Shows: name, format (json/binary), sparse (yes/no), compression, frame count, subjects
  # Shows per-subject: role, frames with data, min/max values for properties

ull-studio validate sc010_tk01.utk
  # Checks: format integrity, subject consistency, timecode continuity, 
  #         value ranges (0-1 for morphs, etc.), no NaN/Inf

ull-studio diff sc010_tk01.utk sc010_tk01_edited.utk
  # Shows frame-by-frame diffs, subject changes, metadata changes

ull-studio export-json sc010_tk01.utk -o sc010_tk01.json
  # Converts binary/sparse to human-readable JSON for debugging
```

**Deliverables:**
- Enhanced `info` command with per-subject breakdowns
- `validate` command with detailed error reports
- `diff` command showing changes between takes
- `export-json` for format conversion

---

## Integration & Dependencies

### Dependency Graph

```
Phase 1: Binary & Sparse Formats (foundation)
    ↓
Phase 2: Morphs & Materials (data types, independent of Phase 1)
    ↓
Phase 3: Live Recording (uses Phases 1-2)
    ↓
Phase 4: Editing & Debugging (uses Phases 1-3)
```

**Can run in parallel:**
- Phase 1 and Phase 2 are mostly independent
- Both complete before Phase 3 starts

**Sequential dependencies:**
- Phase 3 (live recording) requires Phase 1 (binary/sparse formats for performance)
- Phase 4 (editing) works on output of Phase 3

---

### Backward Compatibility Guarantees

1. **JSON format unchanged:** Existing `.json` takes continue to work
2. **C API extended, not modified:** New functions added, old ones untouched
3. **Python module versioned:** `pyUnrealLiveLink.__version__` increments
4. **Studio CLI backward compatible:** New commands, existing ones work as-is
5. **Take files auto-detected:** `Take.load()` works with any format (JSON, binary, sparse)

**Breaking change policy:** None. All features are opt-in.

---

## File Structure Changes

```
UnrealLiveLinkCInterface/
├── include/
│   └── UnrealLiveLinkCInterfaceTypes.h (extend with morph, material structs)
├── src/
│   └── UnrealLiveLinkCInterfaceAPI.c (add morph, material functions)
├── pyUnrealLiveLink/
│   ├── module.cpp (add Python bindings for morph, material)
│   └── examples/
│       ├── morph_example.py (new)
│       └── material_example.py (new)
├── studio/ull_studio/
│   ├── __init__.py (export new classes)
│   ├── take.py (extend ROLES, schema validation)
│   ├── binary.py (new: binary format read/write)
│   ├── live_recorder.py (new: TakeLiveRecorder)
│   ├── editing.py (new: trim, merge, split, etc.)
│   ├── recorder.py (existing: TakeRecorder, unchanged)
│   ├── player.py (existing: TakePlayer, enhanced for binary/sparse)
│   └── cli.py (extend with new commands)
├── docs/
│   ├── FEATURES_MORPHS_MATERIALS.md (new)
│   ├── FEATURES_BINARY_FORMAT.md (new)
│   ├── FEATURES_LIVE_RECORDING.md (new)
│   └── FEATURES_TAKE_EDITING.md (new)
└── tests/
    ├── test_binary_format.py (new)
    ├── test_live_recorder.py (new)
    ├── test_editing.py (new)
    └── existing tests (run unchanged)
```

---

## Implementation Timeline

| Phase | Duration | Deliverables | Breaking Changes |
|-------|----------|--------------|------------------|
| 1 | 2 weeks | Binary format, sparse format, CLI tools | None |
| 2 | 1.5 weeks | Morphs, materials, C API, Python bindings | None |
| 3 | 1.5 weeks | Live recording, real-time optimization | None |
| 4 | 1.5 weeks | Editing CLI, validation tools, polish | None |
| **Total** | **~6-7 weeks** | **All 6 features** | **None** |

---

## Success Criteria

**Phase 1:**
- [ ] Binary takes load 10x faster than JSON
- [ ] Sparse takes are 50-80% smaller
- [ ] Round-trip fidelity: JSON → binary → JSON identical
- [ ] All existing code works unchanged

**Phase 2:**
- [ ] Morph subjects capture/playback correctly
- [ ] Material properties transmit to Unreal
- [ ] No impact on animation/camera/light subjects
- [ ] Schema validation rejects invalid data

**Phase 3:**
- [ ] Live recording captures from Unreal Live Link
- [ ] Real-time performance: <50ms latency, <500MB memory for 10-min take
- [ ] Sparse + binary reduces file size for live recordings
- [ ] Filtering by provider/subject works correctly

**Phase 4:**
- [ ] Editing commands merge/trim/blend takes correctly
- [ ] Validation tool catches format errors
- [ ] All takes valid after editing
- [ ] CLI is discoverable (`ull-studio --help`)

---

## Notes for Implementation

1. **Testing strategy:** Mock Live Link provider for Phases 3-4 (don't require Unreal running)
2. **Compression:** Use zlib; make optional (some workflows prefer uncompressed for real-time)
3. **Performance:** Profile each phase; binary format should be the main win
4. **Documentation:** Each phase gets user manual + examples
5. **Versioning:** Increment `studio.__version__` and `C API version` per phase

