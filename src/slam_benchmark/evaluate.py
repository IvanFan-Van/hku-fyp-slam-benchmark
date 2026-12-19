import csv
import json
import math

import numpy as np
from rclpy.serialization import serialize_message


def read_labels(path):
    with path.open() as stream:
        return {int(t): (float(x),float(y),float(a))
                for t,x,y,a in csv.reader(line for line in stream if not line.startswith('#'))}


def evaluate(poses, labels):
    stamps = sorted(poses.keys() & labels.keys())
    if len(stamps)<2:
        raise ValueError('Need two or more matching timestamps (integer ns)')
    est, ref = [np.array([data[t] for t in stamps]) for data in (poses,labels)]
    error = np.linalg.norm(est[:,:2]-ref[:,:2],axis=1)
    angle = (est[:,2]-ref[:,2]+np.pi)%(2*np.pi)-np.pi
    metrics = dict(matched=len(stamps), labels=len(labels),
                   ate_rmse_m=float(np.sqrt(np.mean(error**2))),
                   yaw_rmse_deg=float(np.degrees(np.sqrt(np.mean(angle**2)))))
    return metrics, (np.array(stamps)-stamps[0])*1e-9, error


def report(messages,grid,args):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    out = args.out
    poses = {}
    with (out/'trajectory.csv').open('w') as stream:
        stream.write('# stamp_ns,x_m,y_m,yaw_rad\n')
        for stamp,p in sorted(messages.items()):
            q = p.orientation
            a = math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
            poses[stamp] = (p.position.x,p.position.y,a)
            stream.write(f'{stamp},{p.position.x},{p.position.y},{a}\n')
    (out/'map.cdr').write_bytes(serialize_message(grid))
    info = grid.info
    cells = np.asarray(grid.data).reshape(info.height,info.width)
    stats = dict(algorithm=args.algorithm, poses=len(poses), map_frame=grid.header.frame_id,
                 known_area_m2=round(np.count_nonzero(cells>=0)*info.resolution**2,3))
    fig,(ax,curve) = plt.subplots(1,2,figsize=(12,5),gridspec_kw={'width_ratios':[1.35,1]},
                                  constrained_layout=True)
    origin = info.origin.position
    from matplotlib.transforms import Affine2D
    q = info.origin.orientation
    transform = Affine2D().rotate(2*math.atan2(q.z,q.w)).translate(origin.x,origin.y)
    ax.imshow(np.where(cells<0,32,cells),origin='lower',cmap='Greys',vmin=0,vmax=100,
              extent=(0,info.width*info.resolution,0,info.height*info.resolution),
              transform=transform+ax.transData,interpolation='nearest')
    corners = transform.transform([[0,0],[info.width*info.resolution,0],
                                   [0,info.height*info.resolution],
                                   [info.width*info.resolution,info.height*info.resolution]])
    ax.set_xlim(corners[:,0].min(),corners[:,0].max())
    ax.set_ylim(corners[:,1].min(),corners[:,1].max())
    xy = np.array(list(poses.values()))
    ax.plot(*xy[:,:2].T,color='#0072ae',lw=2.5,label='Estimate')
    ax.set(title=f'{args.algorithm}  /  {len(poses)} poses',xlabel='x (m)',ylabel='y (m)')
    if args.labels:
        labels = read_labels(args.labels)
        metrics,t,error = evaluate(poses,labels)
        stats.update(metrics)
        truth = np.array([labels[k] for k in sorted(labels)])
        ax.plot(*truth[:,:2].T,'--',color='#e66b26',label='Reference')
        curve.plot(t,error*100,color='#0072ae')
        curve.fill_between(t,error*100,alpha=.1)
        curve.set(title=f"ATE RMSE  {100*stats['ate_rmse_m']:.2f} cm   |   {len(t)}/{len(labels)} matched",
                  xlabel='Time since first match (s)',ylabel='Position error (cm)',ylim=(0,None))
    else:
        t = (np.array(list(poses))-min(poses))*1e-9
        curve.plot(t,np.linalg.norm(xy[:,:2]-xy[0,:2],axis=1))
        curve.set(title='No reference supplied',xlabel='Time (s)',ylabel='Displacement (m)')
    ax.legend()
    curve.grid(alpha=.2)
    fig.savefig(out/'report.png',dpi=140)
    plt.close(fig)
    data = json.dumps(stats,indent=2)
    (out/'metrics.json').write_text(data+'\n')
    print(data,out.resolve())


def compare_drives(folders,output):
    """Compare separate physical drives without treating their clocks as synchronized."""
    import time
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from nav_msgs.msg import OccupancyGrid
    from rclpy.serialization import deserialize_message

    fig,axes = plt.subplots(1,2,figsize=(11,5.6),facecolor='#f4f7fb')
    fig.subplots_adjust(top=.71,bottom=.14)
    limits = []
    for ax,folder,color in zip(axes,folders,['#0068c8','#ce5010']):
        poses = read_labels(folder/'trajectory.csv')
        xy = np.array(list(poses.values()))[:,:2]
        distance = np.linalg.norm(np.diff(xy,axis=0),axis=1).sum()
        gap = np.linalg.norm(xy[-1]-xy[0])
        elapsed = (max(poses)-min(poses))/1e9
        msg = deserialize_message((folder/'map.cdr').read_bytes(),OccupancyGrid)
        info = msg.info
        x,y = info.origin.position.x,info.origin.position.y
        data = np.asarray(msg.data).reshape(info.height,info.width)
        extent = (x,x+info.width*info.resolution,y,y+info.height*info.resolution)
        limits.append(extent)
        ax.imshow(np.ma.masked_less(data,0),cmap='Greys',vmin=0,vmax=100,
                  origin='lower',extent=extent,interpolation='nearest')
        ax.plot(*xy.T,color=color,linewidth=2)
        ax.set(xticks=[],yticks=[],facecolor='#c9d4df')
        ax.set_title(folder.name+'\n'+f'{elapsed:.1f} s   /   Path {distance:.2f} m   /   End gap {gap:.2f} m',
                     fontsize=11,color=color,pad=10)
    for ax in axes:
        ax.axis([fn(v) for fn,v in zip([min,max,min,max],zip(*limits))])
    fig.suptitle('Separate drives   /   Estimated routes',fontsize=17,color='#19314b')
    fig.text(.5,.045,'End gap measures drift only if you returned to the same starting point. No reference trajectory.',
             ha='center',fontsize=11)
    path = output/time.strftime('Drives-%Y%m%d-%H%M%S.png')
    fig.savefig(path,dpi=130)
    plt.close(fig)
    return path
