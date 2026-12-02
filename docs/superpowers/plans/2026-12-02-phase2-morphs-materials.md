# Phase 2: Morphs & Materials Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add two new data type roles (morph, material) to support facial animation and procedural material control, enabling full character animation + material workflows in virtual production.

**Architecture:**
1. Extend C API with new struct types and send functions
2. Add Python bindings for morph and material roles
3. Extend studio toolkit to record/playback these data types
4. Update take format schema to validate new roles
5. Full backward compatibility — existing animation/camera/light subjects unaffected

**Tech Stack:** Python 3.9+, C (for Unreal Live Link), struct packing, existing binary format

**Spec:** `docs/ROADMAP_PLAYBOOK.md` (Phase 2 section)

---

## Global Constraints

- No breaking changes to existing C API (new functions only)
- Python bindings follow existing patterns (struct arrays, name strings)
- Morph values always 0.0-1.0 (blend shape weights)
- Material parameters: scalars (float), vectors (RGBA), textures (string names)
- Take format: new roles use same sparse/compression infrastructure as Phase 1
- All existing tests continue to pass

---

## Review Focus

Five key failure modes to test explicitly:

1. **Non-ASCII morph/parameter names:** Names like "目ぱちぱち" or "ñoño" must round-trip through binary format without corruption
2. **Morph values out of range:** 1.5 or -0.1 passed to recorder; must validate 0-1 on playback or reject
3. **Material parameter type mismatches:** Scalar written but vector expected; decoder must report mismatch
4. **Large material parameter lists:** 100+ parameters in one subject; memory and serialization must handle efficiently
5. **Null frames with morphs/materials:** Subject has data frame 0, 50, 200; frames 1-49 and 51-199 null; playback reuses last frame correctly

Each gets a test in the owning task.

---

## File Structure

```
include/
├── UnrealLiveLinkCInterfaceTypes.h (extend with morph/material structs)

src/
├── UnrealLiveLinkCInterfaceAPI.c (add morph/material functions)

pyUnrealLiveLink/
├── module.cpp (extend with Python bindings)
└── examples/
    ├── morph_example.py (new)
    └── material_example.py (new)

studio/ull_studio/
├── take.py (extend ROLES, schema validation)
├── recorder.py (unchanged, but test with new roles)
├── player.py (extend to handle morph/material playback)
└── cli.py (extend info command to show morph/material details)

tests/
├── test_morph_material_schema.py (new: schema validation)
├── test_morph_material_roundtrip.py (new: binary format)
└── test_c_api_morphs_materials.py (new: C API bindings)

docs/
└── FEATURES_MORPHS_MATERIALS.md (new: usage guide)
```

---

## Task Breakdown

### Task 1: C API Morph Types

**Files:**
- Modify: `include/UnrealLiveLinkCInterfaceTypes.h`

**Interfaces:**
- Produces: 
  - `enum UnrealLiveLink_MorphStatic` (name + parent index arrays)
  - `struct UnrealLiveLink_MorphFrame` (float weight array)
  - `UnrealLiveLink_UpdateMorphFrame()` function signature

- [ ] **Step 1: Document morph role in types header**

Morph role struct layout:
```c
struct UnrealLiveLink_MorphStatic {
    UnrealLiveLink_Name *names;      // morph target names
    int nameCount;
};

struct UnrealLiveLink_Morph {
    float *weights;                  // blend shape weights [0,1]
    int weightCount;                 // must == nameCount
};
```

- [ ] **Step 2: Add morph role enum value to role enumeration**

ROLE enum: 0=basic, 1=transform, 2=animation, 3=camera, 4=light, 5=morph, 6=material

- [ ] **Step 3: Commit**

```bash
git add include/UnrealLiveLinkCInterfaceTypes.h
git commit -m "feat(c-api): add morph role types to Live Link interface"
```

---

### Task 2: C API Material Types

**Files:**
- Modify: `include/UnrealLiveLinkCInterfaceTypes.h`

**Interfaces:**
- Produces:
  - `enum UnrealLiveLink_MaterialParameterType` (scalar, vector, texture)
  - `struct UnrealLiveLink_MaterialParameter`
  - `struct UnrealLiveLink_MaterialStatic`
  - `struct UnrealLiveLink_MaterialFrame`

