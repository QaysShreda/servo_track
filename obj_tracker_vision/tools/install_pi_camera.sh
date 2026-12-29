#!/bin/bash
# =============================================================================
# Install the Raspberry Pi camera (CSI port, CAM/DISP 0/1) on
# Ubuntu 24.04 + Raspberry Pi 5.
#
# Why: Ubuntu's libcamera (0.2) does not support the Raspberry Pi 5 camera
#      system. We build the Raspberry Pi version of libcamera from source.
#
# Run (takes about 20-40 minutes):
#      bash install_pi_camera.sh
# =============================================================================

set -e   # stop at the first error

LIBCAMERA_VERSION="v0.7.2+rpt20261009"
SRC_DIR="$HOME/libcamera-rpi"
GST_PATH="/usr/local/lib/aarch64-linux-gnu/gstreamer-1.0"

echo "=== Step 1/6: Install build tools ==="
sudo apt update
sudo apt install -y git meson ninja-build pkg-config cmake \
    python3-yaml python3-ply python3-jinja2 \
    libyaml-dev libgnutls28-dev openssl libssl-dev \
    libglib2.0-dev libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev \
    libevent-dev libdrm-dev libjpeg-dev libtiff-dev libudev-dev \
    libboost-dev nlohmann-json3-dev \
    gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good

echo "=== Step 2/6: Remove Ubuntu's GStreamer libcamera plugin ==="
# It uses the old libcamera and would hide the new one.
sudo apt remove -y gstreamer1.0-libcamera || true

echo "=== Step 3/6: Download Raspberry Pi libcamera ($LIBCAMERA_VERSION) ==="
if [ ! -d "$SRC_DIR" ]; then
    git clone --depth 1 --branch "$LIBCAMERA_VERSION" \
        https://github.com/raspberrypi/libcamera.git "$SRC_DIR"
fi
cd "$SRC_DIR"

echo "=== Step 4/6: Build (this is the slow part) ==="
if [ ! -d build ]; then
    meson setup build --buildtype=release \
        -Dpipelines=rpi/vc4,rpi/pisp \
        -Dipas=rpi/vc4,rpi/pisp \
        -Dv4l2=enabled \
        -Dgstreamer=enabled \
        -Dtest=false \
        -Dlc-compliance=disabled \
        -Dcam=enabled \
        -Dqcam=disabled \
        -Ddocumentation=disabled \
        -Dpycamera=disabled
fi
ninja -C build -j 3          # 3 jobs so the Pi does not run out of memory

echo "=== Step 5/6: Install ==="
sudo ninja -C build install
sudo ldconfig

# Tell GStreamer (and OpenCV) where the new libcamera plugin is
if ! grep -q "$GST_PATH" "$HOME/.bashrc"; then
    echo "export GST_PLUGIN_PATH=$GST_PATH" >> "$HOME/.bashrc"
fi
export GST_PLUGIN_PATH="$GST_PATH"
rm -rf "$HOME/.cache/gstreamer-1.0"     # forget the old plugin list

# Permission to use the camera
sudo usermod -aG video "$USER"

echo "=== Step 6/6: Test ==="
echo "--- Cameras found by libcamera:"
cam --list || true

echo "--- Taking a test picture: ~/camera_test.jpg"
timeout 15 gst-launch-1.0 -q libcamerasrc \
    ! video/x-raw,width=640,height=480,format=BGRx ! videoconvert \
    ! jpegenc snapshot=true ! filesink location="$HOME/camera_test.jpg" || true

if [ -s "$HOME/camera_test.jpg" ]; then
    echo ""
    echo "DONE: The camera works. Picture saved to ~/camera_test.jpg"
    echo "Open a NEW terminal (or run: source ~/.bashrc) before using ROS."
else
    echo ""
    echo "The picture was not taken. Check the ribbon cable and run:"
    echo "    cam --list"
fi
