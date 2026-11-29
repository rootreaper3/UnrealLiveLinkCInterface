# Animation studio pipeline: MotionBuilder, studio tools and Unreal Engine

This guide connects the two Live Link projects into one studio setup:

* **[MobuLiveLink](https://github.com/ue4plugins/MobuLiveLink)** streams MotionBuilder scenes live: characters, skeletons, cameras, lights and props.
* **UnrealLiveLinkCInterface** (this repository) lets any other tool stream to Live Link: mocap solvers, face trackers, virtual camera rigs, procedural tools and Python scripts. With `ull-studio`, recorded takes can be replayed.

```
 MotionBuilder ──(MobuLiveLink plugin)──┐
                                        │   UDP Message Bus      ┌─ Unreal editor (layout / anim)
 Mocap / face / vcam tools ──(C or Py)──┼───────────────────────►├─ Unreal stage machine (nDisplay / ICVFX)
                                        │                        └─ Unreal render node (Take Recorder / MRQ)
 ull-studio play <takes>  ──(Python)────┘
```

Both providers speak the same Unreal Live Link Message Bus protocol, so Unreal treats them the same way. They differ only in their provider name in the Live Link window.

## 1. Build once per Unreal version

| Component | Built with | Output |
| --- | --- | --- |
| C Interface shared object | Unreal Build Tool, from Unreal source (see the [README](../README.md#building-the-unreal-shared-library)) | `UnrealLiveLinkCInterface.dll` / `libUnrealLiveLinkCInterface.so` |
| C loader, Python module, mock, tests | CMake, no Unreal needed | `libUnrealLiveLinkCInterfaceAPI.a`, `pyUnrealLiveLink`, `libUnrealLiveLinkMock` |
| MobuLiveLink plugin | Unreal Build Tool plus the MotionBuilder SDK (see the MobuLiveLink README) | `MobuLiveLinkPlugin<year>.dll` |

Build the C Interface and MobuLiveLink from the **same Unreal version** that runs on stage. The Message Bus protocol changes rarely, but matching versions removes one variable when debugging.

Put the built shared objects on a shared tools path, for example `\\studio\tools\livelink\UE5.5\`. Artists then load the same binaries.

## 2. Network

On a single machine, everything works with defaults.

On a stage network with several machines:

1. Pick one subnet for Live Link traffic. Wired gigabit or better, with no Wi-Fi in the path.
2. **On each Unreal machine**: Project Settings → UDP Messaging. Set *Unicast Endpoint* to that machine's IP with port `6666` (for example `192.168.1.20:6666`). Leave the multicast settings at their defaults unless IT requires otherwise.
3. **Providers find Unreal by static endpoints:**
   * MotionBuilder: in the Unreal Live Link device settings, add each Unreal machine as a static endpoint.
   * C / Python tools: `UnrealLiveLink_AddStaticEndpoint("192.168.1.20:6666")`, or `ull-studio play --static-endpoint 192.168.1.20:6666`.
4. Open UDP 6666 (and the multicast group 230.0.0.1:6666 if you use multicast) on the host firewall of every machine.

## 3. Naming conventions

Give each source a provider name and each subject a name that both stay stable across days. Unreal Live Link presets and Animation Blueprints refer to them by name.

| Kind | Provider | Subject examples |
| --- | --- | --- |
| MotionBuilder | `Mobu_<host>` | `HERO_Char`, `HERO_Skel`, `SHOTCAM` |
| Mocap solver | `Mocap_<volume>` | `HERO_body`, `VILLAIN_body` |
| Face | `Face_<performer>` | `HERO_face` (basic role, blendshape curves) |
| Virtual camera | `VCam_<operator>` | `VCAM_A` |
| Take playback | `Playback_<stage>` | as recorded |

Save a **Live Link Preset** in Unreal per stage setup, so a restart brings back every source and subject.

## 4. Timecode and genlock

* Feed house timecode to the Unreal machines. Use a Timecode Provider in Project Settings, such as AJA, Blackmagic or LTC.
* MobuLiveLink sends MotionBuilder's timecode with each frame.
* C / Python tools fill `UnrealLiveLink_Metadata.timecode`. `ull-studio` does this from the take's start timecode and frame rate, drop-frame included.
* In Unreal, set each Live Link source's evaluation mode to **Timecode** (rather than Latest) once timecode is flowing, so that subjects from different providers line up on the same frame.

## 5. Recording

* **In Unreal**: use Take Recorder with Live Link sources. That produces animation sequences on the Unreal side, with the timecode they arrived with.
* **Outside Unreal**: use `ull_studio.TakeRecorder` in the tool that produces the data. Save one take per shot and replay it with `ull-studio play`. Previs, lighting and rendering teams can then work without the stage or MotionBuilder running.

## 6. Developing and testing tools without Unreal

Build with CMake (mock enabled by default) and point tools at the mock shared object. Each call is written as JSON lines to `$UNREAL_LIVE_LINK_MOCK_LOG`:

```bash
UNREAL_LIVE_LINK_MOCK_LOG=calls.jsonl ull-studio play take.json --library build/mock/libUnrealLiveLinkMock.so --no-realtime
```

Use this in CI and for testing tools on machines with no Unreal license.

## 7. Troubleshooting

| Symptom | Check |
| --- | --- |
| Source never appears in Unreal | Firewall on UDP 6666. Unicast/static endpoints match the IPs on both sides. Provider started (`StartLiveLink`). |
| Source appears, subject shows no data | The structure call (`Set*Structure`) must come before frames. Changing bones needs a new `SetAnimationStructure`. |
| Character explodes or collapses | Rotations are quaternions `(x, y, z, w)`. Identity is `(0, 0, 0, 1)`, not all zeros. Bone order must put parents before children. |
| Subjects drift relative to each other | Switch the sources to Timecode evaluation and confirm that each tool sends timecode. |
| `UNREAL_LIVE_LINK_WRONG_VERSION` | The UBT-built shared object and this repository's headers come from different API versions. Rebuild both from one checkout. |
