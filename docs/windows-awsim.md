# Windows-native AWSIM preparation

Selected by the user on 2026-10-27 after the Linux binary failed to select a Vulkan
device inside WSL. Autoware remains in the built Linux container. This is a source-built
Windows experiment, not the checksum-identical Linux release executable. The pinned source
includes Windows Ros2ForUnity and Robotec GPU LiDAR plugins; its setup guide primarily
documents Ubuntu, so compilation and runtime behavior must still be tested.

## Prepared inputs

| Input | Identity / location |
| --- | --- |
| AWSIM | Tag `v2.0.1`, commit `9e55528131a1df8de703d997518251491cb4adf6` |
| Source checkout | `artifacts/AWSIM` (ignored by Git) |
| Upstream Editor metadata | `6000.0.34f1`, revision `5ab2d9ed9190`; retained as source provenance, not the install target |
| Windows build Editor | `6000.6.7f1`, revision `b22767f04f04`; user-selected installed version, migration test underway |
| Unity Hub | Installed through `Unity.UnityHub` winget package; version 3.22.4.65535 observed |
| Map package | Official v2.0.0 `Shinjuku.unitypackage`, 1,474,063,052 bytes |
| Map SHA-256 | `fa1be2383899505ccfb4f966e10ce391b0f6ff122fa2cc13ded33874e7d359c9` |
| Scene | `Assets/Awsim/Scenes/AutowareSimulationURPDemo.unity` |
| Render configuration | URP, matching the lightweight demo's pipeline; Windows executable and settings recorded separately |

The source has no tracked LFS objects (`git lfs ls-files` returned no entries); its map
assets are distributed as a separate Unity package. No LFS hydration is required for this
checkout. Do not copy/publish upstream documentation into this repository; consult the
ignored source checkout for its setup and SRP instructions.

## Terminal commands

Run from the DriveGuard root in visible PowerShell terminals:

```powershell
.\host\prepare-windows-awsim.ps1
.\host\fetch-windows-awsim-assets.ps1
```

These steps have completed: pinned source cloned and map package checksum verified.
Unity Hub installation was run visibly with:

```powershell
winget install --id Unity.UnityHub --exact --source winget
```