- [ ] **Step 1: Document material parameter types**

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
    float *scalarValues;             // flat array [0..scalarCount)
    int scalarCount;
    
    float *vectorValues;             // packed as [x,y,z,w] per vector
    int vectorCount;
    
    UnrealLiveLink_Name *textureNames;
    int textureCount;
};
```

- [ ] **Step 2: Add material role enum value**

- [ ] **Step 3: Commit**

```bash
git add include/UnrealLiveLinkCInterfaceTypes.h
git commit -m "feat(c-api): add material role types to Live Link interface"
```

---

### Task 3: Python Bindings for Morphs

**Files:**
- Modify: `pyUnrealLiveLink/module.cpp`
- Create: `pyUnrealLiveLink/examples/morph_example.py`

**Interfaces:**
- Produces:
  - `update_morph_frame(subject_name: str, morph_names: list[str], morph_weights: list[float]) -> None`
  - Python wrapper class `Morph` with weights array

- [ ] **Step 1: Write failing test for morph Python binding**

```python
def test_morph_bindings():
    import pyUnrealLiveLink
    pyUnrealLiveLink.load()
    pyUnrealLiveLink.start_live_link()
    
    # Register morph subject
    pyUnrealLiveLink.create_subject_morph("face", ["eyeBlink_L", "eyeBlink_R", "mouthOpen"])
    
    # Update frame
    pyUnrealLiveLink.update_morph_frame("face", [0.5, 0.0, 1.0])
    
    # Verify (mocked or via real Unreal connection)
    assert pyUnrealLiveLink.last_morph_frame("face") == [0.5, 0.0, 1.0]
```

- [ ] **Step 2: Run test to verify it fails**

- [ ] **Step 3: Implement Python bindings in module.cpp**

- [ ] **Step 4: Run test to verify it passes**

- [ ] **Step 5: Create example: morph_example.py**

```python
import pyUnrealLiveLink

pyUnrealLiveLink.load()
pyUnrealLiveLink.start_live_link()

# Register 9 facial morphs
pyUnrealLiveLink.create_subject_morph("hero_face", [
    "eyeBlink_L", "eyeBlink_R",
    "mouthOpen", "mouthSmile", "mouthFrown",
    "browUp_L", "browUp_R",
    "cheekSquint_L", "cheekSquint_R"
])

# Animate
for frame in range(100):
    t = frame / 100.0
    import math
    blink = math.sin(t * 6.28) * 0.5 + 0.5
    smile = math.sin(t * 3.14) * 0.5 + 0.5
    
    pyUnrealLiveLink.update_morph_frame("hero_face", [
        blink, blink,                    # eyes
        0.0, smile, 0.0,               # mouth
        0.0, 0.0,                       # brows
        0.1, 0.1                        # cheeks
    ])
```

- [ ] **Step 6: Commit**

```bash
git add pyUnrealLiveLink/module.cpp pyUnrealLiveLink/examples/morph_example.py tests/test_morph_bindings.py
git commit -m "feat(python): add morph bindings and example"
```

---

### Task 4: Python Bindings for Materials

**Files:**
- Modify: `pyUnrealLiveLink/module.cpp`
- Create: `pyUnrealLiveLink/examples/material_example.py`

**Interfaces:**
- Produces:
  - `create_subject_material(name, parameters: list[dict]) -> None`
  - `update_material_frame(subject_name, scalars, vectors, textures) -> None`

- [ ] **Step 1-6:** Similar to Task 3, with material parameter handling

Material example:

```python
import pyUnrealLiveLink

pyUnrealLiveLink.load()
pyUnrealLiveLink.start_live_link()

# Register material subject with PBR parameters
pyUnrealLiveLink.create_subject_material("hero_material", [
    {"name": "roughness", "type": "scalar"},
    {"name": "metallic", "type": "scalar"},
    {"name": "baseColor", "type": "vector"},
    {"name": "emissiveTexture", "type": "texture"}
])

