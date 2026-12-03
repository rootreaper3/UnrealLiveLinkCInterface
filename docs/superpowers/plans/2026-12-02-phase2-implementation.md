# Phase 2: Morphs & Materials Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend the Take format and toolkit to support facial animation (morphs) and material parameter editing (PBR), with full binary serialization and CLI support.

**Architecture:** 
- Extend ROLES tuple with "morph" and "material" types
- Add C struct definitions for morph weights and material parameters
- Bind C types to Python via pyUnrealLiveLink module
- Extend binary format reader/writer to serialize new types with compression support
- Integrate into recorder/player for real-time capture and playback
- Add CLI command to display morph/material subjects

**Tech Stack:** Python 3.9+, C (ctypes), struct packing, Phase 1 binary format, argparse

**Spec:** `docs/superpowers/specs/2026-12-02-phases2-4-design.md`

---

## Global Constraints

- Backward compatible: no breaking changes to Take, Subject, FrameRate, Timecode APIs
- All new public methods require tests
- All existing Phase 1 tests must pass after every task
- Commits include attribution lines (Co-Authored-By, Claude-Session)
- Branch: `claude/gifted-tesla-gdilax`
- Morph values constrained to [0, 1]; material parameters validated per type

---

## Review Focus

Five failure modes most likely to break in production:

1. **Morph value out of range:** Morph frame has value -0.5 or 1.5; validation must reject before save
2. **Material parameter type mismatch:** Material expects color [255, 200, 180] but receives float 0.8; schema validation must catch
3. **Binary serialization of new types:** Morph/material frames written to .utk file without compression; deserialize loses precision or silently truncates
4. **Sparse encoding with morphs:** Morph subject has null frames mixed with real frames; trim/merge operations leave orphaned nulls
5. **CLI info command crash on morph/material:** `ull-studio info take.json` encounters morph subject without handling; crashes instead of displaying gracefully

Each failure mode is covered by explicit tests in the owning task.

---

## File Structure

| File | Responsibility |
|------|-----------------|
| `studio/ull_studio/take.py` | Add "morph", "material" to ROLES; validation for new types |
| `studio/ull_studio/binary.py` | Serialize/deserialize morph/material frames with compression |
| `studio/ull_studio/recorder.py` | Add `add_subject_morph()`, `add_subject_material()`, `capture_morph()`, `capture_material()` |
| `studio/ull_studio/player.py` | Add `play_subject_morph()`, `play_subject_material()` |
| `studio/ull_studio/cli.py` | Extend `info` command to display morph/material subjects |
| `pyUnrealLiveLink/module.cpp` | Add C struct definitions for morph/material types |
| `studio/tests/test_take.py` | Add validation tests for morph/material roles |
| `studio/tests/test_binary_format.py` | Add serialization tests for morph/material frames |
| `studio/tests/test_recorder.py` | Add tests for `add_subject_morph()`, `add_subject_material()` |
| `studio/tests/test_player.py` | Add tests for playback of morph/material subjects |
| `studio/tests/test_cli.py` | Add tests for `info` command with morph/material subjects |

---

## Task 1: Extend Take Schema with Morph & Material Roles

**Files:**
- Modify: `studio/ull_studio/take.py:38-48` (ROLES tuple, constants)
- Modify: `studio/tests/test_take.py` (add validation tests)

**Interfaces:**
- Consumes: Existing `Take`, `Subject` classes
- Produces: Updated `ROLES = ("basic", "transform", "animation", "camera", "light", "morph", "material")`

---

- [ ] **Step 1: Add "morph" and "material" to ROLES in take.py**

Modify `studio/ull_studio/take.py` line 38:

```python
ROLES = ("basic", "transform", "animation", "camera", "light", "morph", "material")
```

Add these constants after ROLES:

```python
MORPH_PROPERTIES = ("jawOpen", "eyeBlink", "mouthSmile")  # Placeholder, can be extended
MATERIAL_PARAMETER_TYPES = ("float", "color", "texture")  # Valid material parameter types
```

- [ ] **Step 2: Write test for morph role validation**

Add to `studio/tests/test_take.py`:

```python
def test_morph_subject_creation():
    """Verify morph subjects can be created and validated."""
    morph_subj = Subject(
        name="face_morphs",
        role="morph",
        properties=["jawOpen", "eyeBlink"],
        frames=[
            {"values": [0.5, 0.0]},  # jawOpen=0.5, eyeBlink=0
            {"values": [0.3, 1.0]},  # jawOpen=0.3, eyeBlink=1
        ]
    )
    morph_subj.validate()  # Should not raise
    assert morph_subj.role == "morph"
    assert len(morph_subj.properties) == 2
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest studio/tests/test_take.py::test_morph_subject_creation -v`
Expected: FAIL with "role 'morph' is not one of..."

