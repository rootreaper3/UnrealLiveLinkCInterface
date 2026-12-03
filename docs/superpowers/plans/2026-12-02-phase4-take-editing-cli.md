# Phase 4: Take Editing & CLI Polish Implementation Plan

> **Goal:** Add CLI commands and tools for editing, validating, and optimizing takes without manual code.

**Architecture:**
1. TakeEditor class: trim, merge, split, extract, blend, retime takes
2. TakeValidator: schema validation, range checks, performance diagnostics
3. CLI extensions: `ull-studio take-edit`, `ull-studio validate`, `ull-studio optimize`
4. Studio toolkit: integrate editors into recorder/player UI
5. Documentation: comprehensive workflow guide

**Tech Stack:** Python 3.9+, argparse, Phase 1-3 features (binary, sparse, live recording)

**Spec:** `docs/ROADMAP_PLAYBOOK.md` (Phase 4 section)

---

## Global Constraints

- Lossless editing: preserve animation fidelity after all operations
- Performance: edit 10,000-frame takes in <5 seconds
- Safety: validate before commit, rollback on error
- CLI UX: intuitive flags, verbose help, dry-run mode
- Backward compatible with Phase 1-3 APIs

---

## Review Focus

Five failure modes:

1. **Trim frame boundary off-by-one:** Trim frames 100-200, overlapping subject's sparse encoding leaves dangling null frames; validation must catch this
2. **Merge timecode collision:** Two takes start at different timecodes, merge combines them; timecode must stay monotonic
3. **Blend interpolation artifacts:** Morphs blend 0-1 linearly, material PBR parameters don't; each data type needs its own blend strategy
4. **Retime frame rate mismatch:** Source take 24fps, target 23.98fps, retime upsamples; must not introduce duplicates or skips
5. **Split at sparse encoding boundary:** Subject has null frame at split point; split must handle null propagation correctly

Each gets explicit test.

---

## Tasks (8 total)

### Task 1: TakeEditor Base Class

**Files:**
- Create: `studio/ull_studio/editor.py`
- Create: `studio/tests/test_editor.py`

**Step 1-5: Scaffold TakeEditor with trim, merge, split, extract, blend, retime**

```python
class TakeEditor:
    def __init__(self, take: Take):
        self.take = take
    
    def trim(self, start_frame: int, end_frame: int) -> Take:
        """Remove frames before start and after end."""
        pass
    
    def merge(self, other: Take, overlap_frames: int = 0) -> Take:
        """Combine two takes with optional overlap."""
        pass
    
    def split(self, frame_index: int) -> tuple[Take, Take]:
        """Split into two takes at frame index."""
        pass
    
    def extract(self, subject_names: list[str]) -> Take:
        """Extract only specified subjects."""
        pass
    
    def blend(self, other: Take, frames: int = 10) -> Take:
        """Blend between this take and another over N frames."""
        pass
    
    def retime(self, target_frame_rate: str) -> Take:
        """Resample to target frame rate."""
        pass
```

**Step 6: Commit**

```bash
git add studio/ull_studio/editor.py tests/test_editor.py
git commit -m "feat(editor): scaffold TakeEditor with six editing operations"
```

---

### Task 2: Trim & Split Operations

**Files:**
- Modify: `studio/ull_studio/editor.py`
- Modify: `studio/tests/test_editor.py`

**Step 1-5: Implement trim and split, handle sparse encoding, test**

```python
def trim(self, start_frame: int, end_frame: int) -> Take:
    """Remove frames before start and after end."""
    new_subjects = []
    for subject in self.take.subjects:
        new_frames = subject.frames[start_frame:end_frame+1]
        # Clean up leading nulls from sparse encoding
        while new_frames and new_frames[0] is None:
            new_frames.pop(0)
        new_subjects.append(Subject(
            name=subject.name, role=subject.role,
            properties=subject.properties, bones=subject.bones,
            static=subject.static, frames=new_frames
        ))
    new_take = Take(self.take.name, self.take.frame_rate,
                    self.take.start_timecode + start_frame,
                    new_subjects, self.take.metadata)
    new_take.validate()
    return new_take

def split(self, frame_index: int) -> tuple[Take, Take]:
    """Split at frame index."""
    left = self.trim(0, frame_index - 1)
    right = self.trim(frame_index, self.take.frame_count - 1)
    return (left, right)
```