# Animate material over time
for frame in range(240):
    t = frame / 240.0
    
    pyUnrealLiveLink.update_material_frame("hero_material",
        scalars=[0.5, 0.8],           # roughness, metallic
        vectors=[[0.9, 0.85, 0.7, 1.0]],  # base color (RGBA)
        textures=["Hero_Emissive_01"]
    )
```

- [ ] **Step 7: Commit**

```bash
git add pyUnrealLiveLink/module.cpp pyUnrealLiveLink/examples/material_example.py tests/test_material_bindings.py
git commit -m "feat(python): add material bindings and example"
```

---

### Task 5: Take Format Schema Extension

**Files:**
- Modify: `studio/ull_studio/take.py`
- Modify: `studio/tests/test_take.py`

**Interfaces:**
- Modifies: `ROLES` tuple, `Subject.validate()`
- Extends schema validation for morph and material subjects

- [ ] **Step 1: Write test for morph subject validation**

```python
def test_morph_subject_validation():
    subject = Subject(
        name="face",
        role="morph",
        morphs=["eyeBlink_L", "eyeBlink_R", "mouthOpen"],
        frames=[
            {"values": [0.5, 0.0, 1.0]},
            {"values": [0.3, 0.1, 0.8]},
        ]
    )
    
    subject.validate()  # Should pass
    
    # Invalid: morph value out of range
    subject.frames[0]["values"][0] = 1.5
    with pytest.raises(TakeError, match="morph values must be 0-1"):
        subject.validate()
```

- [ ] **Step 2: Run test to verify it fails**

- [ ] **Step 3: Extend ROLES and add morph validation**

```python
ROLES = ("basic", "transform", "animation", "camera", "light", "morph", "material")

# In Subject.validate():
if self.role == "morph":
    if not self.morphs:
        raise TakeError(f"{where}: morph subjects need a morphs list")
    for frame_idx, frame in enumerate(self.frames):
        if frame is None:
            continue
        values = frame.get("values", [])
        if len(values) != len(self.morphs):
            raise TakeError(f"{where} frame {frame_idx}: {len(values)} values for {len(self.morphs)} morphs")
        for i, v in enumerate(values):
            if not (0.0 <= v <= 1.0):
                raise TakeError(f"{where} frame {frame_idx}: morph {self.morphs[i]} value {v} out of range [0,1]")
```

- [ ] **Step 4: Run test to verify it passes**

- [ ] **Step 5: Write test for material subject validation**

```python
def test_material_subject_validation():
    subject = Subject(
        name="hero_mat",
        role="material",
        static={"parameters": [
            {"name": "roughness", "type": "scalar"},
            {"name": "baseColor", "type": "vector"}
        ]},
        frames=[
            {"scalars": [0.5], "vectors": [[0.9, 0.1, 0.05, 1.0]], "textures": []},
        ]
    )
    
    subject.validate()  # Should pass
```

- [ ] **Step 6: Extend material validation**

Similar pattern to morphs, with parameter type checking.

- [ ] **Step 7: Commit**

```bash
git add studio/ull_studio/take.py tests/test_take.py
git commit -m "feat(schema): extend take format for morph and material roles"
```

---

### Task 6: Binary Format Support for Morphs & Materials

**Files:**
- Modify: `studio/ull_studio/binary.py`
- Modify: `studio/tests/test_binary_format.py`

**Interfaces:**
- Binary serialization for morph and material frame data

- [ ] **Step 1: Write test for morph binary round-trip**

```python
def test_binary_morph_roundtrip():
    take = Take(
        name="morph_binary",
        frame_rate="24",
        start_timecode="01:00:00:00",
        subjects=[
            Subject(
                name="face",
                role="morph",
                morphs=["eyeBlink_L", "eyeBlink_R"],
                frames=[
                    {"values": [0.5, 0.0]},
                    {"values": [1.0, 0.5]},
                ]
            )
        ]
    )
    
    TakeBinary.save(take, "test_morph.utk")
    loaded = TakeBinary.load("test_morph.utk")
    
    assert loaded.subjects[0].role == "morph"
    assert len(loaded.subjects[0].frames) == 2
    assert loaded.subjects[0].frames[0]["values"] == [0.5, 0.0]
