# lcd_i2c.py
# MicroPython HD44780 16x2/20x4 over PCF8574 I2C "8574T" backpack.
# Works on Pico / Pico 2. Default I2C0: GP0 (SDA), GP1 (SCL).
from machine import I2C, Pin
import time

# Default common pin map for many PCF8574T backpacks:
# P0=RS, P1=RW, P2=E, P3=Backlight, P4=D4, P5=D5, P6=D6, P7=D7
_DEFAULT_MAP = dict(RS=0x01, RW=0x02, EN=0x04, BL=0x08)

class LCDI2C:
    """
    Minimal driver for HD44780 LCDs via PCF8574 I2C backpack.

    Parameters:
        i2c        : machine.I2C instance
        addr       : I2C address. If None, will scan and pick a likely address.
        cols, rows : LCD geometry (e.g., 16, 2) — affects cursor mapping only.
        pin_map    : dict overrides for RS/RW/EN/BL bits if your board differs.
                     Example: {'RS':0x01,'RW':0x02,'EN':0x04,'BL':0x08}
        backlight  : start with backlight on (True/False)
    """
    def __init__(self, i2c, addr=None, cols=16, rows=2, pin_map=None, backlight=True):
        self.i2c = i2c
        self.cols = cols
        self.rows = rows
        self.map = _DEFAULT_MAP.copy()
        if pin_map:
            self.map.update(pin_map)
        self.BL_mask = self.map['BL']
        self._bl_on = backlight

        self.addr = addr if addr is not None else self._auto_addr()
        self._init_lcd()

    # ---------- helpers ----------
    def _auto_addr(self):
        addrs = self.i2c.scan()
        if not addrs:
            raise OSError("LCDI2C: No I2C devices found; check wiring/power.")
        # Prefer common PCF8574T addrs
        for pref in (0x27, 0x3F):
            if pref in addrs:
                return pref
        return addrs[0]

    def _expander_write(self, val):
        if self._bl_on:
            val |= self.BL_mask
        else:
            val &= ~self.BL_mask
        self.i2c.writeto(self.addr, bytes([val]))

    def _pulse_en(self, data):
        self._expander_write(data | self.map['EN'])
        time.sleep_us(500)
        self._expander_write(data & ~self.map['EN'])
        time.sleep_us(100)

    def _write4(self, bits, mode=0):
        # mode=0 => cmd (RS=0); mode=self.map['RS'] => data
        high = (bits & 0xF0) | mode
        low  = ((bits << 4) & 0xF0) | mode
        self._expander_write(high); self._pulse_en(high)
        self._expander_write(low);  self._pulse_en(low)

    def _cmd(self, x):  self._write4(x, 0)
    def _dat(self, x):  self._write4(x, self.map['RS'])

    # ---------- public API ----------
    def backlight(self, on=True):
        self._bl_on = bool(on)
        self._expander_write(0)  # push state

    def clear(self):
        self._cmd(0x01); time.sleep_ms(2)

    def home(self):
        self._cmd(0x02); time.sleep_ms(2)

    def set_cursor(self, col, row):
        row = max(0, min(self.rows - 1, row))
        # HD44780 DDRAM row offsets for 20x4; works for 16x2 as subset
        offsets = [0x00, 0x40, 0x14, 0x54]
        self._cmd(0x80 | (offsets[row] + col))

    def write(self, s):
        # Accept str or bytes-like
        if isinstance(s, str):
            for ch in s:
                self._dat(ord(ch))
        else:
            for b in s:
                self._dat(b)

    def print(self, s):
        self.write(s)

    def println(self, s=""):
        self.write(s)
        # move to next line start if available
        # (simple helper; does not wrap across rows > 2)
        pos_next = 0x40 if self.rows > 1 else 0x00
        self._cmd(0x80 | pos_next)

    def create_char(self, location, pattern8bytes):
        location &= 0x7
        self._cmd(0x40 | (location << 3))
        for b in pattern8bytes:
            self._dat(b & 0x1F)  # 5 bits used per row

    def display_on(self, cursor=False, blink=False):
        ctrl = 0x08 | 0x04  # display on
        if cursor: ctrl |= 0x02
        if blink:  ctrl |= 0x01
        self._cmd(0x08 | ctrl)

    def display_off(self):
        self._cmd(0x08)

    def scroll_left(self):
        self._cmd(0x18)

    def scroll_right(self):
        self._cmd(0x1C)

    def write_at(self, col, row, s, clear_line=False):
        if clear_line:
            self.set_cursor(0, row)
            self.write(" " * self.cols)
        self.set_cursor(col, row)
        self.write(s)

    def address(self):
        return self.addr

    # ---------- init sequence ----------
    def _init_lcd(self):
        # 4-bit init per datasheet
        time.sleep_ms(50)
        for _ in range(3):
            self._expander_write(0x30); self._pulse_en(0x30)
            time.sleep_ms(5)
        self._expander_write(0x20); self._pulse_en(0x20)  # 4-bit
        self._cmd(0x28)  # function set: 4-bit, 2-line, 5x8 dots
        self.display_on(cursor=False, blink=False)
        self.clear()
        self._cmd(0x06)  # entry mode: increment
        self.backlight(self._bl_on)

    # ---------- convenience constructors ----------
    @classmethod
    def from_pins(cls, sda=0, scl=1, freq=100000, addr=None, cols=16, rows=2, **kwargs):
        i2c = I2C(0, sda=Pin(sda), scl=Pin(scl), freq=freq)
        return cls(i2c=i2c, addr=addr, cols=cols, rows=rows, **kwargs)


### How to use
"""
from lcd_i2c import LCDI2C

lcd = LCDI2C.from_pins(sda=0, scl=1, cols=16, rows=2, backlight=True)  # auto address
lcd.print("Hello!")
lcd.set_cursor(0, 1)
lcd.print("Pico 2 + LCD")

# Later:
lcd.clear()
lcd.write_at(0, 0, "Door", clear_line=True)
lcd.backlight(False)        # turn off
lcd.backlight(True)         # back on


"""


