#!/usr/bin/env bash
# Runs inside the ros:jazzy container: builds the planner and plans every job in recordings/jobs.txt.
set -eo pipefail
apt-get update -qq
apt-get install -y -qq python3-colcon-common-extensions ros-jazzy-moveit ros-jazzy-moveit-resources-panda-moveit-config >/dev/null
source /opt/ros/jazzy/setup.bash
mkdir -p /tmp/ws && cd /tmp/ws
colcon build --base-paths /ws/ros --event-handlers console_cohesion+
source install/setup.bash
rm -f /ws/recordings/cycles.json
ros2 launch sorting_arm plan.launch.py jobs:=/ws/recordings/jobs.txt out:=/ws/recordings/cycles.json
# the launch exits cleanly even if the planner failed, so check what it wrote
python3 - <<'PY'
import json
jobs = [line for line in open("/ws/recordings/jobs.txt") if line.strip()]
cycles = json.load(open("/ws/recordings/cycles.json"))["cycles"]
assert len(cycles) == len(jobs), f"planned {len(cycles)} of {len(jobs)}"
print("planned", len(cycles), "cycles")
PY
