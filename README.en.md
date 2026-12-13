# PcPartnerDesk

[简体中文](README.md) · **English** · [Test results](docs/validation.md) · [GPL v3](LICENSE)

See your computer’s CPU, GPU, memory, and network activity on a small display at your desk. Manage **ET700** and **Raspberry Pi Pico W** displays from one window. Give each display its own theme and choose which computer it monitors first. With compatible firmware, the displays keep their clocks, calendars, and weather up to date over Wi-Fi even when your computer is off.

![Dashboard with an ET700 preview in Oat and Sage, device status on the right, and four computer metrics below](docs/images/dashboard.png)

*These screenshots show the native desktop app with sample devices, weather, and metrics. The interface is in Chinese. The instructions below include the labels you’ll see on screen.*

## Quick start

### Windows 11 · x64 installer

[Download v2.0.0-rc.2](https://github.com/changBin-x/PcPartnerDesk/releases/tag/v2.0.0-rc.2) · [Changelog in Chinese](CHANGELOG.md)

Download `pcpartnerdesk-2.0.0-rc.2-windows-x64-setup.exe` and `SHA256SUMS`. The installer is unsigned. In PowerShell, run these commands in the download folder and check that the hashes match before installing.

```powershell
(Get-FileHash .\pcpartnerdesk-2.0.0-rc.2-windows-x64-setup.exe -Algorithm SHA256).Hash
Get-Content .\SHA256SUMS
```

Exit the previous version from the system tray before upgrading. Double-click the installer and follow the English wizard. It installs Python and Qt with the app for the current user under `%LOCALAPPDATA%\Programs\PcPartnerDesk` by default. Open **电脑桌面伴侣** from the Start menu. Uninstalling keeps your settings.

### Ubuntu 24.04 · amd64 package

[Download v2.0.0-rc.1](https://github.com/changBin-x/PcPartnerDesk/releases/tag/v2.0.0-rc.1) · [Changelog in Chinese](CHANGELOG.md)

Download the `.deb` and `SHA256SUMS` to the same directory. Quit any running companion app or metrics service, then run these commands there.

```sh
sha256sum -c SHA256SUMS &&
sudo apt install ./pcpartnerdesk-2.0.0-rc.1-ubuntu24.04-amd64.deb
pcpartnerdesk
```

### Run from source

Ubuntu ARM64 still needs testing on hardware.

To run from source, install Git and Python 3.10 or later. If you already have the source, open the repository root and skip to your platform below.

```sh
git clone https://github.com/changBin-x/PcPartnerDesk.git
cd PcPartnerDesk
```

#### Ubuntu

```sh
python3 -m venv ../desk-venv
../desk-venv/bin/python -m pip install '.[desktop]'
../desk-venv/bin/pcpartnerdesk
```

#### Windows 11 · PowerShell

This example uses Python 3.12.

```powershell
py -3.12 -m venv ..\desk-venv
..\desk-venv\Scripts\python.exe -m pip install ".[desktop]"
..\desk-venv\Scripts\pcpartnerdesk.exe
```

**You can try the app without hardware.** Open the device picker in the upper right and choose **ET700 · 本地预览** or **Pico W · 本地预览** (local preview). Explore the pages and themes for either display. To build a native installer, see [Packaging](packaging/README.md).

## Connect your first display

ET700 requires firmware with Desk pairing. Pico W requires command set 3 or later. If it is already on your network, start at step 2.

1. **Set up Wi-Fi.** Open **网络配网** (Wi-Fi setup). Follow the phone QR instructions or connect your computer to the device hotspot. Pico W also supports USB setup. The destination network must support 2.4 GHz. Switching to a hotspot temporarily disconnects your computer from Wi-Fi. The wizard tries to restore the previous connection afterward. Only use an open hotspot in a trusted environment because setup credentials travel in plain text.
2. **Discover the display.** Connect the computer and display to the same local network. In **我的设备** (My devices), click **发现** (Discover) and select the display.
3. **Pair.** On ET700, hold **返回** (Back) for about 1.5 seconds and check the first eight characters of the fingerprint. For Pico W, click **请求配对** (Request pairing) on the computer. Enter the six-digit code shown on the display and click **确认配对** (Confirm pairing).
4. **Check the connection.** Return to **监控台** (Dashboard). Check that your device is selected and marked **在线** (Online). Desk draws the preview locally and reads weather from the ET700. Click **取帧** (Capture frame) to see the actual ET700 screen.

| My devices | Pico W theme preview |
| --- | --- |
| [![Two paired displays and controls for the ET700 name, brightness, and settings](docs/images/devices.png)](docs/images/devices.png) | [![Pico W previewing theme D in a dark desktop window while NOVA 01 remains active on the device](docs/images/pico.png)](docs/images/pico.png) |
| Adjust brightness and capture individual frames on the 800 × 480 landscape ET700. | Preview and select themes for the 128 × 160 portrait Pico W from Desk. |

## Preview and apply themes

Open **屏幕主题** (Display themes) and click **对比** (Compare) to view **A Apricot Morning**, **B Terracotta Paper**, **C Oat & Sage**, and **D Obsidian Black** side by side. Pico W also offers **E NOVA 01**. The desktop app can use light mode, dark mode, or the system setting independently of the display theme.

![ET700 theme comparison with Apricot Morning and Terracotta Paper above Oat and Sage and Obsidian Black](docs/images/themes.png)

**Previews stay on your computer.** Click **应用到设备** (Apply to device) to save the theme to the selected display. Desk reads the configuration back to verify the change. If the button is disabled, check that the device is paired and online, its firmware supports themes, and you selected a different theme. If another computer changed the configuration, review the updated settings before applying again.

## Manage computers and metrics

- Pair each computer separately. In **主机管理** (Host management), drag computers into priority order and save, or select a preferred computer. If that computer goes offline, the display can switch to the next available one.
- Each computer can select its GPU and network adapter automatically or use your choices. Available Intel, AMD, and NVIDIA readings depend on the driver. Desk shows GPU utilization and video memory usage separately and displays `N/A` for unavailable readings. On Ubuntu, a local X11 session can supply graphics utilization through NV-CONTROL for some older NVIDIA cards.
- If discovery fails, check for wireless client isolation and open **诊断** (Diagnostics) to check for port conflicts. Only paired, online displays receive metrics. Use ET700’s HTTP metrics channel on trusted networks only.

### Launch options

In **设置** (Settings), enable **关闭窗口后继续采集** to keep collecting metrics after closing the window. These commands use the executable in your virtual environment.

| Command | Behavior |
| --- | --- |
| `pcpartnerdesk` | Open the window or bring the existing one to the front. |
| `pcpartnerdesk --tray` | Start the background service and tray icon without opening the window. |
| `pcpartnerdesk --headless` | Run without Qt. Install just the service with `python -m pip install .`. |
| `pcpartnerdesk --once` | Print one sample. Check computer and network adapter names before sharing it. |
| `pcpartnerdesk --stop` | Stop the service and close the window for the current user. |

### Settings and privacy

Desk keeps its own pairings and preferences. It ignores the former PcPartner settings. On first use, select your network adapter, configure startup preferences and pair each display.

Settings live in `%LOCALAPPDATA%\PcPartnerDesk` on Windows and `$XDG_CONFIG_HOME/PcPartnerDesk` or `~/.config/PcPartnerDesk` on Linux. Keep your configuration directory, pairing credentials, and any firmware containing keys private.

## Project and license

Additional documentation and the interactive prototype are in Chinese.

[Requirements](docs/requirements.md) · [Architecture](docs/architecture.md) · [Test results](docs/validation.md) · [Packaging](packaging/README.md) · [Interactive prototype](https://github.com/changBin-x/PcPartnerDesk/tree/review/ui-v2/docs/ui_preview)

PcPartnerDesk is licensed under the [GNU GPL v3](LICENSE). Third-party components retain their respective licenses.

[GitHub repository](https://github.com/changBin-x/PcPartnerDesk) · [Report an issue](https://github.com/changBin-x/PcPartnerDesk/issues) · [bin_chang@qq.com](mailto:bin_chang@qq.com)
