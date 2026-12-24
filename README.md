<img width="1024" height="573" alt="image" src="https://github.com/user-attachments/assets/6d52c2a9-9863-41e2-aae6-dfdf0e240af0" />
<img width="1024" height="573" alt="image (1)" src="https://github.com/user-attachments/assets/542e2586-fb6a-46cd-af21-59aea83d9739" />
<img width="1024" height="573" alt="image" src="https://github.com/user-attachments/assets/ee302a48-fefa-42ef-b7d2-b6bc5ad0d528" />
<img width="1024" height="573" alt="image (1)" src="https://github.com/user-attachments/assets/adb8d1ce-476a-4b79-9f64-3b41c9fa54d3" />
# FlowClean

A lightweight, minimalist Windows desktop utility that automatically organizes your messy `Downloads` folder in real time—built with a modern liquid-glass interface.

## Features

- **One-Click & Auto-Watch Modes:** Clean your entire `Downloads` folder instantly or leave Auto-Watch running silently in the background to sort new files as soon as they finish downloading.
- **Smart File Sorting:** Automatically categorizes files into `Images`, `Videos`, `Audio`, `Documents`, `Installers`, `Archives`, and `Other`—while safely ignoring incomplete browser downloads (`.crdownload`, `.part`, `.tmp`) and avoiding filename overwrites.
- **Liquid-Glass UI:** Features native Windows frosted-glass translucency with live **Dark**, **Light**, and **System** theme switching.
- **Ultra-Lightweight:** Built with Python and CustomTkinter so it uses minimal RAM and CPU, even on older or budget Windows PCs.
- **Zero Setup Required:** Runs as a standalone `.exe` with no installation or background bloatware.

## Quick Start

1. Download the latest **`FlowClean.exe`** from the [Releases](../../releases) page.
2. Double-click `FlowClean.exe` to launch *(if Windows SmartScreen appears, click **More info → Run anyway**)*.
3. Click **Clean Now** for an instant cleanup, or toggle **Auto-Watch** to keep your folder organized automatically.

## Run From Source

```bash
git clone https://github.com
cd FlowClean
pip install customtkinter pywinstyles
python organizer.py
```

## Build Standalone `.exe`

```bash
pip install pyinstaller pillow
pyinstaller --noconsole --onefile --distpath . --icon=logo.png --collect-all customtkinter --name "FlowClean" organizer.py
```

## License

Free and open-source under the MIT License.
