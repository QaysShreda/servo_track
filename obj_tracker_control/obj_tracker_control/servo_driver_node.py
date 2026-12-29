# =============================================================================
#  LESSON: servo_driver_node
#  Moves the two servos on the PCA9685 board (I2C: SDA pin 3, SCL pin 5).
#
#   [ horizontal_servo_node ] -> /servo/pan  (0..180)  --+
#                                                        +--> [ servo_driver_node ] --> PCA9685
#   [ vertical_servo_node   ] -> /servo/tilt (30..150) --+       channel 1 = horizontal
#                                                                channel 0 = vertical
#
#  Template: SUBSCRIBER only. The ACT part talks to real hardware.
#  Only THIS node talks to the PCA9685 board (one I2C owner = no fights).
#
#  Steps in this file:
#    STEP 1  Import the libraries
#    STEP 2  Settings (channels, limits, pulse widths)
#    STEP 3  PCA9685 class  - talks to the board with bytes
#    STEP 4  ServoDriver node
#              4.1  __init__          create subscribers + safety timer
#              4.2  pan_callback      a new horizontal TARGET angle arrived
#              4.3  tilt_callback     a new vertical TARGET angle arrived
#              4.4  smooth_step       50 times/s: move a little toward the target
#              4.4b move              angle -> pulse -> board
#              4.5  check_inputs      warn if the servo nodes are not running
#              4.6  stop              switch the servos off
#    STEP 5  main()  start the node
# =============================================================================


# -----------------------------------------------------------------------------
# STEP 1: Import the libraries
# -----------------------------------------------------------------------------
import fcntl                                        # Linux: choose the I2C address
import os                                           # Linux: open / write the I2C bus
import time

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from std_msgs.msg import Float32                    # message type: one number (angle)


# -----------------------------------------------------------------------------
# STEP 2: Settings
# -----------------------------------------------------------------------------
PAN_TOPIC = 'servo/pan'
TILT_TOPIC = 'servo/tilt'

PAN_CHANNEL = 1             # horizontal servo is plugged in header 1
TILT_CHANNEL = 0            # vertical servo is plugged in header 0

PAN_LIMITS = (0.0, 180.0)   # (min, max) degrees - horizontal
TILT_LIMITS = (30.0, 150.0)  # (min, max) degrees - vertical (tested with servo_test_0.py)
START_ANGLE = 90.0          # look straight ahead at start

# A servo wants one pulse every 20 ms (50 Hz): 500 us = 0 deg, 2500 us = 180 deg
MIN_PULSE_US = 500
MAX_PULSE_US = 2500

# PCA9685 board (numbers from the datasheet)
I2C_BUS = '/dev/i2c-1'
PCA_ADDRESS = 0x40
I2C_SLAVE = 0x0703          # Linux code: "talk to this address"
MODE1 = 0x00                # register: sleep / wake / auto-increment
PRESCALE = 0xFE             # register: PWM frequency
LED0_ON_L = 0x06            # register: channel n starts at 0x06 + 4 * n

CHECK_PERIOD = 3.0          # seconds between "is everybody running?" checks

# Smooth motion: the callbacks only set a TARGET. A fast timer moves the servo
# a small step toward the target every SMOOTH_PERIOD seconds (no big jumps).
SMOOTH_PERIOD = 0.02        # 50 Hz = same rate as the servo pulses
SMOOTHING = 0.15            # 0..1: part of the remaining distance per step (smaller = softer)
MAX_SPEED = 120.0           # degrees per second, never faster than this
MIN_CHANGE = 0.1            # degrees: smaller changes are not sent (less buzzing)


# -----------------------------------------------------------------------------
# STEP 3: PCA9685 class - a very small driver, we only write bytes to the chip
# -----------------------------------------------------------------------------
class PCA9685:

    def __init__(self):
        self.fd = os.open(I2C_BUS, os.O_RDWR)
        fcntl.ioctl(self.fd, I2C_SLAVE, PCA_ADDRESS)
        self.set_frequency(50)

    def write(self, register, *values):
        os.write(self.fd, bytes([register, *values]))

    def set_frequency(self, hz):
        prescale = round(25_000_000 / (4096 * hz)) - 1  # 25 MHz clock, 12-bit counter
        self.write(MODE1, 0x10)                     # sleep (needed to change frequency)
        self.write(PRESCALE, prescale)
        self.write(MODE1, 0x00)                     # wake up
        time.sleep(0.005)
        self.write(MODE1, 0xA0)                     # restart + auto-increment

    def set_pulse(self, channel, pulse_us):
        ticks = int(pulse_us * 4096 / 20000)        # 20000 us = one period at 50 Hz
        # 4 bytes: ON_L, ON_H, OFF_L, OFF_H  -> ON at tick 0, OFF at tick "ticks"
        self.write(LED0_ON_L + 4 * channel, 0, 0, ticks & 0xFF, ticks >> 8)

    def off(self, channel):
        self.write(LED0_ON_L + 4 * channel, 0, 0, 0, 0x10)  # full OFF: servo goes limp

    def close(self):
        os.close(self.fd)


def angle_to_pulse(angle):
    """0..180 degrees -> 500..2500 microseconds."""
    return MIN_PULSE_US + (MAX_PULSE_US - MIN_PULSE_US) * angle / 180.0


