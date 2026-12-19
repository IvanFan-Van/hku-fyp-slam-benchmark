"""Read only the laser, wheel pose and fixed laser mount from the onboard stack."""
from math import atan2, cos, sin
from geometry_msgs.msg import TransformStamped
from nav_msgs.msg import Odometry
from sensor_msgs.msg import LaserScan
from tf2_msgs.msg import TFMessage
from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data


def mapper_remaps():
    # Keep maps, poses, services and all mapper TF traffic off the navigation graph.
    return ['-r','__ns:=/benchmark', '-r','/tf:=/benchmark/tf',
            '-r','/tf_static:=/benchmark/tf_static','-r','/scan:=/benchmark/scan',
            '-r','/map:=/benchmark/map','-r','/pose:=/benchmark/pose']


class RobotInputs:
    def __init__(self,node):
        static = QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.fixed = node.create_publisher(TFMessage,'/benchmark/tf_static',static)
        self.dynamic = node.create_publisher(TFMessage,'/benchmark/tf',30)
        self.wheels = node.create_publisher(Odometry,'/benchmark/odom',30)
        self.scan = node.create_publisher(LaserScan,'/benchmark/scan',10)
        self.origin = None
        node.create_subscription(TFMessage,'/tf_static',self.mount,static)
        node.create_subscription(Odometry,'/odom',self.motion,30)
        node.create_subscription(LaserScan,'/scan',self.scan.publish,qos_profile_sensor_data)

    def mount(self,msg):
        for tf in msg.transforms:
            if tf.header.frame_id=='base_link' and tf.child_frame_id=='laser':
                tf.header.frame_id = 'base_footprint'
                self.fixed.publish(TFMessage(transforms=[tf]))

    def motion(self,msg):
        if msg.header.frame_id!='odom' or msg.child_frame_id!='base_link':
            return
        pose = msg.pose.pose
        p,q = pose.position,pose.orientation
        yaw = 2*atan2(q.z,q.w)
        if self.origin is None:
            self.origin = p.x,p.y,yaw
        x,y,a = self.origin
        dx,dy = p.x-x,p.y-y
        p.x,p.y = cos(a)*dx+sin(a)*dy, -sin(a)*dx+cos(a)*dy
        q.z,q.w = sin((yaw-a)/2),cos((yaw-a)/2)
        msg.child_frame_id = 'base_footprint'
        tf = TransformStamped(header=msg.header,child_frame_id=msg.child_frame_id)
        tf.transform.translation.x,tf.transform.translation.y = p.x,p.y
        tf.transform.rotation = q
        self.dynamic.publish(TFMessage(transforms=[tf]))
        self.wheels.publish(msg)


class LaserInputs(RobotInputs):
    """Estimate motion between scans when the wheel scale is not calibrated.

    The tracking origin is the scanner itself. The identity transform aliases
    that origin only inside the benchmark; it is not a chassis calibration.
    """
    def __init__(self,node):
        from scipy.spatial import cKDTree
        self.tree_type = cKDTree
        self.previous = None
        self.pose = (0.,0.,0.)
        self.origin = None
        self.wheels = node.create_publisher(Odometry,'/benchmark/odom',30)
        self.dynamic = node.create_publisher(TFMessage,'/benchmark/tf',30)
        static = QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.fixed = node.create_publisher(TFMessage,'/benchmark/tf_static',static)
        self.scan = node.create_publisher(LaserScan,'/benchmark/scan',10)
        node.create_subscription(LaserScan,'/scan',self.match,qos_profile_sensor_data)

    def match(self,msg):
        import numpy as np
        r = np.asarray(msg.ranges)
        a = msg.angle_min + np.arange(len(r))*msg.angle_increment
        ok = np.isfinite(r) & (r>msg.range_min) & (r<msg.range_max)
        cloud = np.column_stack((r[ok]*np.cos(a[ok]),r[ok]*np.sin(a[ok])))
        if len(cloud)<30:
            return
        if self.previous is None:
            tf = TransformStamped()
            tf.header.frame_id = 'base_footprint'
            tf.child_frame_id = msg.header.frame_id
            tf.transform.rotation.w = 1.
            self.fixed.publish(TFMessage(transforms=[tf]))
        else:
            # Iteratively fit a planar rigid transform to nearby returns.
            angle = 0.
            shift = np.zeros(2)
            points = cloud
            for _ in range(22):
                dist,idx = self.previous.query(points,distance_upper_bound=.22)
                good = dist<.22
                if good.sum()<max(25,len(cloud)*.35):
                    self.previous = self.tree_type(cloud)
                    return
                p,q = points[good],self.previous.data[idx[good]]
                u,v = p.mean(axis=0),q.mean(axis=0)
                h = (p-u).T@(q-v)
                da = atan2(h[0,1]-h[1,0],h.trace())
                rot = np.array([[cos(da),sin(da)],[-sin(da),cos(da)]])
                shift = (shift-u)@rot+v
                angle += da
                points = (points-u)@rot+v
                if abs(da)<.0001 and np.linalg.norm(u-v)<.0003:
                    break
            x,y,yaw = self.pose
            dx,dy = shift
            self.pose = (x+cos(yaw)*dx-sin(yaw)*dy,y+sin(yaw)*dx+cos(yaw)*dy,yaw+angle)
        self.previous = self.tree_type(cloud)
        msg_odom = Odometry()
        msg_odom.header.stamp = msg.header.stamp
        msg_odom.header.frame_id = 'odom'
        msg_odom.child_frame_id = 'base_link'
        pose = msg_odom.pose.pose
        pose.position.x,pose.position.y,yaw = self.pose
        pose.orientation.w,pose.orientation.z = cos(yaw/2),sin(yaw/2)
        self.motion(msg_odom)
        self.scan.publish(msg)
