#!/usr/bin/env python3
# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Nodo ROS 2 (Jazzy) opcional que envuelve el mismo núcleo delta_core.

Publica /delta/joint_states (sensor_msgs/JointState) y /delta/pose
(geometry_msgs/PointStamped); recibe /delta/run (std_msgs/String con el mismo
JSON que el tópico MQTT cmd/run) y /delta/stop (std_msgs/Empty).
Útil si la celda se integra también por ROS 2; el servidor MQTT
(delta_server.py) es la vía principal hacia Node-RED.

    source /opt/ros/jazzy/setup.bash
    python3 rpi/ros2_delta_node.py [--sim]
"""
import json
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rclpy  # noqa: E402
from geometry_msgs.msg import PointStamped  # noqa: E402
from rclpy.node import Node  # noqa: E402
from sensor_msgs.msg import JointState  # noqa: E402
from std_msgs.msg import Empty, String  # noqa: E402

from delta_core import executor, trajectory  # noqa: E402
from delta_core.hardware.robots import DynamixelRobot, SimRobot  # noqa: E402
from delta_core.kinematics.analytic import fk_closed  # noqa: E402
from delta_core.model import DeltaModel  # noqa: E402


class DeltaNode(Node):
    def __init__(self, sim=False):
        super().__init__("delta_controller")
        self.m = DeltaModel.load()
        self.robot = SimRobot(self.m) if sim else DynamixelRobot(self.m)
        self.robot.connect()
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.pub_js = self.create_publisher(JointState, "/delta/joint_states", 10)
        self.pub_p = self.create_publisher(PointStamped, "/delta/pose", 10)
        self.res = self.create_publisher(String, "/delta/result", 10)
        self.create_subscription(String, "/delta/run", self.on_run, 10)
        self.create_subscription(Empty, "/delta/stop", lambda _: self.stop.set(), 10)
        self.create_timer(0.05, self.publish_state)

    def publish_state(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            q, qd, tau = self.robot.read()
        finally:
            self.lock.release()
        js = JointState()
        js.header.stamp = self.get_clock().now().to_msg()
        js.name = ["theta1", "theta2", "theta3"]
        js.position, js.velocity, js.effort = list(map(float, q)), list(map(float, qd)), list(map(float, tau))
        self.pub_js.publish(js)
        p = fk_closed(self.m, q)
        if p is not None:
            ps = PointStamped(); ps.header = js.header; ps.header.frame_id = "delta_base"
            ps.point.x, ps.point.y, ps.point.z = map(float, p)
            self.pub_p.publish(ps)

    def on_run(self, msg):
        cmd = json.loads(msg.data)
        threading.Thread(target=self._run, args=(cmd,), daemon=True).start()

    def _run(self, cmd):
        r = cmd.get("rutina", {"kind": "pick_place"})
        traj = trajectory.build(r.get("kind"), dt=self.m.dt, **{k: v for k, v in r.items() if k != "kind"})
        self.stop.clear()
        with self.lock:
            try:
                executor.move_to(self.m, self.robot, traj.p[0], stop_event=self.stop)
                met, _ = executor.execute(self.m, self.robot, traj, cmd.get("solver", "analitico"),
                                          cmd.get("controlador", "pid"), stop_event=self.stop)
                self.res.publish(String(data=json.dumps(met)))
            except Exception as e:
                self.get_logger().error(str(e))


def main():
    rclpy.init()
    node = DeltaNode(sim="--sim" in sys.argv)
    try:
        rclpy.spin(node)
    finally:
        node.robot.close(); rclpy.shutdown()


if __name__ == "__main__":
    main()
