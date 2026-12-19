"""Score online poses at identical scan stamps; never replay the reference topic."""
import hashlib
import json
import numpy as np
import rosbag2_py as rb
from nav_msgs.msg import Odometry, OccupancyGrid
from sensor_msgs.msg import LaserScan
from rclpy.serialization import deserialize_message
from simulation import interpolate, planar, stamp
from evaluate import read_labels, evaluate


def reference(bag):
    reader = rb.SequentialReader()
    reader.open(rb.StorageOptions(uri=str(bag),storage_id='sqlite3'),rb.ConverterOptions('',''))
    reader.set_filter(rb.StorageFilter(topics=['/ground_truth/odom','/scan']))
    truth, scans = {}, set()
    while reader.has_next():
        topic,raw,_ = reader.read_next()
        if topic == '/scan':
            scans.add(stamp(deserialize_message(raw,LaserScan)))
        else:
            msg = deserialize_message(raw,Odometry)
            truth[stamp(msg)] = planar(msg.pose.pose)
    if not truth or not scans:
        raise ValueError('Expected /scan and /ground_truth/odom in SQLite3 bag')
    return truth, scans


def compare(bag,out,truth,scans,rate):
    names = ['sync','cartographer']
    tracks = [read_labels(out/k/'trajectory.csv') for k in names]
    # A late first scan can give a moving robot a different map origin.
    for name,track in zip(names,tracks):
        t = min(track)
        nearest = min(truth,key=lambda k: abs(k-t))
        x,y,yaw = truth[nearest]
        if np.hypot(x,y)>.02 or abs(yaw)>.02:
            raise ValueError(f'{name} initialized away from the origin. Replay the stationary start with --rate 0.5')
    common = scans.intersection(*tracks)
    labels = dict(interpolate(truth,common))
    if len(labels)<2:
        raise ValueError('Not enough common scan stamps with Gazebo ground truth')
    scores = dict(bag=str(bag.resolve()), scans=len(scans), truth_samples=len(truth),
                  common=len(labels), coverage=len(labels)/len(scans))
    with (out/'ground_truth.csv').open('w') as f:
        f.write('# stamp_ns,x_m,y_m,yaw_rad\n')
        for t,(x,y,a) in sorted(truth.items()):
            f.write(f'{t},{x},{y},{a}\n')
    scores['rate'] = rate
    scores['bag_sha256'] = {}
    for db in bag.glob('*.db3'):
        digest = hashlib.sha256()
        with db.open('rb') as stream:
            for block in iter(lambda: stream.read(1048576),b''):
                digest.update(block)
        scores['bag_sha256'][db.name] = digest.hexdigest()
    errors = []
    for name,track in zip(names,tracks):
        metrics,t,error = evaluate(track,labels)
        metrics.update(poses=len(track),p95_m=float(np.percentile(error,95)),
                       max_m=float(error.max()))
        scores[name] = metrics
        errors.append(error)
    with (out/'errors.csv').open('w') as f:
        f.write('stamp_ns,toolbox_m,cartographer_m\n')
        for row in zip(labels,*errors):
            f.write(','.join(map(str,row))+'\n')
    data = json.dumps(scores,indent=2)
    (out/'comparison.json').write_text(data+'\n')
    print(data,flush=True)
    plot(out,names,tracks,labels,scores,t,errors)


def plot(out,names,tracks,labels,scores,t,errors):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams['axes.unicode_minus'] = False
    navy = '#19314b'
    colors = ['#0068c8','#cd520f']
    titles = ['SLAM Toolbox','Cartographer']
    fig = plt.figure(figsize=(13,8),facecolor='#f4f7fb')
    fig.text(.045,.925,'SLAM Toolbox   /   Cartographer',fontsize=23,color=navy,weight='bold')
    fig.text(.046,.878,f"Gazebo   •   slam_test.world      /      {scores['scans']} scans      /      "
             f"{scores['common']} common timestamps ({scores['coverage']:.1%})      /      5 cm grid",color='#47637e',fontsize=12)
    for i,(name,track,color,title) in enumerate(zip(names,tracks,colors,titles)):
        left = .045+i*.48
        m = scores[name]
        fig.text(left,.802,title,fontsize=17,weight='bold',color=color)
        for j,(key,caption,scale,unit) in enumerate([
                ('ate_rmse_m','Position RMSE',100,'cm'),('p95_m','95th percentile',100,'cm'),
                ('yaw_rmse_deg','Yaw RMSE',1,'°'),('poses','Output poses',1,'')]):
            x = left+j*.115
            fig.text(x,.756,caption,fontsize=10,color='#47637e')
            value = f'{m[key]*scale:.2f} {unit}' if unit else str(m[key])
            fig.text(x,.712,value,fontsize=15,color=navy,weight='bold')
        ax = fig.add_axes([left,.305,.424,.38])
        msg = deserialize_message((out/name/'map.cdr').read_bytes(),OccupancyGrid)
        info = msg.info
        x,y = info.origin.position.x,info.origin.position.y
        data = np.array(msg.data).reshape(info.height,info.width)
        ax.set_facecolor('#c9d4df')
        ax.imshow(np.ma.masked_less(data,0),cmap='Greys',vmin=0,vmax=100,origin='lower',
                  extent=(x,x+info.width*info.resolution,y,y+info.height*info.resolution),
                  interpolation='nearest')
        ax.plot(*np.array([track[s][:2] for s in labels]).T,color=color,lw=3)
        ax.plot(*np.array(list(labels.values()))[:,:2].T,'--',color=navy,lw=1)
        ax.set(xlim=(-4.25,4.25),ylim=(-4.25,4.25),xticks=[],yticks=[])
        ax.spines[:].set_visible(False)
    ax = fig.add_axes([.078,.078,.864,.17])
    for error,color,title in zip(errors,colors,titles):
        ax.plot(t,error*100,color=color,label=title,lw=1.8)
    ax.set(xlabel='Time from first common scan (s)',ylabel='Position error (cm)',ylim=(0,None))
    ax.grid(alpha=.18)
    ax.spines[:].set_visible(False)
    ax.legend(loc='lower right',bbox_to_anchor=(1,1),ncol=2,frameon=False)
    ax.set_title('Dashed path = Gazebo truth',loc='left',fontsize=10,color=navy)
    fig.savefig(out/'comparison.png',dpi=125)
    plt.close(fig)
    print((out/'comparison.png').resolve())
