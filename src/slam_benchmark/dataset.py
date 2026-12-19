"""Small reproducible LaserScan and odometry TF dataset for ROS 2."""
import numpy as np


def demo(folder):
    # Ray intersections with axis-aligned wall segments and two boxes.
    walls = []
    for l, b, r, t in [(-2,-2,6,4), (1,1.6,2,2.3), (3,-1.6,4,-1.1)]:
        walls.extend([(0,l,b,t), (0,r,b,t), (1,b,l,r), (1,t,l,r)])
    rng = np.random.default_rng(17)
    angles = np.arange(360)*np.pi/180 - np.pi
    rows, labels = [], []
    for i, u in enumerate(np.linspace(0, 2*np.pi, 81)):
        x, y, yaw = 1.6*(1-np.cos(u)), .75*np.sin(u), .35*np.sin(u)
        direction = np.array([np.cos(angles+yaw), np.sin(angles+yaw)])
        pos = [x,y]
        ranges = np.full(len(angles), np.inf)
        for axis, value, low, high in walls:
            with np.errstate(divide='ignore', invalid='ignore'):
                d = (value-pos[axis])/direction[axis]
                hit = pos[1-axis]+d*direction[1-axis]
            valid = (d>0) & (low<=hit) & (hit<=high)
            ranges[valid] = np.minimum(ranges[valid], d[valid])
        stamp = (i+100)*100000000
        labels.append((stamp,x,y,yaw))
        rows.append(ranges+rng.normal(0,.005,len(angles)))
    np.savetxt(folder/'labels.csv', labels, delimiter=',', fmt=['%d']+['%.10f']*3,
               header='stamp_ns,x_m,y_m,yaw_rad')


    if np.min(rows) < .3:
        raise ValueError("Demo trajectory too close to an obstacle")
    write_bag(folder/'bag', angles, rows, labels)


def write_bag(path, angles, rows, labels):
    import rosbag2_py as rb
    from rclpy.serialization import serialize_message
    from rclpy.time import Time
    from geometry_msgs.msg import TransformStamped
    from tf2_msgs.msg import TFMessage
    from sensor_msgs.msg import LaserScan

    writer = rb.SequentialWriter()
    writer.open(rb.StorageOptions(uri=str(path), storage_id='sqlite3'),
                rb.ConverterOptions('',''))
    for topic, kind in [('/tf','tf2_msgs/msg/TFMessage'),
                        ('/scan','sensor_msgs/msg/LaserScan')]:
        writer.create_topic(rb.TopicMetadata(name=topic,type=kind,serialization_format='cdr'))

    for i, (row, (stamp,x,y,yaw)) in enumerate(zip(rows,labels)):
        # A biased odometry prior. The demo laser is centred on the base.
        tf = TransformStamped()
        tf.header.stamp = Time(nanoseconds=stamp).to_msg()
        tf.header.frame_id = 'odom'
        tf.child_frame_id = 'base_footprint'
        tf.transform.translation.x = float(x*1.04+i*.002)
        tf.transform.translation.y = float(y*.96)
        angle = (yaw+i*.0008)/2
        tf.transform.rotation.z = float(np.sin(angle))
        tf.transform.rotation.w = float(np.cos(angle))
        writer.write('/tf',serialize_message(TFMessage(transforms=[tf])),stamp)
        scan = LaserScan()
        scan.header.stamp = tf.header.stamp
        scan.header.frame_id = tf.child_frame_id
        scan.angle_min, scan.angle_max = float(angles[0]),float(angles[-1])
        scan.angle_increment = float(angles[1]-angles[0])
        scan.range_min, scan.range_max = .05, 12.
        scan.scan_time = .1
        scan.ranges = row.tolist()
        writer.write('/scan',serialize_message(scan),stamp+20000000)
