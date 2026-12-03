# ESP32-T4-S3-MicroPython-Template

Welcome to the lab using the ESP32-T4-S3 LilyGO!

This repository serves as a foundation for software engineering projects aimed at the ESP32 hardware.
This document will guide you through the setup process and help you prepare to work with your ESP32 hardware.

The supplied firmware already contains MicroPython and LVGL. You write Python;
you do not compile MicroPython, LVGL, or a GUI library.

---

# Public Transport Information

A touchscreen application that shows public transport information in the Karlskrona area. It runs on the LilyGO T4-S3 and gets its data from the Trafiklab Realtime API and the ResRobot Trip API.

## Getting started

### Prerequisites

- A LilyGO ESP32-T4-S3 board and a USB cable
- Visual Studio Code with the PlatformIO IDE extension (see [How to get started](#how-to-get-started) below)
- A Wi-Fi network with internet access. The board cannot connect to eduroam, so use another network or a phone hotspot.
- A Trafiklab account and an API key for the Trafiklab Realtime API
- A ResRobot account and an API key for the ResRobot Trip API

### Installation

1. Download the repository and open it in Visual Studio Code.
2. Install PlatformIO as described under [How to get started](#how-to-get-started). On Linux, also install the udev rules described there.
3. Add your credentials to `project/secrets.py`:

   ```python
   WIFI_SSID         = "SSID"
   WIFI_PASSWORD     = "PWD"
   TRAFIKLAB_API_KEY = "your_trafiklab_api_key"
   RESROBOT_API_KEY  = "your_resrobot_api_key"
   ```

   Never commit real credentials. `project/secrets.py` is excluded by the supplied `.gitignore`.
4. To add a stop, find its ID with the Trafiklab Stop Lookup API and add it to the `STATIONS` list in `project/main.py`:

   ```python
   STATIONS = [
       ("Campus Grasvik", "740032188"),
       ("Karlskrona Centralstation", "740000230"),
       ("Ronneby Resecentrum", "740000069"),
       ("Bergasa station", "740001537"),
       ("Lyckeby centrum", "740000663"),
       ("Amiralen", "740031800"),
       ("Ronneby Flygplats", "740026045"),
       ("Karlskrona Angoringen", "740031886"),
       ("Karlskrona Handelshamnen", "740020699"),
       ("Karlskrona Mariedal Motellet", "740024915")
   ]
   ```

VS Code may underline `import lvgl as lv` in yellow with "lvgl could not be resolved". This is expected. The module exists in the firmware on the board, not on the computer, and it does not affect the program.

## Building and running

### Uploading to the board

1. Connect the board to the computer with a USB cable.
2. Open the PlatformIO tab and run **Project Tasks > t4s3-micropython > Custom > Deploy complete project**. This flashes the firmware and the Python files from `project/`.
3. For everyday work, run **Flash Python application**. It writes only the files in `project/`.
4. Tap **RESET** once when the upload has finished, so the application starts.

### Startup procedure

1. The display and touchscreen are initialized.
2. Saved settings are loaded from `settings.json`. If the file does not exist, default settings are used.
3. The start screen shows the project name, version, group number and member names.
4. The board connects to Wi-Fi. The status shows `WiFi: ON` or `WiFi: OFF`.
5. If a route has been saved, departures or journeys are fetched and refreshed every 60 seconds.
6. If no route has been saved, the departure screen shows `Waiting for selected route`.

If Wi-Fi drops, the app shows `No WiFi connection`, clears the departure table and tries to reconnect when the next update is requested.

### Using the program

- **Navigate:** Swipe left or right to move between the start screen, the departure screen and the settings screen.
- **Departure screen:** Shows up to five results. Each row has the transport mode, line, destination, departure time and status.
- **Settings screen:** Choose a departure station, an optional destination, a transport type and a departure time.
- **No destination selected:** The app shows the next departures from the selected departure station using Trafiklab.
- **Destination selected:** The app requests possible journeys from ResRobot and shows the first vehicle leg of each journey.
- **Update:** Press **Update** on either the departure screen or the settings screen to refresh the information manually.
- **Save:** Applies the selected route, saves the settings and immediately requests new data.
- **Reset:** Restores the default station, transport and time settings.

## Features

- [x] US2.1: Swipe on the touchscreen to navigate between the start screen, departure screen and settings screen
- [x] US3.1: Access to a settings screen
- [ ] US3.2C: Search and select different stops for journey planning
- [x] US3.3: Select a transport type (All, Bus, Train, Boat) using a dropdown
- [x] US3.4: Save current settings as the default and restore them when the device restarts
- [x] US3.5: Reset the current settings to the default values
- [x] US4.1: Live departure data updates automatically every 60 seconds
- [x] US4.2B: Manually refresh departure data with a button in the settings screen
- [x] US4.3: See the current Wi-Fi connection and live data status on the settings screen
- [ ] US5.1: Access a journey selection screen

---

# How to get started

The student workflow works on Windows, Linux, and macOS. The first PlatformIO
setup can take several minutes while tools are installed.

## PlatformIO

1. Install Visual Studio Code
   * Visit [Visual Studio Code's website](https://code.visualstudio.com/download) and download the latest version or use the package manager of your system.
   * Run `Visual Studio Code` and follow the steps.
2. Install the correct extension.
   * Head over to the extensions tab on your left.
   * Search for ["PlatformIO IDE"](https://marketplace.visualstudio.com/items?itemName=platformio.platformio-ide) and install it.


## Linux: serial port access

Windows and macOS need no extra setup. On Linux the board's serial port is
owned by a system group, so PlatformIO cannot open it until you grant access.
Install the PlatformIO udev rules once:

```bash
curl -fsSL [https://raw.githubusercontent.com/platformio/platformio-core/develop/platformio/assets/system/99-platformio-udev.rules](https://raw.githubusercontent.com/platformio/platformio-core/develop/platformio/assets/system/99-platformio-udev.rules) \
  | sudo tee /etc/udev/rules.d/99-platformio-udev.rules
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Then unplug and reconnect the board. If the port is still unreadable, add
yourself to the group that owns it (`ls -l /dev/ttyACM0` shows which):
`dialout` on Debian/Ubuntu, `uucp` on Arch.

```bash
sudo usermod -aG dialout $USER   # or uucp
```

Log out and back in for the group change to take effect.

## How to run the program

1. Open the locally downloaded repository with Visual Studio Code
    * If the "Do you trust the authors of the files in this folder?" dialog appears, click on "Yes, I trust the authors"
2. Open up the file `project/main.py`
3. Connect your ESP32 to your computer via a USB cable.
4. Open the PlatformIO tab in the left sidebar, expand
   **Project Tasks > t4s3-micropython > Custom**, and run **Deploy complete
   project**. This flashes the MicroPython firmware and your Python files in
   one step, and is what the Upload button runs too.

Once the board has firmware on it, **Flash Python application** is faster for
everyday work: it writes only your `project/` files and leaves the firmware
alone.

![PlatformIO tasks for this project](./assets/screenshot.png)

---

# What to add where

Your code belongs in the `/project` folder. The only place you should add, change, or remove things from is the [**/project**](project/main.py) folder. Changing anything else might break the code and cause a lot of headaches for all involved parties.

## How to connect to Wi-Fi

The T4-S3 has built-in Wi-Fi, but it cannot connect to eduroam. Use another
network or a phone hotspot.

Add or modify the `project/secrets.py` file, then set the SSID
(network name), password and API keys.

```python
WIFI_SSID      = "SSID"
WIFI_PASSWORD  = "PWD"
TRAFIKLAB_API_KEY = "your_trafiklab_api_key"
RESROBOT_API_KEY  = "your_resrobot_api_key"
```

Never commit real credentials to GitHub. `project/secrets.py` is excluded by
the supplied `.gitignore`.

## How the APIs are used

- **Trafiklab Realtime API** is used when no destination is selected. It returns live departures from the selected station.
- **ResRobot Trip API** is used when both a departure station and destination are selected. It returns possible journeys between the stations.
- For each planned journey, the app finds the first vehicle leg and extracts its line, direction, transport mode, date and scheduled departure time.
- The app then requests realtime departures from the origin station and tries to match them with the planned journey.
- A realtime match must have the same line, scheduled date and time, direction and transport mode.
- If no reliable realtime match is found, the scheduled departure time and `Timetable` status are shown.
- If a journey has more than one vehicle leg, the destination is shown with the number of changes, for example `Karlskrona Centralstation (1 chg)`.

---

# Troubleshooting

## The screen still shows the old interface, and touch does nothing

The board is probably still in upload mode. Tap **RESET/RST once**. 
A retained image on the AMOLED does not mean the application is running.

## Upload cannot connect

1. Stop PlatformIO Monitor with `Ctrl+C`.
2. Disconnect and reconnect the USB cable if the port is locked.
3. Repeat the BOOT/RESET upload-mode sequence.
4. Start Upload again.

On Linux, `Permission denied` on `/dev/ttyACM0` means the udev rules above are
not installed.

## Upload stops at "Stub running... No serial data received"

The board flashes over the ESP32-S3's built-in USB port, where the baud rate is
virtual and cannot be renegotiated. Check that `upload_speed` in
`platformio.ini` is still `115200`; raising it produces exactly this error.

After a failed upload the board may not restart on its own. Press **RESET**
by hand before retrying.

## Upload fails with "Invalid head of packet"

This appears once a Python application is already running on the board: it
prints to the same USB port the uploader needs, and the automatic reset into
upload mode cannot interrupt it. Enter upload mode by hand instead.

1. Hold **BOOT**.
2. Tap **RESET**.
3. Release **BOOT**.
4. Start the upload task immediately.

The board stays in upload mode afterwards, so press **RESET** once when the
upload finishes to start your application.

Close PlatformIO Monitor first if it is running; anything else holding the
serial port causes the same error.

## The screen is black

Open PlatformIO Monitor after resetting. Startup errors are printed at 115200
baud and also stored as `/debug.log` on the device.

## No departures are shown

1. Check that Wi-Fi is connected.
2. Check that both API keys are correct in `project/secrets.py`.
3. Check that the selected departure and destination stations are different.
4. Press **Update**.
5. Check the status message at the bottom of the departure screen. API errors are also printed to PlatformIO Monitor.

## The time is wrong

The app needs an internet connection to synchronize its clock with NTP. If the
clock has not synchronized, manually selected future departure times may not be
handled correctly.

## LilyGo tutorial

Visit LilyGO [link](https://github.com/Xinyuan-LilyGO/LilyGo-AMOLED-Series)
