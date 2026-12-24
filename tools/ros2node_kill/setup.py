from setuptools import setup

package_name = 'ros2node_kill'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    entry_points={'ros2node.verb': ['kill = ros2node_kill.verb:KillVerb']},
)
