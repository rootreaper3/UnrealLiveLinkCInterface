# Binary Take Format Specification

## Format Overview

**File extension:** `.utk` (Unreal Live Link take, binary)

**Magic bytes:** `"ULK\x01"` (4 bytes, ASCII)

**Version:** 1 (u32, little-endian)

**Purpose:** Compact, seekable, compressible alternative to JSON format for recording, archiving, and streaming animation takes.

## File Layout (Byte Order: Little-Endian)

```
Offset  Size  Field                   Type        Notes
------  ----  -----                   ----        -----
0       4     Magic                   ASCII       "ULK\x01"
4       4     Version                 u32 LE      Current: 1
8       4     Metadata Length         u32 LE      Length of JSON metadata
12      N     Metadata                JSON        Take name, frame_rate, start_timecode, metadata dict
12+N    4     Subject Count           u32 LE      Number of subjects in take
...     ...   Subject Index           [repeated]  Per-subject: name, role, schema
...     4     Frame Count             u32 LE      Total frames in take
...     ...   Frame Index             [repeated]  Per-frame per-subject: byte offset, byte length
...     ...   Frame Data              [binary]    Interleaved frame data with optional compression
```

## Subject Index Entry

For each subject:

```
Offset  Size  Field                   Type        Notes
------  ----  -----                   ----        -----
0       2     Name Length             u16 LE      UTF-8 string length
2       N     Name                    UTF-8       Subject name
2+N     1     Role                    u8          0=basic, 1=transform, 2=animation, 3=camera, 4=light, 5=morph, 6=material
2+N+1   1     Schema Flags            u8          Bit 0: has static data, Bit 1: has properties, Bit 2: has bones
2+N+2   ...   Schema (conditional)    [varies]    See schema sections below
```

### Schema: Animation Role

```
Offset  Size  Field                   Type        Notes
------  ----  -----                   ----        -----
0       2     Bone Count              u16 LE      Number of bones
2       N     Bones                   [repeated]  Per-bone: name + parent index
2+N     2     Property Count          u16 LE      Number of properties
...     N     Properties              [repeated]  Per-property: name (u16 LE + string)
```

### Schema: Camera Role

```
Offset  Size  Field                   Type        Notes
------  ----  -----                   ----        -----
0       1     Focal Length Static     u8          1 if focal_length in static data
1       1     Aspect Ratio Static     u8          1 if aspect_ratio in static data
...
```

### Schema: Light Role

```
(Similar to camera; presence flags for each potential parameter)
```

## Frame Index Entry

For each frame, for each subject:

```
Offset  Size  Field                   Type        Notes
------  ----  -----                   ----        -----
0       8     Byte Offset             u64 LE      Absolute offset of frame data for this subject
8       4     Byte Length             u32 LE      Length of frame data (compressed or not)
12      4     Compression Marker      u32 LE      0xFFFFFFFF = no compression, else zlib compressed size
```

## Frame Data Format

**Per-subject frame data:**

```
Frame 0 (Subject 0):
  - Null marker (u32): 0 if frame present, 1 if null/no data
  - If present:
    - Transforms: [Transform structs] (animation, camera, transform roles)
    - Properties: [float values] (animation role)
    - Lights: [intensity, temperature, etc.] (light role)
    - Morphs: [float values] (morph role)
    - Materials: [scalar values, vector values, texture names]
  - Compression (optional): If not 0xFFFFFFFF marker above, data is zlib-compressed

Frame 0 (Subject 1): [same structure]
...
Frame 1 (Subject 0): [same structure]
...
```

## Transform Struct (12 floats, 48 bytes)

```
Offset  Size  Field                   Type        Notes
------  ----  -----                   ----        -----
0       4     Rotation X              f32 LE      Quaternion X component
4       4     Rotation Y              f32 LE      Quaternion Y component
8       4     Rotation Z              f32 LE      Quaternion Z component
12      4     Rotation W              f32 LE      Quaternion W component
16      4     Translation X           f32 LE      In Unreal units (cm)
20      4     Translation Y           f32 LE      In Unreal units (cm)
24      4     Translation Z           f32 LE      In Unreal units (cm)
28      4     Scale X                 f32 LE      Uniform or per-axis
32      4     Scale Y                 f32 LE
36      4     Scale Z                 f32 LE
```

## Compression (zlib)

When `compress=True` during save:

- Each subject's frame data is compressed with zlib
- Compressed data length stored in Byte Length field
- Marker `0xFFFFFFFF` indicates uncompressed; actual length indicates compressed
- Decompression on read: check marker, decompress if needed

## Example File Structure (3 subjects, 2 frames)

```
Offset  Bytes  Content
------  -----  -------
0       4      "ULK\x01"
4       4      Version: 1
8       4      Metadata length: 150
12      150    Metadata JSON
162     4      Subject count: 3
166     ...    Subject 0 schema (hero, animation)
...     ...    Subject 1 schema (camera, camera)
...     ...    Subject 2 schema (light, light)
...     4      Frame count: 2
...     ...    Frame index: [3 subjects × 2 frames × 16 bytes]
...     ...    Frame data: [interleaved, as above]
```

## Metadata JSON

```json
{
  "format": "ull-take",
  "version": 1,
  "name": "sc010_tk01",
  "frame_rate": "23.98",
  "start_timecode": "01:00:00:00",
  "metadata": {
    "scene": "010",
    "take": "1"
  }
}
```

## Sparse Encoding

When `sparse=True`, frames with no data use a null marker:

```
Frame Data (Sparse):
  Null Marker (u32): 1 = this frame is null (no data for this subject)
                     0 = frame has data (follows)
  [Frame data if marker == 0]
```

A sparse take's playback reuses the last known frame data for all subsequent null frames of that subject.

## Endianness

- **All numeric fields:** Little-endian (LE)
- **Strings:** UTF-8 (no BOM)
- **Floats:** IEEE 754 single-precision (f32)

**Rationale:** Most platforms use LE; binary format is not for human editing, so endianness is fixed for determinism.

## Forward Compatibility

- Version field allows future format changes (v2, v3, etc.)
- Schema flags and role enumeration allow new roles/data without breaking readers
- Readers should skip unknown schema fields

## Size & Performance

- **Typical take:** 1200 frames, 10 subjects, sparse + compression: ~1-5 MB (vs ~50 MB JSON)
- **Load time:** <100ms with seeking; <1s full load
- **Seek performance:** O(1) random access to frame N via index

