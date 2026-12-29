# object_detector_node: finds the BIGGEST red OR blue object in the camera picture.
#
#   /camera/image_raw  --->  [ object_detector_node ]  --->  /red_object/position  (x, y, area)
#                                                     --->  /red_object/box       (rectangle)
#
# Template: SUBSCRIBE + PUBLISH, the sense -> decide -> act cycle (Lesson 11, wall_avoider).
#
# Choose the colour with the parameter track_color ('red' or 'blue'):
#   at start:  ros2 run obj_tracker_vision object_detector_node --ros-args -p track_color:=blue
#   running:   ros2 param set /object_detector_node track_color blue
# The topic names stay "red_object/..." for both colours, so the display and
# servo nodes work without any change.

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, RegionOfInterest   # (1) message types
from geometry_msgs.msg import Point
from cv_bridge import CvBridge
from rcl_interfaces.msg import SetParametersResult   # answer to "ros2 param set"

# ---------- Which colour to track? ----------
# TRACK_COLOR = 'red'   # 'red' or 'blue'

# Colours in HSV (Hue, Saturation, Value). Hue goes 0..179 in OpenCV.
# Each colour is a list of (lower, upper) ranges.
COLOR_RANGES = {
    # red is at BOTH ends of the hue circle, so it needs two ranges
    'red': [
        (np.array([0, 120, 100]), np.array([10, 255, 255])),
        (np.array([170, 120, 100]), np.array([179, 255, 255])),
    ],
    # blue is in the middle: one range is enough
    'blue': [
        (np.array([100, 150, 70]), np.array([130, 255, 255])),
    ],
}

MIN_AREA = 500        # smaller spots (in pixels) are noise


class ObjectDetector(Node):
    def __init__(self):
        super().__init__('object_detector_node')
        # create_subscription(message type, topic name, callback, queue size)
        self.subscription = self.create_subscription(
            Image, 'camera/image_raw', self.image_callback, qos_profile_sensor_data)
        # create_publisher(message type, topic name, queue size)
        self.position_publisher = self.create_publisher(Point, 'red_object/position', 10)
        self.box_publisher = self.create_publisher(RegionOfInterest, 'red_object/box', 10)
        self.bridge = CvBridge()

        # parameter: which colour to track (can be changed while the node runs)
        self.declare_parameter('track_color', 'red')
        color = self.get_parameter('track_color').value
        if color not in COLOR_RANGES:
            raise ValueError(f"track_color must be one of {list(COLOR_RANGES)}, not '{color}'")
        self.color = color
        self.ranges = COLOR_RANGES[color]
        # call on_param_change every time someone runs "ros2 param set ..."
        self.add_on_set_parameters_callback(self.on_param_change)
        self.get_logger().info(f'Object detector has started. Tracking: {self.color.upper()}')

    def on_param_change(self, params):
        for p in params:
            if p.name == 'track_color':
                if p.value not in COLOR_RANGES:
                    return SetParametersResult(
                        successful=False,
                        reason=f"track_color must be one of {list(COLOR_RANGES)}")
                self.color = p.value
                self.ranges = COLOR_RANGES[p.value]
                self.get_logger().info(f'Now tracking: {p.value.upper()}')
        return SetParametersResult(successful=True)

    def image_callback(self, msg):
        # SENSE: ROS image -> OpenCV image
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')

        # DECIDE (a): keep only the pixels of our colour -> black/white mask
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = np.zeros(hsv.shape[:2], dtype=np.uint8)
        for lower, upper in self.ranges:               # red: 2 ranges, blue: 1 range
            mask = cv2.bitwise_or(mask, cv2.inRange(hsv, lower, upper))
        mask = cv2.erode(mask, None, iterations=2)     # remove small dots
        mask = cv2.dilate(mask, None, iterations=2)    # make the object whole again

        # DECIDE (b): find all shapes of our colour and keep the biggest one
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if len(contours) == 0:
            return                                     # no object of our colour
        biggest = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(biggest)
        if area < MIN_AREA:
            return                                     # too small: noise

        # DECIDE (c): the rectangle around it, and its center
        x, y, w, h = cv2.boundingRect(biggest)
        center_x = x + w // 2
        center_y = y + h // 2

        # ACT: publish the position (z = area)
        point = Point()
        point.x = float(center_x)
        point.y = float(center_y)
        point.z = float(area)
        self.position_publisher.publish(point)

        # ACT: publish the rectangle
        box = RegionOfInterest()
        box.x_offset = x
        box.y_offset = y
        box.width = w
        box.height = h
        self.box_publisher.publish(box)

        self.get_logger().info(
            f'{self.color.capitalize()} object at x = {center_x}, y = {center_y}, '
            f'area = {area:.0f}',
            throttle_duration_sec=1.0)


def main(args=None):
    rclpy.init(args=args)
    node = ObjectDetector()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
