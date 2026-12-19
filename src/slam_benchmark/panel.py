#!/usr/bin/env python3
"""Touch display for individual online mapping sessions."""
from math import atan2, cos, sin, degrees
from pathlib import Path
import os
import subprocess
import sys
import time
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np
from PIL import Image, ImageTk, ImageDraw

BG, TEXT, GREEN = '#102639', '#f4faff', '#00776c'
ALGORITHMS = {'SLAM Toolbox':'sync','Cartographer':'cartographer'}
ROUTES = {'Free drive':'Drive manually. Stop the robot before finishing.',
          'Return to start':'Drive a loop. Return to the marked start, facing the original direction.'}


def window(title):
    root = tk.Tk()
    root.configure(bg=BG)
    root.title(title)
    root.geometry(f'{min(960,root.winfo_screenwidth())}x{min(600,root.winfo_screenheight()-50)}')
    return root


def text(parent,value,size=12):
    return tk.Label(parent,text=value,bg=BG,fg=TEXT,font=('DejaVu Sans',size))


def action(parent,title,fn):
    return tk.Button(parent,text=title,bg=GREEN,fg='white',font=('DejaVu Sans',12,'bold'),
                     command=fn,relief='flat',padx=12,pady=10)


class LiveView:
    def __init__(self,algorithm,route):
        self.root = window('Live mapping')
        self.finished = False
        self.root.protocol('WM_DELETE_WINDOW',self.finish)
        self.root.bind('<Escape>',self.finish)
        self.next_frame = 0
        self.last = None
        self.name = next((k for k,v in ALGORITHMS.items() if v==algorithm),algorithm)
        bar = tk.Frame(self.root,bg=BG)
        bar.pack(fill='x')
        action(bar,'Finish run',self.finish).pack(side='right',padx=6,pady=4)
        self.info = text(bar,self.name+'   |   Waiting for sensors…')
        self.info.pack(side='left',padx=12)
        text(self.root,ROUTES.get(route,route),10).pack(side='bottom',pady=5)
        self.image = text(self.root,'Keep the robot still until the map appears.')
        self.image.pack(expand=True,fill='both')

    def finish(self,*_):
        self.finished = True

    def close(self):
        self.root.destroy()

    def refresh(self,grid,poses):
        if time.monotonic()<self.next_frame:
            return
        self.next_frame = time.monotonic()+.15
        self.root.update()
        if grid is None or not poses or self.finished:
            return
        info = grid.info
        w,h = self.image.winfo_width(),self.image.winfo_height()
        scale = min(w/info.width,h/info.height)
        size = (max(1,int(info.width*scale)),max(1,int(info.height*scale)))
        if self.last is not grid or self.base.size!=size:
            cells = np.asarray(grid.data,dtype=np.int16).reshape(info.height,info.width)
            pixels = np.where(cells<0,157,250-2*cells).astype('uint8')
            self.base = Image.fromarray(pixels[::-1]).resize(size,Image.NEAREST).convert('RGB')
            self.last = grid
        frame = self.base.copy()
        draw = ImageDraw.Draw(frame)
        def point(p):
            return ((p.x-info.origin.position.x)*scale/info.resolution,
                    size[1]-(p.y-info.origin.position.y)*scale/info.resolution)
        track = [point(p.position) for p in poses.values()]
        if len(track)>1:
            draw.line(track,fill='#0765c0',width=4)
        x,y = track[-1]
        pose = next(reversed(poses.values()))
        q = pose.orientation
        a = atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
        draw.polygon([(x+16*cos(a+d),y-16*sin(a+d)) for d in (0,2.5,-2.5)],fill='#f05020',outline=BG)
        self.photo = ImageTk.PhotoImage(frame)
        self.image.configure(image=self.photo,text='')
        self.info.configure(text=f'{self.name}    x {pose.position.x:.2f} m    y {pose.position.y:.2f} m    {degrees(a):.0f}°')


def main():
    onboard = '--onboard' in sys.argv
    laser = '--laser-only' in sys.argv
    if onboard:
        os.environ.update(ROS_DOMAIN_ID='42',ROS_LOCALHOST_ONLY='1')
    root = window('Robot SLAM')
    runs = Path.home()/'SLAM Runs'
    runs.mkdir(exist_ok=True)
    text(root,'Live mapping   |   Laser odometry' if laser else 'Live mapping',18).pack(pady=8)
    text(root,'Choose a mapper, then drive the robot with your own controller.',10).pack()
    controls = tk.Frame(root,bg=BG)
    controls.pack(pady=10)
    route = ttk.Combobox(controls,values=list(ROUTES),state='readonly',font=('DejaVu Sans',12),width=16)
    route.current(0)
    route.pack(side='left',padx=6)
    text(root,'Compare two saved drives',14).pack()
    selectors = [ttk.Combobox(root,state='readonly',width=46,font=('DejaVu Sans',11)) for _ in range(2)]
    for box in selectors:
        box.pack(pady=5)
    note = text(root,'',10)
    note.pack(side='bottom',pady=6)
    def history():
        files = sorted(runs.glob('*/metrics.json'),reverse=True)
        for i,box in enumerate(selectors):
            box['values'] = [f.parent.name for f in files]
            if len(files)>i:
                box.current(i)
        note.configure(text=f'{len(files)} saved runs   •   Select the same route for both tests.')
    def start(name):
        folder = runs/(time.strftime('%Y-%m-%d %H-%M-%S')+'  '+name+'  '+route.get())
        root.withdraw()
        with (runs/'last-run.log').open('w') as log:
            result = subprocess.run([sys.executable,str(Path(__file__).with_name('run')),
                '--live','3600','--algorithm',ALGORITHMS[name],'--out',str(folder),
                '--panel','--route',route.get()]+(['--onboard'] if onboard else [])+(['--laser-only'] if laser else []),stdout=log,stderr=subprocess.STDOUT)
        root.deiconify()
        history()
        if result.returncode:
            messagebox.showerror('Run not saved','Check the laser, odometry and robot transforms. '
                                 'Wait for the map before finishing. See SLAM Runs/last-run.log.')
    for name in ALGORITHMS:
        action(controls,name,lambda n=name:start(n)).pack(side='left',padx=5)
    def compare():
        folders = [runs/b.get() for b in selectors]
        if folders[0]==folders[1] or not all((p/'metrics.json').exists() for p in folders):
            messagebox.showinfo('Select two drives','Complete two runs and select different recordings.')
            return
        from evaluate import compare_drives
        path = compare_drives(folders,runs)
        result = tk.Toplevel(root)
        result.title('Saved to '+str(path))
        with Image.open(path) as image:
            image.thumbnail((root.winfo_screenwidth()-20,root.winfo_screenheight()-60))
            result.photo = ImageTk.PhotoImage(image)
        tk.Label(result,image=result.photo).pack()
    action(root,'Compare drives',compare).pack(pady=6)
    history()
    root.mainloop()


if __name__=='__main__':
    main()
