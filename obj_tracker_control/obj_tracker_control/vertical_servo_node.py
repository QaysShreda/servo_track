# =============================================================================
#  LESSON: vertical_servo_node
#  Tilts the camera UP / DOWN to keep the red object in the middle.
#
#   /red_object/position (x, y, area) --> [ vertical_servo_node ] --> /servo/tilt (angle)
#
#  Template: SUBSCRIBE + PUBLISH, the SENSE -> DECIDE -> ACT cycle (Lesson 11).
#  It only uses y. The horizontal_servo_node does the same job with x.
#
#  Steps in this file:
#    STEP 1  Import the libraries
#    STEP 2  Settings (center, dead zone, speed, direction, limits)
#    STEP 3  VerticalServo node
#              3.1  __init__           create subscriber, publisher, timer
#              3.2  position_callback  SENSE -> DECIDE -> ACT
#              3.3  compute_error      SENSE:  pixels from the middle
#              3.4  compute_angle      DECIDE: new angle (P-controller)
#              3.5  publish_angle      ACT:    send the angle to the driver
#              3.6  check_connections  warn if other nodes are not running
#    STEP 4  main()  start the node
# =============================================================================


# -----------------------------------------------------------------------------
# STEP 1: Import the libraries
# -----------------------------------------------------------------------------
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from geometry_msgs.msg import Point                 # input:  x, y, area of the object
from std_msgs.msg import Float32                    # output: one number (angle)


# -----------------------------------------------------------------------------
# STEP 2: Settings
# -----------------------------------------------------------------------------
INPUT_TOPIC = 'red_object/position'
OUTPUT_TOPIC = 'servo/tilt'

IMAGE_CENTER_Y = 240        # picture is 480 pixels high -> middle = 240
DEAD_ZONE = 20              # closer than 20 pixels to the middle: do not move
KP = 0.01                   # degrees to turn for every pixel of error
DIRECTION = -1              # -1: this servo is mounted the other way. Wrong way? use 1

MIN_ANGLE = 30.0            # limits of the vertical servo (tested: 30..150)
MAX_ANGLE = 150.0
START_ANGLE = 90.0

CHECK_PERIOD = 3.0          # seconds between "is everybody running?" checks


# -----------------------------------------------------------------------------
# STEP 3: The node
# -----------------------------------------------------------------------------
class VerticalServo(Node):

    # 3.1 ------------------------------------------------------------ __init__
    def __init__(self):
        super().__init__('vertical_servo_node')
        log = self.get_logger()

        # create_subscription(message type, topic name, callback, queue size)
        self.subscription = self.create_subscription(
            Point, INPUT_TOPIC, self.position_callback, 10)
        # create_publisher(message type, topic name, queue size)
        self.publisher = self.create_publisher(Float32, OUTPUT_TOPIC, 10)
        # timer: every few seconds, check that the other nodes are running
        self.timer = self.create_timer(CHECK_PERIOD, self.check_connections)

        self.angle = START_ANGLE
        self.got_message = False                    # did we see the object lately?

        log.info(f'Listening : /{INPUT_TOPIC}  (needs camera_node + object_detector_node)')
        log.info(f'Publishing: /{OUTPUT_TOPIC}  (needs servo_driver_node)')
        log.info(f'Settings  : center y = {IMAGE_CENTER_Y}, dead zone = {DEAD_ZONE} px, '
                 f'KP = {KP}, direction = {DIRECTION}')
        log.info('Vertical servo node is READY.')

    # 3.2 --------------------------------------------------- position_callback
    def position_callback(self, msg):
        self.got_message = True

        error = self.compute_error(msg.y)           # SENSE
        if abs(error) < DEAD_ZONE:                  # DECIDE (a): close enough?
            self.get_logger().info(
                f'y = {msg.y:.0f}  CENTERED  (tilt = {self.angle:.1f} deg)',
                throttle_duration_sec=1.0)
            return
        self.angle = self.compute_angle(error)      # DECIDE (b): new angle
        self.publish_angle()                        # ACT

        side = 'DOWN' if error > 0 else 'UP  '
        self.get_logger().info(
            f'y = {msg.y:.0f}  object {side} by {abs(error):.0f} px  ->  '
            f'tilt = {self.angle:.1f} deg',
            throttle_duration_sec=1.0)

    # 3.3 ------------------------------------------------------- compute_error
    def compute_error(self, y):
        """+ = object is below the middle, - = above."""
        return y - IMAGE_CENTER_Y

    # 3.4 ------------------------------------------------------- compute_angle
    def compute_angle(self, error):
        """P-controller: tilt a little, more when the error is big."""
        angle = self.angle - DIRECTION * KP * error
        return max(MIN_ANGLE, min(MAX_ANGLE, angle))

    # 3.5 ------------------------------------------------------- publish_angle
    def publish_angle(self):
        msg = Float32()
        msg.data = self.angle
        self.publisher.publish(msg)

    # 3.6 --------------------------------------------------- check_connections
    def check_connections(self):
        log = self.get_logger()
        if self.count_publishers(INPUT_TOPIC) == 0:
            log.warn(f'Nobody publishes /{INPUT_TOPIC}. '
                     'Run:  ros2 run obj_tracker_vision object_detector_node')
        elif not self.got_message:
            log.warn('No red object seen in the last seconds. Show a red object to the camera.')
        if self.count_subscribers(OUTPUT_TOPIC) == 0:
            log.warn(f'Nobody listens to /{OUTPUT_TOPIC}. '
                     'Run:  ros2 run obj_tracker_control servo_driver_node')
        self.got_message = False


# -----------------------------------------------------------------------------
# STEP 4: main() - start the node
# -----------------------------------------------------------------------------
def main(args=None):
    rclpy.init(args=args)
    node = VerticalServo()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    node.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
