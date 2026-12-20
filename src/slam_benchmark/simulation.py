"""Drive the isolated slam_test simulation and collect independent P3D labels."""
import time
import math
import numpy as np
from sensor_msgs.msg import PointCloud2
from sensor_msgs_py.point_cloud2 import create_cloud_xyz32
import rclpy
from rclpy.time import Time
from rclpy.qos import qos_profile_sensor_data
from nav_msgs.msg import Odometry, Path
from geometry_msgs.msg import Twist, PoseStamped
from copy import copy


def stamp(msg):
    return Time.from_msg(msg.header.stamp).nanoseconds


def planar(p):
    q = p.orientation
    return (p.position.x,p.position.y,
            math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)))


def interpolate(truth, stamps):
    times = np.array(sorted(truth))
    values = np.array([truth[t] for t in times])
    values[:,2] = np.unwrap(values[:,2])
    for t in sorted(stamps):
        i = times.searchsorted(t)
        if i < len(times) and times[i] == t:
            yield t, truth[t]
        elif 0 < i < len(times) and times[i]-times[i-1] <= 100000000:
            ratio = (t-times[i-1])/(times[i]-times[i-1])
            x,y,a = values[i-1]*(1-ratio)+values[i]*ratio
            yield t,(x,y,math.atan2(math.sin(a),math.cos(a)))


class Simulation:
    def __init__(self,node):
        self.node = node
        self.truth = {}
        self.maps = []
        self.walls = node.create_publisher(PointCloud2,"/benchmark/occupied",1)
        self.cmd = node.create_publisher(Twist,'/cmd_vel',1)
        node.create_subscription(Odometry,'/ground_truth/odom',self.record,qos_profile_sensor_data)
        self.paths = {}
        for name in ['reference','estimate']:
            path = Path()
            path.header.frame_id = 'map'
            self.paths[name] = path,node.create_publisher(Path,'/benchmark/'+name,1)

    def record_map(self,msg):
        self.maps.append(msg)
        if not self.walls.get_subscription_count():
            return
        # Axis-aligned slam_toolbox occupancy grids. Avoid RViz indexed texture shaders on WSLg.
        info = msg.info
        y,x = np.where(np.asarray(msg.data).reshape(info.height,info.width)>50)
        pos = info.origin.position
        points = np.column_stack((pos.x+(x+.5)*info.resolution,
                                  pos.y+(y+.5)*info.resolution,np.zeros(len(x))))
        if len(points):
            self.walls.publish(create_cloud_xyz32(msg.header,points.astype(np.float32)))

    def trace(self,name,msg):
        path,pub = self.paths[name]
        path.header.stamp = msg.header.stamp
        path.poses.append(PoseStamped(header=copy(path.header),pose=msg.pose.pose))
        pub.publish(path)

    def record(self,msg):
        self.truth[stamp(msg)] = planar(msg.pose.pose)
        if len(self.truth)%5 == 0:
            self.trace('reference',msg)

    def drive(self,ready,route=None):
        deadline = time.monotonic()+120
        def step():
            if time.monotonic()>deadline:
                raise TimeoutError('Check Gazebo clock, P3D, scan, pose and map')
            rclpy.spin_once(self.node,timeout_sec=.1)

        while not (self.truth and ready() and self.cmd.get_subscription_count()):
            step()
        # Timed in simulation seconds. No ground-truth pose feedback.
        start = max(self.truth)
        try:
            for duration,v,w in ([(1.,0.,0.)]+route+[(1.5,0.,0.)] if route else [(1.,0.,0.),(4.,.4,0.),(3.,.24,.55),
                                 (3.,-.24,-.55),(4.,-.4,0.),(1.5,0.,0.)]):
                end = start+int(duration*1e9)
                msg = Twist()
                msg.linear.x,msg.angular.z = float(v),float(w)
                print(f'{duration}s  v={v} m/s  yaw rate={w} rad/s',flush=True)
                last = 0
                while (now:=next(reversed(self.truth))) < end:
                    if now-last>=50000000:
                        self.cmd.publish(msg)
                        last = now
                    step()
                start = end
        finally:
            if rclpy.ok():
                self.cmd.publish(Twist())

    def save(self,args,poses):
        args.labels = args.out/'labels.csv'
        for file,rows in [(args.out/'ground_truth.csv',sorted(self.truth.items())),
                          (args.labels,interpolate(self.truth,poses))]:
            with file.open('w') as stream:
                stream.write('# stamp_ns,x_m,y_m,yaw_rad\n')
                for t,(x,y,a) in rows:
                    stream.write(f'{t},{x},{y},{a}\n')
        from replay import save_replay
        save_replay(args.out,self.maps,self.truth,poses)
