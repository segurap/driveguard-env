# WSL graphics investigation — 2026-10-27

The user requested further local investigation without requiring a Unity account or cloud
GPU. Windows-native build preparation remains available but is not the current experiment.

> **Note:** this investigation is concluded. The one-off probe scripts referenced below
> (`host/diagnose-wsl-graphics.sh`, `host/probe-mesa-dozen.sh`, `host/retest-wsl-graphics.sh`,
> `host/update-wsl-graphics.ps1`, and related probe Dockerfiles) were removed from version
> control and are retrievable from git history if the investigation is ever reopened.

## Findings from commands, not hardware guesses

| Probe | Observation | Meaning |
| --- | --- | --- |
| Host default `glxinfo -B` | `llvmpipe`, accelerated: no | Ubuntu's default OpenGL selection uses software |
| Host with `GALLIUM_DRIVER=d3d12` and NVIDIA adapter selection | `D3D12 (NVIDIA GeForce RTX 4050 Laptop GPU)`, accelerated: yes, GL 4.2 | Hardware OpenGL is available through WSLg |
| Host `vulkaninfo --summary` | CPU `llvmpipe` only | Hardware Vulkan is absent from the installed ICD set |
| Original container | `/dev/dxg` and `libdxcore.so` available, `libd3d12.so` missing | CUDA enumeration did not prove full WSLg graphics forwarding |
| Disposable container with WSLg mounts | Accelerated NVIDIA OpenGL works; Vulkan still CPU-only | Mount/library correction fixes OpenGL, not the missing Vulkan translation driver |
| AWSIM with `-force-glcore` and corrected mounts | Unity: `Forced GfxDevice 'OpenGL Core' was not built from editor, shaders will not be available`; exit 139 | Prebuilt lightweight binary cannot use this OpenGL workaround |

The laptop GPU is not shown to lack Vulkan support. The observed gap is the Linux/WSL
driver path exposed to this application. No VRAM exhaustion was established by these tests.
`nvidia-smi`, X connectivity, GL acceleration and Vulkan device creation are separate gates.

## Reproduce in visible terminals

```powershell
wsl -d Ubuntu-22.04 -u root -- bash /mnt/c/Users/sanke/OneDrive/Documents/UFM_MSAI/CIS-553/Drivegaurd/host/diagnose-wsl-graphics.sh --install-tools
wsl -d Ubuntu-22.04 -u root -- bash /mnt/c/Users/sanke/OneDrive/Documents/UFM_MSAI/CIS-553/Drivegaurd/host/probe-wsl-container.sh
wsl -d Ubuntu-22.04 -u root -- bash /mnt/c/Users/sanke/OneDrive/Documents/UFM_MSAI/CIS-553/Drivegaurd/host/probe-awsim-opengl.sh
```

The last command is a bounded experiment, not a recommended simulator launch. It uses a
disposable container and the existing Linux executable. Exit 124 would mean timeout, not
success; the observed run failed earlier with exit 139. The pinned runtime image and host
driver packages were not replaced. Only host diagnostic utilities were installed.

Evidence is retained in Git-ignored artifacts:

- `artifacts/phase1/wsl-graphics-20261027T105133Z.log`
- `artifacts/phase1/wsl-container-graphics-20261027T105453Z.log`
- `artifacts/phase1/awsim-opengl-20261027T105614Z/Player.log`

## Next experimental path: Mesa Dozen

Mesa's `microsoft-experimental` Vulkan driver (Dozen / `dzn`) translates Vulkan into
D3D12. It is not installed in the current Ubuntu 22.04 ICD set. Test it in its own Docker
layer before considering any persistent configuration change; no third-party graphics PPA
or Linux NVIDIA kernel driver is installed in WSL by this experiment.

Official Mesa 26.2.2 source was downloaded from `archive.mesa3d.org`. Its locally recorded
SHA-256 is `eeb29ca7e56cfaa8e8a79538dcf834e3b18e501c31bef5145e959ea437cc4216`.
This records the downloaded input; it is not a claim of independent signature verification.
The source wrap pins Microsoft's DirectX-Headers v1.619.1. Build uses two compiler jobs,
installs into `/opt/mesa-dozen` inside a separate `driveguard-dozen-probe` image, and selects
its ICD only for the disposable probe process. Reference Autoware and AWSIM pins stay intact.

