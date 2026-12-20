"""Manual driving for the private Gazebo session, using the launcher's input pipe."""

import json
import select
import sys
import time

import rclpy
from geometry_msgs.msg import Twist


def keyboard(sim, ready):
    start = time.monotonic()
    initial = None
    last = 0
    telemetry = 0
    last_input = 0
    twist = Twist()
    ready_sent = False
    finish = None
    try:
        while time.monotonic() - start < 900:
            rclpy.spin_once(sim.node, timeout_sec=0.025)
            if not ready_sent and time.monotonic() - start > 120:
                raise TimeoutError("Waiting for the Gazebo recorder and laser.")
            if not sim.truth:
                continue
            now = next(reversed(sim.truth))
            if initial is None:
                if ready() and sim.cmd.get_subscription_count():
                    initial = now
                continue
            if now - initial < 1500000000:
                continue
            if not ready_sent:
                print("Drive ready", flush=True)
                ready_sent = True
            if now - telemetry >= 100000000:
                print("Gazebo pose " + json.dumps(sim.truth[now]), flush=True)
                telemetry = now
            if finish is None and select.select([sys.stdin], [], [], 0)[0]:
                line = sys.stdin.readline()
                if not line:
                    raise RuntimeError("Drive window disconnected.")
                v, w, done = json.loads(line)
                last_input = time.monotonic()
                twist.linear.x = 0.42 * v
                twist.angular.z = 0.85 * w
                if done:
                    finish = now
            if finish is not None or time.monotonic() - last_input > 0.35:
                twist = Twist()
            if now - last >= 40000000:
                sim.cmd.publish(twist)
                last = now
            if finish is not None and now - finish > 1200000000:
                return
        raise TimeoutError("Gazebo recording reached the 15 minute limit.")
    finally:
        if rclpy.ok():
            sim.cmd.publish(Twist())