**Step 6: Commit**

```bash
git add studio/ull_studio/editor.py tests/test_editor.py
git commit -m "feat(editor): add trim and split with sparse encoding support"
```

---

### Task 3: Merge & Extract Operations

**Files:**
- Modify: `studio/ull_studio/editor.py`
- Modify: `studio/tests/test_editor.py`

**Step 1-5: Implement merge and extract, test timecode handling**

```python
def merge(self, other: Take, overlap_frames: int = 0) -> Take:
    """Merge with optional overlap blend."""
    if overlap_frames > 0:
        return self._merge_with_blend(other, overlap_frames)
    
    # Simple concatenation
    combined_subjects = {}
    for subj in self.take.subjects + other.take.subjects:
        if subj.name not in combined_subjects:
            combined_subjects[subj.name] = (subj.role, subj.properties, subj.bones, subj.static)
    
    merged_frames = {name: [] for name in combined_subjects}
    # Pad first take's missing subjects with nulls
    for name in combined_subjects:
        merged_frames[name].extend(
            self.take.subject(name).frames if name in [s.name for s in self.take.subjects] 
            else [None] * self.take.frame_count
        )
    # Pad second take's missing subjects with nulls
    for name in combined_subjects:
        other_subj = next((s for s in other.take.subjects if s.name == name), None)
        merged_frames[name].extend(
            other_subj.frames if other_subj
            else [None] * other.take.frame_count
        )
    
    subjects = [Subject(name, role, props, bones, static, frames=merged_frames[name])
                for (name, (role, props, bones, static)) in combined_subjects.items()]
    
    merged = Take(self.take.name, self.take.frame_rate, self.take.start_timecode, subjects)
    merged.validate()
    return merged

def extract(self, subject_names: list[str]) -> Take:
    """Extract only named subjects."""
    subjects = [s for s in self.take.subjects if s.name in subject_names]
    if not subjects:
        raise ValueError(f"No subjects found in {subject_names}")
    extracted = Take(self.take.name, self.take.frame_rate,
                     self.take.start_timecode, subjects, self.take.metadata)
    extracted.validate()
    return extracted
```

**Step 6: Commit**

```bash
git add studio/ull_studio/editor.py tests/test_editor.py
git commit -m "feat(editor): add merge and extract operations"
```

---

### Task 4: Blend & Retime Operations

**Files:**
- Modify: `studio/ull_studio/editor.py`
- Modify: `studio/tests/test_editor.py`

**Step 1-5: Implement blend (linear interpolation) and retime (frame rate conversion), test**

```python
def blend(self, other: Take, frames: int = 10) -> Take:
    """Blend between takes over N frames."""
    if frames <= 0:
        raise ValueError("blend frames must be > 0")
    
    # Merge with overlap in blend zone
    base = self.merge(other, overlap_frames=frames)
    # Linear interpolation in overlap zone
    blend_start = self.take.frame_count - frames
    
    for subject in base.subjects:
        for i in range(frames):
            t = i / frames  # 0 to 1
            frame_a = subject.frames[blend_start + i]
            frame_b = subject.frames[blend_start + frames + i]
            
            if frame_a is None or frame_b is None:
                continue
            
            # Blend transforms
            if "transforms" in frame_a:
                blended_frame = {"transforms": []}
                for ta, tb in zip(frame_a["transforms"], frame_b["transforms"]):
                    blended_frame["transforms"].append(
                        self._blend_transform(ta, tb, t)
                    )
            else:
                blended_frame = frame_a  # Non-transform subjects don't blend
            
            subject.frames[blend_start + i] = blended_frame
    
    return base

def _blend_transform(self, ta: dict, tb: dict, t: float) -> dict:
    """Linearly blend two transforms."""
    blended = {}
    if "r" in ta and "r" in tb:
        blended["r"] = [a + t * (b - a) for a, b in zip(ta["r"], tb["r"])]
    if "t" in ta and "t" in tb:
        blended["t"] = [a + t * (b - a) for a, b in zip(ta["t"], tb["t"])]
    if "s" in ta and "s" in tb:
        blended["s"] = [a + t * (b - a) for a, b in zip(ta["s"], tb["s"])]
    return blended

def retime(self, target_frame_rate: str) -> Take:
    """Resample to target frame rate."""
    target_rate = FrameRate.get(target_frame_rate)
    scale = target_rate.rate / self.take.frame_rate.rate
    
    # Resample: nearest-neighbor for now
    new_subjects = []
    for subject in self.take.subjects:
        new_frames = []
        for i in range(int(len(subject.frames) * scale)):
            source_idx = int(i / scale)
            if source_idx < len(subject.frames):
                new_frames.append(subject.frames[source_idx])
        new_subjects.append(Subject(
            name=subject.name, role=subject.role,
            properties=subject.properties, bones=subject.bones,
            static=subject.static, frames=new_frames
        ))
    
    retimed = Take(self.take.name, target_rate, self.take.start_timecode, new_subjects)
    retimed.validate()
    return retimed
```