```powershell
wsl -d Ubuntu-22.04 -u root -- bash /mnt/c/Users/sanke/OneDrive/Documents/UFM_MSAI/CIS-553/Drivegaurd/host/inspect-mesa-dozen.sh
wsl -d Ubuntu-22.04 -u root -- bash /mnt/c/Users/sanke/OneDrive/Documents/UFM_MSAI/CIS-553/Drivegaurd/host/probe-mesa-dozen.sh
```

Result: Mesa 26.2.2 built successfully, but the hardware probe failed with
`ID3D12DeviceFactory::CreateDevice failed` / `VK_ERROR_INITIALIZATION_FAILED` (exit 1).
A second isolated image applied one diagnostic patch to select Mesa's existing legacy
`D3D12CreateDevice` path. That also failed device initialization (exit 1). Neither image
has been promoted to the runtime. Evidence:

- `artifacts/phase1/mesa-dozen-20261027T105928Z.log`
- `artifacts/phase1/driveguard-dozen-legacy-probe-20261027T110536Z.log`

The legacy test can be repeated with `host/probe-mesa-dozen.sh --legacy`. Its patch lives
under `host/graphics-patches`, outside the Autoware patch tree so the installer cannot
accidentally apply it to an Autoware source repository.

Installed WSL reports 2.6.3.0, kernel 6.6.87.2-1, WSLg 1.0.71, Direct3D
1.611.1-81528511, and Windows 10.0.26300.9711. Next compatibility experiment is an
official WSL update followed by restart and repeat probes. Restart interrupts active
shells/containers, so approval was requested before that step. No WSL update, shutdown,
Windows driver replacement or persistent graphics override has been performed here.

Prepared visible command (run only after approving session interruption):

```powershell
.\host\update-wsl-graphics.ps1 -Restart
```

An update may not resolve the driver issue. Do not call this a Vulkan fix until
`vulkaninfo` creates a real hardware device successfully. Even that would still require
AWSIM rendering, sensor publication and performance tests before closing Phase 1.

## Approved WSL update and retest

The user approved the interruption. `host/update-wsl-graphics.ps1 -Restart` ran in a
visible terminal; WSL updated and Ubuntu restarted. Verified versions afterward:

| Component | Before | After |
| --- | --- | --- |
| WSL | 2.6.3.0 | 3.0.3.0 |
| Kernel | 6.6.87.2-1 | 6.18.54.1-1 |
| WSLg | 1.0.71 | 1.0.79 |
| Direct3D | 1.611.1-81528511 | Unchanged |
| DXCore | 10.0.26100.1 | Unchanged |

`host/retest-wsl-graphics.sh` restored host prerequisites and repeated the diagnostics.
Both Dozen paths still returned exit 1 with `VK_ERROR_INITIALIZATION_FAILED`: the
default factory failed `CreateDevice`, and the legacy path failed `D3D12CreateDevice`.
The update therefore did not solve Vulkan access. No second AWSIM attempt was made
against a failed device probe, and no experimental driver was promoted to the runtime.

Post-update evidence:

- `artifacts/phase1/wsl-graphics-20261027T214051Z.log`
- `artifacts/phase1/driveguard-dozen-probe-20261027T214053Z.log` and matching `.exit`
- `artifacts/phase1/driveguard-dozen-legacy-probe-20261027T214059Z.log` and matching `.exit`

Further Windows/NVIDIA driver compatibility investigation is possible but has not been
shown to fix this setup. Do not infer that another rebuild of the same AWSIM executable
will resolve device creation. Offline DriveGuard implementation remains available while
the simulator gate is open.

## Primary references

- [Microsoft WSLg container GPU forwarding](https://github.com/microsoft/wslg/blob/main/samples/container/Containers.md)
- [Microsoft WSL GUI acceleration](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps)
- [Mesa 26.2.2 release notes](https://docs.mesa3d.org/relnotes/26.2.2.html)

Microsoft's container example motivated the missing-library test; measured GL success does
not imply Vulkan success. Mesa's own option name marks the selected driver experimental.
