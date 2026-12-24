# ROS 2 小工具 · ROS 2 Dev Tools

面向 **Linux + ROS 2 Humble** 的本机调试工具。第一个工具 `ros2node-kill` 给 ROS 2 CLI 加上 `ros2 node kill`，根据节点名找到本机进程并发送 `SIGINT`，适合在仿真或开发时停止单个节点、同名节点或当前域里的一组节点。

## 快速开始

已安装 ROS 2 Humble、colcon 和 Git 的 Linux 用户，可在终端复制下面的命令。已有源码时，从仓库根目录执行后面三行安装命令即可。

```bash
source /opt/ros/humble/setup.bash
git clone https://github.com/hahaha439/ros2-dev-tools.git
cd ros2-dev-tools
colcon build --base-paths tools --symlink-install --packages-select ros2node_kill
source install/setup.bash
ros2 node kill --help
```

日常使用时，加载工作区后运行一条命令即可。第一次试用建议先看预览：

```bash
ros2 node kill --all --dry-run  # 预览 PID
ros2 node kill /my_node        # 停止所有确认匹配这个名字的本机进程
```

启动目标节点和运行命令的终端需使用同一个 `ROS_DOMAIN_ID`，并在启动前设置 `ROS_LOCALHOST_ONLY=1`。若多个节点在同一进程里，发信号会影响整个进程。 [中文说明与完整示例](tools/ros2node_kill/README.zh-CN.md)

## English

Small local debugging tools for **ROS 2 Humble on Linux**. The first tool, `ros2node-kill`, adds `ros2 node kill` to the ROS 2 CLI. It resolves verified local PIDs by graph name and sends `SIGINT`. It supports exact-name matches, duplicate names, bulk stopping within the current ROS domain, and a dry run.

Copy the installation block above, then try `ros2 node kill --all --dry-run`. Run the command and target nodes in the same domain with `ROS_LOCALHOST_ONLY=1` set before startup. A signal affects every node hosted by the target process. [English documentation and test instructions](tools/ros2node_kill/README.md)

[Apache-2.0](LICENSE)