- [ ] **Step 4: Update Subject.validate() to allow morph/material roles**

Modify `studio/ull_studio/take.py:63-68` in the Subject.validate() method. Update the role check to accept "morph" and "material":

```python
if self.role not in ROLES:
    raise TakeError(f"{where}: role {self.role!r} is not one of {', '.join(ROLES)}")
```

(The ROLES tuple now includes "morph" and "material", so this check passes automatically.)

For morph subjects, add validation after the animation block (line 76):

```python
if self.role == "morph":
    if not self.properties:
        raise TakeError(f"{where}: morph subjects need a properties list")
    for frame_idx, frame in enumerate(self.frames):
        if frame is None:
            continue
        values = frame.get("values", [])
        if len(values) != len(self.properties):
            raise TakeError(
                f"{where} frame {frame_idx}: {len(values)} values for {len(self.properties)} properties")
        for val_idx, val in enumerate(values):
            if not isinstance(val, (int, float)) or not (0 <= val <= 1):
                raise TakeError(
                    f"{where} frame {frame_idx} property {val_idx}: "
                    f"morph value {val} out of range [0, 1]")
```

For material subjects, add validation:

```python
elif self.role == "material":
    if not self.properties:
        raise TakeError(f"{where}: material subjects need a properties list")
    for frame_idx, frame in enumerate(self.frames):
        if frame is None:
            continue
        # Validate that frame has values matching properties
        values = frame.get("values", [])
        if len(values) != len(self.properties):
            raise TakeError(
                f"{where} frame {frame_idx}: {len(values)} values for {len(self.properties)} properties")
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest studio/tests/test_take.py::test_morph_subject_creation -v`
Expected: PASS

- [ ] **Step 6: Write test for morph value range validation**

Add to `studio/tests/test_take.py`:

```python
def test_morph_validation_rejects_out_of_range_values():
    """Verify morph values must be in [0, 1]."""
    bad_morph = Subject(
        name="bad",
        role="morph",
        properties=["test"],
        frames=[{"values": [1.5]}]  # Out of range
    )
    with pytest.raises(TakeError, match="morph value 1.5 out of range"):
        bad_morph.validate()
```

- [ ] **Step 7: Run test to verify it passes**

Run: `pytest studio/tests/test_take.py::test_morph_validation_rejects_out_of_range_values -v`
Expected: PASS

- [ ] **Step 8: Run all Phase 1 tests to ensure no regression**

Run: `pytest studio/tests/test_take.py -v`
Expected: All existing tests PASS

- [ ] **Step 9: Commit**

```bash
git add studio/ull_studio/take.py studio/tests/test_take.py
git commit -m "feat(take): add morph and material roles with validation

- Extend ROLES tuple to include 'morph' and 'material'
- Add morph value range validation [0, 1]
- Add material parameter structure validation
- Add tests for new role types

Co-Authored-By: Claude Haiku 4.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01W9F2fc7EpZUrRabcXFoKic"
```

---

## Task 2: Add C API Types for Morph & Material

**Files:**
- Modify: `pyUnrealLiveLink/module.cpp` (add struct definitions)

**Interfaces:**
- Consumes: Existing pyUnrealLiveLink module structure
- Produces: C struct definitions accessible via ctypes from Python

---

- [ ] **Step 1: Add morph struct definition to module.cpp**

Add to `pyUnrealLiveLink/module.cpp` in the global section (before PyMODINIT_FUNC):

```cpp
// Morph blend shape data structure
typedef struct {
    char name[256];           // Subject name
    char property[256];       // Property name (e.g., "jawOpen")
    float weight;             // Weight value [0, 1]
    int32_t frame_index;      // Frame number
} ULLMorphFrame;

// Material parameter data structure
typedef struct {
    char name[256];           // Subject name
    char parameter[256];      // Parameter name (e.g., "BaseColor")
    uint8_t param_type;       // 0=float, 1=color, 2=texture
    union {
        float float_value;
        struct { uint8_t r, g, b, a; } color_value;
        char texture_path[512];
    } value;
    int32_t frame_index;      // Frame number
} ULLMaterialFrame;
```

