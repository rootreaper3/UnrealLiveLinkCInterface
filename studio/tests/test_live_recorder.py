"""Live recording from Unreal Live Link stream with real-time performance."""

import pytest
import time
from ull_studio import FrameRate, Timecode, Take, TakeLiveRecorder


BONES = [{"name": "root", "parent": -1}, {"name": "pelvis", "parent": 0}]


class TestTakeLiveRecorderBase:
    """Task 1: TakeLiveRecorder base class with start/stop/is_recording, ring buffer."""

    def test_init_defaults(self):
        """Test TakeLiveRecorder initialization with defaults."""
        rec = TakeLiveRecorder()
        assert not rec.is_recording
        assert rec.take_name == "live_recording"
        assert rec.frame_rate == FrameRate.get("24")
        assert rec.start_timecode == Timecode.parse("01:00:00:00", FrameRate.get("24"))
        assert rec.cache_frames == 500

    def test_init_custom_params(self):
        """Test TakeLiveRecorder initialization with custom parameters."""
        rec = TakeLiveRecorder(
            provider_name="Mobu_Stage",
            subjects=["hero", "cam"],
            take_name="sc010_take",
            frame_rate="23.98",
            start_timecode="02:00:00:00",
            cache_frames=1000
        )
        assert rec.provider_name == "Mobu_Stage"
        assert rec.subjects == ["hero", "cam"]
        assert rec.take_name == "sc010_take"
        assert rec.frame_rate == FrameRate.get("23.98")
        assert rec.start_timecode == Timecode.parse("02:00:00:00", FrameRate.get("23.98"))
        assert rec.cache_frames == 1000
        assert not rec.is_recording

    def test_start_stop_recording(self):
        """Test start() and stop() methods."""
        rec = TakeLiveRecorder()
        assert not rec.is_recording
        rec.start()
        assert rec.is_recording
        take = rec.stop()
        assert not rec.is_recording
        assert isinstance(take, Take)

    def test_take_method_returns_take(self):
        """Test take() returns a Take object."""
        rec = TakeLiveRecorder(take_name="test_take")
        take = rec.take()
        assert isinstance(take, Take)
        assert take.name == "test_take"

    def test_ring_buffer_capacity(self):
        """Test ring buffer doesn't exceed cache_frames limit."""
        rec = TakeLiveRecorder(cache_frames=5)
        # Inject mock frames
        for i in range(10):
            rec._inject_frame({
                'timestamp': time.monotonic(),
                'provider': 'test',
                'data': {'hero': {'transforms': [{}, {}], 'values': [i]}}
            })
        # Should only keep 5 most recent frames
        assert len(rec._frames) <= rec.cache_frames

    def test_provider_name_filter(self):
        """Test provider filtering on frame injection."""
        rec = TakeLiveRecorder(provider_name="Mobu_Stage", cache_frames=100)
        rec._inject_frame({
            'timestamp': time.monotonic(),
            'provider': 'Mobu_Stage',
            'data': {'hero': {}}
        })
        rec._inject_frame({
            'timestamp': time.monotonic(),
            'provider': 'Other_Provider',
            'data': {'hero': {}}
        })
        # Only Mobu_Stage frame should be recorded
        assert len(rec._frames) == 1
        assert rec._frames[0]['provider'] == 'Mobu_Stage'


