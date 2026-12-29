#!/usr/bin/env python3
"""
Camera test: open the camera and show the live picture in a window.

No ROS needed. Run:
    python3 camera_test.py

Keys in the window:
    q  -> quit
    s  -> save a picture (snapshot_1.jpg, snapshot_2.jpg, ...)
"""

import os
import time

# Hide the long log messages from libcamera and OpenCV (must be before cv2)
os.environ.setdefault('LIBCAMERA_LOG_LEVELS', '*:ERROR')
os.environ.setdefault('OPENCV_LOG_LEVEL', 'ERROR')
# Where the Raspberry Pi libcamera GStreamer plugin is installed
os.environ.setdefault('GST_PLUGIN_PATH',
                      '/usr/local/lib/aarch64-linux-gnu/gstreamer-1.0')

import cv2  # noqa: E402


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

CAMERA_TYPE = 'csi'   # 'csi' = Raspberry Pi camera (CAM/DISP port)
#                       'usb' = USB webcam
USB_ID = 0            # for 'usb' only: 0 = /dev/video0
WIDTH = 640
HEIGHT = 480
WINDOW_NAME = 'Camera Test  (q = quit, s = save)'


def open_camera():
    """Open the camera chosen in CAMERA_TYPE."""
    if CAMERA_TYPE == 'csi':
        # Raspberry Pi camera: libcamera -> GStreamer -> OpenCV
        pipeline = (
            f'libcamerasrc ! video/x-raw,width={WIDTH},height={HEIGHT},format=BGRx ! '
            'videoconvert ! video/x-raw,format=BGR ! '
            'appsink drop=true max-buffers=1')
        return cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)

    # USB webcam
    camera = cv2.VideoCapture(USB_ID, cv2.CAP_V4L2)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
    return camera


def find_camera_users():
    """Return [(pid, name, paused)] of programs that are using the camera."""
    users = []
    for pid in os.listdir('/proc'):
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            fd_dir = f'/proc/{pid}/fd'
            uses_camera = any(
                os.readlink(os.path.join(fd_dir, fd)).startswith('/dev/media')
                for fd in os.listdir(fd_dir))
            if uses_camera:
                with open(f'/proc/{pid}/stat') as f:
                    stat = f.read()
                name = stat[stat.find('(') + 1:stat.rfind(')')]
                paused = stat[stat.rfind(')') + 2] == 'T'
                users.append((int(pid), name, paused))
        except OSError:
            continue        # process ended, or not ours
    return users


def main():
    print(f'Opening the {CAMERA_TYPE.upper()} camera ...')

    # Only ONE program can use the Raspberry Pi camera at a time
    if CAMERA_TYPE == 'csi':
        users = find_camera_users()
        if users:
            print('ERROR: The camera is already used by another program:')
            for pid, name, paused in users:
                state = '  (PAUSED with Ctrl+Z)' if paused else ''
                print(f'  - PID {pid}: {name}{state}')
            pids = ' '.join(str(pid) for pid, _, _ in users)
            print('Stop it with Ctrl+C in its terminal, or run:')
            print(f'  kill -9 {pids}')
            return

    camera = open_camera()

    ok, frame = camera.read() if camera.isOpened() else (False, None)
    if not ok:
        print('ERROR: Cannot read a picture from the camera.')
        if CAMERA_TYPE == 'csi':
            print('  - Did you run tools/install_pi_camera.sh ?')
            print('  - Did you open a NEW terminal after the install?')
            print('  - Check with:  cam --list')
        else:
            print('  - Is the USB camera plugged in?  ls /dev/video*')
        return

    print(f'Camera OK: {frame.shape[1]} x {frame.shape[0]}')
    print('Press q in the window to quit, s to save a picture.')

    snapshot = 0
    last_time = time.time()

    while True:
        ok, frame = camera.read()
        if not ok:
            print('ERROR: Lost the camera.')
            break

        # Frames per second
        now = time.time()
        fps = 1.0 / max(now - last_time, 1e-6)
        last_time = now

        cv2.putText(frame, f'FPS: {fps:.0f}', (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        cv2.imshow(WINDOW_NAME, frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        if key == ord('s'):
            snapshot += 1
            name = f'snapshot_{snapshot}.jpg'
            cv2.imwrite(name, frame)
            print(f'Saved {name}')

    camera.release()
    cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
