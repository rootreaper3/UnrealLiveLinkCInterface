# Phase 2: Morphs & Materials

Extended animation capture to include facial blend shapes and material parameters.

## Overview

**Morphs (Blend Shapes):** Record facial animation via blend shape weights. Each morph subject holds a list of property names and per-frame values in [0, 1].

**Materials:** Capture material parameter changes (BaseColor, Metallic, Roughness, etc.) as scalar or color values per frame.

## Usage

### Recording Morphs

```python
from ull_studio import TakeRecorder

rec = TakeRecorder("facial_animation")
rec.add_subject_morph("face", ["jawOpen", "eyeBlink", "mouthSmile"])

for frame in range(100):
    rec.capture({
        "face": {"values": [0.5, 0.0, 0.3]}  # jawOpen=0.5, eyeBlink=0, mouthSmile=0.3
    })

take = rec.take()
take.save("facial.utk", compress=True)
```

### Recording Materials

```python
rec = TakeRecorder("material_animation")
rec.add_subject_material("armor", ["BaseColor", "Metallic"])

rec.capture({
    "armor": {"values": [[[255, 200, 180, 255], 0.8]]}  # Color + metallic value
})

take = rec.take()
take.save("materials.utk")
```

## Schema

### Morph Subject
- Role: `"morph"`
- Properties: List of blend shape names
- Per-frame data: `{"values": [float, ...]}` where each float ∈ [0, 1]
- Validation: Morph values must be in range [0, 1]

### Material Subject
- Role: `"material"`
- Properties: List of parameter names (e.g., ["BaseColor", "Metallic"])
- Per-frame data: `{"values": [scalar|color, ...]}` where colors are [R,G,B,A]

## Binary Format

Both morph and material subjects are fully serialized in binary format (.utk):
- Subject metadata (name, role, properties) stored in metadata JSON
- Per-frame data compressed with zlib if requested
- Full roundtrip preservation: load/save → load produces identical take

## Backward Compatibility

- Existing JSON takes (animation, camera, light, transform) load unchanged
- Binary format auto-detects and handles both Phase 1 and Phase 2 subjects
- Python API maintains full backward compatibility with existing code

## Constraints

- Morph values: [0, 1] inclusive (enforced by validation)
- Material parameters: floats or color arrays [0, 255]
- Full sparse encoding support: null frames for unchanged subjects
- Compression support: optional per-take

## Testing

- 21 tests for Take, TakeRecorder, and binary serialization
- 7 tests for binary format detection and compression
- 3 end-to-end integration tests covering all workflows
- 47 total tests pass with no regressions

