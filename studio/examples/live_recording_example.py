#!/usr/bin/env python3
"""Example: Record animation directly from Unreal Live Link stream.

This example demonstrates how to record streaming animation data from Unreal
Live Link without manual capture() calls. The recorder automatically captures
frames from the network stream with timecode synchronization and sparse encoding.

Requirements:
- Unreal Engine with Live Link streaming active
- UnrealLiveLinkCInterface library loaded
"""

import time
import signal
from ull_studio import TakeLiveRecorder


def main():
    """Record animation from Live Link for 30 seconds or until Ctrl+C."""

    print("=" * 70)
    print("Unreal Live Link Real-Time Recording Example")
    print("=" * 70)

    # Initialize recorder for Mobu Live Link provider
    # Records "hero_char" and "shot_cam" subjects at 23.98fps
    recorder = TakeLiveRecorder(
        provider_name="Mobu_Stage",  # Optional: filter by provider name
        subjects=["hero_char", "shot_cam"],  # Optional: specific subjects only
        take_name="live_recording_example",
        frame_rate="23.98",
        start_timecode="01:00:00:00",
        compress=True,
        cache_frames=1000
    )

    print(f"Recording Configuration:")
    print(f"  Provider:     {recorder.provider_name or 'any'}")
    print(f"  Subjects:     {recorder.subjects or 'all'}")
    print(f"  Frame Rate:   {recorder.frame_rate.name} fps")
    print(f"  Start TC:     {recorder.start_timecode}")
    print(f"  Buffer:       {recorder.cache_frames} frames")
    print(f"  Compression:  {'enabled' if recorder.compress else 'disabled'}")
    print()

    # Start recording
    print("Starting recording... (Press Ctrl+C to stop)")
    recorder.start()

    # Simulate incoming frame data (in real use, this comes from Live Link stream)
    # For demonstration, we inject mock frames
    try:
        frame_count = 0
        start_time = time.time()

        while frame_count < 300:  # ~12 seconds at 24fps
            # Simulate frame from Live Link stream
            # In production, this would come from pyUnrealLiveLink callbacks
            recorder._on_frame_received("Mobu_Stage", {
                "hero_char": {
                    "transforms": [
                        {"r": [0, 0, 0, 1], "t": [0, 0, 0]},  # root
                        {"r": [0, 0, 0, 1], "t": [0, 0, 100 + frame_count % 10]}  # hip
                    ],
                    "values": [frame_count % 100 / 100]  # Morphs
                },
                "shot_cam": {
                    "transform": {"t": [0, -300, 160]},
                    "focal_length": 35 + (frame_count % 10)
                }
            })

            frame_count += 1

            # Print progress every 50 frames
            if frame_count % 50 == 0:
                elapsed = time.time() - start_time
                fps = frame_count / elapsed
                print(f"  [{frame_count:3d} frames] - {fps:.1f} fps - "
                      f"TC: {recorder._advance_timecode()} (buffered: {len(recorder._frames)})")

            # Simulate frame timing
            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\nRecording interrupted by user")

    # Stop recording and get the Take
    print("\nStopping recording...")
    take = recorder.stop()

    # Print recording statistics
    print("\nRecording Statistics:")
    print(f"  Total frames:    {take.frame_count}")
    print(f"  Duration:        {take.duration:.2f} seconds")
    print(f"  Subjects:        {len(take.subjects)}")
    for subject in take.subjects:
        print(f"    - {subject.name} ({subject.role}): {len(subject.frames)} frames")

    # Optionally save the recording
    # take.save("live_recording_example.utk", sparse=True, compress=True)
    # print(f"\nSaved recording to: live_recording_example.utk")

    print("\nExample complete!")


if __name__ == "__main__":
    main()