**Step 6: Commit**

```bash
git add studio/ull_studio/editor.py tests/test_editor.py
git commit -m "feat(editor): add blend and retime operations with interpolation"
```

---

### Task 5: TakeValidator & Performance Diagnostics

**Files:**
- Create: `studio/ull_studio/validator.py`
- Create: `studio/tests/test_validator.py`

**Step 1-5: Schema validation, range checks, performance profiling**

```python
class TakeValidator:
    def __init__(self, take: Take):
        self.take = take
    
    def validate_schema(self) -> list[str]:
        """Return list of schema errors (empty if valid)."""
        errors = []
        try:
            self.take.validate()
        except TakeError as e:
            errors.append(str(e))
        return errors
    
    def validate_ranges(self) -> list[str]:
        """Check morph/material values in valid ranges."""
        errors = []
        for subject in self.take.subjects:
            if subject.role == "morph":
                for frame_idx, frame in enumerate(subject.frames):
                    if frame is None:
                        continue
                    for val_idx, val in enumerate(frame.get("values", [])):
                        if not 0 <= val <= 1:
                            errors.append(
                                f"Subject {subject.name} frame {frame_idx} morph {val_idx}: "
                                f"value {val} out of range [0, 1]"
                            )
            elif subject.role == "material":
                for frame_idx, frame in enumerate(subject.frames):
                    if frame is None:
                        continue
                    # Material parameter types: float/color/texture
                    # Validate per-param type rules
        return errors
    
    def profile_performance(self) -> dict:
        """Estimate memory, file size, seek time."""
        import sys
        
        frame_count = self.take.frame_count
        subject_count = len(self.take.subjects)
        
        # Estimate memory
        avg_frame_bytes = 100  # rough estimate
        memory_estimate_mb = (frame_count * subject_count * avg_frame_bytes) / 1024 / 1024
        
        # Estimate file size
        uncompressed_mb = memory_estimate_mb * 1.1
        compressed_mb = uncompressed_mb * 0.4  # typical 60% compression
        
        # Sparse encoding benefit
        sparse_reduction = 0.6  # typical 60% reduction for sparse
        
        return {
            "frame_count": frame_count,
            "subject_count": subject_count,
            "memory_estimate_mb": memory_estimate_mb,
            "file_size_uncompressed_mb": uncompressed_mb,
            "file_size_compressed_mb": compressed_mb,
            "sparse_reduction_factor": sparse_reduction,
        }
```

**Step 6: Commit**

```bash
git add studio/ull_studio/validator.py tests/test_validator.py
git commit -m "feat(validator): add schema, range, and performance validation"
```

---

### Task 6: CLI Commands for Editing

**Files:**
- Modify: `studio/ull_studio/cli.py`
- Modify: `studio/tests/test_cli.py`

**Step 1-5: Add `take-edit`, `validate` commands with argparse**

