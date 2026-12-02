# Unreal Live Link C Interface: Features User Manual

This manual covers the 6 new features with examples, CLI commands, and best practices.

---

## Part 1: Binary & Sparse Formats

### 1.1 Binary Format Basics

**What:** `.utk` files are compact, binary-encoded takes that load faster and use less disk.

**When to use:**
- Production pipelines (need fast load times)
- Large takes (100k+ frames)
- Real-time playback on slower drives
- Network streaming (bandwidth-sensitive)

**When to stick with JSON:**
- Development/debugging (human-readable)
- Hand-editing takes
- Version control (diffs)

### 1.2 Convert to Binary

```bash
# Single take
ull-studio convert-to-binary sc010_tk01.json

# Output: sc010_tk01.utk
# File size ~10x smaller, loads 10x faster

# With compression (optional, slower but smaller)
ull-studio convert-to-binary sc010_tk01.json --compress

# Keep original JSON
ull-studio convert-to-binary sc010_tk01.json -o archive/sc010_tk01.utk
```

### 1.3 Sparse Format: Store Only Changes

**What:** Sparse format only stores frames where data actually changes. Unreal Live Link doesn't care about intermediate frames where nothing happens.

**Example scenario:**
- 300-frame take
- Hero character animates frames 1-100
- Light turns on at frame 150, stays on until 300
- Camera static entire take

**Sparse result:**
- Hero: frames 1-100 (100 frames)
- Light: frames 150, 300 (boundary frames)
- Camera: frame 1 only (static)
- **Total: ~105 stored frames instead of 900** ✓

### 1.4 Compress for Sparse Takes

```bash
# Encode sparse (omit static frames)
ull-studio compact sc010_tk01.json -o sc010_tk01-sparse.json

# Convert sparse JSON to sparse binary with compression
ull-studio convert-to-binary sc010_tk01-sparse.json --compress -o sc010_tk01-sparse.utk

# Check compression results
ull-studio info sc010_tk01-sparse.utk
# Output:
#   Format: binary (sparse)
#   Compression: zlib
#   Original size: ~50MB
#   Compressed size: ~1.2MB (98% reduction!)
```

### 1.5 Auto-Detection on Load

The system automatically detects format:

```python
from ull_studio import Take

# Works with any format; auto-detected
take = Take.load("sc010_tk01.json")      # JSON, non-sparse
take = Take.load("sc010_tk01.utk")       # Binary, non-sparse
take = Take.load("sc010_tk01-sparse.utk") # Binary, sparse

# All play identically
TakePlayer(take, pyUnrealLiveLink).play()
```

### 1.6 Format Comparison

| Property | JSON | Binary | Binary+Sparse | Binary+Sparse+Compress |
|----------|------|--------|---------------|------------------------|
| File size (300 frames, 10 subjects) | ~50MB | ~5MB | ~2MB | ~1.2MB |
| Load time | 2s | 0.2s | 0.15s | 0.5s |
| Human-readable | ✓ | ✗ | ✗ | ✗ |
| Seeks to frame N | ✗ | ✓ | ✓ | ✓ |
| Edit-friendly | ✓ | ✗ | ✗ | ✗ |
| Use case | Dev | Production | Production | Archive |

---

## Part 2: Morphs & Materials

### 2.1 Facial Animation with Morphs

**What:** Morph targets (blend shapes) drive facial and character deformations.

**Use case:** Capture facial animation from a face tracker or mocap solver.

