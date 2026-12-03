# Phases 2–4 Implementation Design

**Execution approach:** Incremental with staged parallelism  
**Timeline:** 4–5 weeks  
**Scope:** 22 implementation tasks across 3 phases  
**Status:** Design approved, ready for planning and execution

---

## Intent & Why

Extend UnrealLiveLink's studio toolkit from Phase 1 (binary format, sparse encoding) with:
1. New animation data types (blend shapes, material parameters)
2. Real-time recording from live Unreal without manual capture calls
3. CLI-driven take editing and validation for production workflows

This bridges the gap between raw motion capture and production-ready animation data.

---

## Goals

- ✅ Record streaming animation from Unreal Live Link in real-time
- ✅ Support facial animation (morphs) and material editing (PBR parameters)
- ✅ Provide CLI tools for take trimming, merging, blending, and validation
- ✅ Maintain full backward compatibility with Phase 1 (JSON + binary formats)
- ✅ Performance: <50ms latency for live recording, edit 10K-frame takes in <5s
- ✅ Zero breaking changes to existing Python/C/CLI APIs

---

## Non-Goals

- ❌ Real-time playback UI (UI remains in Unreal/external tools)
- ❌ Audio sync or timecode LTC capture
- ❌ Cloud storage or version control integration
- ❌ GPU acceleration for blending/interpolation
- ❌ Support for formats other than binary/JSON

---

## Anti-Goals

- ❌ Don't ship without Phase 2 validation (morphs/materials schema locked down first)
- ❌ Don't merge Phase 3/4 without passing all Phase 2 tests
- ❌ Don't allow CLI operations that corrupt sparse encoding
- ❌ Don't introduce latency regressions in live recording

---

## Constraints

- **Backward compatibility:** No changes to `Take`, `Subject`, `FrameRate`, `Timecode` public APIs
- **Performance:** Live recording <50ms latency; edits <5s on 10K frames; memory <500MB for 10-min takes
- **Dependencies:** All phases depend on Phase 1 (binary format, sparse encoding, compression)
- **Testing:** Every new public method requires tests; all existing tests must pass
- **Commits:** One commit per task; attribution lines included
- **Branches:** Work on `claude/gifted-tesla-gdilax` in both repositories

---

## Approaches Considered

### A: Monolithic (all 22 tasks at once)
- **Pro:** Single session, complete in one pass
- **Con:** High risk, 22 unrelated tasks make debugging hard, context explosion
- **Verdict:** ❌ Ruled out

### B: Parallel (three forked subagents, one per phase)
- **Pro:** Fastest wall-clock time (2–3 weeks)
- **Con:** Phase 2 bugs hidden until merge; phases 3&4 won't work if Phase 2 is wrong
- **Verdict:** ⚠️ Too risky for a foundation

### C: Sequential (Phase 2 → 3 → 4, all native)
- **Pro:** Safest, bugs caught early, full context each phase
- **Con:** Slowest (6–7 weeks), long conversation history
- **Verdict:** ⚠️ Too slow; we can parallelize safely

### D: **Incremental with Staged Parallelism** ✅ CHOSEN
- Phase 2 (foundation) in this session: 8 tasks
- Once Phase 2 passes: fork Phase 3 and 4 in parallel
- Integrate results when both are done
- **Pro:** 4–5 weeks, Phase 2 proven before 3&4 start, phases 3&4 independent
- **Con:** Requires hand-off to forks at midpoint; small integration risk
- **Verdict:** ✅ Best tradeoff

---

## How It Works

### Stage 1: Phase 2 (This Session) — Foundation
**Goal:** Extend schema and C/Python APIs to support morphs and materials  
**Tasks:** 8 (C types, Python bindings, schema, binary serialization, studio toolkit, CLI)  
**Success:** All Phase 2 tests pass, Phase 1 tests unbroken, code committed to `claude/gifted-tesla-gdilax`

**Why first:**
- Morphs/materials are data types (not operations); they define what can be recorded/edited
- If schema is wrong, phases 3&4 can't work correctly
- Tests will catch issues before we build on top

**Deliverables:**
- ✅ New roles in `ROLES` tuple: "morph", "material"
- ✅ C types for morph (name, subject, weights) and material (name, subject, parameters)
- ✅ Python bindings for create/update morph/material subjects
- ✅ Binary format serialization for morphs/materials (with compression support)
- ✅ Recorder and player extensions for morph/material subjects
- ✅ CLI command `ull-studio info` updated to show morph/material subjects
- ✅ 20+ new tests, all Phase 1 tests still passing

---

### Stage 2: Phases 3 & 4 (Parallel Forks) — Features
**Goal:** Add live recording and take editing workflows  
**Tasks:** 6 (Phase 3) + 8 (Phase 4) = 14 tasks, run in parallel

