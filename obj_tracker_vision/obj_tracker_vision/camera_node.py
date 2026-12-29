

import cv2
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image                      # (1) message type
from cv_bridge import CvBridge                         # OpenCV image <-> ROS image

# Raspberry Pi camera on the CAM/DISP port (libcamera -> OpenCV), 640 x 480
PI_CAMERA = ('libcamerasrc ! video/x-raw,width=640,height=480,format=BGRx ! '
             'videoconvert ! video/x-raw,format=BGR ! appsink drop=true max-buffers=1')


class CameraNode(Node):
    def __init__(self):
        super().__init__('camera_node')
        # create_publisher(message type, topic name, queue size)
        self.publisher = self.create_publisher(
            Image, 'camera/image_raw', qos_profile_sensor_data)    # (2) topic name
        self.bridge = CvBridge()

        # open the camera
        self.camera = cv2.VideoCapture(PI_CAMERA, cv2.CAP_GSTREAMER)
        # USB webcam instead:  self.camera = cv2.VideoCapture(0)
        if self.camera.isOpened():
            self.get_logger().info('Camera node has started.')
        else:
            self.get_logger().error('Cannot open the camera! Is another program using it?')

        self.timer = self.create_timer(1.0 / 15, self.timer_callback)   # 15 pictures per second

    def timer_callback(self):
        ok, frame = self.camera.read()                 # take one picture
        if not ok:
            self.get_logger().warn('No picture from the camera.', throttle_duration_sec=2.0)
            return

        msg = self.bridge.cv2_to_imgmsg(frame, encoding='bgr8')   # (3) fill the message
        msg.header.stamp = self.get_clock().now().to_msg()        # when
        msg.header.frame_id = 'camera_link'                       # where (TF frame)
        self.publisher.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = CameraNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