```python
from ull_studio import TakeRecorder
import pyUnrealLiveLink

# Start recording facial morphs
rec = TakeRecorder(
    "face_capture",
    frame_rate="30",
    start_timecode="01:00:00:00"
)

# Define morph targets (blend shape names from character)
rec.add_subject(
    "hero_face",
    "morph",
    morphs=[
        "eyeBlink_L", "eyeBlink_R",
        "mouthOpen", "mouthSmile", "mouthFrown",
        "browUp_L", "browUp_R",
        "cheekSquint_L", "cheekSquint_R"
    ]
)

# Capture frame-by-frame (e.g., from face tracker)
for frame in face_tracker_stream():
    rec.capture({
        "hero_face": {
            "values": [
                frame.left_blink, frame.right_blink,
                frame.mouth_open, frame.smile, frame.frown,
                frame.left_brow, frame.right_brow,
                frame.left_cheek, frame.right_cheek
            ]
        }
    })

rec.take().save("hero_face.utk", sparse=True, compress=True)
```

### 2.2 Playback Morphs in Unreal

In Unreal Blueprint or Animation Blueprint:

```
Live Link Pose Handler
├─ Subject: "hero_face"
└─ MorphTargets:
    ├─ eyeBlink_L
    ├─ eyeBlink_R
    └─ ... (auto-populated from take)
```

Unreal automatically applies morph weights 0-1 to character's blend shapes.

### 2.3 Material Properties: Procedural PBR

**What:** Drive material parameters in real-time (roughness, metallic, emissions, texture swaps).

**Use case:** Virtual production where environments respond to scene state.

```python
# Record material changes over time
rec = TakeRecorder("vp_materials", frame_rate="24")

rec.add_subject(
    "hero_material",
    "material",
    parameters=[
        {"name": "roughness", "type": "scalar"},
        {"name": "metallic", "type": "scalar"},
        {"name": "emissiveIntensity", "type": "scalar"},
        {"name": "baseColor", "type": "vector"},
        {"name": "emissiveTexture", "type": "texture"}
    ]
)

# Frame 0: clean, shiny hero
rec.capture({
    "hero_material": {
        "scalars": [0.1, 0.8, 0.0],  # rough, metallic, emissive
        "vectors": [[0.9, 0.85, 0.7, 1.0]],  # gold base color
        "textures": ["Hero_Emissive_Off"]
    }
})

# Frame 100: hero gets wet (increase roughness, reduce metallic)
rec.capture({
    "hero_material": {
        "scalars": [0.6, 0.3, 0.0],
        "vectors": [[0.9, 0.85, 0.7, 1.0]],
        "textures": ["Hero_Emissive_Off"]
    }
})

# Frame 200: hero glows (enable emissive texture)
rec.capture({
    "hero_material": {
        "scalars": [0.1, 0.8, 1.0],
        "vectors": [[0.9, 0.85, 0.7, 1.0]],
        "textures": ["Hero_Emissive_On"]
    }
})

rec.take().save("hero_materials.utk")
```

### 2.4 Material Parameter Limits

- **Scalars:** Floats (any value; Unreal clamps to 0-1 by default)
- **Vectors:** RGBA (4 floats: r, g, b, a or x, y, z, w)
- **Textures:** String names; must exist in Unreal project

### 2.5 Combining Morphs + Materials

```python
# Single take with both facial animation AND material changes
rec = TakeRecorder("vp_complete")

# Facial morphs
rec.add_subject("hero_face", "morph", morphs=["eyeBlink_L", ...])

# Body material
rec.add_subject("hero_body", "material", parameters=[...])

# Standard animation
rec.add_subject("hero_body", "animation", bones=[...], properties=["custom_prop"])

# All capture together
for frame in mocap_solver():
    rec.capture({
        "hero_face": {"values": [...]},
        "hero_body": {
            "transforms": [{"t": [...], "r": [...]}],
            "values": [prop_val]  # animation properties
        },
        "hero_body_mat": {
            "scalars": [roughness, metallic],
            "vectors": [[r, g, b, a]],
            "textures": ["Tex_Name"]
        }
    })
```

**Note:** Use separate subjects for the same character's different roles (animation, morph, material). Unreal treats them as independent providers.

---

## Part 3: Live Recording

### 3.1 Record from Unreal Live Link

