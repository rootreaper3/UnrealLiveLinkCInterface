# Take Editing Workflows (Phase 4)

Take editing allows you to modify, combine, and optimize motion capture takes without manual code. Use the CLI commands or Python API.

## CLI Usage

### Trim unwanted frames

Remove the first 10 and last 5 frames of a take:

```bash
ull-studio take-edit capture.json --trim 10 94 --output trimmed.json
```

### Split a take into two parts

Split at frame 500:

```bash
ull-studio take-edit long_take.json --split 500 --output split_take.json
```

Creates `split_take_left.json` (frames 0-499) and `split_take.json` (frames 500+).

### Merge two takes

Combine two separate takes:

```bash
ull-studio take-edit take1.json --merge take2.json --output merged.json
```

### Merge with blend

Merge with 10-frame smooth blend between them:

```bash
ull-studio take-edit take1.json --merge take2.json --blend 10 --output merged.json
```

### Extract specific subjects

Keep only animation actors, discard cameras:

```bash
ull-studio take-edit full_take.json --extract hero shotcam --output subjects_only.json
```

### Retime to different frame rate

Convert from 24fps to 30fps:

```bash
ull-studio take-edit capture.json --retime 30 --output retimed.json
```

Supported frame rates: 23.98, 24, 25, 29.97, 30, 47.95, 48, 50, 59.94, 60, 72, 96, 100, 120

### Validate a take

Check schema and range errors:

```bash
ull-studio validate capture.json
```

Verbose output with performance diagnostics:

```bash
ull-studio validate capture.json --verbose
```

### Optimize a take

Compress to reduce file size (requires .utk binary format for compression):

```bash
ull-studio optimize capture.json --compress --output optimized.utk
```

### Dry-run mode

Preview edits without writing:

```bash
ull-studio take-edit capture.json --trim 100 500 --dry-run --output dummy.json
```

## Python API

### Basic imports

```python
from ull_studio import Take, TakeEditor, TakeValidator

# Load a take
take = Take.load("sc010.json")
```

### Trim frames

```python
editor = TakeEditor(take)
trimmed = editor.trim(100, 500)  # Keep frames 100-500 (inclusive)
trimmed.save("sc010_trimmed.json")
```

### Extract subjects

```python
editor = TakeEditor(take)
hero_only = editor.extract(["hero"])
hero_only.save("sc010_hero.json")
```

### Blend takes

```python
other = Take.load("sc010_alternate.json")
blended = editor.blend(other, frames=15)  # 15-frame smooth blend
blended.save("sc010_blended.json")
```

### Retime to new frame rate

```python
retimed = editor.retime("30")
retimed.save("sc010_30fps.json")
```

### Validate before saving

```python
validator = TakeValidator(take)
errors = validator.validate_schema()

if errors:
    for error in errors:
        print(f"Validation error: {error}")
else:
    perf = validator.profile_performance()
    print(f"Take is valid: {perf['frame_count']} frames, {perf['memory_estimate_mb']:.1f}MB")
    take.save("sc010.utk", compress=True)
```

## Workflow Examples

### Production take assembly

Typical workflow for assembling final takes from live recording:

```python
from ull_studio import Take, TakeEditor, TakeValidator, TakeLiveRecorder

# 1. Record from live Unreal (optional - can also load from files)
recorder = TakeLiveRecorder(provider_name="Stage", take_name="sc010_hero")
recorder.start()
# ... record for 2 minutes ...
take1 = recorder.stop().take()

# 2. Validate raw take
validator = TakeValidator(take1)
if validator.validate_schema():
    print("Schema errors found!")
    exit(1)

# 3. Edit: trim dead frames
editor = TakeEditor(take1)
take1_trimmed = editor.trim(10, take1.frame_count - 10)

# 4. Extract only animation (remove camera, lights)
take1_hero = TakeEditor(take1_trimmed).extract(["hero"])

# 5. Load alternate takes
take2 = Take.load("sc010_hero_take2.json")
take2_trimmed = TakeEditor(take2).trim(5, take2.frame_count - 5)

# 6. Merge with smooth blend
merged = TakeEditor(take1_hero).merge(take2_trimmed, overlap_frames=15)

# 7. Validate final result
final_validator = TakeValidator(merged)
errors = final_validator.validate_schema()
if errors:
    print("Final take has errors!")
    exit(1)

# 8. Optimize and save
merged.save("sc010_hero_final.utk", compress=True)
print(f"Final take: {merged.frame_count} frames")
```

### Batch processing multiple takes

```python
from pathlib import Path
from ull_studio import Take, TakeEditor

# Trim all JSON takes in a directory
input_dir = Path("raw_takes")
output_dir = Path("trimmed_takes")
output_dir.mkdir(exist_ok=True)

for take_file in input_dir.glob("*.json"):
    take = Take.load(take_file)
    editor = TakeEditor(take)
    trimmed = editor.trim(5, take.frame_count - 5)
    trimmed.save(output_dir / f"{take.name}_trimmed.json")
    print(f"Trimmed {take_file.name}")
```

### Combining multiple shots into a sequence

```python
from ull_studio import Take, TakeEditor

# Load individual shots
shot1 = Take.load("shot1.json")
shot2 = Take.load("shot2.json")
shot3 = Take.load("shot3.json")

# Merge in sequence with blends
editor = TakeEditor(shot1)
merged = editor.merge(shot2, overlap_frames=5)
editor = TakeEditor(merged)
final = editor.merge(shot3, overlap_frames=5)

final.save("sequence_complete.json")
```

## Failure Modes and Recovery

### Out-of-range morph values

If validation finds morph values outside [0, 1], the blend operation may have caused it:

```python
validator = TakeValidator(blended)
errors = validator.validate_ranges()
if errors:
    # Clamp values and save again
    for subject in blended.subjects:
        if subject.role == "morph":
            for frame in subject.frames:
                if frame is not None:
                    frame["values"] = [max(0, min(1, v)) for v in frame["values"]]
    blended.save("fixed.json")
```

### Sparse encoding boundaries

Split and trim operations automatically clean up sparse (null) frames:

```python
editor = TakeEditor(take)
left, right = editor.split(100)  # Splits cleanly even at sparse boundaries
```

### Timecode continuity

Merge always preserves timecode from the first take:

```python
take1 = Take.load("start_at_00_00_00_00.json")
take2 = Take.load("start_at_00_00_05_00.json")

merged = TakeEditor(take1).merge(take2)
print(merged.start_timecode)  # Will be 00:00:00:00 from take1
```

## Performance Tips

- **Large takes (10,000+ frames):** Use `--dry-run` first to preview edits
- **Memory usage:** Profile with `ull-studio validate --verbose` before large merges
- **File size:** Use `ull-studio optimize --compress` to reduce disk usage by ~60%
- **Retime:** From lower to higher frame rate (e.g., 24→30) works best

## Limitations and Future Work

- Blend only supports linear interpolation (no easing curves yet)
- Material subject blending not yet implemented (stays static)
- Sparse encoding optimization not yet integrated with CLI
- No automatic frame rate conversion for audio (video only)