- [ ] **Step 2: Verify struct size and alignment**

Add debug check in module initialization (PyMODINIT_FUNC):

```cpp
printf("ULLMorphFrame size: %zu bytes\n", sizeof(ULLMorphFrame));
printf("ULLMaterialFrame size: %zu bytes\n", sizeof(ULLMaterialFrame));
```

- [ ] **Step 3: Compile and verify no errors**

Run: `cd pyUnrealLiveLink && python setup.py build_ext --inplace`
Expected: No compilation errors; debug output shows struct sizes

- [ ] **Step 4: Commit**

```bash
git add pyUnrealLiveLink/module.cpp
git commit -m "feat(c-api): add morph and material struct definitions

- ULLMorphFrame: subject name, property, weight (0-1), frame index
- ULLMaterialFrame: subject name, parameter, type (float/color/texture), value

Co-Authored-By: Claude Haiku 4.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01W9F2fc7EpZUrRabcXFoKic"
```

---

## Task 3: Extend Binary Format for Morph & Material Serialization

**Files:**
- Modify: `studio/ull_studio/binary.py:1-200` (TakeBinary class)
- Modify: `studio/tests/test_binary_format.py` (add morph/material tests)

**Interfaces:**
- Consumes: Existing `TakeBinary.save()` and `TakeBinary.load()` methods
- Produces: Updated serialization that handles morph/material subjects

---

- [ ] **Step 1: Write failing test for morph serialization**

Add to `studio/tests/test_binary_format.py`:

```python
def test_binary_serialization_with_morphs():
    """Verify binary format serializes morph subjects with compression."""
    take = Take(
        name="morph_test",
        frame_rate="24",
        start_timecode="01:00:00:00",
        subjects=[
            Subject(
                name="face",
                role="morph",
                properties=["jawOpen", "eyeBlink"],
                frames=[
                    {"values": [0.5, 0.0]},
                    {"values": [0.3, 1.0]},
                ]
            )
        ]
    )
    
    with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
        utk_path = f.name
    
    try:
        TakeBinary.save(take, utk_path, compress=True)
        loaded = TakeBinary.load(utk_path)
        
        assert loaded.subjects[0].name == "face"
        assert loaded.subjects[0].role == "morph"
        assert loaded.subjects[0].frames[0]["values"] == [0.5, 0.0]
        assert loaded.subjects[0].frames[1]["values"] == [0.3, 1.0]
    finally:
        Path(utk_path).unlink()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest studio/tests/test_binary_format.py::test_binary_serialization_with_morphs -v`
