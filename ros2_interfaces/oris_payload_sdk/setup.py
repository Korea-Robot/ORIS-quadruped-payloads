# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
from glob import glob

from setuptools import find_packages, setup

package_name = 'oris_payload_sdk'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='remmarp',
    maintainer_email='remmarp@gmail.com',
    description='ROS2 client SDK for the ORIS quadruped payload platform',
    license='GPL-3.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'oris_sdk = oris_payload_sdk.cli:main',
            'mock_robot = oris_payload_sdk.examples.mock_robot:main',
            'gnss_monitor_example = '
            'oris_payload_sdk.examples.gnss_monitor_example:main',
            'service_call_example = '
            'oris_payload_sdk.examples.service_call_example:main',
            'common_interface_example = '
            'oris_payload_sdk.examples.common_interface_example:main',
        ],
    },
)
