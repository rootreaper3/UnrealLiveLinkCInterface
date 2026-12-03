#!/usr/bin/env python
"""Example: Take editing workflow for production take assembly."""

from pathlib import Path
from ull_studio import Take, TakeEditor, TakeValidator


def main():
    """Assemble a final take from multiple raw recordings."""

    # 1. Load raw takes
    print("Loading raw takes...")
    take1_path = Path(__file__).parent.parent / "examples" / "sample_take.json"

    # For this example, we'll create a sample take
    if not take1_path.exists():
        print(f"Sample take not found at {take1_path}")
        print("Run this example from a directory with take files")
        return 1

    take1 = Take.load(take1_path)
    print(f"Loaded {take1.name}: {take1.frame_count} frames at {take1.frame_rate.name} fps")

    # 2. Validate raw take
    print("\nValidating raw take...")
    validator = TakeValidator(take1)
    errors = validator.validate_schema()

    if errors:
        print(f"Validation errors found:")
        for error in errors:
            print(f"  - {error}")
        return 1

    perf = validator.profile_performance()
    print(f"✓ Valid! {perf['frame_count']} frames, {perf['subject_count']} subjects")
    print(f"  Memory estimate: {perf['memory_estimate_mb']:.1f} MB")
    print(f"  Compressed size: {perf['file_size_compressed_mb']:.1f} MB")

    # 3. Trim dead frames
    print("\nTrimming dead frames...")
    editor = TakeEditor(take1)

    # Remove first 5 and last 10 frames
    trimmed = editor.trim(5, take1.frame_count - 11)
    print(f"✓ Trimmed to {trimmed.frame_count} frames")

    # 4. Extract specific subjects
    print("\nExtracting subjects...")
    subject_names = [s.name for s in trimmed.subjects[:min(2, len(trimmed.subjects))]]
    if subject_names:
        editor = TakeEditor(trimmed)
        extracted = editor.extract(subject_names)
        print(f"✓ Extracted {len(extracted.subjects)} subjects: {', '.join(s.name for s in extracted.subjects)}")
    else:
        extracted = trimmed
        print(f"✓ No subjects to extract, keeping all")

    # 5. Retime if needed
    print("\nOptional: Retime to 30fps...")
    # editor = TakeEditor(extracted)
    # retimed = editor.retime("30")
    # print(f"✓ Retimed to {retimed.frame_count} frames at {retimed.frame_rate.name} fps")

    # 6. Final validation
    print("\nFinal validation...")
    final_validator = TakeValidator(extracted)
    final_errors = final_validator.validate_schema()
    final_errors.extend(final_validator.validate_ranges())

    if final_errors:
        print("Final validation errors:")
        for error in final_errors:
            print(f"  - {error}")
        return 1

    print("✓ Final take is valid!")

    # 7. Save result
    output_path = Path(__file__).parent / "output_take.json"
    print(f"\nSaving to {output_path}...")
    extracted.save(output_path)
    print(f"✓ Saved {output_path} ({output_path.stat().st_size} bytes)")

    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
