# Local WSL memory mitigation candidate

The failed startup's exact-boot kernel journal confirms global OOM at
2026-11-01 05:39:33 UTC with zero free swap (2 GiB total). The kernel killed host
PID 2059, `component_conta`, in the DriveGuard Docker cgroup. A separate container
segfaulted in `librclcpp.so` seven seconds later; its cause is not established.

`local-memory.wslconfig` proposes 8 GB swap and leaves the RAM allocation at its
existing default. This is an experimental capacity mitigation, not proof of
sustained operation or real-time performance. It does not fix sensor configuration;
the separately prepared simulator overlay addresses that launch path.

The candidate is not installed or applied automatically by `setup.py`.
Microsoft documents the global `.wslconfig` swap setting and WSL restart requirement:
https://learn.microsoft.com/en-us/windows/wsl/wsl-config

Apply from the repository's VS Code PowerShell terminal only when ready to stop
all running WSL distributions and the DriveGuard container. The guard preserves any
configuration created since inspection; it deliberately refuses to overwrite it.

```powershell
$wslConfigPath = Join-Path $env:USERPROFILE '.wslconfig'
if (Test-Path -LiteralPath $wslConfigPath) {
    throw 'Existing .wslconfig found; review and merge instead of overwriting it.'
}
Copy-Item -LiteralPath .\config\wsl\local-memory.wslconfig -Destination $wslConfigPath -ErrorAction Stop
wsl.exe --shutdown
wsl.exe -d Ubuntu-22.04 --exec free -h
```

Review that `Swap` is approximately 8 GiB before another bounded Autoware startup.
These commands have not been run by the agent. Keep the resulting configuration
and memory output as evidence; swap availability alone does not qualify startup.

To revert a file created by these exact commands, first verify its contents still
match this candidate, then remove that specific user-profile file and restart WSL.
Do not remove it if another application or user has added settings.
