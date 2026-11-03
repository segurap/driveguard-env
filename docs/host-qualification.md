# Local host qualification — 2026-10-24

**2026-10-26 update:** The user selected local development first and cloud later. The
reference-profile comparison below is historical capacity evidence, not a hard eligibility
gate. Proceed with measured local build/runtime tests; see [local-to-cloud.md](local-to-cloud.md).

Docker Engine/Compose and NVIDIA Container Toolkit are now installed inside WSL. A
temporary GPU-enabled Ubuntu 22.04 container successfully reported the RTX 4050 and
driver 581.32. Thus the older Docker-missing observation below is resolved. CUDA inference,
container graphics, pinned build and end-to-end simulator behavior still require verification.

**2026-10-27 runtime result:** image build succeeded and the container started. GPU
enumeration, X display and DDS network/buffer preflight passed. AWSIM then failed to
select a Vulkan physical device: Unity listed only `llvmpipe` and fell back to software
OpenGL, producing unsupported-shader errors. The sensor graph was absent. This is a
graphics-path failure, not evidence that the laptop ran out of VRAM. The full Unity log
and ROS manifest are retained under `artifacts/phase1/runtime-20261027T102702Z`.
Autoware was not launched without AWSIM sensors. The v2.0.1 official assets were checked;
neither is a Windows-native executable package. A Windows build from pinned source would
require Unity setup and cross-Windows/WSL DDS configuration (the existing loopback-only
CycloneDDS file must not be assumed to work across those hosts).

Decision: **does not meet the full AWSIM/Autoware reference profile**. Qualification was
attempted on this machine as requested; no simulator build or baseline run was performed.
Windows remains suitable for offline core development. WSL GPU/display discovery succeeds,
but that alone does not qualify Unity rendering, CUDA inference or the complete stack.

| Check | Observed result | Assessment |
| --- | --- | --- |
| Windows | Windows 11 Home, 10.0.26300 | Editing host |
| Ubuntu | WSL2 Ubuntu 22.04.5, kernel 6.6.87.2 | Available; not a native Ubuntu qualification |
| GPU | RTX 4050 Laptop, 6141 MiB, driver 581.32; visible in WSL | Below required 8 GB VRAM |
| Windows RAM | 16,208,592 KiB usable (~15.5 GiB) | Limited headroom for full stack plus Windows |
| WSL RAM | ~7.5 GiB total, ~6.8 GiB available at inspection | Below reference memory; also below reported ~9 GB build peak |
| WSL swap | 2 GiB | Does not replace VRAM or runtime RAM qualification |
| Disk | ~480.5 GiB free on checkout filesystem; WSL ext4 reports ~950 GiB virtual free | Check physical storage backing; virtual disk numbers do not add physical capacity |
| GPU bridge | `/dev/dxg` exists; WSL `nvidia-smi` succeeds | GPU enumeration passed, rendering/inference untested |
| Display | WSLg, `DISPLAY=:0`, X0 socket; `xdpyinfo` connects | X connection passed; Vulkan/Unity untested |
| Docker | Missing in Windows PATH and WSL PATH | Container path unavailable |
| ROS / Autoware / AWSIM | No discovered CLI or expected home installation directories | Not installed at inspected locations |
| DDS loopback | No MULTICAST flag on `lo` | Host prerequisite unmet |
| DDS receive buffer | `rmem_max=212992` | Repository expects 2147483647; prerequisite unmet |
| Python | WSL Python 3.10.12 | Available; core checks in WSL not yet run |

Raw evidence (Git-ignored):

- `artifacts/phase1/windows-host-2026-10-24/manifest.json`
- `artifacts/phase1/wsl-host-2026-10-24/manifest.json`

WSL was started for read-only inspection. No Docker installation, WSL memory configuration,
kernel network configuration, driver changes, model downloads or simulator build was made.

## Path forward

For the stated acceptance gate, select a supported GPU host with >=8 GB VRAM and adequate
RAM, qualify it with the runbook, then capture a real manual baseline. This machine's VRAM
cannot be raised through WSL configuration. Increasing WSL RAM on this 16 GB laptop also
reduces Windows headroom and does not resolve the GPU shortfall.

A reduced-resource experiment on this laptop is a separate path: install container tooling,
verify WSLg Vulkan/NVIDIA rendering, choose a realistic RAM/swap budget, and profile AWSIM
plus Autoware before accepting it as usable. Reduced graphics or disabling RViz may help,
but neither establishes full support or guarantees sufficient VRAM. Do not change detector
models, sensors or source pins merely to fit memory and then compare those results as if
they used the unchanged reference environment. Keep such runs explicitly experimental.

Configuration selection can proceed independently: A/B profiles are defined under
`config/autoware`, with effective runtime application still pending.
