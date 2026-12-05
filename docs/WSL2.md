# Setup Windows Subsystem for Linux 2 (WSL2)

Run the following command from a Windows Powershell or Powershell prompt with Administrator privileges.

```powershell
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all
```

Install WSL Preview and Ubuntu 24.04 LTS from the Microsoft Store

* [WSL Preview](https://aka.ms/wslstorepage)
* [Ubuntu 22.04](https://apps.microsoft.com/store/detail/ubuntu-22041-lts/9PN20MSR04DW)

## Configuring WSL with Git for Windows (recommended)

Start by installing the [latest Git for Windows](https://github.com/git-for-windows/git/releases/latest) ⬇️

Inside your WSL installation, run the following command to set GCM as the Git credential helper:

```shell
git config --global credential.helper "/mnt/c/Program\ Files/Git/mingw64/bin/git-credential-manager.exe"
```

> **Note**: the location of git-credential-manager.exe may be different in your installation of Git for Windows.

If you intend to use Azure DevOps you must also set the following Git configuration inside of your WSL installation.

```shell
git config --global credential.https://dev.azure.com.useHttpPath true
```

## Enable Systemd

Launch the Ubuntu distribution, then run the following command to enable SystemD.

```shell
cat <<EOF | sudo tee -a /etc/wsl.conf
[boot]
systemd = true
EOF
```

From a CMD prompt, run the following command to stop the WSL engine.

```shell
wsl --shutdown
```

Relauch the Ubuntu distribution.


## Reclaim disk space

Repeated state runs leave old tool versions behind. On WSL2 the distribution lives in a virtual disk (`ext4.vhdx`) that grows when Linux writes data but does not shrink when files are deleted. Running `prune-versions --apply` (or the weekly `maintenance.prune` timer) frees space inside Linux only. Windows sees the space again after the virtual disk is trimmed and compacted.

> **Warning**: `wsl --shutdown` stops **all** distributions and every service running in them (docker, KiroCrew, agentgateway, ...). Run it when the machine is idle, and save or close your work first. Never compact the disk while WSL is running.

### 1. Check the space before

In the WSL shell:

```shell
df -h /
```

In Windows PowerShell (no Administrator needed), list your distributions and note the name (for example `Ubuntu-24.04`):

```powershell
wsl -l -v
```

Find the `ext4.vhdx` of that distribution and show its size. Replace the name with yours:

```powershell
$distro = 'Ubuntu-24.04'
$vhdx = Join-Path (Get-ChildItem HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss | Get-ItemProperty | Where-Object DistributionName -eq $distro).BasePath 'ext4.vhdx'
$vhdx; '{0:N1} GB' -f ((Get-Item -LiteralPath $vhdx).Length / 1GB)
```

If the printed path starts with `\\?\`, remove that prefix before using it in the later steps. Keep the `$vhdx` variable in the same PowerShell window, or copy the path.

### 2. Free space inside Linux

In the WSL shell, run a dry run first, then apply:

```shell
sudo prune-versions
sudo prune-versions --apply
```

Before the `maintenance.prune` state is installed, call the script directly:

```shell
sudo python3 /srv/salt/scripts/prune-versions.py
sudo python3 /srv/salt/scripts/prune-versions.py --apply
```

The script already runs `apt-get clean`, so you do not need to run it yourself.

### 3. Trim the filesystem

In the WSL shell, tell the virtual disk which blocks are now unused:

```shell
sudo fstrim -av
```

### 4. Option A (recommended, one-time): sparse VHD

A sparse VHD gives trimmed space back to Windows automatically, so steps 5 and 6 are no longer needed. Run this once per distribution from Windows PowerShell (no Administrator needed). Check first that your WSL version supports it (`wsl --version`; this machine runs WSL 3.0.5.0, whose `wsl --help` lists `--manage <Distro> --set-sparse <true|false>`):

```powershell
wsl --shutdown
wsl --manage Ubuntu-24.04 --set-sparse true
```

Restart the distribution afterwards. From then on, run `sudo fstrim -av` (step 3) after each cleanup and Windows reclaims the space on its own.

To make every newly created distribution sparse, add this to `%UserProfile%\.wslconfig` (Microsoft lists `sparseVhd` under the `[experimental]` section, default `false`):

```ini
[experimental]
sparseVhd=true
```

> **Note**: Microsoft documents `sparseVhd` as an experimental setting, so its behavior can change between WSL releases. It only applies to newly created VHDs. Existing distributions need `--set-sparse true`.

### 5. Option B: compact with Optimize-VHD

Use this if you do not enable sparse mode and Hyper-V is available. Open PowerShell **as Administrator**. The `Optimize-VHD` cmdlet comes from the Hyper-V PowerShell module (`Get-Command Optimize-VHD` checks that it is present).

```powershell
wsl --shutdown
Optimize-VHD -Path $vhdx -Mode Full
```

Replace `$vhdx` with the full path if you opened a new window. The disk must not be attached, or only attached read-only.

### 6. Option C: compact with diskpart (no Hyper-V)

Open PowerShell or CMD **as Administrator**:

```powershell
wsl --shutdown
diskpart
```

At the `DISKPART>` prompt, replace the path with your `ext4.vhdx`:

```text
select vdisk file="C:\path\to\ext4.vhdx"
attach vdisk readonly
compact vdisk
detach vdisk
exit
```

### 7. Verify

In Windows PowerShell, check the size of the file again:

```powershell
'{0:N1} GB' -f ((Get-Item -LiteralPath $vhdx).Length / 1GB)
```

Restart the distribution (open the Ubuntu terminal or run `wsl -d Ubuntu-24.04`), then in the WSL shell:

```shell
df -h /
```

The script never touches Windows. After `--apply` on WSL2 it prints a reminder of these steps.

Sources:

* [Manage disk space used by WSL](https://learn.microsoft.com/en-us/windows/wsl/disk-space)
* [Advanced settings configuration in WSL (`.wslconfig`, `[experimental]`)](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)
* [Basic commands for WSL](https://learn.microsoft.com/en-us/windows/wsl/basic-commands)
* [Optimize-VHD (Hyper-V)](https://learn.microsoft.com/en-us/powershell/module/hyper-v/optimize-vhd)