class TestTimecodeSync:
    """Task 3: Timecode synchronization with drift detection."""

    def test_advance_timecode_per_frame(self):
        """Test timecode advances correctly per frame."""
        rec = TakeLiveRecorder(frame_rate="24", start_timecode="01:00:00:00")
        tc0 = rec._advance_timecode()
        tc1 = rec._advance_timecode()
        tc2 = rec._advance_timecode()
        assert str(tc0) == "01:00:00:01"
        assert str(tc1) == "01:00:00:02"
        assert str(tc2) == "01:00:00:03"

    def test_timecode_wrap_at_24_hours(self):
        """Test timecode wraps correctly at 24-hour boundary."""
        # Start near midnight
        rec = TakeLiveRecorder(
            frame_rate="23.98",
            start_timecode="23:59:59:00"
        )
        # Advance to past midnight
        for _ in range(100):
            rec._advance_timecode()
        # Should wrap back to 00:00:00:xx
        tc = rec._advance_timecode()
        assert str(tc).startswith("00:")

    def test_drift_detection(self):
        """Test drift detection logs warning when frame time deviates."""
        rec = TakeLiveRecorder(frame_rate="24")
        expected_time = 1.0 / 24.0  # ~41.67ms per frame at 24fps

        # Normal timing (small drift)
        drift = rec._check_drift(expected_time + 0.001)
        assert drift < 0.1

        # Large drift (>100ms)
        large_drift = rec._check_drift(expected_time + 0.15)
        assert large_drift > 0.1

    def test_frame_skip_handling(self):
        """Test graceful handling of skipped frames in network."""
        rec = TakeLiveRecorder(frame_rate="24")
        rec.start()

        # Inject frames with one skipped (simulate network delay)
        rec._on_frame_received("test", {"hero": {"values": [0.0]}})  # Frame 0
        rec._on_frame_received("test", {"hero": {"values": [0.1]}})  # Frame 1 (but frame 2 was lost)
        rec._on_frame_received("test", {"hero": {"values": [0.2]}})  # Frame 3 arrives

        # Should still build a valid take
        take = rec.take()
        assert take.frame_count >= 3

    def test_different_frame_rates(self):
        """Test timecode advancement at different frame rates."""
        # 23.98 fps
        rec_23 = TakeLiveRecorder(frame_rate="23.98", start_timecode="00:00:00:00")
        for _ in range(24):
            rec_23._advance_timecode()
        tc_23 = rec_23._advance_timecode()

        # 29.97 fps
        rec_30 = TakeLiveRecorder(frame_rate="29.97", start_timecode="00:00:00:00")
        for _ in range(30):
            rec_30._advance_timecode()
        tc_30 = rec_30._advance_timecode()

        # Both should handle wrapping correctly
        assert isinstance(tc_23, Timecode)
        assert isinstance(tc_30, Timecode)