**What:** Point a recorder at Unreal's Live Link network and capture whatever's being streamed in real-time.

**Use case:** Capture a performance from MobuLiveLink + other tools without manual `.capture()` calls.

```python
import pyUnrealLiveLink
from ull_studio import TakeLiveRecorder

# Connect to Unreal
pyUnrealLiveLink.load()
pyUnrealLiveLink.start_live_link()

# Option 1: Record all subjects from a provider
rec = TakeLiveRecorder(
    provider_name="Mobu_Stage",  # from MobuLiveLink
    take_name="sc010_tk01",
    frame_rate="23.98",
    start_timecode="01:00:00:00",
    metadata={"scene": "sc010", "director": "Alice"}
)

print("Recording... Press Ctrl+C to stop")
rec.start()
try:
    # Let it run; it captures frames automatically
    import time
    while True:
        time.sleep(0.1)
except KeyboardInterrupt:
    pass
rec.stop()

# Save as sparse binary (smallest file)
take = rec.take()
take.save("sc010_tk01.utk", sparse=True, compress=True)
print(f"Saved: 1200 frames, 23.98fps, {Path('sc010_tk01.utk').stat().st_size / 1024 / 1024:.1f}MB")
```

### 3.2 Selective Recording

```python
# Only record specific subjects (save bandwidth, memory)
rec = TakeLiveRecorder(
    subjects=["hero_char", "shot_cam"],  # ignore other subjects
    take_name="sc010_tk01",
    frame_rate="23.98",
    start_timecode="01:00:00:00"
)

rec.start()
# ... run for desired duration ...
rec.stop()
rec.take().save("sc010_tk01.utk", sparse=True, compress=True)
```

### 3.3 Real-Time Optimization

For long takes, optimize memory and I/O:

```python
rec = TakeLiveRecorder(
    subjects=["hero_char", "shot_cam"],
    take_name="sc010_hero_long",
    
    # Only cache last 1000 frames in memory
    # (stream older frames to disk)
    cache_frames=1000,
    
    # Write sparse (omit static frames)
    sparse=True,
    
    # Compress with zlib
    compress=True,
    
    # Ring buffer size (larger = more RAM, fewer disk seeks)
    buffer_size_mb=512
)

rec.start()
# ... can run for hours without memory issues ...
rec.stop()

# Resulting file is small and ready to play
rec.take().save("sc010_hero_long.utk")
```

### 3.4 Multi-Streamer Recording

Unreal can receive from multiple providers simultaneously (e.g., MobuLiveLink + face tracker + VR cameras). Record them together:

```python
rec = TakeLiveRecorder(
    take_name="sc010_all_sources",
    frame_rate="23.98",
    start_timecode="01:00:00:00"
)

# Records all subjects from all providers
rec.start()
time.sleep(300)  # 5 minutes at 23.98fps
rec.stop()

# Take will have subjects from all providers/tools
rec.take().save("sc010_all_sources.utk", sparse=True, compress=True)
```

---

## Part 4: Take Editing

### 4.1 Trim Take

**What:** Keep only a range of frames.

```bash
# Extract frames 100-500 (401 frames total)
ull-studio trim sc010_tk01.utk --frame-start 100 --frame-end 500 -o sc010_tk01_trimmed.utk

# Timecode adjusts automatically:
# Input: starts at 01:00:00:00, frame 100 is 01:00:04:04
# Output: starts at 01:00:04:04, 401 frames
```

**Use case:** Remove pre-roll/post-roll from recordings, extract the best take from a longer capture.

### 4.2 Merge Takes

**What:** Concatenate multiple takes into one.

```bash
# Combine 3 takes sequentially
ull-studio merge sc010_tk01.utk sc010_tk02.utk sc010_tk03.utk -o sc010_full.utk

# Timecode advances:
# sc010_tk01: frames 1-240 (10 seconds at 24fps)
# sc010_tk02: appended, frames 241-480
# sc010_tk03: appended, frames 481-720
```

