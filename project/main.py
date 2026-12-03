import time
import gc
import json
import network
import ntptime
import urequests
import lvgl as lv
from board_lvgl import start_board
from secrets import WIFI_SSID, WIFI_PASSWORD, RESROBOT_API_KEY, TRAFIKLAB_API_KEY

# Stations that can be selected in the app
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

# "All destinations" means that only departures are shown
DESTINATIONS = [("All destinations", None)] + STATIONS

# Transport options and ResRobot filters
TRANSPORTS = ["All", "Bus", "Train", "Boat"]
PRODUCTS = {"All": 1023, "Bus": 136, "Train": 22, "Boat": 256}

# Converts ResRobot product codes into transport names
MODES = {
    1: "Flight", 2: "Train", 4: "Train", 8: "Bus", 16: "Train",
    32: "Metro", 64: "Tram", 128: "Bus", 256: "Boat", 512: "Taxi"
}

# API addresses, settings file and refresh interval
RESROBOT_URL = "https://api.resrobot.se/v2.1/trip"
REALTIME_URL = "https://realtime-api.trafiklab.se/v1/departures/"
SETTINGS_FILE = "settings.json"
UPDATE_INTERVAL = 60000

# Colours used in the interface
WHITE, NAVY, BLUE = 0xFFFFFF, 0x172B4D, 0x1764C0
PALE, GRAY, GREEN = 0xEAF2FF, 0x64748B, 0x16803C
ORANGE, RED = 0xD97706, 0xC62828


# Sets the background colour of an LVGL object
def background(obj, color):
    obj.set_style_bg_color(lv.color_hex(color), 0)
    obj.set_style_bg_opa(lv.OPA.COVER, 0)


# Creates a text label at a given position
def label(parent, text, x, y, size=16, color=NAVY):
    item = lv.label(parent)
    item.set_text(text)
    item.set_style_text_font(
        {16: lv.font_montserrat_16, 20: lv.font_montserrat_20,
         28: lv.font_montserrat_28}[size], 0
    )
    item.set_style_text_color(lv.color_hex(color), 0)
    item.align(lv.ALIGN.TOP_LEFT, x, y)
    return item


# Creates a clickable button with centred text
def button(parent, text, x, y, width, callback=None,
           color=BLUE, height=44):
    btn = lv.button(parent)
    btn.set_size(width, height)
    btn.align(lv.ALIGN.TOP_LEFT, x, y)
    background(btn, color)

    title = label(btn, text, 0, 0, 16, WHITE)
    title.center()

    if callback:
        btn.add_event_cb(callback, lv.EVENT.CLICKED, None)

    return btn, title


# Creates a dropdown menu
def dropdown(parent, options, x, y, width):
    dd = lv.dropdown(parent)
    dd.set_options("\n".join(options))
    dd.set_size(width, 42)
    dd.align(lv.ALIGN.TOP_LEFT, x, y)
    return dd


# Creates a simple rectangular UI container
def panel(parent, x, y, width, height, color):
    obj = lv.obj(parent)
    obj.set_size(width, height)
    obj.align(lv.ALIGN.TOP_LEFT, x, y)
    obj.set_style_border_width(0, 0)
    obj.set_style_pad_all(0, 0)
    obj.remove_flag(lv.obj.FLAG.SCROLLABLE)
    background(obj, color)
    return obj


# Calculates Swedish local time, including daylight saving time
def swedish_time():
    timestamp = time.time()
    year = time.gmtime(timestamp)[0]

    march = time.mktime((year, 3, 31, 1, 0, 0, 0, 0))
    october = time.mktime((year, 10, 31, 1, 0, 0, 0, 0))

    march -= ((time.gmtime(march)[6] + 1) % 7) * 86400
    october -= ((time.gmtime(october)[6] + 1) % 7) * 86400

    offset = 7200 if march <= timestamp < october else 3600
    return time.gmtime(timestamp + offset)


# Sends a GET request and returns JSON data
def get_json(url):
    response = urequests.get(url, timeout=15)

    try:
        if response.status_code != 200:
            raise ValueError("HTTP " + str(response.status_code))

        return response.json()
    finally:
        response.close()


# Converts API boolean-like values into Python True or False
def is_true(value):
    return value is True or str(value).lower() == "true"


