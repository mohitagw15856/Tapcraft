"""Read Windows Precision Touchpad contacts through Win32 Raw Input."""

import ctypes as ct
from ctypes import wintypes as wt
from struct import unpack_from

DIGITIZER = 0x0D
TOUCHPAD = 0x05
FINGER = 0x22
CONTACT_ID = 0x51
CONTACT_COUNT = 0x54
TIP_SWITCH = 0x42
DESKTOP = 0x01
X = 0x30
Y = 0x31
HID_SUCCESS = 0x00110000
WM_INPUT = 0x00FF
WM_INPUT_DEVICE_CHANGE = 0x00FE
GIDC_REMOVAL = 2
RIDI_PREPARSEDDATA = 0x20000005
RID_INPUT = 0x10000003
RIDEV_REMOVE = 0x01
RIDEV_INPUTSINK = 0x100
RIDEV_DEVNOTIFY = 0x2000
RIM_TYPEHID = 2
RIM_TYPEKEYBOARD = 1
KEYBOARD = 0x06
RI_KEY_BREAK = 0x01
RI_KEY_EXTENDED = 0x06
UINT_ERROR = 0xFFFFFFFF


class RawInputDevice(ct.Structure):
    _fields_ = [
        ("usage_page", wt.USHORT), ("usage", wt.USHORT),
        ("flags", wt.DWORD), ("window", wt.HWND),
    ]


class RawInputHeader(ct.Structure):
    _fields_ = [
        ("type", wt.DWORD), ("size", wt.DWORD),
        ("device", wt.HANDLE), ("param", wt.WPARAM),
    ]


class HidCaps(ct.Structure):
    _fields_ = [
        ("usage", wt.USHORT), ("usage_page", wt.USHORT),
        ("input_length", wt.USHORT), ("output_length", wt.USHORT),
        ("feature_length", wt.USHORT), ("reserved", wt.USHORT * 17),
        ("link_nodes", wt.USHORT), ("input_button_caps", wt.USHORT),
        ("input_value_caps", wt.USHORT), ("input_indices", wt.USHORT),
        ("output_button_caps", wt.USHORT), ("output_value_caps", wt.USHORT),
        ("output_indices", wt.USHORT), ("feature_button_caps", wt.USHORT),
        ("feature_value_caps", wt.USHORT), ("feature_indices", wt.USHORT),
    ]


class ValueCaps(ct.Structure):
    _fields_ = [
        ("page", wt.USHORT), ("report_id", wt.BYTE), ("alias", wt.BYTE),
        ("bit_field", wt.USHORT), ("link", wt.USHORT),
        ("link_usage", wt.USHORT), ("link_page", wt.USHORT),
        ("is_range", wt.BYTE), ("string_range", wt.BYTE),
        ("designator_range", wt.BYTE), ("absolute", wt.BYTE),
        ("has_null", wt.BYTE), ("reserved", wt.BYTE),
        ("bit_size", wt.USHORT), ("report_count", wt.USHORT),
        ("reserved2", wt.USHORT * 5), ("units_exp", wt.ULONG), ("units", wt.ULONG),
        ("minimum", wt.LONG), ("maximum", wt.LONG),
        ("physical_minimum", wt.LONG), ("physical_maximum", wt.LONG),
        ("usage_min", wt.USHORT), ("usage_max", wt.USHORT),
        ("reserved_or_range", wt.USHORT * 6),
    ]

    def usages(self):
        return range(self.usage_min, self.usage_max + 1) if self.is_range else (self.usage_min,)


SubclassProc = ct.WINFUNCTYPE(
    wt.LPARAM, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, ct.c_size_t, ct.c_size_t,
)


def _api(dll, name, result, *args):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = args
    return function


user32 = ct.WinDLL("user32", use_last_error=True)
hid = ct.WinDLL("hid")
comctl32 = ct.WinDLL("comctl32")
uint_ptr = ct.POINTER(wt.UINT)
ushort_ptr = ct.POINTER(wt.USHORT)

register_input = _api(user32, "RegisterRawInputDevices", wt.BOOL,
                      ct.POINTER(RawInputDevice), wt.UINT, wt.UINT)
raw_input_data = _api(user32, "GetRawInputData", wt.UINT,
                      wt.HANDLE, wt.UINT, ct.c_void_p, uint_ptr, wt.UINT)
raw_device_info = _api(user32, "GetRawInputDeviceInfoW", wt.UINT,
                       wt.HANDLE, wt.UINT, ct.c_void_p, uint_ptr)
get_key_name = _api(user32, "GetKeyNameTextW", ct.c_int, wt.LONG, wt.LPWSTR, ct.c_int)
map_key = _api(user32, "MapVirtualKeyW", wt.UINT, wt.UINT, wt.UINT)
set_subclass = _api(comctl32, "SetWindowSubclass", wt.BOOL,
                    wt.HWND, SubclassProc, ct.c_size_t, ct.c_size_t)
remove_subclass = _api(comctl32, "RemoveWindowSubclass", wt.BOOL,
                       wt.HWND, SubclassProc, ct.c_size_t)