**Use case:** Director wants best take from each shot; assemble into one timeline.

```bash
# Merge with timecode continuity (scenes at different start times)
ull-studio merge --start-timecode 01:00:00:00 sc010_tk01.utk sc010_tk02.utk -o sc010_full.utk
```

### 4.3 Split Takes

**What:** Break one take into multiple at frame boundaries.

```bash
# Split at frames 100 and 200
ull-studio split sc010_full.utk --splits 100,200 -o sc010_part_{n}.utk

# Outputs:
# sc010_part_1.utk (frames 1-100)
# sc010_part_2.utk (frames 101-200)
# sc010_part_3.utk (frames 201-end)
```

**Use case:** Break long recording into manageable pieces for editing or archival.

### 4.4 Extract Subjects

**What:** Keep only specific subjects, discard others.

```bash
# Extract hero and camera, discard props/lights
ull-studio extract sc010_full.utk --subjects hero_char,shot_cam -o sc010_filtered.utk

# Useful for:
# - Sending cleaner data downstream
# - Reducing file size (remove unnecessary subjects)
# - Isolating specific parts of performance
```

### 4.5 Blend Between Takes

**What:** Smoothly transition between two takes (crossfade).

```bash
# Start blending at frame 200 of first take, 24-frame transition
ull-studio blend sc010_tk01.utk sc010_tk02.utk \
    --blend-start 200 --blend-duration 24 \
    -o sc010_blended.utk

# Result:
# Frames 1-200: sc010_tk01 (unchanged)
# Frames 201-224: Interpolate between both takes
# Frames 225+: sc010_tk02 (from frame 25 onwards)
```

**How it works:**
- For animation subjects: spherical interpolation (SLERP) of transforms
- For properties: linear interpolation
- For cameras: interpolate focal length, position, rotation
- For lights: interpolate intensity, color
- For morphs/materials: linear interpolation of all values

**Use case:** Smooth out performance glitches, transition between multiple camera angles, combine best moments.

### 4.6 Retime (Change Frame Rate)

**What:** Convert take from one frame rate to another.

```bash
# Convert from 24fps to 23.98fps (drop-frame)
ull-studio retime sc010_tk01.utk --from-rate 24 --to-rate 23.98 -o sc010_retime.utk

# 240 frames @ 24fps = 10 seconds
# 239.6 frames @ 23.98fps = 10 seconds (same duration, different frame count)
```