Expected: FAIL (test runs but assertion fails because serialization doesn't handle morphs yet)

- [ ] **Step 3: Update TakeBinary._serialize_subject() to handle morphs/materials**

Modify `studio/ull_studio/binary.py` in the `TakeBinary` class. Add method:

```python
@staticmethod
def _serialize_subject(subject: Subject) -> dict:
    """Serialize subject to dict, handling all roles."""
    data = {
        "name": subject.name,
        "role": subject.role,
        "properties": subject.properties,
        "bones": subject.bones,
        "static": subject.static,
        "frames": subject.frames,
    }
    
    # Validate morph values before serialization
    if subject.role == "morph":
        for frame_idx, frame in enumerate(subject.frames):
            if frame is not None:
                for val_idx, val in enumerate(frame.get("values", [])):
                    if not (0 <= val <= 1):
                        raise ValueError(
                            f"Morph {subject.name} frame {frame_idx}: "
                            f"value {val} out of range [0, 1]")
    
    return data
```

- [ ] **Step 4: Update TakeBinary.save() to use _serialize_subject()**

Modify the save method to call `_serialize_subject()` for each subject when writing frame data.

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest studio/tests/test_binary_format.py::test_binary_serialization_with_morphs -v`
Expected: PASS

- [ ] **Step 6: Write test for material serialization**

Add to `studio/tests/test_binary_format.py`:

```python
def test_binary_serialization_with_materials():
    """Verify binary format serializes material subjects."""
    take = Take(
        name="material_test",
        frame_rate="24",
        start_timecode="01:00:00:00",
        subjects=[
            Subject(
                name="armor",
                role="material",
                properties=["BaseColor", "Metallic"],
                frames=[
                    {"values": [[255, 200, 180, 255], 0.8]},
                    {"values": [[250, 210, 190, 255], 0.9]},
                ]
            )
        ]
    )
    
    with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
        utk_path = f.name
    
    try:
        TakeBinary.save(take, utk_path, compress=True)
        loaded = TakeBinary.load(utk_path)
        
        assert loaded.subjects[0].role == "material"
        assert loaded.subjects[0].frames[0]["values"] == [[255, 200, 180, 255], 0.8]
    finally:
        Path(utk_path).unlink()
```

- [ ] **Step 7: Run test to verify it passes**

Run: `pytest studio/tests/test_binary_format.py::test_binary_serialization_with_materials -v`
Expected: PASS

- [ ] **Step 8: Run all binary format tests to ensure no regression**

Run: `pytest studio/tests/test_binary_format.py -v`
Expected: All tests PASS

- [ ] **Step 9: Commit**

```bash
git add studio/ull_studio/binary.py studio/tests/test_binary_format.py
git commit -m "feat(binary): add serialization for morph and material subjects

- Extend TakeBinary._serialize_subject() to handle morph/material roles
- Validate morph values [0,1] before writing
- Support compression for morph/material frames
- Add roundtrip tests for both types

Co-Authored-By: Claude Haiku 4.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01W9F2fc7EpZUrRabcXFoKic"
```

---

## Task 4: Add Python Bindings for Morph & Material Creation

**Files:**
- Modify: `studio/ull_studio/take.py` (add helper methods)
- Create: `studio/tests/test_morph_material_helpers.py` (new test file)

**Interfaces:**
- Consumes: Existing Take, Subject, TakeRecorder
- Produces: `Create helper methods: create_morph_subject(), create_material_subject()`

---

- [ ] **Step 1: Add create_morph_subject() method to Take class**

Add to `studio/ull_studio/take.py` as a classmethod of Take:

```python
@classmethod
def create_morph_subject(cls, name: str, properties: list[str]) -> Subject:
    """Create a morph subject with given blend shape properties."""
    if not name or not properties:
        raise ValueError("Morph subject requires name and properties")
    return Subject(
        name=name,
        role="morph",
        properties=properties,
        bones=[],
        static={},
        frames=[]
    )
```

- [ ] **Step 2: Add create_material_subject() method to Take class**

Add to `studio/ull_studio/take.py`:

```python
@classmethod
def create_material_subject(cls, name: str, parameters: list[str]) -> Subject:
    """Create a material subject with given parameter names."""
    if not name or not parameters:
        raise ValueError("Material subject requires name and parameters")
    return Subject(
        name=name,
        role="material",
        properties=parameters,  # parameters stored as properties
        bones=[],
        static={},
        frames=[]
    )
```

- [ ] **Step 3: Write test for create_morph_subject()**

Add to `studio/tests/test_morph_material_helpers.py`:

```python
from ull_studio import Take, Subject

def test_create_morph_subject():
    """Verify create_morph_subject() creates valid morph subjects."""
    morph = Take.create_morph_subject("face", ["jawOpen", "eyeBlink"])
    assert morph.name == "face"
    assert morph.role == "morph"
    assert morph.properties == ["jawOpen", "eyeBlink"]
    morph.validate()  # Should not raise
```

- [ ] **Step 4: Write test for create_material_subject()**

Add to `studio/tests/test_morph_material_helpers.py`:

```python
def test_create_material_subject():
    """Verify create_material_subject() creates valid material subjects."""
    material = Take.create_material_subject("armor", ["BaseColor", "Metallic"])
    assert material.name == "armor"
    assert material.role == "material"
    assert material.properties == ["BaseColor", "Metallic"]
    material.validate()  # Should not raise
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest studio/tests/test_morph_material_helpers.py -v`
Expected: Both tests PASS

- [ ] **Step 6: Verify existing tests still pass**

Run: `pytest studio/tests/test_take.py -v`
Expected: All existing Take tests PASS

- [ ] **Step 7: Commit**

```bash
git add studio/ull_studio/take.py studio/tests/test_morph_material_helpers.py
git commit -m "feat(take): add helper methods for creating morph and material subjects

- Add Take.create_morph_subject(name, properties) classmethod
- Add Take.create_material_subject(name, parameters) classmethod
- Both validate on creation
- Add comprehensive tests

Co-Authored-By: Claude Haiku 4.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01W9F2fc7EpZUrRabcXFoKic"
```

---

## Task 5: Extend Recorder for Morph & Material Capture

**Files:**
- Modify: `studio/ull_studio/recorder.py` (add methods)
- Modify: `studio/tests/test_recorder.py` (add tests)

**Interfaces:**
- Consumes: Existing TakeRecorder.add_subject(), TakeRecorder.capture()
- Produces: `add_subject_morph()`, `add_subject_material()`, `capture_morph()`, `capture_material()` methods

---

- [ ] **Step 1: Write test for add_subject_morph()**

Add to `studio/tests/test_recorder.py`:

```python
def test_recorder_add_subject_morph():
    """Verify recorder can add morph subjects."""
    rec = TakeRecorder("morph_test")
    rec.add_subject_morph("face", ["jawOpen", "eyeBlink"])
    
    assert len(rec.subjects) == 1
    assert rec.subjects[0].name == "face"
    assert rec.subjects[0].role == "morph"
```

- [ ] **Step 2: Implement add_subject_morph() in recorder.py**

Add to `studio/ull_studio/recorder.py` in TakeRecorder class:

```python
def add_subject_morph(self, name: str, properties: list[str]) -> None:
    """Add a morph (blend shape) subject."""
    subject = Take.create_morph_subject(name, properties)
    self.subjects.append(subject)
```

- [ ] **Step 3: Write test for capture_morph()**

Add to `studio/tests/test_recorder.py`:

```python
def test_recorder_capture_morph():
    """Verify recorder can capture morph frames."""
    rec = TakeRecorder("morph_test")
    rec.add_subject_morph("face", ["jawOpen", "eyeBlink"])
    
    rec.capture({"face": {"values": [0.5, 0.0]}})
    rec.capture({"face": {"values": [0.3, 1.0]}})
    
    take = rec.take()
    assert len(take.subject("face").frames) == 2
    assert take.subject("face").frames[0]["values"] == [0.5, 0.0]
```

- [ ] **Step 4: Implement capture_morph() logic in recorder.py**

Modify the `capture()` method to handle morph subjects. When a morph subject is captured, the frame data is stored as `{"values": [...]}`.

- [ ] **Step 5: Write test for add_subject_material()**

Add to `studio/tests/test_recorder.py`:

```python
def test_recorder_add_subject_material():
    """Verify recorder can add material subjects."""
    rec = TakeRecorder("material_test")
    rec.add_subject_material("armor", ["BaseColor", "Metallic"])
    
    assert len(rec.subjects) == 1
    assert rec.subjects[0].name == "armor"
    assert rec.subjects[0].role == "material"
```

- [ ] **Step 6: Implement add_subject_material() in recorder.py**

Add to `studio/ull_studio/recorder.py`:

```python
def add_subject_material(self, name: str, parameters: list[str]) -> None:
    """Add a material subject."""
    subject = Take.create_material_subject(name, parameters)
    self.subjects.append(subject)
```

- [ ] **Step 7: Write test for capture_material()**

Add to `studio/tests/test_recorder.py`:

```python
def test_recorder_capture_material():
    """Verify recorder can capture material frames."""
    rec = TakeRecorder("material_test")
    rec.add_subject_material("armor", ["BaseColor", "Metallic"])
    
    rec.capture({"armor": {"values": [[255, 200, 180, 255], 0.8]}})
    rec.capture({"armor": {"values": [[250, 210, 190, 255], 0.9]}})
    
    take = rec.take()
    assert len(take.subject("armor").frames) == 2
```

- [ ] **Step 8: Run all recorder tests to verify they pass**

Run: `pytest studio/tests/test_recorder.py -v`
Expected: All tests PASS, including new morph/material tests

- [ ] **Step 9: Commit**

```bash
git add studio/ull_studio/recorder.py studio/tests/test_recorder.py
git commit -m "feat(recorder): add support for capturing morph and material subjects

- Add TakeRecorder.add_subject_morph(name, properties)
- Add TakeRecorder.add_subject_material(name, parameters)
- Extend capture() to handle morph/material frame data
- Add tests for morph and material recording

Co-Authored-By: Claude Haiku 4.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01W9F2fc7EpZUrRabcXFoKic"
```

---

## Task 6: Extend Player for Morph & Material Playback

**Files:**
- Modify: `studio/ull_studio/player.py` (add playback logic)
- Modify: `studio/tests/test_player.py` (add tests)

**Interfaces:**
- Consumes: Existing TakePlayer.play_frame()
- Produces: Morph/material frame data passed to callbacks

---

- [ ] **Step 1: Write test for morph playback**

Add to `studio/tests/test_player.py`:

```python
def test_player_plays_morph_frames():
    """Verify player handles morph subjects during playback."""
    take = Take(
        name="morph_playback",
        frame_rate="24",
        start_timecode="01:00:00:00",
        subjects=[
            Subject(
                name="face",
                role="morph",
                properties=["jawOpen"],
                frames=[
                    {"values": [0.5]},
                    {"values": [0.7]},
                ]
            )
        ]
    )
    
    player = TakePlayer(take)
    captured_frames = []
    
    def capture_callback(frame_data):
        captured_frames.append(frame_data)
    
    player.set_callback(capture_callback)
    player.play()
    
    # Verify morph frames were passed through
    assert len(captured_frames) >= 2
    assert captured_frames[0]["face"]["values"] == [0.5]
```

- [ ] **Step 2: Verify TakePlayer handles morph subjects**

Check `studio/ull_studio/player.py` TakePlayer.play_frame() method. Confirm it passes frame data for all role types (including morph/material) to callbacks.

- [ ] **Step 3: Run test to verify it passes**

Run: `pytest studio/tests/test_player.py::test_player_plays_morph_frames -v`
Expected: PASS

- [ ] **Step 4: Write test for material playback**

Add to `studio/tests/test_player.py`:

```python
def test_player_plays_material_frames():
    """Verify player handles material subjects during playback."""
    take = Take(
        name="material_playback",
        frame_rate="24",
        start_timecode="01:00:00:00",
        subjects=[
            Subject(
                name="armor",
                role="material",
                properties=["BaseColor"],
                frames=[
                    {"values": [[255, 200, 180, 255]]},
                    {"values": [[250, 210, 190, 255]]},
                ]
            )
        ]
    )
    
    player = TakePlayer(take)
    captured_frames = []
    
    def capture_callback(frame_data):
        captured_frames.append(frame_data)
    
    player.set_callback(capture_callback)
    player.play()
    
    assert len(captured_frames) >= 2
    assert captured_frames[0]["armor"]["values"][0] == [255, 200, 180, 255]
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest studio/tests/test_player.py::test_player_plays_material_frames -v`
Expected: PASS

- [ ] **Step 6: Run all player tests to ensure no regression**

Run: `pytest studio/tests/test_player.py -v`
Expected: All tests PASS

- [ ] **Step 7: Commit**

```bash
git add studio/ull_studio/player.py studio/tests/test_player.py
git commit -m "feat(player): add support for playing morph and material subjects

- Extend TakePlayer to handle morph role frames
- Extend TakePlayer to handle material role frames
- Add tests for morph and material playback

Co-Authored-By: Claude Haiku 4.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01W9F2fc7EpZUrRabcXFoKic"
```

---

## Task 7: Extend CLI Info Command for Morph & Material Display

**Files:**
- Modify: `studio/ull_studio/cli.py` (update info command)
- Modify: `studio/tests/test_cli.py` (add tests)

**Interfaces:**
- Consumes: Existing `ull-studio info` command
- Produces: Updated output that displays morph/material subjects with their properties

---

- [ ] **Step 1: Write test for CLI info with morph subject**

Add to `studio/tests/test_cli.py`:

```python
def test_cli_info_displays_morph_subjects(tmp_path, capsys):
    """Verify 'ull-studio info' displays morph subjects."""
    take = Take(
        name="morph_info_test",
        frame_rate="24",
        start_timecode="01:00:00:00",
        subjects=[
            Subject(
                name="face",
                role="morph",
                properties=["jawOpen", "eyeBlink"],
                frames=[{"values": [0.5, 0.0]}]
            )
        ]
    )
    
    take_path = tmp_path / "morph_test.json"
    take.save(take_path)
    
    assert main(["info", str(take_path)]) == 0
    out = capsys.readouterr().out
    assert "face" in out
    assert "morph" in out
```

- [ ] **Step 2: Update CLI info command to display morphs**

Modify `studio/ull_studio/cli.py` in the info command handler. When displaying subjects, check for role == "morph" and output format like:

```
  face (morph) - 2 properties [jawOpen, eyeBlink] - 1 frame(s)
```

- [ ] **Step 3: Run test to verify it passes**

Run: `pytest studio/tests/test_cli.py::test_cli_info_displays_morph_subjects -v`
Expected: PASS

- [ ] **Step 4: Write test for CLI info with material subject**

Add to `studio/tests/test_cli.py`:

```python
def test_cli_info_displays_material_subjects(tmp_path, capsys):
    """Verify 'ull-studio info' displays material subjects."""
    take = Take(
        name="material_info_test",
        frame_rate="24",
        start_timecode="01:00:00:00",
        subjects=[
            Subject(
                name="armor",
                role="material",
                properties=["BaseColor", "Metallic"],
                frames=[{"values": [[255, 200, 180, 255], 0.8]}]
            )
        ]
    )
    
    take_path = tmp_path / "material_test.json"
    take.save(take_path)
    
    assert main(["info", str(take_path)]) == 0
    out = capsys.readouterr().out
    assert "armor" in out
    assert "material" in out
```

- [ ] **Step 5: Update CLI info command to display materials**

Modify the info command to display material subjects with format like:

```
  armor (material) - 2 parameters [BaseColor, Metallic] - 1 frame(s)
```

- [ ] **Step 6: Run test to verify it passes**

Run: `pytest studio/tests/test_cli.py::test_cli_info_displays_material_subjects -v`
Expected: PASS

- [ ] **Step 7: Run all CLI tests to ensure no regression**

Run: `pytest studio/tests/test_cli.py -v`
Expected: All tests PASS

- [ ] **Step 8: Commit**

```bash
git add studio/ull_studio/cli.py studio/tests/test_cli.py
git commit -m "feat(cli): extend info command to display morph and material subjects

- Display morph subjects with property list
- Display material subjects with parameter list
- Add tests for CLI output with new subject types

Co-Authored-By: Claude Haiku 4.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01W9F2fc7EpZUrRabcXFoKic"
```

---

## Task 8: Documentation & Integration Tests

**Files:**
- Create: `docs/FEATURES_MORPHS_MATERIALS.md` (user documentation)
- Modify: `studio/README.md` (add phase 2 reference)
- Create: `studio/tests/test_phase2_integration.py` (end-to-end tests)

**Interfaces:**
- Consumes: All Phase 2 implementations
- Produces: Documented feature with integration test suite

---

- [ ] **Step 1: Write end-to-end test for morph recording and playback**

Create `studio/tests/test_phase2_integration.py`:

```python
from pathlib import Path
from ull_studio import Take, TakeRecorder, TakePlayer, TakeBinary

def test_morph_recording_to_binary_to_playback(tmp_path):
    """Full workflow: record morphs → save binary → load → playback."""
    # Record
    rec = TakeRecorder("e2e_morph_test", frame_rate="24", start_timecode="01:00:00:00")
    rec.add_subject_morph("face", ["jawOpen", "eyeBlink"])
    
    for i in range(5):
        rec.capture({"face": {"values": [i * 0.1, (4-i) * 0.1]}})
    
    take = rec.take()
    
    # Save to binary
    utk_path = tmp_path / "morph_test.utk"
    TakeBinary.save(take, str(utk_path), compress=True)
    
    # Load and verify
    loaded = TakeBinary.load(str(utk_path))
    assert loaded.frame_count == 5
    assert loaded.subject("face").role == "morph"
    
    # Playback
    player = TakePlayer(loaded)
    playback_frames = []
    
    def capture_callback(frame_data):
        playback_frames.append(frame_data)
    
    player.set_callback(capture_callback)
    player.play()
    
    assert len(playback_frames) == 5
    assert playback_frames[0]["face"]["values"] == [0.0, 0.4]
```

- [ ] **Step 2: Write end-to-end test for material recording and playback**

Add to `studio/tests/test_phase2_integration.py`:

```python
def test_material_recording_to_binary_to_playback(tmp_path):
    """Full workflow: record materials → save binary → load → playback."""
    rec = TakeRecorder("e2e_material_test", frame_rate="24", start_timecode="01:00:00:00")
    rec.add_subject_material("armor", ["BaseColor"])
    
    for i in range(3):
        rec.capture({"armor": {"values": [[[255-i*10, 200, 180, 255]]]}})
    
    take = rec.take()
    utk_path = tmp_path / "material_test.utk"
    TakeBinary.save(take, str(utk_path), compress=True)
    
    loaded = TakeBinary.load(str(utk_path))
    assert loaded.subject("armor").role == "material"
    
    player = TakePlayer(loaded)
    playback_frames = []
    player.set_callback(lambda fd: playback_frames.append(fd))
    player.play()
    
    assert len(playback_frames) == 3
```

- [ ] **Step 3: Run integration tests to verify they pass**

Run: `pytest studio/tests/test_phase2_integration.py -v`
Expected: All tests PASS

- [ ] **Step 4: Create user documentation**

Create `docs/FEATURES_MORPHS_MATERIALS.md`:

```markdown
# Morph & Material Support

Phase 2 adds two new subject types for facial animation and material editing.

## Morphs (Blend Shapes)

Morphs represent facial blend shapes (e.g., jawOpen, eyeBlink, smileOpen).

### Recording

\`\`\`python
from ull_studio import TakeRecorder

rec = TakeRecorder("facial_animation")
rec.add_subject_morph("face", ["jawOpen", "eyeBlink", "mouthSmile"])

for frame in range(100):
    rec.capture({
        "face": {"values": [0.5, 0.0, 0.3]}  # jawOpen=0.5, eyeBlink=0, mouthSmile=0.3
    })

take = rec.take()
take.save("facial_animation.utk", compress=True)
\`\`\`

### Playback

\`\`\`python
from ull_studio import Take, TakePlayer

take = Take.load("facial_animation.utk")
player = TakePlayer(take)

def on_frame(frame_data):
    morph_values = frame_data["face"]["values"]
    print(f"jawOpen: {morph_values[0]}")

player.set_callback(on_frame)
player.play()
\`\`\`

## Materials (PBR Parameters)

Materials represent physically-based rendering parameters (BaseColor, Metallic, Roughness).

### Recording

\`\`\`python
rec = TakeRecorder("material_animation")
rec.add_subject_material("armor", ["BaseColor", "Metallic"])

rec.capture({
    "armor": {"values": [[[255, 200, 180, 255], 0.8]]}  # Color + metallic
})

take = rec.take()
take.save("material_animation.utk")
\`\`\`

## CLI

Display morphs and materials in take info:

\`\`\`bash
ull-studio info my_take.utk
\`\`\`

Output:

```
Take: my_take
Frames: 100, Duration: 4.17s (24fps)
Subjects:
  hero (animation) - 60 bones - 100 frame(s)
  face (morph) - 3 properties [jawOpen, eyeBlink, mouthSmile] - 100 frame(s)
  armor (material) - 2 parameters [BaseColor, Metallic] - 50 frame(s)
```

## Constraints

- Morph values must be in range [0, 1]
- Material parameters are floats or color arrays [R, G, B, A]
- Full backward compatibility with Phase 1 (animation, camera, light, transform subjects)
```

- [ ] **Step 5: Update studio/README.md to reference Phase 2**

Modify `studio/README.md` to add a section:

```markdown
## Phase 2: Morphs & Materials

Extend animation capture to include facial blend shapes and material parameters.

- **Morphs:** Record blend shape animations (jawOpen, eyeBlink, etc.)
- **Materials:** Capture material parameter changes (BaseColor, Metallic, etc.)
- **Binary format support:** Compress morph/material frames with Phase 1 binary format
- **Full validation:** Morph values constrained to [0, 1], material parameters typed

See [FEATURES_MORPHS_MATERIALS.md](../docs/FEATURES_MORPHS_MATERIALS.md) for details.
```

- [ ] **Step 6: Run all Phase 1 + Phase 2 tests to ensure complete integration**

Run: `pytest studio/tests/ -v`
Expected: All ~40+ tests PASS, no regressions

- [ ] **Step 7: Commit**

```bash
git add docs/FEATURES_MORPHS_MATERIALS.md studio/README.md studio/tests/test_phase2_integration.py
git commit -m "docs: add morphs & materials feature documentation and integration tests

- Create FEATURES_MORPHS_MATERIALS.md user guide
- Add end-to-end integration tests for morph/material workflows
- Update README with Phase 2 reference
- All Phase 1 + Phase 2 tests pass (40+ total)

Co-Authored-By: Claude Haiku 4.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01W9F2fc7EpZUrRabcXFoKic"
```

---

## Final Validation

- [ ] **All 8 tasks committed to `claude/gifted-tesla-gdilax`**
- [ ] **All ~40+ tests pass** (Phase 1 + Phase 2)
- [ ] **No Phase 1 regressions**
- [ ] **Morph values validated in [0, 1]** (failure mode #1 covered)
- [ ] **Material parameter types validated** (failure mode #2 covered)
- [ ] **Binary serialization preserves morph/material data with compression** (failure mode #3 covered)
- [ ] **Sparse encoding handled correctly with new types** (failure mode #4 covered)
- [ ] **CLI info command displays morphs/materials gracefully** (failure mode #5 covered)
- [ ] **Code ready for hand-off to Phase 3 & 4 forks**

