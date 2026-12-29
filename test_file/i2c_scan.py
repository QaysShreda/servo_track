#!/usr/bin/env python3
"""
I2C scan: find every device on the I2C bus (like 'i2cdetect -y 1').

No ROS needed. Run:
    python3 i2c_scan.py

SDA = pin 3, SCL = pin 5  ->  bus 1 (/dev/i2c-1)
The PCA9685 servo board should be at address 0x40 (and 0x70 = "all call").
"""

import fcntl
import os


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

I2C_BUS = '/dev/i2c-1'
I2C_SLAVE = 0x0703      # Linux code: "talk to this address"

KNOWN_DEVICES = {
    0x40: 'PCA9685 servo board (default address)',
    0x70: 'PCA9685 "all call" address (same board)',
    0x68: 'MPU6050 / DS3231 clock',
    0x3C: 'OLED display (SSD1306)',
    0x27: 'LCD display (PCF8574)',
}


def main():
    print(f'Scanning {I2C_BUS} ...')
    try:
        fd = os.open(I2C_BUS, os.O_RDWR)
    except PermissionError:
        print(f'ERROR: No permission to use {I2C_BUS}.')
        print('  Run:  sudo usermod -aG i2c $USER   then log out and in again.')
        return
    except FileNotFoundError:
        print(f'ERROR: {I2C_BUS} not found. Is I2C turned on?')
        print('  Run:  sudo raspi-config  ->  Interface Options  ->  I2C')
        return

    found = []
    print('    ' + ' '.join(f'{col:2x}' for col in range(16)))
    for row in range(0, 0x80, 0x10):
        line = f'{row:02x}: '
        for address in range(row, row + 0x10):
            if address < 0x03 or address > 0x77:        # reserved addresses
                line += '   '
                continue
            try:
                fcntl.ioctl(fd, I2C_SLAVE, address)
                os.read(fd, 1)                          # does anybody answer?
                line += f'{address:02x} '
                found.append(address)
            except OSError:
                line += '-- '
        print(line)
    os.close(fd)

    print()
    if not found:
        print('No device found.')
        print('  - Check wires: SDA -> pin 3, SCL -> pin 5, VCC -> 3.3V, GND -> GND')
        return
    print(f'Found {len(found)} device(s):')
    for address in found:
        print(f'  {hex(address)}  {KNOWN_DEVICES.get(address, "unknown device")}')


if __name__ == '__main__':
    main()
