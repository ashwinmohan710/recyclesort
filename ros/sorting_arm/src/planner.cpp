// Reads one job per line ("item_id reach_metres bin") and plans the arm's full cycle for each:
// hover over the belt, lower, grip, lift, carry to the bin, release, come back.
// The result is written as JSON joint trajectories for the web page to replay.
#include <array>
#include <fstream>
#include <map>
#include <memory>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include <geometry_msgs/msg/pose.hpp>
#include <moveit/move_group_interface/move_group_interface.hpp>
#include <moveit/robot_state/conversions.hpp>
#include <rclcpp/rclcpp.hpp>

using moveit::planning_interface::MoveGroupInterface;

namespace {

constexpr double HOVER = 0.36;  // metres, height of the flange above the robot base
constexpr double GRASP = 0.21;
constexpr double DROP = 0.40;

const std::map<std::string, std::array<double, 2>> BINS = {
    {"plastic", {0.05, 0.50}}, {"metal", {-0.30, 0.40}}, {"paper", {-0.48, 0.0}},
    {"glass", {-0.30, -0.40}}, {"other", {0.05, -0.50}},
};

geometry_msgs::msg::Pose pointing_down(double x, double y, double z) {
  geometry_msgs::msg::Pose pose;
  pose.position.x = x;
  pose.position.y = y;
  pose.position.z = z;
  pose.orientation.x = 1.0;
  pose.orientation.w = 0.0;
  return pose;
}

class Cycle {
public:
  Cycle(MoveGroupInterface& arm, const moveit::core::RobotState& ready) : arm_(arm), state_(ready) {}

  // Plan one motion from where the last one ended and append its points to the recording.
  bool move(const geometry_msgs::msg::Pose& goal, const std::string& planner, const std::string& label) {
    arm_.setStartState(state_);
    arm_.setPoseTarget(goal, "panda_link8");
    MoveGroupInterface::Plan plan;
    // Straight-line moves need gentler scaling to stay inside the joint limits. If a line still
    // breaks them, try slower, and as a last resort move joint to joint.
    const bool straight = planner == "LIN";
    bool planned = false;
    for (const double slow : {1.0, 0.5, 0.25}) {
      arm_.setPlannerId(planner);
      arm_.setMaxVelocityScalingFactor((straight ? 0.4 : 0.9) * slow);
      arm_.setMaxAccelerationScalingFactor((straight ? 0.25 : 0.6) * slow);
      planned = arm_.plan(plan) == moveit::core::MoveItErrorCode::SUCCESS;
      if (planned) break;
    }
    if (!planned && straight) {
      arm_.setPlannerId("PTP");
      planned = arm_.plan(plan) == moveit::core::MoveItErrorCode::SUCCESS;
      if (planned) RCLCPP_WARN(rclcpp::get_logger("planner"), "used a joint move for '%s'", label.c_str());
    }
    if (!planned) {
      RCLCPP_ERROR(rclcpp::get_logger("planner"), "planning failed at '%s'", label.c_str());
      return false;
    }
    const auto& trajectory = plan.trajectory.joint_trajectory;
    double last = 0.0;
    for (const auto& point : trajectory.points) {
      const double at = point.time_from_start.sec + point.time_from_start.nanosec * 1e-9;
      last = at;
      points_ << (first_ ? "" : ",") << "[" << time_ + at;
      first_ = false;
      for (double q : point.positions) points_ << "," << q;
      points_ << ",\"" << label << "\"]";
    }
    time_ += last;
    const auto& end = trajectory.points.back().positions;
    for (std::size_t i = 0; i < trajectory.joint_names.size(); ++i) {
      state_.setVariablePosition(trajectory.joint_names[i], end[i]);
    }
    state_.update();
    return true;
  }

  void pause(double seconds) { time_ += seconds; }
  double seconds() const { return time_; }
  std::string points() const { return points_.str(); }

private:
  MoveGroupInterface& arm_;
  moveit::core::RobotState state_;
  std::ostringstream points_;
  double time_ = 0.0;
  bool first_ = true;
};

}  // namespace

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  auto node = std::make_shared<rclcpp::Node>("planner", rclcpp::NodeOptions().automatically_declare_parameters_from_overrides(true));
  const std::string jobs_path = node->get_parameter("jobs").as_string();
  const std::string out_path = node->get_parameter("out").as_string();
  rclcpp::executors::SingleThreadedExecutor executor;
  executor.add_node(node);
  std::thread spinner([&executor] { executor.spin(); });

  MoveGroupInterface arm(node, "panda_arm");
  arm.setPlanningPipelineId("pilz_industrial_motion_planner");
  moveit::core::RobotState ready(arm.getRobotModel());
  ready.setToDefaultValues();
  ready.setToDefaultValues(ready.getJointModelGroup("panda_arm"), "ready");
  ready.update();

  std::ifstream jobs(jobs_path);
  std::ofstream out(out_path);
  out.precision(5);
  out << "{\"joints\":[";
  const auto names = arm.getJointNames();
  for (std::size_t i = 0; i < names.size(); ++i) out << (i ? "," : "") << "\"" << names[i] << "\"";
  out << "],\"cycles\":[";

  int id = 0, planned = 0, failed = 0;
  double reach = 0.0;
  std::string bin;
  while (jobs >> id >> reach >> bin) {
    const auto [bx, by] = BINS.at(bin);
    Cycle cycle(arm, ready);
    bool ok = cycle.move(pointing_down(reach, 0.0, HOVER), "PTP", "reach");
    ok = ok && cycle.move(pointing_down(reach, 0.0, GRASP), "LIN", "lower");
    cycle.pause(0.25);  // gripper closes
    const double grip_at = cycle.seconds();
    ok = ok && cycle.move(pointing_down(reach, 0.0, HOVER), "LIN", "lift");
    ok = ok && cycle.move(pointing_down(bx, by, DROP), "PTP", "carry");
    cycle.pause(0.25);  // gripper opens
    const double release_at = cycle.seconds();
    ok = ok && cycle.move(pointing_down(0.45, 0.0, HOVER), "PTP", "return");
    if (!ok) {
      ++failed;
      RCLCPP_ERROR(node->get_logger(), "could not plan item %d", id);
      continue;
    }
    out << (planned++ ? "," : "") << "{\"item\":" << id << ",\"bin\":\"" << bin << "\",\"seconds\":" << cycle.seconds()
        << ",\"grip\":" << grip_at << ",\"release\":" << release_at << ",\"points\":[" << cycle.points() << "]}";
  }
  out << "],\"bins\":{";
  bool first = true;
  for (const auto& [name, at] : BINS) {
    out << (first ? "" : ",") << "\"" << name << "\":[" << at[0] << "," << at[1] << "]";
    first = false;
  }
  out << "}}\n";
  RCLCPP_INFO(node->get_logger(), "planned %d cycles, %d failed", planned, failed);
  executor.cancel();
  spinner.join();
  rclcpp::shutdown();
  return planned > 0 && failed == 0 ? 0 : 1;
}
