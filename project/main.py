
import sys
import time
import json
import network
import requests
import lvgl as lv

from board_lvgl import start_board
from debug_log import log
from secrets import WIFI_SSID, WIFI_PASSWORD, TRAFIKLAB_API_KEY

STATIONS = [
    ("Campus Grasvik", "740032188"),
    ("Karlskrona Centralstation", "740000230"),
    ("Ronneby Resecentrum", "740000069"),
    ("Bergasa station", "740001537"),
    ("Lyckeby centrum", "740000663")
    #("Amiralen", "740031800")
    #("Ronneby Flygplats", "740026045")
    #("Karlskrona Angöringen","740031886")
    #("Karlskrona Handelshamnen","740020699")
    #("Karlskrona Mariedal Motellet","740024915")
]


MODES = ["All", "Bus", "Train", "Ferry"]
API = "https://realtime-api.trafiklab.se/v1/departures/"
SETTINGS_FILE = "settings.json"

WHITE = 0xFFFFFF
NAVY = 0x172B4D
BLUE = 0x1764C0
PALE = 0xEAF2FF
GRAY = 0x64748B
GREEN = 0x15803D
RED = 0xB91C1C


class Application:
    def __init__(self):
        self.display, self.touch, self.handler = start_board()
        self.wlan = network.WLAN(network.STA_IF)
        self.saved = {"from": 0, "to": 1, "mode": 0, "now": True, "hour": 15, "minute": 30}
        self.load_settings()
        self.loading = False
        self.connected = False
        self.last_attempt = time.ticks_ms()
        self.create_ui()
        lv.timer_create(self.start, 500, None)
        lv.timer_create(self.check_wifi, 3000, None)
        lv.timer_create(self.refresh, 60000, None)
        log("Application ready")

    def background(self, obj, color):
        obj.set_style_bg_color(lv.color_hex(color), 0)
        obj.set_style_bg_opa(lv.OPA.COVER, 0)

    def label(self, parent, value, x, y, size=16, color=NAVY):
        item = lv.label(parent)
        item.set_text(str(value))
        fonts = {16: lv.font_montserrat_16, 20: lv.font_montserrat_20, 28: lv.font_montserrat_28}
        item.set_style_text_font(fonts[size], 0)
        item.set_style_text_color(lv.color_hex(color), 0)
        item.align(lv.ALIGN.TOP_LEFT, x, y)
        return item

    def button(self, parent, name, x, y, width, callback, color=BLUE):
        btn = lv.button(parent)
        btn.set_size(width, 44)
        btn.align(lv.ALIGN.TOP_LEFT, x, y)
        self.background(btn, color)
        btn.add_event_cb(callback, lv.EVENT.CLICKED, None)
        title = self.label(btn, name, 0, 0, 16, WHITE)
        title.center()
        return btn

    def dropdown(self, parent, options, x, y, width):
        dd = lv.dropdown(parent)
        dd.set_options("\n".join(options))
        dd.set_size(width, 42)
        dd.align(lv.ALIGN.TOP_LEFT, x, y)
        return dd

    def create_ui(self):
        self.tiles = lv.tileview(lv.screen_active())
        self.tiles.set_size(600, 450)
        self.tiles.set_scrollbar_mode(lv.SCROLLBAR_MODE.OFF)

        self.home = self.tiles.add_tile(0, 0, lv.DIR.RIGHT)
        self.departures = self.tiles.add_tile(1, 0, lv.DIR.LEFT | lv.DIR.RIGHT)
        self.settings = self.tiles.add_tile(2, 0, lv.DIR.LEFT)


        for tile in (self.home, self.departures, self.settings):
            self.background(tile, WHITE)
            tile.set_style_pad_all(0, 0)

        self.create_home()
        self.create_departures()
        self.create_settings()

    def create_home(self):
        title = self.label(self.home, "Public Transport\nInformation", 0, 0, 28)
        title.set_style_text_align(lv.TEXT_ALIGN.CENTER, 0)
        title.align(lv.ALIGN.CENTER, 0, -70)

        group = self.label(self.home, "Group 23\nHesam, Joudi, Elsa, Julia, Adam, Sara\nVersion 1.3", 0, 0, 16, GRAY)
        group.set_style_text_align(lv.TEXT_ALIGN.CENTER, 0)
        group.align(lv.ALIGN.CENTER, 0, 40)

    def create_departures(self):
        self.route_title = self.label(self.departures, "Departures", 20, 15, 20)
        self.route_title.set_width(450)
        self.wifi_departures = self.label(self.departures, "WiFi: OFF", 478, 18, 16, RED)
        self.route_info = self.label(self.departures, "Waiting for data", 22, 53, 16, GRAY)

        header = lv.obj(self.departures)
        header.set_size(560, 38)
        header.align(lv.ALIGN.TOP_LEFT, 20, 91)
        header.set_style_border_width(0, 0)
        header.set_style_pad_all(0, 0)
        self.background(header, NAVY)

        for name, x in (("MODE", 9), ("LINE", 92), ("DESTINATION", 155), ("TIME", 388), ("STATUS", 461)):
            self.label(header, name, x, 9, 16, WHITE)

        self.rows = []

        for index in range(5):
            row = lv.obj(self.departures)
            row.set_size(560, 44)
            row.align(lv.ALIGN.TOP_LEFT, 20, 134 + index * 46)
            row.set_style_border_width(0, 0)
            row.set_style_pad_all(0, 0)
            row.remove_flag(lv.obj.FLAG.SCROLLABLE)
            self.background(row, PALE if index % 2 == 0 else WHITE)

            fields = []
            for x, width in ((8, 80), (92, 62), (155, 230), (388, 70), (461, 94)):
                field = self.label(row, "-", x, 11)
                field.set_width(width)
                fields.append(field)

            self.rows.append(fields)

        self.status = self.label(self.departures, "Waiting for data", 22, 376, 16, GRAY)
        self.label(self.departures, "Data: Trafiklab.se", 22, 418, 16, GRAY)
        self.button(self.departures, "Update", 438, 397, 140, self.refresh)

    def create_settings(self):
        self.label(self.settings, "Settings", 22, 12, 28)
        self.wifi_settings = self.label(self.settings, "WiFi: OFF", 477, 20, 16, RED)

        self.label(self.settings, "From", 25, 59)
        self.from_dd = self.dropdown(self.settings, [s[0] for s in STATIONS], 25, 81, 550)

        self.label(self.settings, "To", 25, 130)
        self.to_dd = self.dropdown(self.settings, [s[0] for s in STATIONS], 25, 152, 550)

        self.label(self.settings, "Transport", 25, 201)
        self.mode_dd = self.dropdown(self.settings, MODES, 25, 223, 260)

        self.label(self.settings, "Departure time", 315, 201)
        self.time_dd = self.dropdown(self.settings, ["Now", "Specific time"], 315, 223, 260)
        self.time_dd.add_event_cb(self.time_changed, lv.EVENT.VALUE_CHANGED, None)

        self.hour_dd = self.dropdown(self.settings, ["%02d" % h for h in range(24)], 25, 281, 260)
        self.minute_dd = self.dropdown(self.settings, ["%02d" % m for m in range(60)], 315, 281, 260)

        self.button(self.settings, "Save", 25, 337, 260, self.save)
        self.button(self.settings, "Reset", 315, 337, 260, self.reset, GRAY)

        self.settings_status = self.label(self.settings, "", 25, 388, 16, GRAY)
        self.data_status = self.label(self.settings, "Data: Waiting", 25, 416, 16, GRAY)
        self.show_saved()

    def time_changed(self, event):
        disabled = self.time_dd.get_selected() == 0
        for dd in (self.hour_dd, self.minute_dd):
            if disabled:
                dd.add_state(lv.STATE.DISABLED)
            else:
                dd.remove_state(lv.STATE.DISABLED)

    def show_saved(self):
        self.from_dd.set_selected(self.saved["from"])
        self.to_dd.set_selected(self.saved["to"])
        self.mode_dd.set_selected(self.saved["mode"])
        self.time_dd.set_selected(0 if self.saved["now"] else 1)
        self.hour_dd.set_selected(self.saved["hour"])
        self.minute_dd.set_selected(self.saved["minute"])
        self.time_changed(None)

    def load_settings(self):
        try:
            with open(SETTINGS_FILE) as f:
                data = json.load(f)

            for key in self.saved:
                if key in data:
                    self.saved[key] = data[key]

            if self.saved["from"] not in range(len(STATIONS)):
                self.saved["from"] = 0
            if self.saved["to"] not in range(len(STATIONS)):
                self.saved["to"] = 1
            if self.saved["mode"] not in range(len(MODES)):
                self.saved["mode"] = 0
            if self.saved["hour"] not in range(24):
                self.saved["hour"] = 15
            if self.saved["minute"] not in range(60):
                self.saved["minute"] = 30
        except (OSError, ValueError, TypeError):
            pass

    def save(self, event):
        start = self.from_dd.get_selected()
        end = self.to_dd.get_selected()

        if start == end:
            self.settings_status.set_text("Choose different stations")
            return

        selected = {
            "from": start,
            "to": end,
            "mode": self.mode_dd.get_selected(),
            "now": self.time_dd.get_selected() == 0,
            "hour": self.hour_dd.get_selected(),
            "minute": self.minute_dd.get_selected()
        }

        try:
            with open(SETTINGS_FILE, "w") as f:
                json.dump(selected, f)
            self.saved = selected
            self.settings_status.set_text("Settings saved")
            self.refresh(None)
        except OSError:
            self.settings_status.set_text("Save failed")

    def reset(self, event):
        self.from_dd.set_selected(0)
        self.to_dd.set_selected(1)
        self.mode_dd.set_selected(0)
        self.time_dd.set_selected(0)
        self.hour_dd.set_selected(15)
        self.minute_dd.set_selected(30)
        self.time_changed(None)
        self.settings_status.set_text("Default settings restored")

    def start(self, timer):
        timer.delete()
        self.connect_wifi()

    def connect_wifi(self):
        self.last_attempt = time.ticks_ms()
        try:
            self.wlan.active(True)
            if not self.wlan.isconnected():
                self.wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        except OSError as error:
            log("WiFi error: %r" % error)

    def check_wifi(self, timer):
        connected = self.wlan.isconnected()

        if connected != self.connected:
            self.connected = connected
            value = "WiFi: ON" if connected else "WiFi: OFF"
            color = GREEN if connected else RED

            for item in (self.wifi_departures, self.wifi_settings):
                item.set_text(value)
                item.set_style_text_color(lv.color_hex(color), 0)

            if connected:
                self.refresh(None)

        if not connected and time.ticks_diff(time.ticks_ms(), self.last_attempt) > 20000:
            self.connect_wifi()

    def refresh(self, event):
        if self.loading:
            return
        self.loading = True
        try:
            self.fetch_departures()
        finally:
            self.loading = False

    def fetch_json(self, url):
        response = None
        try:
            response = requests.get(url, timeout=2)
            if response.status_code != 200:
                raise ValueError("HTTP %s" % response.status_code)
            return response.json()
        finally:
            if response is not None:
                response.close()

    def fetch_departures(self):
        settings = self.saved
        start_name, stop_id = STATIONS[settings["from"]]
        self.route_title.set_text(start_name)
        self.route_info.set_text("All departures | %s" % MODES[settings["mode"]])

        if not self.wlan.isconnected():
            self.status.set_text("WiFi disconnected - showing previous data")
            self.data_status.set_text("Data: Offline")
            return

        self.status.set_text("Updating...")
        self.data_status.set_text("Data: Loading")

        try:
            base = API + stop_id
            current = self.fetch_json(base + "?key=" + TRAFIKLAB_API_KEY)
            query = current.get("query") or {}

            if settings["now"]:
                data = current
                cutoff = str(query.get("queryTime") or current.get("timestamp") or "")[:16]
            else:
                date = str(query.get("queryTime") or current.get("timestamp") or "")[:10]
                if len(date) != 10:
                    raise ValueError("Missing date")
                cutoff = "%sT%02d:%02d" % (date, settings["hour"], settings["minute"])
                data = self.fetch_json(base + "/" + cutoff + "?key=" + TRAFIKLAB_API_KEY)

            wanted_mode = MODES[settings["mode"]].upper()
            matches = []

            for item in data.get("departures") or []:
                route = item.get("route") or {}
                mode = str(route.get("transport_mode") or item.get("transport_mode") or "").upper()
                if mode not in ("BUS", "TRAIN", "FERRY"):
                    continue
                if wanted_mode != "ALL" and mode != wanted_mode:
                    continue

                when = str(item.get("realtime") or item.get("scheduled") or "")
                if len(when) < 16 or (cutoff and when[:16] < cutoff):
                    continue
                matches.append((when, item, mode))

            matches.sort(key=lambda entry: entry[0])

            values = []
            for when, item, mode in matches[:5]:
                route = item.get("route") or {}
                scheduled = str(item.get("scheduled") or "")
                realtime = str(item.get("realtime") or "")
                status = "Canceled" if item.get("canceled") else "Scheduled"

                if not item.get("canceled") and len(scheduled) >= 16 and len(realtime) >= 16:
                    try:
                        sh = int(scheduled[11:13]) * 60 + int(scheduled[14:16])
                        rh = int(realtime[11:13]) * 60 + int(realtime[14:16])
                        delay = rh - sh
                        if delay < -720:
                            delay += 1440
                        elif delay > 720:
                            delay -= 1440
                        status = "+%d min" % delay if delay > 0 else "On time"
                    except ValueError:
                        status = "Updated"

                values.append((
                    mode,
                    str(route.get("designation") or "-"),
                    str(route.get("direction") or "-")[:22],
                    when[11:16],
                    status
                ))

            for index, row in enumerate(self.rows):
                record = values[index] if index < len(values) else ("-", "-", "-", "-", "-")
                for cell, value in zip(row, record):
                    for old, new in (("å", "a"), ("ä", "a"), ("ö", "o"), ("Å", "A"), ("Ä", "A"), ("Ö", "O")):
                        value = value.replace(old, new)
                    cell.set_text(value)

            self.status.set_text("%d departures shown" % len(values) if values else "No departures found")
            self.data_status.set_text("Data: Updated")

        except Exception as error:
            log("API error: %r" % error)
            self.status.set_text("Update failed - showing previous data")
            self.data_status.set_text("Data: Error")


try:
    app = Application()
except Exception as error:
    log("FATAL: %r" % error)
    sys.print_exception(error)
    raise
