"""Listen to a ROS 2 robot. Never publish motion commands."""
import time
import rclpy
from run_context import process


def capture(bag,seconds):
    topics = ['/scan','/odom','/tf','/tf_static']
    rclpy.init()
    node = rclpy.create_node('benchmark_listener')
    try:
        def wait_for(check):
            until = time.monotonic()+10
            while True:
                missing = [name for name in topics if not check(name)]
                if not missing:
                    return
                if time.monotonic()>until:
                    raise ValueError('Missing robot data: '+', '.join(missing))
                rclpy.spin_once(node,timeout_sec=.2)
        wait_for(node.count_publishers)
        with process(['ros2','bag','record','-o',str(bag),*topics]) as writer:
            wait_for(lambda name: any('recorder' in s.node_name
                     for s in node.get_subscriptions_info_by_topic(name)))
            for remaining in range(seconds,0,-1):
                if writer.poll() is not None:
                    raise ValueError('Recording stopped. Check available disk space.')
                print('Recording:',remaining,flush=True)
                time.sleep(1)
    finally:
        node.destroy_node()
        rclpy.shutdown()