```

- [ ] **Step 2: Run test to verify it fails**

- [ ] **Step 3: Extend binary serializer for morph/material frames**

Modify `_serialize_frame_data()` to handle new roles.

- [ ] **Step 4-5: Run test, verify passes**

- [ ] **Step 6: Write test for material binary round-trip**

- [ ] **Step 7: Extend binary for materials**

- [ ] **Step 8: Run all binary tests**

- [ ] **Step 9: Commit**

```bash
git add studio/ull_studio/binary.py tests/test_binary_format.py
git commit -m "feat(binary): add morph and material serialization"
```

---

### Task 7: Studio Toolkit Morph/Material Support

**Files:**
- Modify: `studio/ull_studio/recorder.py`
- Modify: `studio/ull_studio/player.py`
- Modify: `studio/tests/test_take.py`

**Interfaces:**
- `TakeRecorder.add_subject(..., role="morph", morphs=[...])`
- `TakeRecorder.add_subject(..., role="material", parameters=[...])`
- `TakeRecorder.capture({"subject": {"values": [...]}})` for morphs
- `TakeRecorder.capture({"subject": {"scalars": [...], "vectors": [...], "textures": [...]}})` for materials

- [ ] **Step 1-9: Write tests, implement recording/playback, commit**

Example recording:

```python
rec = TakeRecorder("vp_complete", frame_rate="30")
rec.add_subject("hero_face", "morph", morphs=["eyeBlink", "smile"])
rec.add_subject("hero_body", "material", parameters=[
    {"name": "emissive_intensity", "type": "scalar"}
])

for frame in mocap_solver():
    rec.capture({
        "hero_face": {"values": [frame.blink, frame.smile]},
        "hero_body": {"scalars": [frame.glow]}
    })

rec.take().save("vp_complete.utk", compress=True)
```

- [ ] **Step 10: Commit**

```bash
git add studio/ull_studio/recorder.py studio/ull_studio/player.py tests/test_take.py
git commit -m "feat(studio): add morph and material recording/playback"
```

---

### Task 8: CLI Support & Documentation

**Files:**
- Modify: `studio/ull_studio/cli.py`
- Modify: `studio/README.md`
- Create: `docs/FEATURES_MORPHS_MATERIALS.md`

**Interfaces:**
- Enhanced `ull-studio info` to show morph/material details

- [ ] **Step 1: Extend `ull-studio info` command**

Output morphs and materials:

```
Subjects:
  hero_face (morph):
    - Morphs: eyeBlink_L, eyeBlink_R, mouthOpen
    - Frames: 240/240 with data
    - Values range: 0.0-1.0
  
  hero_material (material):
    - Parameters: roughness (scalar), baseColor (vector)
    - Frames: 240/240 with data
```

- [ ] **Step 2: Update README with morph/material examples**

- [ ] **Step 3: Create FEATURES_MORPHS_MATERIALS.md**

- [ ] **Step 4: Commit**

```bash
git add studio/ull_studio/cli.py studio/README.md docs/FEATURES_MORPHS_MATERIALS.md
git commit -m "docs: add morph and material documentation and CLI support"
```

---

## Validation Checklist

Before Phase 2 is complete:

- [ ] C API morph/material types defined and documented
- [ ] Python bindings working (test_morph_bindings, test_material_bindings pass)
- [ ] Take schema validates morphs (0-1 range) and materials (parameter types)
- [ ] Binary format serializes/deserializes morphs and materials
- [ ] TakeRecorder captures morph/material data
- [ ] TakePlayer streams morph/material data to Unreal
- [ ] CLI info command shows morph/material details
- [ ] All 37 existing tests still pass + 10+ new tests pass
- [ ] No breaking changes to existing APIs
- [ ] Examples work end-to-end

---

## Success Metrics

- Morph subject records 100 frames of 10 blend shapes in <100ms load time
- Material subject records 100 frames of 20 parameters in <100ms load time
- Full round-trip (record → save → load → playback) fidelity preserved
- Morph values strictly validated 0-1 at schema layer
- Material parameter types matched at playback

---

## Next Phase

Phase 3: Live Recording (capture from Unreal Live Link in real-time)