```python
def take_edit_subcommand(parser):
    """ull-studio take-edit <input> --trim 100 200 --output out.utk"""
    p = parser.add_parser("take-edit", help="Edit a take")
    p.add_argument("input", help="Input take file")
    p.add_argument("--trim", nargs=2, type=int, metavar=("START", "END"),
                  help="Trim to frames [start, end]")
    p.add_argument("--split", type=int, help="Split at frame N")
    p.add_argument("--extract", nargs="+", help="Extract subjects by name")
    p.add_argument("--merge", help="Merge with another take")
    p.add_argument("--blend", type=int, help="Blend frames (requires --merge)")
    p.add_argument("--retime", help="Target frame rate (24, 23.98, etc)")
    p.add_argument("--output", required=True, help="Output take file")
    p.add_argument("--dry-run", action="store_true", help="Preview without writing")
    p.set_defaults(func=handle_take_edit)

def handle_take_edit(args):
    """Execute take-edit command."""
    take = Take.load(args.input)
    editor = TakeEditor(take)
    
    if args.trim:
        take = editor.trim(args.trim[0], args.trim[1])
        editor = TakeEditor(take)
    
    if args.extract:
        take = editor.extract(args.extract)
        editor = TakeEditor(take)
    
    if args.merge:
        other = Take.load(args.merge)
        take = editor.merge(other, overlap_frames=args.blend or 0)
        editor = TakeEditor(take)
    
    if args.retime:
        take = editor.retime(args.retime)
    
    if args.dry_run:
        print(f"Would write {take.frame_count} frames to {args.output}")
        return 0
    
    take.save(args.output)
    print(f"Saved {args.output}")
    return 0
```

**Step 6: Commit**

```bash
git add studio/ull_studio/cli.py tests/test_cli.py
git commit -m "feat(cli): add take-edit command for trim, split, merge, extract, retime"
```

---

### Task 7: Validate & Optimize Commands

**Files:**
- Modify: `studio/ull_studio/cli.py`
- Modify: `studio/tests/test_cli.py`

**Step 1-5: Add `validate` and `optimize` commands**

```python
def validate_subcommand(parser):
    """ull-studio validate <take> [--verbose]"""
    p = parser.add_parser("validate", help="Validate a take")
    p.add_argument("input", help="Take file to validate")
    p.add_argument("--verbose", action="store_true", help="Detailed output")
    p.set_defaults(func=handle_validate)

def handle_validate(args):
    """Execute validate command."""
    take = Take.load(args.input)
    validator = TakeValidator(take)
    
    errors = validator.validate_schema()
    errors.extend(validator.validate_ranges())
    
    if errors:
        for err in errors:
            print(f"ERROR: {err}")
        return 1
    
    perf = validator.profile_performance()
    if args.verbose:
        print(f"Valid! Frames: {perf['frame_count']}, Subjects: {perf['subject_count']}")
        print(f"Memory: {perf['memory_estimate_mb']:.1f}MB")
        print(f"File (uncompressed): {perf['file_size_uncompressed_mb']:.1f}MB")
        print(f"File (compressed): {perf['file_size_compressed_mb']:.1f}MB")
    else:
        print(f"Valid! {perf['frame_count']} frames, {perf['subject_count']} subjects")
    
    return 0

def optimize_subcommand(parser):
    """ull-studio optimize <take> --compress --sparse --output out.utk"""
    p = parser.add_parser("optimize", help="Optimize a take")
    p.add_argument("input", help="Input take")
    p.add_argument("--compress", action="store_true", help="Enable zlib compression")
    p.add_argument("--sparse", action="store_true", help="Enable sparse encoding")
    p.add_argument("--output", required=True, help="Output take")
    p.set_defaults(func=handle_optimize)

def handle_optimize(args):
    """Execute optimize command."""
    take = Take.load(args.input)
    
    # Save with options
    if args.input.endswith(".utk"):
        from .binary import TakeBinary
        TakeBinary.save(take, args.output, compress=args.compress)
    else:
        take.save(args.output)
    
    input_size = Path(args.input).stat().st_size
    output_size = Path(args.output).stat().st_size
    reduction = (1 - output_size / input_size) * 100
    
    print(f"Optimized: {input_size} → {output_size} bytes ({reduction:.1f}% reduction)")
    return 0
```

