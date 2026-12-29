#!/usr/bin/env python3
"""
Servo test: move ONE servo on the PCA9685 board.

No ROS needed. Run:
    python3 servo_test_1.py

What it does:
    1. Checks the PCA9685 board on the I2C bus (SDA pin 3, SCL pin 5).
    2. Sweeps the servo: 90 -> 30 -> 90 -> 150 -> 90 degrees.
    3. Lets you type an angle (0..180) and press Enter.

Type in the terminal:
    0..180  -> move the servo to this angle
    s       -> sweep again
    q       -> quit (the servo is switched off)
"""

import fcntl
import os
import time


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

SERVO_CHANNEL = 1       # 0 = vertical servo (tilt), 1 = horizontal servo (pan)
SERVO_NAME = 'horizontal (pan)'
I2C_BUS = '/dev/i2c-1'  # SDA/SCL on pins 3 and 5
PCA_ADDRESS = 0x40      # default address of the PCA9685 board
MIN_PULSE_US = 500      # pulse for 0 degrees
MAX_PULSE_US = 2500     # pulse for 180 degrees

# PCA9685 registers (from the datasheet)
MODE1 = 0x00
PRESCALE = 0xFE
LED0_ON_L = 0x06        # channel n starts at 0x06 + 4 * n
I2C_SLAVE = 0x0703      # Linux code: "talk to this address"


def open_board():
    """Open the I2C bus and set the PCA9685 to 50 Hz (servo frequency)."""
    fd = os.open(I2C_BUS, os.O_RDWR)
    fcntl.ioctl(fd, I2C_SLAVE, PCA_ADDRESS)
    os.write(fd, bytes([MODE1]))
    os.read(fd, 1)                          # fails here if no board answers

    prescale = round(25_000_000 / (4096 * 50)) - 1
    os.write(fd, bytes([MODE1, 0x10]))      # sleep (needed to change frequency)
    os.write(fd, bytes([PRESCALE, prescale]))
    os.write(fd, bytes([MODE1, 0x00]))      # wake up
    time.sleep(0.005)
    os.write(fd, bytes([MODE1, 0xA0]))      # restart + auto-increment
    return fd


def move(fd, angle):
    """Angle (0..180) -> pulse width -> PCA9685 channel."""
    angle = max(0, min(180, angle))
    pulse_us = MIN_PULSE_US + (MAX_PULSE_US - MIN_PULSE_US) * angle / 180
    ticks = int(pulse_us * 4096 / 20000)    # 20000 us = one period at 50 Hz
    register = LED0_ON_L + 4 * SERVO_CHANNEL
    os.write(fd, bytes([register, 0, 0, ticks & 0xFF, ticks >> 8]))
    print(f'  servo {SERVO_CHANNEL} -> {angle:5.1f} deg  (pulse {pulse_us:.0f} us)')


def servo_off(fd):
    """Stop the pulses: the servo goes limp."""
    register = LED0_ON_L + 4 * SERVO_CHANNEL
    os.write(fd, bytes([register, 0, 0, 0, 0x10]))


def sweep(fd):
    for angle in (90, 30, 90, 150, 90):
        move(fd, angle)
        time.sleep(1.0)


def main():
    print(f'Testing servo {SERVO_CHANNEL}: {SERVO_NAME}')
    print(f'Opening PCA9685 at address {hex(PCA_ADDRESS)} on {I2C_BUS} ...')

    try:
        fd = open_board()
    except PermissionError:
        print(f'ERROR: No permission to use {I2C_BUS}.')
        print('  Run:  sudo usermod -aG i2c $USER   then log out and in again.')
        return
    except FileNotFoundError:
        print(f'ERROR: {I2C_BUS} not found. Is I2C turned on?')
        print('  Run:  sudo raspi-config  ->  Interface Options  ->  I2C')
        return
    except OSError:
        print('ERROR: The PCA9685 board does not answer.')
        print('  - Check wires: SDA -> pin 3, SCL -> pin 5, VCC -> 3.3V, GND -> GND')
        print('  - Check with:  sudo i2cdetect -y 1   (you should see 40)')
        return

    print('Board OK.')
    print('Servo power must come from the green V+/GND terminal (5-6 V).')
    print()
    print('Sweep:')
    sweep(fd)

    print()
    print('Type an angle 0..180 and press Enter.  s = sweep,  q = quit')
    try:
        while True:
            text = input('angle> ').strip().lower()
            if text == 'q':
                break
            if text == 's':
                sweep(fd)
                continue
            try:
                move(fd, float(text))
            except ValueError:
                print('  Please type a number 0..180, s or q')
    except (KeyboardInterrupt, EOFError):
        print()

    servo_off(fd)
    os.close(fd)
    print(f'Servo {SERVO_CHANNEL} switched off. Bye.')


if __name__ == '__main__':
    main()
