#!/usr/bin/env python3
"""
Camera connection test for Raspberry Pi 5 (no ROS needed).

Checks the camera step by step and tells you where the problem is:

    Step 1: Is a camera connected to the CSI port (CAM/DISP 0 or 1)?
    Step 2: Is a USB camera connected?
    Step 3: Do we have permission to use the camera?
    Step 4: Can we grab a picture?
            - CSI camera  -> through libcamera (GStreamer)
            - USB camera  -> through V4L2
    Step 5: Save the picture and show it in a window.

Run:
    python3 camera_check.py
"""

import os

# Hide the long log messages from libcamera and OpenCV (must be before cv2)
os.environ.setdefault('LIBCAMERA_LOG_LEVELS', '*:ERROR')
os.environ.setdefault('OPENCV_LOG_LEVEL', 'ERROR')
# Where the Raspberry Pi libcamera GStreamer plugin is installed
os.environ.setdefault('GST_PLUGIN_PATH',
                      '/usr/local/lib/aarch64-linux-gnu/gstreamer-1.0')

import cv2  # noqa: E402

# Picture size for the test
WIDTH = 640
HEIGHT = 480

# Known Raspberry Pi camera sensors (name in the kernel -> camera module)
KNOWN_SENSORS = {
    'ov5647': 'Camera Module v1 (5 MP)',
    'imx219': 'Camera Module v2 (8 MP)',
    'imx708': 'Camera Module 3 (12 MP)',
    'imx477': 'HQ Camera (12 MP)',
    'imx296': 'Global Shutter Camera',
    'imx500': 'AI Camera',
}

# Video devices that belong to the Pi itself (not real USB cameras)
PI_INTERNAL_DEVICES = ('rp1-cfe', 'pispbe', 'rpivid', 'bcm2835', 'hevc')

V4L_DIR = '/sys/class/video4linux'
SAVE_FILE = 'camera_test.jpg'


def read_name(device):
    """Return the name of a /sys/class/video4linux device."""
    try:
        with open(os.path.join(V4L_DIR, device, 'name')) as f:
            return f.read().strip()
    except OSError:
        return ''


def find_csi_camera():
    """Step 1: look for a camera sensor on the CSI (CAM/DISP) port."""
    if not os.path.isdir(V4L_DIR):
        return None
    for device in sorted(os.listdir(V4L_DIR)):
        if not device.startswith('v4l-subdev'):
            continue
        name = read_name(device)              # example: 'ov5647 11-0036'
        sensor = name.split()[0] if name else ''
        if sensor in KNOWN_SENSORS:
            return sensor
    return None


def find_usb_cameras():
    """Step 2: look for USB cameras (/dev/videoN that are not Pi parts)."""
    cameras = []
    if not os.path.isdir(V4L_DIR):
        return cameras
    for device in sorted(os.listdir(V4L_DIR)):
        if not device.startswith('video'):
            continue
        name = read_name(device)
        if not name.startswith(PI_INTERNAL_DEVICES):
            cameras.append((int(device[5:]), name))
    return cameras


def check_permission():
    """Step 3: can this user open /dev/video0?"""
    path = '/dev/video0'
    if not os.path.exists(path):
        return True          # nothing to check
    return os.access(path, os.R_OK | os.W_OK)


def grab_from_csi():
    """Step 4a: grab one picture from the CSI camera through libcamera."""
    pipeline = (
        f'libcamerasrc ! video/x-raw,width={WIDTH},height={HEIGHT},format=BGRx ! '
        'videoconvert ! video/x-raw,format=BGR ! appsink drop=true max-buffers=1'
    )
    camera = cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)
    if not camera.isOpened():
        return None
    for _ in range(10):      # first pictures can be dark, skip a few
        ok, frame = camera.read()
    camera.release()
    return frame if ok else None


def grab_from_usb(index):
    """Step 4b: grab one picture from a USB camera through V4L2."""
    camera = cv2.VideoCapture(index, cv2.CAP_V4L2)
    if not camera.isOpened():
        return None
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
    for _ in range(10):
        ok, frame = camera.read()
    camera.release()
    return frame if ok else None


def show_picture(frame, title):
    """Step 5: save the picture and show it (if a screen is connected)."""
    cv2.imwrite(SAVE_FILE, frame)
    print(f'   Picture saved to: {os.path.abspath(SAVE_FILE)}')

    if not os.environ.get('DISPLAY'):
        print('   No screen (DISPLAY not set) -> open the saved file instead.')
        return
    try:
        cv2.imshow(title, frame)
        print('   Showing picture. Press any key in the window to close.')
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    except cv2.error:
        print('   Could not open a window -> open the saved file instead.')


def main():
    print('=' * 55)
    print(' Camera connection test')
    print('=' * 55)

    # Step 1
    sensor = find_csi_camera()
    if sensor:
        print(f'[OK]   Step 1: CSI camera found: {sensor} '
              f'({KNOWN_SENSORS[sensor]})')
    else:
        print('[--]   Step 1: No camera on the CSI (CAM/DISP) port')

    # Step 2
    usb_cameras = find_usb_cameras()
    if usb_cameras:
        for index, name in usb_cameras:
            print(f'[OK]   Step 2: USB camera found: /dev/video{index} ({name})')
    else:
        print('[--]   Step 2: No USB camera found')

    if not sensor and not usb_cameras:
        print('\n[FAIL] No camera detected.')
        print('       - CSI: power off, check the ribbon cable direction')
        print('         and that the latch is closed, then power on.')
        print('       - USB: unplug and plug the camera again.')
        return

    # Step 3
    if check_permission():
        print('[OK]   Step 3: Permission to use the camera')
    else:
        print('[FAIL] Step 3: No permission. Run this, then log out and in:')
        print('       sudo usermod -aG video $USER')
        return

    # Step 4 + 5: CSI camera
    if sensor:
        frame = grab_from_csi()
        if frame is not None:
            print(f'[OK]   Step 4: Got a picture from the CSI camera '
                  f'({frame.shape[1]}x{frame.shape[0]})')
            show_picture(frame, 'CSI camera test')
            return
        print('[FAIL] Step 4: CSI camera is connected, but libcamera')
        print('       could not read it.')
        print('       On Raspberry Pi 5 you need the Raspberry Pi version')
        print('       of libcamera (Ubuntu\'s libcamera does not support it).')

    # Step 4 + 5: USB camera
    for index, name in usb_cameras:
        frame = grab_from_usb(index)
        if frame is not None:
            print(f'[OK]   Step 4: Got a picture from /dev/video{index} '
                  f'({frame.shape[1]}x{frame.shape[0]})')
            show_picture(frame, 'USB camera test')
            return
        print(f'[FAIL] Step 4: Could not read a picture from /dev/video{index}')


if __name__ == '__main__':
    main()
