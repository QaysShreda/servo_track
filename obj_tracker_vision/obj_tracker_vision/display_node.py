# display_node: shows the camera picture with the red object on it.
#
#   /camera/image_raw     ---+
#   /red_object/position  ---+--->  [ display_node ]  --->  window
#   /red_object/box       ---+
#
# Template: 3 SUBSCRIBERS. Two callbacks only SAVE the newest data,
# the image callback DRAWS it (like pose_callback in Lesson 11, wall_avoider).

import cv2
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, RegionOfInterest   # (1) message types
from geometry_msgs.msg import Point
from cv_bridge import CvBridge

GREEN = (0, 255, 0)   # colours in OpenCV are (Blue, Green, Red)
RED = (0, 0, 255)


class DisplayNode(Node):
    def __init__(self):
        super().__init__('display_node')
        # create_subscription(message type, topic name, callback, queue size)
        self.image_subscription = self.create_subscription(
            Image, 'camera/image_raw', self.image_callback, qos_profile_sensor_data)
        self.position_subscription = self.create_subscription(
            Point, 'red_object/position', self.position_callback, 10)
        self.box_subscription = self.create_subscription(
            RegionOfInterest, 'red_object/box', self.box_callback, 10)
        self.bridge = CvBridge()

        self.position = None      # the newest position (none yet)
        self.box = None           # the newest rectangle (none yet)
        self.frames_without_object = 0
        self.get_logger().info('Display node has started.')

    def position_callback(self, msg):
        self.position = msg       # save the newest position
        self.frames_without_object = 0

    def box_callback(self, msg):
        self.box = msg            # save the newest rectangle

    def image_callback(self, msg):
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')

        # the detector sends nothing when it sees no red object:
        # after 5 pictures without a new position, the object is lost
        self.frames_without_object += 1
        if self.position is not None and self.box is not None \
                and self.frames_without_object <= 5:
            self.draw_object(frame)
        else:
            cv2.putText(frame, 'No red object', (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, RED, 2)

        cv2.imshow('Red Object Tracker', frame)
        cv2.waitKey(1)            # needed to update the window

    def draw_object(self, frame):
        x = int(self.position.x)
        y = int(self.position.y)
        area = int(self.position.z)
        b = self.box

        # rectangle around the object, and a dot at its center
        cv2.rectangle(frame, (b.x_offset, b.y_offset),
                      (b.x_offset + b.width, b.y_offset + b.height), GREEN, 2)
        cv2.circle(frame, (x, y), 5, RED, -1)

        # text: position above the rectangle, area in the corner
        cv2.putText(frame, f'x={x}  y={y}', (b.x_offset, max(b.y_offset - 10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, GREEN, 2)
        cv2.putText(frame, f'area = {area} px', (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, GREEN, 2)


def main(args=None):
    rclpy.init(args=args)
    node = DisplayNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