default_subclass = _api(comctl32, "DefSubclassProc", wt.LPARAM,
                        wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
get_caps = _api(hid, "HidP_GetCaps", wt.LONG, ct.c_void_p, ct.POINTER(HidCaps))
get_value_caps = _api(hid, "HidP_GetValueCaps", wt.LONG,
                      ct.c_int, ct.POINTER(ValueCaps), ushort_ptr, ct.c_void_p)
get_value = _api(hid, "HidP_GetUsageValue", wt.LONG,
                 ct.c_int, wt.USHORT, wt.USHORT, wt.USHORT,
                 ct.POINTER(wt.ULONG), ct.c_void_p, ct.c_char_p, wt.ULONG)
get_usages = _api(hid, "HidP_GetUsages", wt.LONG,
                  ct.c_int, wt.USHORT, wt.USHORT, ushort_ptr,
                  ct.POINTER(wt.ULONG), ct.c_void_p, ct.c_char_p, wt.ULONG)
max_usages = _api(hid, "HidP_MaxUsageListLength", wt.ULONG, ct.c_int, wt.USHORT, ct.c_void_p)


class TouchpadReports:
    def __init__(self, handle):
        size = wt.UINT()
        result = raw_device_info(handle, RIDI_PREPARSEDDATA, None, ct.byref(size))
        if result == UINT_ERROR or not size.value:
            raise OSError("Touchpad report descriptor is unavailable")
        self.descriptor = ct.create_string_buffer(size.value)
        if raw_device_info(handle, RIDI_PREPARSEDDATA, self.descriptor, ct.byref(size)) == UINT_ERROR:
            raise OSError("Could not read the touchpad report descriptor")

        caps = HidCaps()
        if (get_caps(self.descriptor, ct.byref(caps)) != HID_SUCCESS
                or (caps.usage_page, caps.usage) != (DIGITIZER, TOUCHPAD)):
            raise OSError("Device does not expose Precision Touchpad reports")

        count = wt.USHORT(caps.input_value_caps)
        values = (ValueCaps * count.value)()
        if get_value_caps(0, values, ct.byref(count), self.descriptor) != HID_SUCCESS:
            raise OSError("Could not read touchpad coordinate ranges")

        self.count_links = {}
        groups = {}
        for value in values[:count.value]:
            for usage in value.usages():
                if (value.page, usage) == (DIGITIZER, CONTACT_COUNT):
                    self.count_links[value.report_id] = value.link
                if (value.link_page, value.link_usage) == (DIGITIZER, FINGER):
                    group = groups.setdefault((value.report_id, value.link), {})
                    group[value.page, usage] = (value.minimum, value.maximum, value.bit_size)
        self.fingers = {}
        for (report_id, link), group in sorted(groups.items()):
            required = [(DESKTOP, X), (DESKTOP, Y), (DIGITIZER, CONTACT_ID)]
            if all(usage in group for usage in required):
                self.fingers.setdefault(report_id, []).append((link, group[DESKTOP, X], group[DESKTOP, Y]))
        if not self.fingers or not self.count_links:
            raise OSError("Touchpad report lacks finger coordinates")

        self.length = caps.input_length
        self.usage_buffer = (wt.USHORT * max(1, max_usages(0, DIGITIZER, self.descriptor)))()
        self.remaining = 0
        self.contacts = {}

    def _value(self, report, link, page, usage):
        value = wt.ULONG()
        status = get_value(0, page, link, usage, ct.byref(value), self.descriptor, report, self.length)
        return value.value if status == HID_SUCCESS else None

    @staticmethod
    def _normalize(value, limits):
        low, high, bits = limits
        if value is None or high <= low:
            return None
        if low < 0 and bits and value >= 1 << (bits - 1):
            value -= 1 << bits
        return max(0.0, min(1.0, (value - low) / (high - low)))

    def feed(self, report):
        """Return a completed frame, or None while a hybrid frame is still arriving."""
        if len(report) != self.length or report[0] not in self.count_links:
            return None
        count = self._value(report, self.count_links[report[0]], DIGITIZER, CONTACT_COUNT)
        if count is None:
            return None
        # A nonzero count begins a frame. Hybrid continuation reports carry zero.
        if count:
            self.remaining = count
            self.contacts = {}
        elif not self.remaining:
            return {}

        for link, x_limits, y_limits in self.fingers.get(report[0], [])[:self.remaining]:
            self.remaining -= 1
            buttons = wt.ULONG(len(self.usage_buffer))
            status = get_usages(0, DIGITIZER, link, self.usage_buffer, ct.byref(buttons),
                                self.descriptor, report, self.length)
            if status != HID_SUCCESS or TIP_SWITCH not in self.usage_buffer[:buttons.value]:
                continue
            contact = self._value(report, link, DIGITIZER, CONTACT_ID)
            x = self._normalize(self._value(report, link, DESKTOP, X), x_limits)
            y = self._normalize(self._value(report, link, DESKTOP, Y), y_limits)
            if contact is not None and x is not None and y is not None:
                self.contacts[contact] = (x, y)
        if self.remaining:
            return None
        return self.contacts


class RawTouchpad:
    """Receive touchpad reports and, when opted in, keyboard key states."""

    def __init__(self, window, on_frame, on_error):
        self.window = window
        self.on_frame = on_frame
        self.on_error = on_error
        self.on_key = None
        self.devices = {}
        self.callback = SubclassProc(self._message)
        if not set_subclass(window, self.callback, 1, 0):
            raise OSError("Could not attach the touchpad listener")
        registration = RawInputDevice(DIGITIZER, TOUCHPAD, RIDEV_INPUTSINK | RIDEV_DEVNOTIFY, window)
        if not register_input(ct.byref(registration), 1, ct.sizeof(registration)):
            error = ct.WinError(ct.get_last_error())
            remove_subclass(window, self.callback, 1)
            raise error

    def close(self):
        usages = [(DIGITIZER, TOUCHPAD)]
        if self.on_key is not None:
            usages.append((DESKTOP, KEYBOARD))
        self.on_key = None
        registrations = (RawInputDevice * len(usages))(
            *(RawInputDevice(page, usage, RIDEV_REMOVE, None) for page, usage in usages)
        )
        register_input(registrations, len(registrations), ct.sizeof(RawInputDevice))
        remove_subclass(self.window, self.callback, 1)
        self.devices.clear()

    def set_keyboard_callback(self, callback):
        if (self.on_key is None) == (callback is None):
            return
        flags = RIDEV_INPUTSINK | RIDEV_DEVNOTIFY if callback else RIDEV_REMOVE
        registration = RawInputDevice(DESKTOP, KEYBOARD, flags, self.window if callback else None)
        if not register_input(ct.byref(registration), 1, ct.sizeof(registration)):
            raise ct.WinError(ct.get_last_error())
        self.on_key = callback

    def _message(self, window, message, wparam, lparam, _id, _ref):
        try:
            if message == WM_INPUT:
                self._receive(lparam)
            elif message == WM_INPUT_DEVICE_CHANGE and wparam == GIDC_REMOVAL:
                if lparam in self.devices:
                    self.devices.pop(lparam)
                    self.on_frame(lparam, {})
                if self.on_key is not None:
                    self.on_key(lparam, None, "", False)
        except Exception as error:  # noqa: BLE001 - exceptions must stay inside the Win32 callback
            self.on_error(str(error))
        return default_subclass(window, message, wparam, lparam)

    def _receive(self, handle):
        header_size = ct.sizeof(RawInputHeader)
        size = wt.UINT()
        if raw_input_data(handle, RID_INPUT, None, ct.byref(size), header_size) == UINT_ERROR:
            return
        if size.value < header_size + 8:
            return
        packet = ct.create_string_buffer(size.value)
        if raw_input_data(handle, RID_INPUT, packet, ct.byref(size), header_size) != size.value:
            return
        header = RawInputHeader.from_buffer(packet)
        if header.type == RIM_TYPEKEYBOARD and self.on_key is not None:
            if size.value >= header_size + 16:
                self._keyboard(header.device, packet, header_size)
            return
        if header.type != RIM_TYPEHID or not header.device:
            return
        length, count = unpack_from("<II", packet, header_size)
        start = header_size + 8
        if not length or start + length * count > size.value:
            return
        if header.device not in self.devices:
            try:
                self.devices[header.device] = TouchpadReports(header.device)
            except OSError as error:
                self.devices[header.device] = None
                self.on_error(str(error))
        decoder = self.devices[header.device]
        if decoder is not None:
            for offset in range(start, start + length * count, length):
                contacts = decoder.feed(packet[offset:offset + length])
                if contacts is not None:
                    self.on_frame(header.device, contacts)

    def _keyboard(self, device, packet, offset):
        scan, flags, _, virtual_key = unpack_from("<HHHH", packet, offset)
        if scan == 0xFF or not 0 < virtual_key < 0xFF:
            return
        extended = bool(flags & RI_KEY_EXTENDED)
        if not scan:
            mapped = map_key(virtual_key, 4)
            scan, extended = mapped & 0xFF, bool(mapped >> 8)
        key_id = (virtual_key, scan, extended)
        pressed = not flags & RI_KEY_BREAK
        name = KEY_NAMES.get(virtual_key)
        if name is None and pressed:
            buffer = ct.create_unicode_buffer(64)
            get_key_name(((scan & 0x7F) << 16) | (int(extended) << 24), buffer, len(buffer))
            name = buffer.value
        self.on_key(device, key_id, name or "", pressed)


KEY_NAMES = {
    0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x10: "Shift", 0x11: "Ctrl", 0x12: "Alt",
    0x13: "Pause", 0x14: "Caps Lock", 0x1B: "Esc", 0x20: "Space", 0x21: "Page Up",
    0x22: "Page Down", 0x23: "End", 0x24: "Home", 0x25: "←", 0x26: "↑", 0x27: "→",
    0x28: "↓", 0x2C: "Print Screen", 0x2D: "Insert", 0x2E: "Delete", 0x5B: "Win", 0x5C: "Win",
    0xA0: "Shift", 0xA1: "Shift", 0xA2: "Ctrl", 0xA3: "Ctrl", 0xA4: "Alt", 0xA5: "Alt Gr",
}
