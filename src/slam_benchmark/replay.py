"""Render actual OccupancyGrid snapshots and time-matched Gazebo motion."""
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def save_replay(out,maps,truth,poses):
    from simulation import planar, stamp
    font = ImageFont.truetype('DejaVuSans.ttf',16)
    title = ImageFont.truetype('DejaVuSans-Bold.ttf',21)
    frames = []
    blue,orange = '#0069bb','#ee7628'
    def xy(x,y,*_):
        return round(300+x*65),round(342-y*65)

    start = min(truth)
    estimates = [(t,xy(*planar(p))) for t,p in sorted(poses.items())]
    grids = []
    for msg in maps:
        info = msg.info
        pos = info.origin.position
        data = np.array(msg.data).reshape(info.height,info.width)
        cells = np.where(data<0,168,248-2*data.astype(int)).astype('uint8')
        size = tuple(round(i*info.resolution*65) for i in (info.width,info.height))
        grid = Image.fromarray(cells[::-1]).resize(size,Image.NEAREST)
        grids.append((stamp(msg),grid,xy(pos.x,pos.y+info.height*info.resolution)))
    track = []
    for t,p in sorted(truth.items()):
        track.append(xy(*p))
        if len(track)%10 and t!=max(truth):
            continue
        frame = Image.new('RGB',(600,660),'#16283c')
        visible = [g for g in grids if g[0]<=t]
        if visible:
            _,grid,origin = visible[-1]
            frame.paste(grid,origin)
        draw = ImageDraw.Draw(frame)
        draw.text((34,18),'Gazebo   /   slam_test',font=title,fill='white')
        draw.text((472,21),f'{(t-start)/1e9:5.1f} s',font=font,fill='white')
        draw.line(track,fill=orange,width=6)
        route = [point for s,point in estimates if s<=t]
        if len(route)>1:
            draw.line(route,fill=blue,width=2)
        x,y,a = p
        c,s = np.cos(a),np.sin(a)
        def local(u,v):
            return xy(x+c*u-s*v,y+s*u+c*v)
        draw.polygon([local(u,v) for u,v in [(.26,.19),(.26,-.19),(-.26,-.19),(-.26,.19)]],
                     fill='#123459',outline='white')
        draw.polygon([local(.25,0),local(-.1,.12),local(-.1,-.12)],fill='#40ddd2')
        for offset,color,label in [(38,orange,'Gazebo truth'),(228,'#56afff','SLAM estimate')]:
            draw.rectangle((offset,622,offset+20,626),fill=color)
            draw.text((offset+28,613),label,font=font,fill='white')
        draw.text((450,613),f'{len(visible)} maps',font=font,fill='white')
        frames.append(frame)
    frames[0].save(out/'replay.gif',save_all=True,append_images=frames[1:],
                   duration=[200]*(len(frames)-1)+[1800],loop=0)