The account step must be completed by the user in Hub: sign in, activate the license
appropriate to the user's account. The selected Editor **6000.6.7f1** is installed.
Earlier 6000.0.58f2 instructions are superseded after Hub reported a package-signature
validation bug and the user selected the installed updated version instead.
The earlier 6000.0.34f1 instruction is superseded: Unity reports that builds from that
version are affected by CVE-2025-59489. See the [official advisory](https://unity.com/security/sept-2025-01).
This is a deliberate Unity 6.6 migration in the ignored build checkout; it does not
change the AWSIM source commit. Unity will update local project metadata during import.
Do not put account credentials or license files in the repository. The build helper uses
the Mono backend, so it does not intentionally require Visual Studio IL2CPP build support.

Once the Editor is installed/activated and this project is closed in any interactive Editor:

```powershell
.\host\build-windows-awsim.ps1
# If installed somewhere else:
# .\host\build-windows-awsim.ps1 -EditorPath 'D:\Unity\6000.6.7f1\Editor\Unity.exe'
```

The helper checks the source commit, Editor version and map checksum; copies the
DriveGuard-owned C# helper into the ignored checkout; imports Shinjuku with Unity's
documented `-importPackage` command; selects URP and Mono; then builds for Win64.
ImportMap, Configure and Build use separate batch invocations and logs. Configure and Build
require an imported map material to load successfully, so a successful process exit alone
cannot incorrectly mark an absent map as ready. See the
[Unity command-line reference](https://docs.unity.com/en-us/engine/6000.0/manual/unity-editor/command-line-arguments/editor).
It changes only the build checkout, preserving the main Linux pins and patches.
Unity output streams to the terminal and is retained under
`artifacts/phase1/windows-build-<timestamp>`. The executable goes under
`artifacts/windows-player/<timestamp>/AWSIM.exe`. A distinct `build-manifest.json` records
provenance; `manifest.json` and `packages-lock.json` retain Unity's package metadata.
The full tracked `migration.diff` includes graphics assets and generated input code as well
as RGL changes. The actual C# helper is copied beside the logs. Unity-generated metadata
and imported package assets remain local.

PowerShell syntax checks passed. On 2026-10-31 a visible build invocation started with
6000.6.7f1; logs are under `artifacts/phase1/windows-build-20261031T194045Z`. Unity began
updating packages, including Cinemachine 2.10.3 -> 6.6.0 and URP/HDRP 17.0.3 -> 17.6.0.
These changes must be treated as a dependency migration; the pinned source commit alone
does not identify the effective project. Preserve package manifests, the full migration
diff and compatibility fixes with the build evidence.

The first attempt failed on eight obsolete `GetInstanceID()` calls in the RGL plugin.
Replacing the calls alone exposed forbidden `EntityId`-to-`int` conversions. The complete
`host/unity-patches/0001-unity66-entity-id.patch` uses `GetEntityId()` and full `EntityId`
types for managed cache keys, fields and constructors, preserving identity without hashes
or truncation. Native pointer contracts are unchanged. The helper applies the patch
idempotently only to the ignored Windows checkout. Runtime ID sharing still requires validation.
Failed Editor exits can leave a stale lock; the helper removes it only when no Editor is
running and an exclusive file-open succeeds. Retry
`artifacts/phase1/windows-build-20261031T195228Z` failed before the type migration.
Attempt `windows-build-20261031T200159Z` passed initial C# compilation (exit 0) after the
full patch and correction of the helper backend enum to `ScriptingImplementation.Mono2x`.
Configure exited successfully but its inline package import did not produce the expected
Shinjuku directory/material. That player attempt was deliberately stopped (exit -1).
Retry `windows-build-20261031T201114Z` uses the separate CLI import and required-asset
gates. ImportMap, Configure and Build all passed (exit 0; BuildReport Success), including
the material-load check. The executable is `artifacts/windows-player/20261031T201114Z/AWSIM.exe`.
Do not start another Editor during a build. Console output can be followed
in VS Code's integrated PowerShell:

```powershell
Get-Content .\artifacts\phase1\windows-build-console-current.log -Tail 30 -Wait
```

## Repeatable bounded startup check

Run from VS Code's integrated PowerShell:

```powershell
.\host\check-windows-awsim.ps1 -BuildManifest .\artifacts\phase1\windows-build-20261031T201114Z\build-manifest.json
```

This checks the executable hash, launches for 60 seconds with graphics enabled, domain 42,
localhost only and `RMW_IMPLEMENTATION=rmw_cyclonedds_cpp`, streams the log, records
startup markers/errors, and stops its player automatically. It restores the caller's ROS
environment afterward. It is a startup check, not a Windows/WSL networking test.

The check passed on 2026-10-31:
[runtime report](../artifacts/phase1/windows-runtime-20261031T202909Z/runtime.json),
[player log](../artifacts/phase1/windows-runtime-20261031T202909Z/Player.log).
Observed Direct3D 12 on RTX 4050, RGL 0.18.0 and standalone ROS 2 Humble with Cyclone DDS.
No matched fatal exception or early exit occurred. An earlier startup defaulted to Fast DDS;
the explicit Cyclone selection also works. Neither player is left running. Native sensor
delivery, detailed resource-sharing behavior, visual map quality and driving remain open.

## Windows-to-WSL clock and LiDAR check

```powershell
python setup.py --only dds
# In another VS Code terminal, to follow background work:
python setup.py --watch
```

The default is Cyclone DDS **TCP**, domain 42, using Windows localhost forwarding to a
container receiver on TCP port 19542. The Windows participant initiates the connection
and has no TCP listener. This uses the existing
[WSL localhost forwarding](https://learn.microsoft.com/en-us/windows/wsl/networking)
and the DDS [TCP transport configuration](https://raw.githubusercontent.com/eclipse-cyclonedds/cyclonedds/0.10.5/etc/cyclonedds.xsd).
No firewall rule/default, WSL configuration or reference Linux `cyclonedds.xml` is changed.
The user's decision is to keep the firewall unchanged; the prepared firewall helper was
previewed only and is not part of the setup chain.

The check passed in `windows-wsl-dds-20261031T212537381265Z`:
[report](../artifacts/phase1/windows-wsl-dds-20261031T212537381265Z/report.json),
[topics/QoS/samples](../artifacts/phase1/windows-wsl-dds-20261031T212537381265Z/topics.json).
It received 161 clock samples with advancing simulation time and 3 nonempty LiDAR samples;
the last cloud had 27075 points, 649800 data bytes and frame `velodyne_top`. Discovery
captured 26 topics and 13 services. Both test processes stopped after capture; the existing
container remains running. The initial TCP port-conflict attempt is retained separately.

Per-run Windows/Linux DDS XML files, player/native/DDS logs and JSON reports are kept
under `artifacts/phase1/windows-wsl-dds-<timestamp>/`. Windows config uses a plain `C:/...`
path: the bundled library's native API rejected `file:///C:/...` but accepted the path
and inline XML. WSL commands use `--exec` with Linux path conversion for Docker copies.
The helper fails early on native player initialization errors and requires actual samples
rather than accepting topic names alone. It refuses to start alongside an existing AWSIM player.

This is a short receiver proof. Do not apply its fixed TCP listen port unchanged to every
Autoware process: those processes need a compatible transport/port/discovery arrangement.
Steady rates, latency, drops, additional sensor payloads, control delivery and driving still
need qualification. Record TCP as an experimental platform condition in comparisons.
The helper's optional `--transport udp` mode is diagnostic; direct UDP delivery did not
pass under the current unchanged firewall policy.

## Sustained delivery check (user-run liveness test passed)

From VS Code PowerShell at the repository root:

```powershell
.\.venv\Scripts\python.exe setup.py --only dds-sustained
```

This observes for 120 seconds instead of stopping after the first three LiDAR samples.
It records receive counts, wall-time receive rates, maximum receive gaps, final silence,
clock advancement gaps and backward clock steps. The liveness criteria require advancing
clock, nonempty LiDAR, both receive spans covering at least half the observation window,
no backward clock step, and no receive/clock-advancement stall exceeding 5 seconds.
These are explicit provisional liveness thresholds, not calibrated performance or drop-rate
requirements. The setup bar and receiver counts remain visible; the helper stops the
test player afterward and leaves firewall rules unchanged. Startup can add time beyond
the 120-second observation window. Inspect `report.json` and `topics.json` in the printed
evidence directory before advancing to Autoware integration.

The user ran this mode in VS Code PowerShell and supplied terminal evidence showing
`DDS PASS: sustained clock/LiDAR liveness criteria met` and completion after 2:31 total
elapsed time. The saved [JSON report](../artifacts/phase1/windows-wsl-dds-20261101T030557303854Z/topics.json)
was then reviewed directly: 10601 clock messages at approximately 96.73 Hz and 1113
LiDAR messages at 10.32 Hz over their receive spans. Maximum receive gaps were 0.0602
and 0.1621 seconds, with no recorded backward clock step. These receiver-side rates
do not establish end-to-end latency or a calibrated drop rate. No agent terminal commands
were used for this review.

## Next: separate-process Autoware transport gate (prepared, not executed)

Run the user-terminal lint and bridge check in [config/dds/README.md](../config/dds/README.md).
The new `autoware-bridge` setup stage tests a candidate TCP-42 to UDP-43 adapter with
two separate receiver processes and a harmless reverse canary. It does not enable vehicle
commands or launch Autoware. This is the next gate before a persistent Autoware session.
The user subsequently ran the bridge check successfully; saved reports confirmed both
UDP receivers and the reverse canary. The next prepared gate is `autoware-startup`; see
[transport startup instructions](../config/dds/README.md). It enables command forwarding
and observes a bounded headless stack session without issuing route/engagement requests.
New startup/supervisor code remains unexecuted and unlinted until the user runs it in
VS Code PowerShell. The stage performs container Python compilation and shell syntax
checks before GPU work. The tracker and animated view retain the pending-execution label.

## Remaining runtime gates after the bounded DDS check

1. Launch the Windows executable from a visible terminal without a sourced ROS installation.
   Save Unity's player log and confirm native GPU rendering, a loaded map, and functioning
   sensors. Verify plugin dependencies rather than treating a visible window as success.
2. Inspect the active WSL networking mode and both hosts' addresses. Existing `cyclonedds.xml`
   binds to Linux `lo`; it is not a ready-made Windows-to-WSL DDS configuration.
3. Create separate host-specific DDS configs with matching domain/RMW and verified peers.
   Determine actual Windows firewall requirements; do not disable the firewall broadly.
4. Capture the actual simulator topics and QoS from Autoware's container before engagement.
   Measure sensor delivery and clock behavior. A Windows simulator plus Linux stack is a
   new platform condition and must be recorded in result provenance.
5. Run the manual baseline gate, then proceed with automated adapter/relay work. Keep the
   Windows experiment's evidence separate from later native Linux/cloud qualification.
