# RecycleSort

A sorting line for litter. A camera looks down at a belt, OpenCV finds each item, a small network picks a
bin, and MoveIt 2 plans the arm that moves it there. Watch it run, speed up the belt, and see what the
arm misses.

![The belt camera and the arm](docs/line.png)

## How it works

1. Cut-outs of real litter from the [TACO](https://github.com/pedropro/TACO) photos are laid on a belt.
2. `vision.py` finds them with OpenCV and a fine-tuned MobileNetV3 sorts each into plastic, metal, paper,
   glass or other.
3. A C++ ROS 2 node asks MoveIt 2 (Pilz planner, Franka Panda arm) for a pick and drop motion per item.
   CI runs it in a ROS 2 Jazzy container and saves the motions.
4. The web page replays them. An item is missed if the arm is still busy when it arrives.

## Results

| | |
| --- | --- |
| Held-out TACO objects (685, from photos not used in training) | 63% in the right bin |
| Always guessing "plastic" on the same objects | 49% |
| The 40 larger held-out items on the belt | 38 found, 30 of those sorted right |

Glass is the weakest (27% recall), with few examples and clear surfaces.

## What is simulated

The belt is a picture made from real cut-outs on a plain background, so finding items is much easier than
on a real line. The arm motions are planned but not physically simulated: there is no gripper contact,
weight or dropping.

## Run it

```bash
pip install -r requirements.txt
(cd web && npm ci && npm run build)
uvicorn recyclesort.server:app --port 8099
```

Open http://localhost:8099.

To retrain, `pip install -r requirements-train.txt`, then `python -m recyclesort.train` (downloads the
TACO photos) and `python -m recyclesort.belt`. To plan the motions again, delete
`recordings/cycles.json` and run `ros/plan_in_ros.sh` in a `ros:jazzy` container, as the CI file does.

## Stack

C++17, ROS 2, MoveIt 2, Python, PyTorch, ONNX Runtime, OpenCV, FastAPI, React, TypeScript, three.js.

Arm model from [moveit_resources](https://github.com/moveit/moveit_resources) (BSD).