def limit(value, limits):
    """Keep value between limits[0] and limits[1]."""
    return max(limits[0], min(limits[1], value))


# -----------------------------------------------------------------------------
# STEP 4: The node
# -----------------------------------------------------------------------------
class ServoDriver(Node):

    # 4.1 ------------------------------------------------------------ __init__
    def __init__(self):
        super().__init__('servo_driver_node')
        log = self.get_logger()

        log.info('[1/3] Opening the PCA9685 board ...')
        self.pca = PCA9685()
        log.info(f'      Board OK at {hex(PCA_ADDRESS)} on {I2C_BUS}')

        log.info('[2/3] Creating subscribers ...')
        # create_subscription(message type, topic name, callback, queue size)
        self.pan_subscription = self.create_subscription(
            Float32, PAN_TOPIC, self.pan_callback, 10)
        self.tilt_subscription = self.create_subscription(
            Float32, TILT_TOPIC, self.tilt_callback, 10)
        log.info(f'      /{PAN_TOPIC}  -> channel {PAN_CHANNEL} (horizontal) '
                 f'{PAN_LIMITS[0]:.0f}..{PAN_LIMITS[1]:.0f} deg')
        log.info(f'      /{TILT_TOPIC} -> channel {TILT_CHANNEL} (vertical)   '
                 f'{TILT_LIMITS[0]:.0f}..{TILT_LIMITS[1]:.0f} deg')

        log.info(f'[3/3] Moving both servos to {START_ANGLE:.0f} deg')
        self.move(PAN_CHANNEL, START_ANGLE)
        self.move(TILT_CHANNEL, START_ANGLE)

        # where each servo IS now, and where it SHOULD go
        self.current = {PAN_CHANNEL: START_ANGLE, TILT_CHANNEL: START_ANGLE}
        self.target = {PAN_CHANNEL: START_ANGLE, TILT_CHANNEL: START_ANGLE}
        self.sent = {PAN_CHANNEL: START_ANGLE, TILT_CHANNEL: START_ANGLE}

        # smooth timer: moves the servos a little bit 50 times per second
        self.smooth_timer = self.create_timer(SMOOTH_PERIOD, self.smooth_step)

        # safety timer: every few seconds, check that the servo nodes are running
        self.timer = self.create_timer(CHECK_PERIOD, self.check_inputs)

        log.info('Servo driver is READY. Needs: horizontal_servo_node, vertical_servo_node')

    # 4.2 -------------------------------------------------------- pan_callback
    def pan_callback(self, msg):
        angle = limit(msg.data, PAN_LIMITS)         # DECIDE: stay inside the limits
        self.target[PAN_CHANNEL] = angle            # ACT later in smooth_step
        self.get_logger().info(f'Pan  (horizontal) -> {angle:5.1f} deg',
                               throttle_duration_sec=1.0)

    # 4.3 ------------------------------------------------------- tilt_callback
    def tilt_callback(self, msg):
        angle = limit(msg.data, TILT_LIMITS)        # DECIDE: stay inside the limits
        self.target[TILT_CHANNEL] = angle           # ACT later in smooth_step
        self.get_logger().info(f'Tilt (vertical)   -> {angle:5.1f} deg',
                               throttle_duration_sec=1.0)

    # 4.4 --------------------------------------------------------- smooth_step
    def smooth_step(self):
        max_step = MAX_SPEED * SMOOTH_PERIOD        # most degrees allowed in one step
        for channel in (PAN_CHANNEL, TILT_CHANNEL):
            distance = self.target[channel] - self.current[channel]
            step = SMOOTHING * distance             # big distance = big step, then slows down
            step = max(-max_step, min(max_step, step))
            self.current[channel] += step
            if abs(self.current[channel] - self.sent[channel]) >= MIN_CHANGE:
                self.move(channel, self.current[channel])
                self.sent[channel] = self.current[channel]

    # 4.4b --------------------------------------------------------------- move
    def move(self, channel, angle):
        self.pca.set_pulse(channel, angle_to_pulse(angle))

    # 4.5 -------------------------------------------------------- check_inputs
    def check_inputs(self):
        if self.count_publishers(PAN_TOPIC) == 0:
            self.get_logger().warn(
                f'Nobody publishes /{PAN_TOPIC}. '
                'Run:  ros2 run obj_tracker_control horizontal_servo_node')
        if self.count_publishers(TILT_TOPIC) == 0:
            self.get_logger().warn(
                f'Nobody publishes /{TILT_TOPIC}. '
                'Run:  ros2 run obj_tracker_control vertical_servo_node')

    # 4.6 ---------------------------------------------------------------- stop
    def stop(self):
        self.pca.off(PAN_CHANNEL)
        self.pca.off(TILT_CHANNEL)
        self.pca.close()
        print('[servo_driver_node] Servos switched off. Bye.')


# -----------------------------------------------------------------------------
# STEP 5: main() - start the node
# -----------------------------------------------------------------------------
def main(args=None):
    rclpy.init(args=args)
    try:
        node = ServoDriver()
    except OSError as error:
        print(f'[servo_driver_node] ERROR: cannot use the PCA9685 board: {error}')
        print('  Check wires (SDA pin 3, SCL pin 5) and run:  python3 i2c_scan.py')
        rclpy.try_shutdown()
        return
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    node.stop()
    node.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
