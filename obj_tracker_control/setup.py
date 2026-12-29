from setuptools import find_packages, setup

package_name = 'obj_tracker_control'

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
            'servo_driver_node = obj_tracker_control.servo_driver_node:main',
            'horizontal_servo_node = obj_tracker_control.horizontal_servo_node:main',
            'vertical_servo_node = obj_tracker_control.vertical_servo_node:main',
        ],
    },
)