class TestSparseEncoding:
    """Task 4: Sparse encoding during capture (omit unchanged frames)."""

    def test_sparse_encoding_removes_unchanged(self):
        """Test sparse encoding marks unchanged subject data as null."""
        rec = TakeLiveRecorder()

        # Same data for two frames
        rec._inject_frame({
            'timestamp': time.monotonic(),
            'provider': 'test',
            'data': {'hero': {'values': [0.5]}}
        })
        rec._inject_frame({
            'timestamp': time.monotonic(),
            'provider': 'test',
            'data': {'hero': {'values': [0.5]}}  # Unchanged
        })
        rec._inject_frame({
            'timestamp': time.monotonic(),
            'provider': 'test',
            'data': {'hero': {'values': [0.7]}}  # Changed
        })

        # Apply sparse encoding
        rec._apply_sparse_encoding()

        # First frame kept, second marked sparse, third kept
        assert rec._frames[0]['data']['hero'] is not None
        assert rec._frames[1]['data']['hero'] is None
        assert rec._frames[2]['data']['hero'] is not None

    def test_sparse_encoding_multiple_subjects(self):
        """Test sparse encoding handles multiple subjects independently."""
        rec = TakeLiveRecorder()

        # Hero unchanged, cam changes
        rec._inject_frame({
            'timestamp': time.monotonic(),
            'provider': 'test',
            'data': {
                'hero': {'values': [0.5]},
                'cam': {'transform': {'t': [0, 0, 100]}}
            }
        })
        rec._inject_frame({
            'timestamp': time.monotonic(),
            'provider': 'test',
            'data': {
                'hero': {'values': [0.5]},  # Unchanged
                'cam': {'transform': {'t': [1, 1, 100]}}  # Changed
            }
        })

        rec._apply_sparse_encoding()

        # Hero should be sparse, cam should be kept
        assert rec._frames[1]['data']['hero'] is None
        assert rec._frames[1]['data']['cam'] is not None

    def test_sparse_encoding_maintains_first_frame(self):
        """Test sparse encoding always keeps first frame of each subject."""
        rec = TakeLiveRecorder()

        # All frames identical
        for i in range(5):
            rec._inject_frame({
                'timestamp': time.monotonic(),
                'provider': 'test',
                'data': {'hero': {'values': [0.5]}}
            })

        rec._apply_sparse_encoding()

        # First frame always kept
        assert rec._frames[0]['data']['hero'] is not None
        # Rest sparse
        for frame in rec._frames[1:]:
            assert frame['data']['hero'] is None

    def test_sparse_encoding_with_transforms(self):
        """Test sparse encoding works with animation transforms."""
        rec = TakeLiveRecorder()

        # Same transform for two frames
        transform = {'r': [0, 0, 0, 1], 't': [0, 0, 100]}

        for i in range(3):
            rec._inject_frame({
                'timestamp': time.monotonic(),
                'provider': 'test',
                'data': {
                    'hero': {'transforms': [transform, transform]}
                }
            })

        rec._apply_sparse_encoding()

        # First kept, rest sparse
        assert rec._frames[0]['data']['hero'] is not None
        assert rec._frames[1]['data']['hero'] is None
        assert rec._frames[2]['data']['hero'] is None

    def test_sparse_encoding_file_size_reduction(self):
        """Test that sparse encoding reduces serialized size."""
        import json

        rec = TakeLiveRecorder()

        # 100 identical frames
        for _ in range(100):
            rec._inject_frame({
                'timestamp': time.monotonic(),
                'provider': 'test',
                'data': {'hero': {'values': [0.5]}}
            })

        # Size before sparse encoding
        take_before = rec.take()
        json_before = json.dumps(take_before.to_json())

        # Apply sparse and create new take
        rec._apply_sparse_encoding()
        take_after = rec.take()
        json_after = json.dumps(take_after.to_json())

        # Sparse should be smaller (fewer non-null frames)
        assert len(json_after) < len(json_before)


class TestFrameCallbacks:
    """Task 2: Live Link stream hooking and frame callbacks."""

    def test_on_frame_received_callback(self):
        """Test frame received callback is processed."""
        rec = TakeLiveRecorder(provider_name="test_provider", cache_frames=100)

        # Simulate frame from Live Link
        rec._on_frame_received("test_provider", {
            "hero": {"transforms": [{}, {}], "values": [0.5]},
            "cam": {"transform": {}}
        })

        # Frames should be buffered
        assert len(rec._frames) == 1

    def test_on_frame_received_filters_provider(self):
        """Test provider filtering on frame callback."""
        rec = TakeLiveRecorder(provider_name="Mobu_Stage", cache_frames=100)

        # Frame from correct provider
        rec._on_frame_received("Mobu_Stage", {"hero": {"values": [1.0]}})
        assert len(rec._frames) == 1

        # Frame from wrong provider (should be ignored)
        rec._on_frame_received("Other_Provider", {"hero": {"values": [2.0]}})
        assert len(rec._frames) == 1  # Still 1

    def test_on_frame_received_filters_subjects(self):
        """Test subject filtering on frame callback."""
        rec = TakeLiveRecorder(subjects=["hero", "cam"], cache_frames=100)

        # Inject frame with extra subject
        rec._on_frame_received("test", {
            "hero": {"values": [0.5]},
            "cam": {"transform": {}},
            "extra": {"data": [1]}  # Should be filtered out
        })

        take = rec.take()
        subject_names = {s.name for s in take.subjects}
        assert "hero" in subject_names
        assert "cam" in subject_names
        assert "extra" not in subject_names

    def test_recording_accumulates_frames(self):
        """Test recording accumulates frames during capture."""
        rec = TakeLiveRecorder()
        rec.start()

        # Simulate incoming frames
        for i in range(10):
            rec._on_frame_received("test", {
                "hero": {"values": [float(i) / 10]}
            })

        assert rec.is_recording
        assert len(rec._frames) == 10

        take = rec.stop()
        assert not rec.is_recording
        assert take.frame_count > 0