**Phase 3: Live Recording**
- TakeLiveRecorder subscribes to Unreal Live Link network stream
- Captures frames with ring buffer, sparse encoding, timecode sync
- Performance: <50ms latency, <500MB for 10-min takes
- Deliverable: `ull_studio.TakeLiveRecorder` class + CLI example

**Phase 4: Take Editing & CLI**
- TakeEditor with 6 operations: trim, split, merge, extract, blend, retime
- TakeValidator with schema checks, range validation, performance profiling
- CLI commands: `take-edit`, `validate`, `optimize`
- Deliverable: `ull_studio.TakeEditor` + `TakeValidator` classes + 3 CLI commands

**Why parallel:**
- Phase 3 (recording) and Phase 4 (editing) don't depend on each other
- Both depend safely on Phase 2 (as a black box—no direct imports from Phase 2 internals)
- Independent test suites; no conflicts

**Integration point:**
- Once both forks complete, results are cherry-picked into main branch
- Minimal conflicts expected (each fork adds new files, doesn't modify shared code)
- Final validation: all 37+ tests pass, no Phase 1/2 regressions

---

## Decisions Made

1. **Framework:** Python 3.9+, argparse for CLI (consistent with Phase 1)
2. **Data model:** Morphs are float arrays [0–1], materials are typed parameters (float/color/texture)
3. **Recording architecture:** Ring buffer + timecode tracking, not thread-based polling
4. **Editing strategy:** In-memory Take objects, no streaming; lossless trim/merge/split
5. **Validation approach:** Schema-first (from_json validates on load), range checks on edit operations
6. **CLI UX:** Subcommands (take-edit, validate, optimize), consistent with existing ull-studio CLI

---

## What's Left to the Builder

**Phase 2 (this session):**
- Write tests for morph/material type validation
- Implement C-to-Python bindings in `pyUnrealLiveLink` module
- Extend binary format reader/writer for new types
- Create Recorder.add_subject_morph(), Player.play_subject_morph() methods

**Phase 3 (fork):**
- Implement TakeLiveRecorder._on_frame_received() callback
- Add timecode drift detection
- Optimize memory usage with configurable ring buffer sizes

**Phase 4 (fork):**
- Implement blend interpolation strategy (linear for transforms, per-type for materials)
- Add retime resampling (nearest-neighbor, can upgrade to cubic later)
- Build CLI argument parsing for complex merge/blend workflows

**Integration (after both forks):**
- Merge Phase 3 and Phase 4 commits into main branch
- Run full test suite (Phase 1 + 2 + 3 + 4)
- Verify no conflicts, no regressions
- Commit merged result to `claude/gifted-tesla-gdilax`

---

## Success Criteria

- ✅ Phase 2: All 20+ new tests pass, Phase 1 tests unbroken, code committed
- ✅ Phase 3: TakeLiveRecorder captures frames live, <50ms latency, <500MB memory for 10-min take
- ✅ Phase 4: Take editing CLI works end-to-end, validation catches schema errors
- ✅ Integration: All ~40+ tests pass, zero Phase 1/2 regressions
- ✅ Code quality: All commits have tests, attribution lines, meaningful messages

---

## Timeline Estimate

| Phase | Duration | Notes |
|-------|----------|-------|
| Phase 2 | 1–1.5 weeks | C types, Python bindings, binary serialization, CLI |
| Phase 3 (fork) | 1–1.5 weeks | Live recording, ring buffer, timecode sync |
| Phase 4 (fork) | 1–1.5 weeks | Take editor, validator, CLI commands |
| Phases 3 & 4 overlap | — | Parallel execution saves 1–1.5 weeks |
| Integration + final tests | 3–5 days | Merge, validate, commit |
| **Total** | **4–5 weeks** | Sequential Phase 2 + parallel Phases 3 & 4 |

---

## Rollback Plan

If Phase 2 has critical issues:
- Stop, revert commits to `claude/gifted-tesla-gdilax`
- Do not start Phase 3/4 forks until Phase 2 passes

If Phase 3 or 4 has issues during parallelism:
- Keep Phase 2 (foundation is solid)
- Rework the problematic phase in a new fork
- Re-integrate when fixed

---

## Open Questions Answered

**Q: Why not parallel all three?**  
A: Phase 2 defines the schema that phases 3&4 depend on. If the schema is wrong, 3&4 won't integrate correctly. Sequential Phase 2 catches that early.

**Q: What if Phase 2 passes but Phase 3/4 find bugs?**  
A: They're isolated (no breaking changes to Phase 2 public APIs). We fix them in their forks and re-integrate. Phase 2 stays solid.

**Q: How do I track progress across three branches?**  
A: Each fork reports completion with test results. You merge to main when both forks pass. Single integration commit makes it clear.

**Q: What if merging Phase 3 & 4 causes conflicts?**  
A: Unlikely (each adds new files). If it happens, it's in CLI/test code—easy to resolve manually.