# Makes text comparisons consistent
def normalize(value):
    return str(value or "").strip().lower()


# Decides the departure time and status shown for one departure
def realtime_status(scheduled, departure):
    scheduled = scheduled or "-"

    if departure is None:
        return scheduled, "Timetable", GRAY

    if is_true(departure.get("canceled")):
        return scheduled, "Cancelled", RED

    if not is_true(departure.get("is_realtime")):
        return scheduled, "Timetable", GRAY

    realtime = str(departure.get("realtime") or "")[11:16] or scheduled
    delay = departure.get("delay")

    if delay is None:
        return realtime, "Realtime", GRAY

    delay = int(delay)

    if delay > 0:
        return realtime, "+%d min" % ((delay + 59) // 60), ORANGE

    if delay < 0:
        return realtime, "-%d min" % ((abs(delay) + 59) // 60), GREEN

    return realtime, "On time", GREEN


# Works out the transport type from ResRobot product information
def transport_mode(product):
    text = " ".join([
        str(product.get("catOutL") or ""),
        str(product.get("catOutS") or ""),
        str(product.get("name") or "")
    ]).lower()

    for word, mode in (
        ("buss", "Bus"), ("bus", "Bus"),
        ("tåg", "Train"), ("train", "Train"),
        ("båt", "Boat"), ("boat", "Boat"), ("ferry", "Boat"),
        ("flyg", "Flight"), ("flight", "Flight"),
        ("tunnelbana", "Metro"), ("metro", "Metro"),
        ("spårvagn", "Tram"), ("tram", "Tram")
    ):
        if word in text:
            return mode

    return MODES.get(int(product.get("cls") or 0), "Buss")


# Main application class
class Application:
    def __init__(self):
        self.display, self.touch, self.handler = start_board()
        self.wlan = network.WLAN(network.STA_IF)

        # Default settings, replaced by saved settings if available
        self.saved = {
            "from": 0, "to": 0, "transport": 0,
            "use_now": True, "hour": 12, "minute": 0
        }

        self.load_settings()

        self.from_index = self.saved["from"]
        self.to_index = self.saved["to"]
        self.transport_index = self.saved["transport"]
        self.hour = self.saved["hour"]
        self.minute = self.saved["minute"]
        self.use_now = self.saved["use_now"]

        self.clock_synced = False
        self.saved_route = None
        self.saved_date = None
        self.menu = None
        self.wifi_labels = []
        self.last_wifi = None
        self.last_update = time.ticks_ms()
        self.update_requested = False

        self.create_ui()
        self.connect_wifi()

    # Loads saved settings from settings.json
    def load_settings(self):
        try:
            with open(SETTINGS_FILE) as file:
                data = json.load(file)

            for key in self.saved:
                if key in data:
                    self.saved[key] = data[key]

            # Checks that saved values are valid
            limits = {
                "from": len(STATIONS),
                "to": len(DESTINATIONS),
                "transport": len(TRANSPORTS),
                "hour": 24,
                "minute": 60
            }

            for key, limit in limits.items():
                if self.saved[key] not in range(limit):
                    self.saved[key] = 0 if key in (
                        "from", "to", "transport"
                    ) else 12 if key == "hour" else 0

        except (OSError, ValueError, TypeError):
            pass

    # Saves the current settings to settings.json
    def save_settings(self):
        settings = {
            "from": self.from_index,
            "to": self.to_index,
            "transport": self.transport_index,
            "use_now": self.use_now,
            "hour": self.hour,
            "minute": self.minute
        }

        try:
            with open(SETTINGS_FILE, "w") as file:
                json.dump(settings, file)
            return True
        except OSError:
            return False

    # Starts WiFi connection if it is not already connected
    def connect_wifi(self):
        self.wlan.active(True)

        if not self.wlan.isconnected():
            try:
                self.wlan.connect(WIFI_SSID, WIFI_PASSWORD)
            except OSError:
                self.status.set_text("WiFi connection failed")

    # Synchronises the device clock using NTP
    def sync_clock(self):
        try:
            ntptime.settime()
            self.clock_synced = True
        except Exception:
            self.clock_synced = False

        return self.clock_synced

    # Updates WiFi indicators when the connection changes
    def update_wifi_status(self):
        connected = self.wlan.isconnected()

        if connected == self.last_wifi:
            return

        self.last_wifi = connected

        for item in self.wifi_labels:
            item.set_text("WiFi: ON" if connected else "WiFi: OFF")
            item.set_style_text_color(
                lv.color_hex(GREEN if connected else GRAY), 0
            )

        if connected and self.saved_route:
            self.update_requested = True

    # Adds a WiFi status label to a screen
    def wifi_label(self, parent):
        self.wifi_labels.append(
            label(parent, "WiFi: OFF", 475, 22, 16, GRAY)
        )

    # Creates the three main screens
    def create_ui(self):
        screen = lv.screen_active()
        background(screen, WHITE)

        self.tiles = lv.tileview(screen)
        self.tiles.set_size(600, 450)
        self.tiles.set_scrollbar_mode(lv.SCROLLBAR_MODE.OFF)

        self.home = self.tiles.add_tile(0, 0, lv.DIR.RIGHT)
        self.departures = self.tiles.add_tile(
            1, 0, lv.DIR.LEFT | lv.DIR.RIGHT
        )
        self.settings = self.tiles.add_tile(2, 0, lv.DIR.LEFT)

        for tile in (self.home, self.departures, self.settings):
            background(tile, WHITE)
            tile.set_style_pad_all(0, 0)

        self.create_home()
        self.create_departures()
        self.create_settings()

    # Creates the home screen
    def create_home(self):
        title = label(
            self.home, "Public Transport\nInformation", 0, 0, 28
        )
        title.set_style_text_align(lv.TEXT_ALIGN.CENTER, 0)
        title.align(lv.ALIGN.CENTER, 0, -85)

        group = label(
            self.home,
            "Group 23\n\nHesam, Joudi, Elsa, Julia, Adam, Sara\n\nVersion 3.3",
            0, 0, 16, GRAY
        )
        group.set_style_text_align(lv.TEXT_ALIGN.CENTER, 0)
        group.align(lv.ALIGN.CENTER, 0, 35)

        label(self.home, "Swipe left to continue", 190, 410, 16, GRAY)

    # Creates the departures screen and departure table
    def create_departures(self):
        self.route_title = label(
            self.departures, "Departures", 20, 15, 20
        )
        self.route_title.set_width(445)
        self.wifi_label(self.departures)

        self.route_info = label(
            self.departures, "Waiting for selected route", 20, 55, 16, GRAY
        )
        self.route_info.set_width(555)

        header = panel(self.departures, 20, 91, 560, 38, NAVY)

        for name, x in (
            ("MODE", 9), ("LINE", 92), ("DESTINATION", 155),
            ("TIME", 388), ("STATUS", 461)
        ):
            label(header, name, x, 9, 16, WHITE)

        self.rows = []

        # Creates five rows for departure results
        for i in range(5):
            row = panel(
                self.departures, 20, 134 + i * 46, 560, 44,
                PALE if i % 2 == 0 else WHITE
            )
            fields = []

            for x, width in (
                (8, 80), (92, 62), (155, 230),
                (388, 70), (461, 94)
            ):
                field = label(row, "-", x, 11)
                field.set_width(width)
                fields.append(field)

            self.rows.append(fields)

        self.status = label(
            self.departures, "Waiting for data", 22, 376, 16, GRAY
        )
        self.status.set_width(550)

        label(
            self.departures, "Data from Trafiklab.se", 22, 418, 16, GRAY
        )
        button(
            self.departures, "Update", 438, 397, 140, self.request_update
        )

    # Creates the settings screen
    def create_settings(self):
        label(self.settings, "Settings", 22, 12, 28)
        self.wifi_label(self.settings)

        label(self.settings, "From", 25, 59)
        _, self.from_label = button(
            self.settings, STATIONS[self.from_index][0], 25, 81, 550,
            lambda event: self.open_menu("from")
        )

        label(self.settings, "To (optional)", 25, 130)
        _, self.to_label = button(
            self.settings, DESTINATIONS[self.to_index][0], 25, 152, 550,
            lambda event: self.open_menu("to")
        )

        label(self.settings, "Transport", 25, 201)

        # Transport is selected using a dropdown
        self.transport_dd = dropdown(
            self.settings, TRANSPORTS, 25, 223, 260
        )
        self.transport_dd.set_selected(self.transport_index)

        label(self.settings, "Departure time", 315, 201)
        _, self.time_label = button(
            self.settings, self.selected_time(), 315, 223, 260,
            self.open_time_menu
        )

        button(self.settings, "Save", 25, 290, 170, self.save)
        button(self.settings, "Update", 210, 290, 170, self.request_update)
        button(self.settings, "Reset", 395, 290, 170, self.reset, GRAY)

        self.settings_status = label(self.settings, "", 25, 350, 16, GRAY)
        self.settings_status.set_width(550)

        # Live data status shown on the settings screen
        self.data_status = label(
            self.settings, "Data: Waiting", 25, 380, 16, GRAY
        )
        self.data_status.set_width(550)

    # Creates or clears the popup menu
    def prepare_menu(self, title):
        if self.menu is None:
            self.menu = panel(
                lv.screen_active(), 0, 0, 600, 450, WHITE
            )
            self.menu.center()
        else:
            self.menu.clean()

        label(self.menu, title, 15, 12, 20)
        button(
            self.menu, "Close", 465, 5, 120, self.close_menu, GRAY, 36
        )
        self.menu.remove_flag(lv.obj.FLAG.HIDDEN)

    # Opens the station selection popup
    def open_menu(self, target):
        self.selecting = target
        self.prepare_menu(
            "Select departure" if target == "from"
            else "Select destination"
        )

        options = STATIONS if target == "from" else DESTINATIONS

        for i, option in enumerate(options):
            button(
                self.menu, option[0], 20, 52 + i * 35, 560,
                lambda event, index=i: self.select_option(index),
                BLUE, 32
            )

    # Hides the popup menu
    def close_menu(self, event=None):
        self.menu.add_flag(lv.obj.FLAG.HIDDEN)

    # Saves the selected station
    def select_option(self, index):
        if self.selecting == "from":
            self.from_index = index
        else:
            self.to_index = index

        self.update_labels()
        self.close_menu()

    # Opens the departure-time picker
    def open_time_menu(self, event=None):
        self.prepare_menu("Select departure time")

        self.edit_hour = self.hour
        self.edit_minute = self.minute

        if self.use_now and self.clock_synced:
            current = swedish_time()
            self.edit_hour, self.edit_minute = current[3], current[4]

        label(self.menu, "Hours", 135, 85, 20)
        label(self.menu, "Minutes", 385, 85, 20)

        # Creates the + buttons for hours and minutes
        for x, hour, minute in (
            (75, 1, 0), (335, 0, 1)
        ):
            button(
                self.menu, "+", x, 125, 190,
                lambda event, h=hour, m=minute: self.change_time(h, m)
            )

        self.hour_label = label(self.menu, "00", 150, 195, 28)
        self.minute_label = label(self.menu, "00", 410, 195, 28)
        label(self.menu, ":", 290, 195, 28)

        # Creates the - buttons for hours and minutes
        for x, hour, minute in (
            (75, -1, 0), (335, 0, -1)
        ):
            button(
                self.menu, "-", x, 255, 190,
                lambda event, h=hour, m=minute: self.change_time(h, m)
            )

        button(
            self.menu, "Now", 25, 350, 260,
            lambda event: self.confirm_time(True), GRAY
        )
        button(
            self.menu, "Confirm", 315, 350, 260,
            lambda event: self.confirm_time(False)
        )

        self.update_time_display()

    # Changes the selected hour or minute
    def change_time(self, hour, minute):
        self.edit_hour = (self.edit_hour + hour) % 24
        self.edit_minute = (self.edit_minute + minute) % 60
        self.update_time_display()

    # Updates the time shown in the picker
    def update_time_display(self):
        self.hour_label.set_text("%02d" % self.edit_hour)
        self.minute_label.set_text("%02d" % self.edit_minute)

    # Saves the selected departure time
    def confirm_time(self, now):
        self.use_now = now
        self.hour = self.edit_hour
        self.minute = self.edit_minute
        self.update_labels()
        self.close_menu()

    # Returns the selected departure time as text
    def selected_time(self):
        return "Now" if self.use_now else "%02d:%02d" % (
            self.hour, self.minute
        )

    # Updates the selected settings shown on screen
    def update_labels(self):
        for item, text in (
            (self.from_label, STATIONS[self.from_index][0]),
            (self.to_label, DESTINATIONS[self.to_index][0]),
            (self.time_label, self.selected_time())
        ):
            item.set_text(text)
            item.center()

    # Saves the selected route and requests new data
    def save(self, event=None):
        self.transport_index = self.transport_dd.get_selected()
        origin = STATIONS[self.from_index]
        destination = DESTINATIONS[self.to_index]

        if origin[1] == destination[1]:
            self.settings_status.set_text("Choose different stations")
            return

        self.settings_status.set_text(
            "Settings saved" if self.save_settings() else "Save failed"
        )

        self.saved_route = (
            origin, destination, TRANSPORTS[self.transport_index],
            self.selected_time()
        )
        self.saved_date = None
        self.route_title.set_text(origin[0])

        self.route_info.set_text(
            "To: " + destination[0] + " | " + self.saved_route[2] +
            " | " + self.saved_route[3]
        )

        self.clear_rows()
        self.request_update()

    # Restores the default settings
    def reset(self, event=None):
        self.from_index = 0
        self.to_index = 0
        self.transport_index = 0
        self.hour = 12
        self.minute = 0
        self.use_now = True

        self.transport_dd.set_selected(0)
        self.update_labels()
        self.settings_status.set_text("Defaults restored - press Save")

    # Requests a departure update
    def request_update(self, event=None):
        if self.saved_route is None:
            self.status.set_text("Select a station in Settings")
            return

        self.update_requested = True
        self.status.set_text("Updating...")
        self.set_data_status("Data: Loading")

    # Clears the departure result rows
    def clear_rows(self):
        for row in self.rows:
            for field in row:
                field.set_text("-")
                field.set_style_text_color(lv.color_hex(NAVY), 0)

    # Updates the live data status on the settings screen
    def set_data_status(self, text):
        self.data_status.set_text(text)

    # Works out the date and time for an API request
    def search_datetime(self):
        selected = self.saved_route[3]

        if selected == "Now":
            return "", ""

        if not self.clock_synced and not self.sync_clock():
            raise ValueError("Clock synchronization failed")

        if self.saved_date is None:
            t = swedish_time()
            current = "%02d:%02d" % (t[3], t[4])

            # Uses tomorrow if the selected time has already passed
            if selected < current:
                t = time.gmtime(time.mktime(t) + 86400)

            self.saved_date = "%04d-%02d-%02d" % (t[0], t[1], t[2])

        return self.saved_date, selected

    # Fetches realtime departures for one station
    def fetch_realtime(self, station_id, date="", departure=""):
        url = REALTIME_URL + station_id

        if date and departure:
            url += "/" + date + "T" + departure[:5]

        return get_json(
            url + "?key=" + TRAFIKLAB_API_KEY
        ).get("departures", [])

    # Fetches possible journeys between two stations
    def fetch_trips(self):
        origin, destination, transport, _ = self.saved_route
        date, departure = self.search_datetime()

        url = (
            RESROBOT_URL + "?format=json&originId=" + origin[1] +
            "&destId=" + destination[1] +
            "&products=" + str(PRODUCTS[transport]) +
            "&numF=5&numB=0&passlist=0&lang=en&accessId=" +
            RESROBOT_API_KEY
        )

        if date:
            url += "&date=" + date + "&time=" + departure

        data = get_json(url)
        error = data.get("errorCode")

        if error == "SVC_NO_RESULT":
            return []

        if error:
            raise ValueError(str(error))

        return data.get("Trip", [])

    # Loads departures when no destination is selected
    def load_all_departures(self):
        origin, _, transport, _ = self.saved_route
        date, departure = self.search_datetime()
        results = []

        for item in self.fetch_realtime(
            origin[1], date, departure
        ):
            route = item.get("route") or {}
            mode = str(
                route.get("transport_mode") or "Other"
            ).lower()
            mode = mode[0].upper() + mode[1:]

            if transport != "All" and mode != transport:
                continue

            scheduled = str(item.get("scheduled") or "")[11:16]
            departure_time, status, color = realtime_status(
                scheduled, item
            )

            timestamp = (
                item.get("scheduled")
                if is_true(item.get("canceled"))
                else item.get("realtime") or item.get("scheduled")
            ) or ""

            results.append((
                timestamp, mode,
                str(route.get("designation") or route.get("name") or "-"),
                route.get("direction") or "-",
                departure_time, status, color
            ))

        results.sort(key=lambda item: item[0])
        return [item[1:] for item in results[:5]]

    # Matches a planned trip with realtime departure data
    def match_realtime(self, trip, departures):
        if not trip["date"] or not trip["scheduled"] or not trip["direction"]:
            return None

        scheduled = trip["date"] + "T" + trip["scheduled"]
        matches = []

        for item in departures:
            route = item.get("route") or {}
            line = str(
                route.get("designation") or route.get("name") or ""
            )

            if (
                line != trip["line"] or
                str(item.get("scheduled") or "")[:16] != scheduled or
                normalize(route.get("direction")) !=
                normalize(trip["direction"]) or
                normalize(route.get("transport_mode")) !=
                normalize(trip["mode"])
            ):
                continue

            matches.append(item)

        return matches[0] if len(matches) == 1 else None

    # Loads planned journeys when both stations are selected
    def load_journeys(self):
        results = []
        cache = {}

        for trip in self.fetch_trips():
            if len(results) >= 5:
                break

            legs = trip.get("LegList", {}).get("Leg", [])
            vehicles = [leg for leg in legs if leg.get("Product")]

            if not vehicles:
                continue

            leg = vehicles[0]
            products = leg["Product"]
            product = (
                products[0] if isinstance(products, list) else products
            )
            origin = leg.get("Origin", {})

            info = {
                "mode": transport_mode(product),
                "line": str(
                    product.get("line") or
                    product.get("displayNumber") or
                    product.get("num") or "-"
                ),
                "direction": leg.get("direction", ""),
                "date": origin.get("date", ""),
                "scheduled": origin.get("time", "")[:5]
            }

            station_id = str(origin.get("extId") or "")
            matched = None

            # Fetches realtime data for the first vehicle leg
            if station_id and info["date"] and info["scheduled"]:
                key = (station_id, info["date"], info["scheduled"])

                if key not in cache:
                    try:
                        cache[key] = self.fetch_realtime(
                            station_id, info["date"], info["scheduled"]
                        )
                    except Exception:
                        cache[key] = []

                matched = self.match_realtime(info, cache[key])

            departure, status, color = realtime_status(
                info["scheduled"], matched
            )
            destination = self.saved_route[1][0]

            if len(vehicles) > 1:
                destination += " (%d chg)" % (len(vehicles) - 1)

            results.append((
                info["mode"], info["line"], destination,
                departure, status, color
            ))

        return results

    # Shows the results in the departure table
    def render_results(self, results):
        self.clear_rows()

        for i, result in enumerate(results[:5]):
            for field, value in zip(self.rows[i], result[:5]):
                field.set_text(str(value))

            self.rows[i][4].set_style_text_color(
                lv.color_hex(result[5]), 0
            )

        self.status.set_text("" if results else "No departures found")

    # Fetches and displays new departure information
    def update_departures(self):
        self.update_requested = False
        self.last_update = time.ticks_ms()

        if not self.wlan.isconnected():
            self.clear_rows()
            self.status.set_text("No WiFi connection")
            self.set_data_status("Data: Offline")
            self.connect_wifi()
            return

        self.set_data_status("Data: Loading")
        gc.collect()

        try:
            # Shows departures or journeys depending on the destination
            results = (
                self.load_all_departures()
                if self.saved_route[1][1] is None
                else self.load_journeys()
            )

            self.render_results(results)
            self.set_data_status("Data: Updated")

        except Exception as error:
            self.clear_rows()
            self.status.set_text("API error: " + str(error))
            self.set_data_status("Data: Error")
            print("API error:", error)

        finally:
            self.last_update = time.ticks_ms()
            gc.collect()

    # Main loop function that keeps the app running
    def run(self):
        while True:
            self.update_wifi_status()

            if self.saved_route:
                elapsed = time.ticks_diff(
                    time.ticks_ms(), self.last_update
                )

                if self.update_requested or elapsed >= UPDATE_INTERVAL:
                    self.update_departures()

            time.sleep_ms(100)


app = Application()
app.run()