class TestMemoryEfficiency:
    """Task 5: Real-time performance optimization."""

    def test_memory_footprint_bounded(self):
        """Test that ring buffer keeps memory bounded."""
        import tracemalloc

        rec = TakeLiveRecorder(cache_frames=500, compress=True)

        tracemalloc.start()

        # Inject 1000 frames (2x the cache size)
        for i in range(1000):
            rec._inject_frame({
                'timestamp': time.monotonic(),
                'provider': 'test',
                'data': {
                    'hero': {'transforms': [{}, {}], 'values': [float(i % 100) / 100]},
                    'cam': {'transform': {'t': [i, i, i]}}
                }
            })

        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        # Peak memory should be reasonable (less than 100MB for mock data)
        peak_mb = peak / 1024 / 1024
        assert peak_mb < 100, f"Peak memory too high: {peak_mb}MB"

    def test_compression_option(self):
        """Test compression can be enabled/disabled."""
        rec_compressed = TakeLiveRecorder(compress=True)
        rec_uncompressed = TakeLiveRecorder(compress=False)

        assert rec_compressed.compress is True
        assert rec_uncompressed.compress is False

    def test_long_recording_stability(self):
        """Test recording stability over extended duration (10-minute equivalent)."""
        # 24fps × 60s × 10min = 14,400 frames
        frame_count = 1440  # Reduced to 1440 for testing

        rec = TakeLiveRecorder(frame_rate="24", cache_frames=1000)
        rec.start()

        # Simulate steady frame stream
        for i in range(frame_count):
            rec._on_frame_received("test", {
                "hero": {"values": [float(i % 50) / 50]},
                "cam": {"transform": {"t": [i % 100, i % 100, 100 + i]}}
            })

        # Should maintain reasonable size
        assert len(rec._frames) <= rec.cache_frames
        take = rec.stop()
        assert take.frame_count > 0

    def test_buffer_size_config(self):
        """Test buffer size is configurable."""
        rec_small = TakeLiveRecorder(cache_frames=100)
        rec_large = TakeLiveRecorder(cache_frames=5000)

        assert rec_small.cache_frames == 100
        assert rec_large.cache_frames == 5000

    def test_ring_buffer_overflow_handling(self):
        """Test ring buffer gracefully drops oldest frames when full."""
        rec = TakeLiveRecorder(cache_frames=5)

        # Inject 20 frames to a buffer of size 5
        for i in range(20):
            rec._inject_frame({
                'timestamp': time.monotonic(),
                'provider': 'test',
                'data': {'hero': {'values': [float(i)]}}
            })

        # Should only have 5 most recent frames
        assert len(rec._frames) == 5

        # Frames should be from indices 15-19
        values = [f['data']['hero']['values'][0] for f in rec._frames]
        assert values == [15.0, 16.0, 17.0, 18.0, 19.0]

    def test_frame_injection_latency(self):
        """Test frame injection latency is minimal."""
        import time as time_module

        rec = TakeLiveRecorder(cache_frames=1000)
        rec.start()

        # Inject 100 frames and measure time
        start = time_module.perf_counter()
        for i in range(100):
            rec._on_frame_received("test", {
                "hero": {"values": [float(i)]},
                "cam": {"transform": {"t": [i, i, i]}}
            })
        elapsed = time_module.perf_counter() - start

        # Should process 100 frames in less than 5 seconds
        assert elapsed < 5.0, f"Frame injection latency too high: {elapsed}s for 100 frames"