**Resampling strategy:** Interpolate missing frames (don't just drop/repeat).

**Use case:** Match frame rates between different capture sources.

---

## Part 5: Validation & Debugging

### 5.1 Info Command

```bash
ull-studio info sc010_tk01.utk

# Output:
# Take: sc010_tk01
# Format: binary
# Sparse: yes
# Compression: zlib
# Version: 1
# Frame rate: 23.98
# Start timecode: 01:00:00:00
# Duration: 1200 frames (50.04 seconds)
# Metadata: scene=sc010, take=1
#
# Subjects:
#   hero_char (animation):
#     - Bones: 65
#     - Properties: ['jaw_open', 'eye_blink_L']
#     - Frames with data: 1200/1200 (100%)
#     - Transform range: pos ±250 cm, scale 0.9-1.1
#
#   shot_cam (camera):
#     - Static: focal_length=35mm, aperture=2.8
#     - Frames: 1200/1200
#     - Focal length: 35.0 (constant)
#
#   key_light (light):
#     - Frames with data: 50/1200 (sparse)
#     - Intensity: 0.0-1.0
```

### 5.2 Validate Command

```bash
ull-studio validate sc010_tk01.utk

# Output (if valid):
# ✓ Format integrity OK
# ✓ All subjects consistent
# ✓ No NaN/Inf values
# ✓ Timecode: continuous, no skips
# ✓ Morph values: 0.0-1.0 (OK)
# ✓ Material scalars: within range (OK)
# Valid

# Output (if errors):
# ✗ Subject 'hero_char' frame 150: NaN in transform
# ✗ Morph values exceed 1.0 at frame 230
# ✗ Timecode discontinuity at frame 500
# 3 errors found
```

### 5.3 Diff Command

```bash
ull-studio diff sc010_tk01.utk sc010_tk01_edited.utk

# Output:
# Changed subjects: hero_char (frames differ), shot_cam (unchanged)
#
# hero_char (animation):
#   Frame 50-100: transform changes within normal range
#   Frame 150: joint 'left_knee' missing (was at frame 149)
#
# Metadata:
#   - take: "sc010_tk01" → "sc010_tk01_v2"
#   - timestamp: added
#
# Summary: 1 subject changed, ~200 frames affected, metadata updated
```

### 5.4 Export to JSON (Debugging)

```bash
# Convert binary/sparse to human-readable JSON
ull-studio export-json sc010_tk01.utk -o sc010_tk01_debug.json

# Open in editor to inspect structure:
{
  "format": "ull-take",
  "version": 1,
  "name": "sc010_tk01",
  "frame_rate": "23.98",
  "subjects": [
    {
      "name": "hero_char",
      "role": "animation",
      "bones": [...],
      "frames": [
        {"transforms": [...]},
        {"transforms": [...]}
      ]
    }
  ]
}
```

---

## Part 6: CLI Reference

### Complete Command List

```bash
ull-studio --help

# Recording & capture
ull-studio record <provider> <name>              # Live recording
ull-studio convert-skeleton <export> <take.json> # Import external skeletons

# Format conversion
ull-studio convert-to-binary <take.json> [--compress]  # → .utk
ull-studio export-json <take.utk> -o <out.json>        # → .json
ull-studio compact <take.json> -o <out.json>           # Sparse encoding

# Inspection
ull-studio info <take>                   # Metadata and subject info
ull-studio validate <take>               # Integrity check
ull-studio diff <take1> <take2>          # Compare takes

# Editing
ull-studio trim <take> --frame-start N --frame-end M -o <out>
ull-studio merge <take1> <take2> ... -o <out>
ull-studio split <take> --splits N,M,... -o <out_{n}>
ull-studio extract <take> --subjects name1,name2 -o <out>
ull-studio blend <take1> <take2> --blend-start N --blend-duration M -o <out>
ull-studio retime <take> --from-rate X --to-rate Y -o <out>

# Playback
ull-studio play <take.json|take.utk> [--library <path>] [--loop]
ull-studio play <take> --provider "Name" --static-endpoint 192.168.1.20:6666
```

---

## Part 7: Workflow Examples

### Example 1: Production Capture & Archive

```bash
# 1. Record from live MobuLiveLink
ull-studio record "Mobu_Stage" "sc010_tk01" --duration 60

# 2. Optimize for archive
ull-studio compact sc010_tk01.utk -o sc010_tk01_archive.utk --compress

# 3. Verify integrity
ull-studio validate sc010_tk01_archive.utk

# 4. Store archive
cp sc010_tk01_archive.utk /archive/shots/sc010/
```

### Example 2: Merge Best Takes

```bash
# 1. Record multiple takes
ull-studio record "Mobu_Stage" "sc010_tk01"
ull-studio record "Mobu_Stage" "sc010_tk02"
ull-studio record "Mobu_Stage" "sc010_tk03"

# 2. Director picks best moments (frames 50-150 from tk01, 200-400 from tk02)
ull-studio trim sc010_tk01.utk --frame-start 50 --frame-end 150 -o sc010_best1.utk
ull-studio trim sc010_tk02.utk --frame-start 200 --frame-end 400 -o sc010_best2.utk

# 3. Merge with smooth blend
ull-studio blend sc010_best1.utk sc010_best2.utk --blend-duration 24 -o sc010_final.utk

# 4. Convert to binary for playback
ull-studio convert-to-binary sc010_final.utk -o sc010_final_playback.utk

# 5. Stream to stage machines
ull-studio play sc010_final_playback.utk --provider "Stage_A" \
    --static-endpoint 192.168.1.20:6666 \
    --static-endpoint 192.168.1.21:6666
```

### Example 3: Facial Animation + Material Changes

```python
from ull_studio import TakeRecorder
import pyUnrealLiveLink
from pathlib import Path

# Start Unreal connection
pyUnrealLiveLink.load()
pyUnrealLiveLink.start_live_link()

# Set up recording
rec = TakeRecorder(
    "hero_vp_complete",
    frame_rate="30",
    start_timecode="01:00:00:00",
    metadata={"scene": "vp_hero_monologue"}
)

# Define face animation
rec.add_subject(
    "hero_face",
    "morph",
    morphs=["eyeBlink_L", "eyeBlink_R", "mouthOpen", "mouthSmile", "browUp"]
)

# Define material response
rec.add_subject(
    "hero_body",
    "material",
    parameters=[
        {"name": "emissiveIntensity", "type": "scalar"},
        {"name": "emissiveTexture", "type": "texture"}
    ]
)

# Standard skeletal animation
rec.add_subject(
    "hero_skeleton",
    "animation",
    bones=[{"name": "root", "parent": -1}, {"name": "spine", "parent": 0}, ...],
    properties=["sweat_level"]
)

# Capture synchronized data
for frame_num in range(900):  # 30 seconds @ 30fps
    face_data = get_face_tracker_frame()
    anim_data = get_mocap_frame()
    material_state = get_material_controller_state()
    
    rec.capture({
        "hero_face": {
            "values": [
                face_data.blink_l, face_data.blink_r,
                face_data.mouth_open, face_data.smile,
                face_data.brow
            ]
        },
        "hero_body": {
            "scalars": [material_state.glow_intensity],
            "vectors": [],
            "textures": [material_state.texture_name]
        },
        "hero_skeleton": {
            "transforms": anim_data.transforms,
            "values": [material_state.sweat]
        }
    })

# Save and optimize
take = rec.take()
take.save("hero_vp_complete.utk", sparse=True, compress=True)

# Archive & verify
ull-studio validate hero_vp_complete.utk
ull-studio info hero_vp_complete.utk
```

---

## Part 8: Troubleshooting

### "File is too large; playback lags"

```bash
# 1. Convert to binary with compression
ull-studio convert-to-binary large_take.json --compress -o large_take.utk

# 2. Extract only needed subjects
ull-studio extract large_take.utk --subjects hero_char,camera -o small_take.utk

# 3. Trim unused frames
ull-studio trim small_take.utk --frame-start 100 --frame-end 500 -o trimmed.utk

# 4. Check result
ull-studio info trimmed.utk
```

### "Morphs not applying in Unreal"

- Verify subject role is `"morph"` (not `"animation"`)
- Check morph names match character's blend shapes exactly
- Ensure morph values are 0.0-1.0
- In Unreal, map Live Link subject to character's morph targets

### "Live recording memory explodes"

```python
# Reduce cached frames, enable sparse + compression
rec = TakeLiveRecorder(
    subjects=["hero_char"],  # only needed subjects
    cache_frames=500,         # keep last 500 frames in memory
    sparse=True,
    compress=True
)
```

### "Blend transition jerks"

- Check timecode continuity between takes
- Ensure both takes have same frame rate
- Increase blend duration (use 24+ frames for smooth transition)
- Verify subject presence at blend point in both takes

---

## Conclusion

This manual covers all 6 features with practical examples. Start with **binary format** for immediate performance gains, then layer in **live recording** and **editing** as workflows demand.

For questions or issues, consult the CLI help:

```bash
ull-studio --help
ull-studio <command> --help
```

