#!/usr/bin/env python3
"""
Servo GPIO test: move ONE servo connected DIRECTLY to a Raspberry Pi GPIO pin
(no PCA9685 board).

No ROS needed. Install the GPIO library once:
    sudo apt install python3-lgpio

Run:
    python3 servo_gpio_test.py

Wiring (servo has 3 wires):
    orange / yellow  (signal) -> GPIO 18  = physical pin 12
    red              (+5V)    -> pin 2 or 4  (5V)   small servo (SG90) only!
    brown / black    (GND)    -> pin 6  (GND)
    A big servo (MG996R) needs an external 5-6 V supply. Connect its GND to Pi GND too.

What it does:
    1. Opens the GPIO chip of the 40-pin header.
    2. Sweeps the servo: 90 -> 30 -> 90 -> 150 -> 90 degrees.
    3. Lets you type an angle (0..180) and press Enter.

Type in the terminal:
    0..180  -> move the servo to this angle
    s       -> sweep again
    q       -> quit (the servo is switched off)
"""

import time

try:
    import lgpio
except ImportError:
    lgpio = None


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

SERVO_GPIO = 18         # GPIO number (NOT the pin number). GPIO 18 = pin 12
MIN_PULSE_US = 500      # pulse for 0 degrees
MAX_PULSE_US = 2500     # pulse for 180 degrees
FREQUENCY = 50          # servos want one pulse every 20 ms = 50 Hz
HEADER_LABEL = 'pinctrl-rp1'   # name of the 40-pin header GPIO chip on Pi 5


def open_header_chip():
    """Find and open the GPIO chip of the 40-pin header (Pi 5: chip 4 or 0)."""
    for chip in (4, 0):
        try:
            handle = lgpio.gpiochip_open(chip)
        except lgpio.error:
            continue
        _, _, _, label = lgpio.gpio_get_chip_info(handle)
        if label == HEADER_LABEL:
            print(f'GPIO chip {chip} ({label}) opened.')
            return handle
        lgpio.gpiochip_close(handle)
    return None


def move(handle, angle):
    """Angle (0..180) -> pulse width -> GPIO pin."""
    angle = max(0, min(180, angle))
    pulse_us = int(MIN_PULSE_US + (MAX_PULSE_US - MIN_PULSE_US) * angle / 180)
    lgpio.tx_servo(handle, SERVO_GPIO, pulse_us, FREQUENCY)
    print(f'  GPIO {SERVO_GPIO} -> {angle:5.1f} deg  (pulse {pulse_us} us)')


def servo_off(handle):
    """Pulse width 0 = stop the pulses: the servo goes limp."""
    lgpio.tx_servo(handle, SERVO_GPIO, 0)


def sweep(handle):
    for angle in (90, 30, 90, 150, 90):
        move(handle, angle)
        time.sleep(1.0)


def main():
    print(f'Testing a servo on GPIO {SERVO_GPIO}')

    if lgpio is None:
        print('ERROR: The lgpio library is not installed.')
        print('  Run:  sudo apt install python3-lgpio')
        return

    handle = open_header_chip()
    if handle is None:
        print('ERROR: Cannot open the GPIO chip of the 40-pin header.')
        print('  - Check:  ls -l /dev/gpiochip*')
        print('  - No permission?  sudo usermod -aG dialout $USER  then log in again')
        return

    try:
        lgpio.gpio_claim_output(handle, SERVO_GPIO, 0)
    except lgpio.error as error:
        print(f'ERROR: Cannot use GPIO {SERVO_GPIO}: {error}')
        print('  Another program may be using this pin.')
        lgpio.gpiochip_close(handle)
        return

    print('Sweep:')
    sweep(handle)

    print()
    print('Type an angle 0..180 and press Enter.  s = sweep,  q = quit')
    try:
        while True:
            text = input('angle> ').strip().lower()
            if text == 'q':
                break
            if text == 's':
                sweep(handle)
                continue
            try:
                move(handle, float(text))
            except ValueError:
                print('  Please type a number 0..180, s or q')
    except (KeyboardInterrupt, EOFError):
        print()

    servo_off(handle)
    lgpio.gpio_free(handle, SERVO_GPIO)
    lgpio.gpiochip_close(handle)
    print(f'Servo on GPIO {SERVO_GPIO} switched off. Bye.')


if __name__ == '__main__':
    main()
