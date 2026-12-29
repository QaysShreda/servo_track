from setuptools import find_packages, setup

package_name = 'obj_tracker_vision'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='ros2',
    maintainer_email='ros2@todo.todo',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'camera_node = obj_tracker_vision.camera_node:main',
            'object_detector_node = obj_tracker_vision.object_detector_node:main',
            'display_node = obj_tracker_vision.display_node:main',
        ],
    },
)