**Step 6: Commit**

```bash
git add studio/ull_studio/cli.py tests/test_cli.py
git commit -m "feat(cli): add validate and optimize commands"
```

---

### Task 8: Documentation & Integration

**Files:**
- Create: `docs/FEATURES_TAKE_EDITING.md`
- Create: `studio/examples/editing_workflow.py`
- Modify: `studio/README.md`

**Step 1: Create workflow documentation**

```markdown
# Take Editing Workflows

## CLI Usage

### Trim unwanted frames
\`\`\`bash
ull-studio take-edit capture.json --trim 0 500 --output trimmed.json
\`\`\`

### Merge two takes
\`\`\`bash
ull-studio take-edit take1.json --merge take2.json --blend 10 --output merged.json
\`\`\`

### Extract specific subjects
\`\`\`bash
ull-studio take-edit full_take.json --extract hero shotcam --output subjects_only.json
\`\`\`

### Validate and optimize
\`\`\`bash
ull-studio validate capture.json --verbose
ull-studio optimize capture.json --compress --sparse --output optimized.utk
\`\`\`

## Python API

```python
from ull_studio import Take, TakeEditor, TakeValidator

take = Take.load("sc010.json")
editor = TakeEditor(take)

# Trim frames 100-500
trimmed = editor.trim(100, 500)

# Extract only hero
hero_only = editor.extract(["hero"])

# Blend with another take
other = Take.load("sc010_alternate.json")
blended = editor.blend(other, frames=15)

# Validate before saving
validator = TakeValidator(blended)
errors = validator.validate_schema()
if not errors:
    blended.save("sc010_final.utk", compress=True)
```

## Workflow Examples

### Production take assembly
1. Record raw takes from live Unreal
2. Validate each take for schema errors
3. Trim dead frames at beginning/end
4. Extract only animation subject (strip camera)
5. Merge best takes of each shot
6. Blend transitions between takes
7. Optimize to binary + compression
```

**Step 2: Create workflow example**

```python
import pyUnrealLiveLink
from ull_studio import Take, TakeEditor, TakeValidator, TakeLiveRecorder

# Record from live Unreal
recorder = TakeLiveRecorder(provider_name="Stage", take_name="sc010_hero")
recorder.start()
# ... record for 2 minutes ...
take1 = recorder.stop().take()

# Validate
validator = TakeValidator(take1)
if validator.validate_schema():
    print("Schema errors found!")
    exit(1)

# Edit
editor = TakeEditor(take1)
take1_trimmed = editor.trim(10, take1.frame_count - 10)  # Remove first/last frames
take1_hero = editor.extract(["hero"])

# Record alternate take
take2 = Take.load("sc010_hero_alternate.json")
take2_trimmed = TakeEditor(take2).trim(5, take2.frame_count - 5)

# Merge with blend
merged = TakeEditor(take1_trimmed).merge(take2_trimmed, overlap_frames=15)

# Optimize and save
merged.save("sc010_hero_final.utk", compress=True)
print(f"Final take: {merged.frame_count} frames")
```

**Step 3-8: Update README, commit**

```bash
git add docs/FEATURES_TAKE_EDITING.md studio/examples/editing_workflow.py studio/README.md
git commit -m "docs: add take editing documentation and workflow examples"
```

---

## Validation Checklist

- [ ] TakeEditor trim, split, merge, extract operations work correctly
- [ ] Sparse encoding preserved after edit operations
- [ ] Blend interpolates transforms smoothly
- [ ] Retime resamples without frame skips/duplicates
- [ ] TakeValidator catches schema errors, range violations
- [ ] Performance profiling estimates realistic memory/file size
- [ ] CLI commands parse arguments correctly
- [ ] `--dry-run` mode shows what would happen
- [ ] All existing tests pass + 10+ new tests pass

---

## Success Metrics

- Edit 10,000-frame takes in <5 seconds
- Merge two takes with <100ms overhead
- Blend produces smooth transitions (no visible pops)
- Validation catches 100% of schema errors
- CLI intuitive enough to use without manual

