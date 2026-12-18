"""Endfield main-menu composition for the G32 console.

The scene is rendered from code, not a screenshot with invisible buttons.
Coordinates, drawing and polygon hit testing share a 1280 x 720 design space.
Transport and device configuration remain owned by the console's App.
"""
from __future__ import annotations

import math
import random
import time
import tkinter as tk
from PIL import Image, ImageDraw, ImageFilter, ImageTk
import numpy as np

YELLOW = '#f4f83c'
WHITE = '#e6e8dd'
INK = '#252b2b'


def polygon_contains(points, x, y):
    inside = False
    for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
        if (ay > y) != (by > y) and x < (bx-ax)*(y-ay)/(by-ay)+ax:
            inside = not inside
    return inside


def inset(points, amount):
    cx = sum(x for x, y in points)/len(points)
    cy = sum(y for x, y in points)/len(points)
    return [(x+(cx-x)*amount, y+(cy-y)*amount) for x, y in points]


def rounded(points, radius=5):
    """Rounded polygon corners; sampled for identical raster/vector silhouettes."""
    out=[]
    for i,(x,y) in enumerate(points):
        px,py=points[i-1]
        nx,ny=points[(i+1)%len(points)]
        lp=max(.001,math.hypot(px-x,py-y))
        ln=max(.001,math.hypot(nx-x,ny-y))
        r=min(radius,lp*.3,ln*.3)
        ax,ay=x+(px-x)*r/lp,y+(py-y)*r/lp
        bx,by=x+(nx-x)*r/ln,y+(ny-y)*r/ln
        for j in range(7):
            t=j/6
            out.append(((1-t)**2*ax+2*(1-t)*t*x+t*t*bx,
                        (1-t)**2*ay+2*(1-t)*t*y+t*t*by))
    return out


class SceneControl:
    def __init__(self, scene, key, title, subtitle, icon, points, command,
                 center, angle=0, large=False, gold=False):
        self.scene, self.key = scene, key
        self.title, self.subtitle, self.icon = title, subtitle, icon
        self.points, self.command, self.center = rounded(points,7 if large else 5), command, center
        self.angle, self.large, self.gold = angle, large, gold
        self._sel = False

    def set_selected(self, on):
        if self._sel != bool(on):
            self._sel = bool(on)
            self.scene.schedule()

    def _activate(self):
        self.command()

    def bounds(self):
        xs, ys = zip(*self.points)
        return min(xs), min(ys), max(xs), max(ys)


class SceneCaption:
    """Small presentation adapter for the existing App label update calls."""
    def __init__(self, scene):
        self.scene, self.text = scene, ''

    def configure(self, **kw):
        self.text = kw.get('text', self.text)
        self.scene.schedule()


class EndfieldScene(tk.Canvas):
    def __init__(self, parent, app, theme):
        super().__init__(parent, bg='#1c2222', highlightthickness=0, bd=0,
                         takefocus=True)
        self.app, self.th = app, theme
        self.controls = []
        self.hover = None
        self.focus_index = -1
        self.scale = 1
        self.offset = (0, 0)
        self._pending = None
        self._background = None
        self._background_size = None
        self._design_art = None
        self._raster_art = {}
        self._sprites = {}
        self._terrain_frames = []
        self._terrain_frame = None
        self._glow_frames = []
        self._glow_frame = None
        self._draw_tag = 'world'
        self._group_offsets = {}
        self._group_visible = {}
        self._pointer_target = (0., 0.)
        self._pointer = [0., 0.]
        self._hover_amount = {}
        self._press_times = {}
        self._elapsed = 0.
        self._last_tick = None
        self._animation_job = None
        self._alive = True
        self._trace_ids = []
        self._build_controls()
        self.bind('<Configure>', lambda e: self.schedule())
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', self._leave)
        self.bind('<Button-1>', self._click)
        self.bind('<Tab>', lambda e: self._focus_next(1))
        self.bind('<Shift-Tab>', lambda e: self._focus_next(-1))
        self.bind('<Return>', self._key_activate)
        self.bind('<FocusOut>', lambda e: self.schedule())
        self.bind('<Map>', self._resume_motion)
        self.bind('<Unmap>', self._pause_motion)
        self.bind('<Destroy>', self._dispose_motion)
        for var in (app.v_fps_readout, app.v_rate_readout, app.v_frame_readout,
                    app.v_latest_event, app.v_state, app.v_vdd, app.v_hint,
                    app.v_osd):
            self._trace_ids.append((var, var.trace_add('write', lambda *args: self.schedule())))

    def _build_controls(self):
        a = self.app
        def add(key,title,sub,icon,poly,cmd,center,angle=0,large=False,gold=False):
            b=SceneControl(self,key,title,sub,icon,poly,cmd,center,angle,large,gold)
            self.controls.append(b)
            return b
        a.mode_btns={}
        left=(
            ('screen','副屏模式','EXTEND DISPLAY',[(170,102),(337,94),(288,195),(123,200)],(229,148),3),
            ('mirror','全屏镜像','DESKTOP MIRROR',[(124,211),(283,204),(254,315),(91,320)],(188,263),2),
        )
        for key,title,sub,points,center,angle in left:
            a.mode_btns[key]=add(key,title,sub,key,points,lambda k=key:a._set_mode(k),center,angle,True)
        a.panel_power_btn=add('panel_power','副屏息屏','PANEL POWER','power',
            [(90,331),(251,326),(259,439),(82,447)],a._toggle_panel_power,(172,383),3,True)
        add('music','音乐空间','MUSIC SPACE','music',[(91,457),(262,449),(292,552),(109,564)],a._toggle_music,(192,505),4,True)
        a.orient_btns={}
        right=(
            ('portrait','竖屏摆放','PORTRAIT','portrait',[(1015,151),(1098,145),(1119,223),(1032,229)],(1067,185),4,lambda:a._set_layout('portrait')),
            ('land_rot','横屏旋转','ROTATE 90°','land_rot',[(1106,143),(1191,137),(1212,215),(1127,222)],(1159,177),4,lambda:a._set_layout('land_rot')),
            ('land_flat','横屏适应','FIT TO PANEL','land_flat',[(1042,241),(1128,235),(1144,314),(1056,321)],(1094,276),4,lambda:a._set_layout('land_flat')),
            ('osd','屏显信息','OSD POSITION','osd',[(1137,233),(1224,227),(1240,306),(1152,313)],(1188,268),4,a._toggle_osd),
            ('detect','重新检测','DETECT','detect',[(1059,333),(1146,326),(1151,405),(1062,413)],(1106,369),5,a.check_vdd),
            ('repair','修复启用','REPAIR','repair',[(1155,324),(1244,317),(1248,397),(1160,405)],(1202,361),5,a.enable_vdd),
            ('advanced','高级参数','PARAMETERS','advanced',[(1056,425),(1147,418),(1137,498),(1045,506)],(1097,461),5,a._toggle_adv),
            ('admin','权限管理','ADMIN ACCESS','admin',[(1157,416),(1247,409),(1238,489),(1147,497)],(1193,452),5,a._relaunch_as_admin),
        )
        for key,title,sub,icon,poly,center,angle,cmd in right:
            b=add(key,title,sub,icon,poly,cmd,center,angle)
            if key in a.LAYOUT_PRESETS:a.orient_btns[key]=b
        a.run_cv=add('run','开始投屏','ESTABLISH CONNECTION','run',
            [(475,572),(686,562),(697,646),(651,647),(594,635),(536,615),(485,588)],
            a._toggle_run,(597,599),2,gold=True)
        add('report','运行日志','TRANSMISSION REPORT','report',
            [(703,561),(922,540),(895,573),(852,601),(801,624),(710,644)],
            a._toggle_log,(803,587),6,gold=True)
        add('settings','', '', 'advanced',[(202,29),(244,29),(244,71),(202,71)],a._toggle_adv,(223,49))
        add('messages','', '', 'log',[(276,29),(318,29),(318,71),(276,71)],a._toggle_log,(297,49))
        add('device','', '', 'detect',[(352,29),(394,29),(394,71),(352,71)],a.check_vdd,(373,49))
        a.lbl_orient_note=SceneCaption(self)
        a.lbl_hint=SceneCaption(self)
        a.lbl_vdd=SceneCaption(self)

    def schedule(self):
        if self._alive and self._pending is None and self.winfo_exists():
            self._pending=self.after_idle(self.redraw)

    def _resume_motion(self, event=None):
        if event is not None and event.widget is not self:return
        if self._alive and self._animation_job is None and self._design_art is not None:
            self._last_tick=time.perf_counter()
            self._animation_job=self.after(16,self._animate)

    def _pause_motion(self, event=None):
        if event is not None and event.widget is not self:return
        if self._animation_job is not None:
            self.after_cancel(self._animation_job)
            self._animation_job=None
        self._last_tick=None
        self._pointer_target=(0.,0.)

    def _dispose_motion(self,event):
        if event.widget is not self:return
        self._alive=False
        self._pause_motion()
        if self._pending is not None:
            self.after_cancel(self._pending)
            self._pending=None
        for var,trace in self._trace_ids:
            var.trace_remove('write',trace)
        self._trace_ids.clear()

    @staticmethod
    def _ease_out(t):
        """Restrained mechanical settle, with a small overshoot near the end."""
        t=max(0.,min(1.,t))-1
        return 1+2.05*t*t*t+1.05*t*t

    def _group(self,tag,x,y,delay=0.,duration=.7,entry=(0.,0.)):
        visible=self._elapsed>=delay
        if self._group_visible.get(tag) is not visible:
            self.itemconfigure(tag,state='normal' if visible else 'hidden')
            self._group_visible[tag]=visible
        arrival=self._ease_out((self._elapsed-delay)/duration)
        x+=entry[0]*(1-arrival)
        y+=entry[1]*(1-arrival)
        x,y=round(x*self.scale)/self.scale,round(y*self.scale)/self.scale
        old=self._group_offsets.get(tag,(0.,0.))
        if (x,y)!=old:
            self.move(tag,(x-old[0])*self.scale,(y-old[1])*self.scale)
        self._group_offsets[tag]=(x,y)

    def _apply_motion(self):
        """Move retained Canvas layers; never rerasterize the terrain per frame."""
        px,py=self._pointer
        t=self._elapsed
        self._group('world',px*4,py*2.5,entry=(0,18),duration=.95)
        if self._terrain_frames:
            frame=min(len(self._terrain_frames)-1,max(0,round((t-.12)/.78*(len(self._terrain_frames)-1))))
            if frame!=self._terrain_frame:
                self.itemconfigure('terrain-image',image=self._terrain_frames[frame])
                self._terrain_frame=frame
            if t>1.3:
                # Keep the full-resolution final sprite, release intro frames.
                self._terrain_frames=[]
                self._terrain_frame=None
                self.itemconfigure('terrain-image',image=self._sprites['terrain'][0])
        self._group('locator',px*7,py*5,.38,.8,(0,-25))
        self._group('profile',px*13,py*8,.34,.8,(25,10))
        self._group('banner',px*10,py*6,.24,.75,(-22,5))
        self._group('hud',px*6,py*3,.15,.7,(0,-10))
        for i,b in enumerate(self.controls):
            hot=self._hover_amount.get(b.key,0.)
            side=-1 if b.center[0]<678 else 1
            age=t-self._press_times.get(b.key,-100.)
            press=math.sin(min(1.,age/.24)*math.pi)*3 if 0<=age<.24 else 0.
            if b.key in ('settings','messages','device'):
                depth,delay,entry=4,.08,(0,-10)
            elif b.gold:
                depth,delay,entry=11,.38+(i-12)*.06,(0,-24)
            else:
                depth=10 if b.large else 12
                delay=.10+(i if i<4 else (i-4)//2)*.055
                entry=(-side*34,8)
            self._group('control:'+b.key,px*depth+side*hot*2,
                        py*depth*.55-hot*5+press,delay,.65,entry)
        # A moving glint follows the physical circumference instead of rotating
        # the menu. Thin topographic pulses remain behind text and controls.
        wx,wy=self._group_offsets.get('world',(0.,0.))
        for index,(radius,start,speed) in enumerate(((331,32,5.2),(343,190,-3.4))):
            theta=start+t*speed
            for segment in range(5):
                a0=theta-segment*2.1
                points=[(678+wx+radius*math.cos(math.radians(a0+j*.4)),
                         326+wy+radius*math.sin(math.radians(a0+j*.4))) for j in range(6)]
                self.coords('rim:%d:%d'%(index,segment),*[v for x,y in points for v in self.to_screen(x,y)])
        # Slowly travelling contour highlights, not an opaque radar sweep.
        for index,points in enumerate(self._contour_paths):
            strength=(.5+.5*math.sin(t*.85-index*1.15))**5
            self.itemconfigure('contour:%d'%index,fill=self._blend('#697246','#c1c979',strength*.5))
        for index in range(3):
            phase=(t*.42+index/3)%1
            radius=9+phase*24
            lx,ly=self._group_offsets.get('locator',(0.,0.))
            x,y=681+lx,270+ly
            self.coords('beacon:%d'%index,*self.to_screen(x-radius,y-radius*.33),
                        *self.to_screen(x+radius,y+radius*.33))
            self.itemconfigure('beacon:%d'%index,outline=self._blend('#cdd380','#969c42',phase))
        # One short light passes along the locator stem every 3.2 seconds.
        phase=(t/3.2)%1
        lx,ly=self._group_offsets.get('locator',(0.,0.))
        x,y=699-18*phase+lx,71+176*phase+ly
        self.coords('locator-glint',*self.to_screen(x,y),*self.to_screen(x-1.5,y+14))
        glow=round((.5+.5*math.sin(t*1.8))*7)
        if self._glow_frames and glow!=self._glow_frame:
            self.itemconfigure('beacon-glow',image=self._glow_frames[glow])
            self._glow_frame=glow

    @staticmethod
    def _blend(a,b,t):
        return '#'+''.join('%02x'%round(int(a[i:i+2],16)*(1-t)+int(b[i:i+2],16)*t) for i in (1,3,5))

    def _animate(self):
        self._animation_job=None
        if not self._alive or not self.winfo_ismapped():return
        now=time.perf_counter()
        dt=min(.05,max(0.,now-(self._last_tick or now)))
        self._last_tick=now
        self._elapsed+=dt
        settle=1-math.exp(-dt*9)
        for i in range(2):
            self._pointer[i]+=(self._pointer_target[i]-self._pointer[i])*settle
        keyboard=self.controls[self.focus_index] if self.focus_get() is self and self.focus_index>=0 else None
        for b in self.controls:
            old=self._hover_amount.get(b.key,0.)
            self._hover_amount[b.key]=old+((1. if b is self.hover or b is keyboard else 0.)-old)*(1-math.exp(-dt*15))
        self._apply_motion()
        # 60 Hz during entry/interaction, 24 Hz for unobtrusive idle detail.
        moving=self._elapsed<1.6 or any(abs(self._pointer_target[i]-self._pointer[i])>.003 for i in range(2))
        moving=moving or any(.002<v<.998 for v in self._hover_amount.values())
        moving=moving or any(self._elapsed-v<.3 for v in self._press_times.values())
        self._animation_job=self.after(16 if moving else 41,self._animate)

    def to_screen(self,x,y):
        return self.offset[0]+x*self.scale,self.offset[1]+y*self.scale

    def to_design(self,x,y):
        return (x-self.offset[0])/self.scale,(y-self.offset[1])/self.scale

    def control_at(self,x,y):
        for b in reversed(self.controls):
            tag='control:'+b.key
            if not self._group_visible.get(tag,True):continue
            dx,dy=self._group_offsets.get(tag,(0.,0.))
            if polygon_contains(b.points,x-dx,y-dy):return b
        return None

    def _motion(self,e):
        x,y=self.to_design(e.x,e.y)
        self._pointer_target=(max(-1.,min(1.,(x-640)/640)),max(-1.,min(1.,(y-360)/360)))
        b=self.control_at(x,y)
        if b is not self.hover:
            self.hover=b
            self.configure(cursor='hand2' if b else '')
            self.schedule()

    def _leave(self,e):
        self.hover=None
        self._pointer_target=(0.,0.)
        self.schedule()

    def _click(self,e):
        b=self.control_at(*self.to_design(e.x,e.y))
        if b:
            self.focus_set()
            self.focus_index=self.controls.index(b)
            self._press_times[b.key]=self._elapsed
            b._activate()
            self.schedule()

    def _focus_next(self,step):
        self.focus_index=(self.focus_index+step)%len(self.controls)
        self.schedule()
        return 'break'

    def _key_activate(self,e=None):
        if 0<=self.focus_index<len(self.controls):
            b=self.controls[self.focus_index]
            self._press_times[b.key]=self._elapsed
            b._activate()
        return 'break'

    def text(self,x,y,text,size=14,color=WHITE,font=None,angle=0,anchor='center',bold=False,**kw):
        kw.setdefault('tags',self._draw_tag)
        return self.create_text(*self.to_screen(x,y),text=text,fill=color,
            font=(font or self.th.F_UI,-max(8,round(size*self.scale)),'bold' if bold else 'normal'),
            anchor=anchor,angle=angle,**kw)

    def line(self,points,color,width=1,**kw):
        kw.setdefault('tags',self._draw_tag)
        return self.create_line(*[v for x,y in points for v in self.to_screen(x,y)],
                                fill=color,width=width*self.scale,**kw)

    def poly(self,points,fill='',outline='',width=1):
        return self.create_polygon(*[v for x,y in points for v in self.to_screen(x,y)],
            fill=fill,outline=outline,width=width*self.scale,joinstyle='round',tags=self._draw_tag)

    def icon(self,kind,cx,cy,size=32,angle=0,color=INK):
        t=math.radians(-angle)
        u=size/32
        def tr(p):
            return [(cx+(x*math.cos(t)-y*math.sin(t))*u,cy+(x*math.sin(t)+y*math.cos(t))*u) for x,y in p]
        def p(points):self.poly(tr(points),color)
        def l(points,width=2):self.line(tr(points),color,width*u)
        def r(x,y,w,h):p([(x,y),(x+w,y),(x+w,y+h),(x,y+h)])
        if kind in ('screen','mirror'):
            p([(-14,-11),(10,-11),(10,6),(-14,6)])
            inner=tr([(-11,-8),(7,-8),(7,3),(-11,3)])
            self.poly(inner,'#c9cec4')
            r(-4,6,4,6);r(-11,11,18,3)
            if kind=='screen':r(5,-4,11,20)
            else:
                l([(-8,-2),(3,-2),(0,-5)],2)
                l([(3,-2),(0,1)],2)
        elif kind in ('portrait','land_rot','land_flat'):
            if kind=='portrait':
                r(-9,-15,18,30);self.poly(tr([(-6,-12),(6,-12),(6,9),(-6,9)]),'#c9cec4')
                r(-2,11,4,2)
            elif kind=='land_rot':
                r(-15,-6,30,19);self.poly(tr([(-12,-3),(12,-3),(12,9),(-12,9)]),'#c9cec4')
                l([(-10,-12),(9,-12),(5,-16)],2); l([(9,-12),(5,-8)],2)
            else:
                r(-10,-15,20,30);self.poly(tr([(-7,-12),(7,-12),(7,12),(-7,12)]),'#c9cec4');r(-7,-4,14,8)
        elif kind=='power':
            l([(-7,-12),(-12,-8),(-15,-2),(-15,6),(-11,12),(-5,16),
               (5,16),(11,12),(15,6),(15,-2),(12,-8),(7,-12)],3)
            l([(0,-17),(0,1)],3)
        elif kind=='advanced':
            for y,x in ((-10,5),(0,-6),(10,7)):
                r(-16,y-1,32,2);r(x-3,y-5,6,10)
        elif kind in ('log','report'):
            if kind=='log':
                r(-12,-15,24,30)
                for y in (-8,0,8):
                    self.line(tr([(-7,y),(7,y)]),'#c9cec4',2)
                r(-7,-19,14,5)
            else:
                for i,h in enumerate((9,17,25)):r(-13+i*10,14-h,6,h)
                l([(-16,-3),(-4,-10),(2,-6),(15,-18),(15,-10)],2)
        elif kind=='repair':
            p([(-14,10),(6,-10),(5,-16),(11,-19),(9,-12),(14,-8),(20,-10),(17,-3),(11,-3),(-9,16)])
        elif kind=='osd':
            r(-16,-12,32,24);self.poly(tr([(-12,-8),(12,-8),(12,8),(-12,8)]),'#c9cec4')
            r(-9,-5,10,3);r(-9,1,17,3)
        elif kind=='admin':
            p([(0,-18),(15,-11),(12,9),(0,18),(-12,9),(-15,-11)])
            self.line(tr([(-7,0),(-1,6),(9,-7)]),'#c9cec4',3)
        elif kind=='music':
            r(-9,-7,4,22);r(5,-13,4,24);r(-9,-13,18,4);r(-15,11,10,5);r(-1,7,10,5)
        elif kind=='run':
            if self.app._running:r(-9,-11,22,22)
            else:p([(-9,-15),(-9,15),(17,0)])
        else:
            p([(0,-17),(17,0),(0,17),(-17,0)])
            self.line(tr([(-7,0),(-1,6),(9,-7)]),'#c9cec4',3)

    def _render_background(self):
        """Cache terrain and independent glass sprites once, at 2x resolution."""
        aa=2
        W,H=1280*aa,720*aa
        yy,xx=np.mgrid[0:H,0:W].astype(np.float32)
        x,y=xx/aa,yy/aa
        cx,cy,r=678.,326.,349.
        dist=np.sqrt((x-cx)**2+(y-cy)**2)
        fog=(np.sin(x*.008+y*.004)+np.cos(y*.015-x*.003))*5
        lum=23+21*np.exp(-((x-440)**2+(y-140)**2)/180000)+fog
        arr=np.stack((lum*.94,lum+2,lum+3),axis=-1)
        # The terrain is an original procedural asset. Small irregular contour
        # bands create map detail rather than concentric radar waves.
        terrain=(np.sin(x*.016+y*.011)*.25+np.cos(y*.019-x*.007)*.24+
                 np.sin(x*.035-y*.024)*.10+np.cos(x*.057+y*.039)*.055+
                 np.sin(x*.093-y*.043)*.025+np.cos(x*.003+y*.004)*.25)
        bands=np.floor(terrain*29)
        edge=(bands!=np.roll(bands,1,axis=0))|(bands!=np.roll(bands,1,axis=1))
        inmap=dist<r-10
        mapbase=42+terrain*12+np.sin(x*.13)*np.sin(y*.12)*2
        for i,delta in enumerate((0,2,2)):
            arr[:,:,i]=np.where(inmap,mapbase+delta,arr[:,:,i])
        cold=(x<550)|(y>440)
        colors=np.where(cold[:,:,None],np.array([81,97,104]),np.array([107,106,75]))
        arr=np.where((inmap&edge)[:,:,None],colors*.72+arr*.28,arr)
        # Outer heavy bevel / shadow, with top-left directional light.
        bevel=(dist>=r-9)&(dist<r+8)
        rim=27+14*(-(x-cx)+(cy-y))/r
        for i in range(3):arr[:,:,i]=np.where(bevel,rim,arr[:,:,i])
        arr=np.where(((dist>r+8)&(dist<r+13))[:,:,None],arr*.55,arr)
        im=Image.fromarray(np.clip(arr,0,255).astype('uint8'),'RGB').convert('RGBA')
        empty_base=im.copy()
        ImageDraw.Draw(empty_base).ellipse(((cx-r+10)*aa,(cy-r+10)*aa,(cx+r-10)*aa,(cy+r-10)*aa),fill='#252d2b')
        d=ImageDraw.Draw(im)
        def pts(p):return [(round(a*aa),round(b*aa)) for a,b in p]
        def line(p,c,width=1):d.line(pts(p),fill=c,width=max(1,round(width*aa)),joint='curve')
        def poly(p,c):d.polygon(pts(p),fill=c)
        # Slanting world-grid axes extend behind every menu column.
        for off in (-340,0,340,680):
            line([(200+off,-30),(-70+off,720)],'#454d49',.8)
            line([(30+off,-40),(550+off,720)],'#343d3a',.7)
        rng=random.Random(24)
        for _ in range(130):
            px,py=rng.uniform(340,1000),rng.uniform(10,640)
            if (px-cx)**2+(py-cy)**2<(r-20)**2:
                s=rng.choice((2,3,4,6))
                poly([(px,py),(px+s,py-1),(px+s+1,py+s),(px+1,py+s+1)],'#555d57')
        # Raised irregular map region, matching the reference's dominant yellow footprint.
        land=[(509,205),(553,180),(620,180),(627,154),(680,154),(682,107),
              (641,107),(627,87),(645,66),(710,68),(710,101),(749,102),
              (751,151),(778,170),(770,206),(807,211),(825,250),(851,249),
              (853,225),(889,228),(889,265),(938,269),(951,309),(913,318),
              (913,350),(863,357),(865,406),(799,409),(766,413),(716,462),
              (659,459),(617,466),(581,454),(555,430),(551,367),(514,344),
              (508,295),(490,273),(498,234)]
        for off,col in ((10,'#161c1b'),(7,'#777c49'),(4,'#b6b65b')):
            poly([(px,py+off) for px,py in land],col)
        poly(land,'#979b3f')
        mask=Image.new('L',(W,H));md=ImageDraw.Draw(mask);md.polygon(pts(land),fill=255)
        stripes=Image.new('RGBA',(W,H));sd=ImageDraw.Draw(stripes)
        for k in range(-720,1280,6):
            sd.line(pts([(k,0),(k+720,720)]),fill=(227,230,112,80),width=aa)
        stripes.putalpha(Image.fromarray(np.minimum(np.asarray(stripes.getchannel('A')),np.asarray(mask))))
        im=Image.alpha_composite(im,stripes);d=ImageDraw.Draw(im)
        line(land+[land[0]],'#d7d876',1)
        for p in ([(530,255),(573,233),(604,248),(642,239)],[(555,294),(590,315),(617,303)],
                  [(588,390),(647,377),(690,388)],[(742,209),(737,263),(786,281)],
                  [(839,283),(868,302),(866,333)],[(667,180),(663,223),(639,247)]):
            line(p,'#d3d768',2)
        for px,py,pw,ph in ((565,339,48,24),(761,180,19,37),(813,276,26,22),(707,131,30,22)):
            poly([(px,py),(px+pw,py),(px+pw,py+ph),(px,py+ph)],'#aeb44c')
            line([(px,py+ph),(px+pw,py+ph),(px+pw,py)],'#d1d768',1)
        # Finer industrial topology: offset buildings and traces clipped to the land.
        for _ in range(68):
            px,py=rng.uniform(510,917),rng.uniform(175,437)
            if not polygon_contains(land,px,py):continue
            bw,bh=rng.choice((4,6,9,14)),rng.choice((3,5,8))
            if not polygon_contains(land,px+bw,py+bh):continue
            col=rng.choice(('#b5bb57','#93983e','#b9bf59'))
            poly([(px,py),(px+bw,py),(px+bw,py+bh),(px,py+bh)],col)
            if bw>8:line([(px,py+bh+2),(px+bw,py+bh+2)],'#777f38',.7)
        # Isolate the terrain for the hologram's fade/scale entrance. The dark
        # disc, dotted reference field and rim are already present underneath.
        terrain_mask=Image.new('L',(W,H))
        ImageDraw.Draw(terrain_mask).ellipse(((cx-r+10)*aa,(cy-r+10)*aa,(cx+r-10)*aa,(cy+r-10)*aa),fill=255)
        terrain_layer=im.copy();terrain_layer.putalpha(terrain_mask)
        self._store_layer('terrain',terrain_layer,aa)
        im=empty_base;d=ImageDraw.Draw(im)
        for off in (-340,0,340,680):
            line([(200+off,-30),(-70+off,720)],'#454d49',.8)
            line([(30+off,-40),(550+off,720)],'#343d3a',.7)
        for gx in range(360,1000,24):
            for gy in range(20,660,24):
                if (gx-cx)**2+(gy-cy)**2<(r-20)**2:
                    poly([(gx,gy),(gx+1,gy),(gx+1,gy+1),(gx,gy+1)],'#6b7564')
        # Multiple segmented white/yellow ring bands; their gaps align with cards.
        def arc(radius,start,end,color,width):
            d.arc(((cx-radius)*aa,(cy-radius)*aa,(cx+radius)*aa,(cy+radius)*aa),
                  start,end,fill=color,width=max(1,int(width*aa)))
        arc(r,0,359,'#717a70',.7)
        for st,en in ((193,226),(139,185),(27,77),(286,330)):
            arc(r-1,st,en,'#d2d8cd',5)
        arc(r-14,151,183,'#969b3a',5)
        arc(r-17,28,113,'#ded530',2)
        arc(r+5,79,124,'#939738',1)
        # Five fine signal ribbons flowing from the radial map into menu plates.
        for yy0,xx0 in ((155,306),(266,268),(382,259),(500,278)):
            for i in range(5):
                endx=cx-math.sqrt(max(1,(r+3)**2-(yy0-cy)**2))
                line([(xx0,yy0+i*3),(xx0+18,yy0+i*3),(endx-8,yy0+10+i*3),(endx+2,yy0+10+i*3)],'#8f9890',.7)
        for px,py in ((44,320),(310,20),(1197,545),(1130,661),(730,30)):
            line([(px-6,py),(px+6,py)],'#c0c7bd',.8)
            line([(px,py-6),(px,py+6)],'#c0c7bd',.8)
        # Glass sprites stay separate from the terrain so their depth, hover and
        # staggered arrival move both the silhouette and its content together.
        for b in self.controls:
            if b.key in ('settings','messages','device'):continue
            p=b.points
            layer=Image.new('RGBA',(W,H));ld=ImageDraw.Draw(layer)
            shadow=[(x+5,y+7) for x,y in p]
            ld.polygon(pts(shadow),fill=(3,9,8,95))
            shadow_layer=layer
            layer=Image.new('RGBA',(W,H));ld=ImageDraw.Draw(layer)
            col=(212,200,37,180) if b.gold else (226,231,218,202)
            ld.polygon(pts(p),fill=col)
            edge=(231,217,71,230) if b.gold else (226,234,220,180)
            for amount,shift in ((-.04,0),(.025,0),(.065,0),(-.025,5)):
                ip=[(x+shift,y+shift) for x,y in inset(p,amount)]
                ld.line(pts(ip+[ip[0]]),fill=edge,width=aa,joint='curve')
            pm=Image.new('L',(W,H));ImageDraw.Draw(pm).polygon(pts(inset(p,.08)),fill=255)
            etch=Image.new('RGBA',(W,H));ed=ImageDraw.Draw(etch)
            bx,by=b.center
            for j in range(7):
                rr=21+j*6
                ed.ellipse(((bx+45-rr)*aa,(by-50-rr)*aa,(bx+45+rr)*aa,(by-50+rr)*aa),outline=(77,89,75,24),width=aa)
            etch.putalpha(Image.fromarray(np.minimum(np.asarray(etch.getchannel('A')),np.asarray(pm))))
            layer=Image.alpha_composite(layer,etch)
            self._store_layer('control:'+b.key,Image.alpha_composite(shadow_layer,layer),aa)
        terrain_image=im
        im=Image.new('RGBA',(W,H))
        d=ImageDraw.Draw(im)
        # Bottom-left profile / device card: overlaps the map, as in the game.
        card=[(140,573),(467,545),(475,645),(153,679),(128,661)]
        layer=Image.new('RGBA',(W,H));ld=ImageDraw.Draw(layer)
        ld.polygon(pts([(x+7,y+9) for x,y in card]),fill=(0,0,0,140))
        ld.polygon(pts(card),fill=(54,62,56,240))
        ld.line(pts(card+[card[0]]),fill=(181,180,68,255),width=2*aa)
        im=Image.alpha_composite(im,layer);d=ImageDraw.Draw(im)
        avatar=[(155,582),(217,577),(222,651),(160,658)]
        poly(avatar,'#202b29');line(avatar+[avatar[0]],'#d8df50',1)
        for i in range(8):line([(158+i*8,650),(181+i*4,580)],'#49564a',1)
        self._store_layer('profile',im,aa)
        im=Image.new('RGBA',(W,H));d=ImageDraw.Draw(im)
        # Upper-right communication banner, replacing the game's rotating promotion.
        banner=[(904,26),(1168,10),(1182,106),(919,121)]
        poly([(x+8,y+7) for x,y in banner],'#111b1a')
        poly(banner,'#66735e');line(banner+[banner[0]],'#d5d83b',2)
        for i in range(12):line([(1005+i*12,21),(948+i*12,111)],'#7c8b6a',1)
        poly([(901,19),(1016,12),(1019,28),(904,35)],'#d3db30')
        poly([(1119,29),(1152,27),(1162,87),(1129,91)],'#293a32')
        line([(1124,35),(1148,33),(1156,80),(1133,83)],'#dfe48c',2)
        self._store_layer('banner',im,aa)
        im=terrain_image
        glow=Image.new('RGBA',(112,80))
        gd=ImageDraw.Draw(glow)
        gd.ellipse((35,24,77,56),fill=(245,248,77,165))
        glow=glow.filter(ImageFilter.GaussianBlur(9))
        self._raster_art['beacon-glow']=(glow,(653,242))
        # Subtle glass reflections crossing the disc.
        layer=Image.new('RGBA',(W,H));ld=ImageDraw.Draw(layer)
        ld.polygon(pts([(405,20),(440,10),(787,665),(775,674)]),fill=(229,238,220,7))
        im=Image.alpha_composite(im,layer)
        return im.convert('RGB')

    def _store_layer(self,tag,im,aa):
        box=im.getbbox()
        self._raster_art[tag]=(im.crop(box),(box[0]/aa,box[1]/aa))

    def _sprite(self,tag):
        photo,origin=self._sprites[tag]
        self.create_image(*self.to_screen(*origin),image=photo,anchor='nw',tags=tag)

    def _terrain_effects(self):
        self._contour_paths=(
            [(439,248),(453,234),(471,233),(485,218),(506,215),(519,206)],
            [(394,381),(412,375),(423,361),(442,356),(452,340),(477,337)],
            [(584,491),(608,493),(629,483),(656,486),(678,477),(699,479)],
            [(796,443),(818,432),(842,432),(865,415),(889,412),(903,397)],
        )
        for index,points in enumerate(self._contour_paths):
            self.line(points,'#697246',.85,tags=('world','contour:%d'%index),smooth=True)
        for index in range(2):
            for segment in range(5):
                color=self._blend('#e0e7bd','#606e5c',segment/5)
                self.line([(0,0),(1,1)],color,1.8,tags=('world','rim:%d:%d'%(index,segment)))

    def redraw(self):
        if self._pending is not None:
            self.after_cancel(self._pending)
            self._pending=None
        w,h=self.winfo_width(),self.winfo_height()
        if w<10 or h<10:return
        self.scale=min(w/1280,h/720)
        self.offset=((w-1280*self.scale)/2,(h-720*self.scale)/2)
        if self._design_art is None:self._design_art=self._render_background()
        size=(max(1,round(1280*self.scale)),max(1,round(720*self.scale)))
        if size!=self._background_size:
            self._background=ImageTk.PhotoImage(self._design_art.resize(size,Image.Resampling.LANCZOS))
            self._sprites={tag:(ImageTk.PhotoImage(im.resize(
                (max(1,round(im.width*self.scale/2)),max(1,round(im.height*self.scale/2))),
                Image.Resampling.LANCZOS)),origin) for tag,(im,origin) in self._raster_art.items()}
            self._background_size=size
            glow_art,_=self._raster_art['beacon-glow']
            glow_art=glow_art.resize((max(1,round(56*self.scale)),max(1,round(40*self.scale))),Image.Resampling.LANCZOS)
            self._glow_frames=[]
            for index in range(8):
                frame=glow_art.copy()
                frame.putalpha(frame.getchannel('A').point([round(v*(.35+.65*index/7)) for v in range(256)]))
                self._glow_frames.append(ImageTk.PhotoImage(frame))
            self._terrain_frames=[]
            if self._elapsed<1.3:
                art,origin=self._raster_art['terrain']
                tw,th=self._sprites['terrain'][0].width(),self._sprites['terrain'][0].height()
                for index in range(13):
                    progress=index/12
                    zoom=.93+.07*self._ease_out(progress)
                    frame=art.resize((max(1,round(tw*zoom)),max(1,round(th*zoom))),Image.Resampling.BILINEAR)
                    frame.putalpha(frame.getchannel('A').point([round(v*progress) for v in range(256)]))
                    self._terrain_frames.append(ImageTk.PhotoImage(frame))
                self._terrain_frames[-1]=self._sprites['terrain'][0]
        self.delete('all')
        self._group_offsets={}
        self._group_visible={}
        self._draw_tag='world'
        self.create_image(*self.offset,image=self._background,anchor='nw',tags='world')
        terrain_art,origin=self._raster_art['terrain']
        self.create_image(*self.to_screen(origin[0]+terrain_art.width/4,origin[1]+terrain_art.height/4),
                          image=self._sprites['terrain'][0],tags=('world','terrain-image'))
        self._terrain_frame=None
        self._glow_frame=None
        self._terrain_effects()
        a=self.app
        for i,b in enumerate(self.controls):
            self._draw_tag='control:'+b.key
            if self._draw_tag in self._sprites:self._sprite(self._draw_tag)
            hot=b is self.hover or (self.focus_get() is self and self.focus_index==i)
            if hot or b._sel:
                self.poly(inset(b.points,.04),outline=YELLOW,width=2.5 if hot else 1.8)
                if b._sel:
                    # Small yellow selection locator along the left edge.
                    x0,y0,x1,y1=b.bounds()
                    self.line([(x0+5,(y0+y1)/2-10),(x0+5,(y0+y1)/2+10)],YELLOW,3)
            if b.key=='run' and a._running:
                self.poly(inset(b.points,.025),fill='#b7664b',outline='#e8a272',width=1.5)
            cx,cy=b.center
            if b.key in ('settings','messages','device'):
                self.icon(b.icon,cx,cy,28,color=WHITE)
                continue
            if b.gold:
                self.icon(b.icon,cx-59,cy,27,b.angle,WHITE)
                title=('停止投屏' if a._running else '开始投屏') if b.key=='run' else b.title
                self.text(cx+11,cy-1,title,22,WHITE,angle=b.angle)
                self.text(cx+7,cy+23,b.subtitle,8,'#333927',self.th.F_MONO,angle=b.angle)
            else:
                self.icon(b.icon,cx,cy-14,37 if b.large else 30,b.angle)
                self.text(cx,cy+25 if b.large else cy+18,b.title,22 if b.large else 15,INK,angle=b.angle)
        # Real telemetry occupies the same upper circular band as game resources.
        self._draw_tag='hud'
        for px,var,unit in ((538,a.v_fps_readout,'FPS'),(697,a.v_rate_readout,'/ SEC'),(862,a.v_frame_readout,'/ FRAME')):
            self.icon('detect',px-37,42,22,0,YELLOW)
            self.text(px,40,var.get(),21,WHITE,self.th.F_DISPLAY,anchor='w')
            self.text(px,63,unit,8,'#c3c8b6',self.th.F_MONO,anchor='w')
        self.poly([(390,88),(530,78),(546,110),(401,123)],fill='#333b34')
        self.text(425,101,'USB',19,WHITE,self.th.F_DISPLAY,angle=4)
        self.text(487,97,'480 / 854',19,WHITE,self.th.F_DISPLAY,angle=4)
        self._draw_tag='banner'
        self._sprite('banner')
        self.text(905,21,'TERMINAL CONNECTION',8,INK,self.th.F_MONO,anchor='w',angle=4)
        self.text(933,54,'G32',39,WHITE,self.th.F_DISPLAY,anchor='w',angle=4,bold=True)
        self.text(934,89,'副屏控制终端 / DISPLAY LINK',12,WHITE,anchor='w',angle=4)
        self._draw_tag='locator'
        self.create_image(*self.to_screen(653,242),image=self._glow_frames[0],anchor='nw',tags=('locator','beacon-glow'))
        for i in range(3):
            self.create_oval(0,0,1,1,outline='#cdd380',width=max(1,self.scale),tags=('locator','beacon:%d'%i))
        self.line([(699,71),(681,247)],YELLOW,4)
        self.line([(699,71),(697,85)],'#ffffda',1.4,tags=('locator','locator-glint'))
        self.poly([(681,244),(670,267),(680,263),(693,266)],WHITE,INK,1.4)
        self.text(692,311,'THE HUB',31,WHITE,self.th.F_DISPLAY,angle=3,bold=True)
        self._draw_tag='hud'
        self.poly([(309,502),(554,486),(552,519),(307,536)],'#303930')
        self.line([(311,508),(311,525)],YELLOW,4)
        self.text(343,513,'控制终端',13,WHITE,anchor='w',angle=3)
        self.text(485,504,'01',34,WHITE,self.th.F_DISPLAY,angle=3)
        self.text(532,505,'◈',18,WHITE,angle=3)
        self.text(707,526,'●  '+('STREAMING / 投屏中' if a._running else 'STANDBY / 待机'),11,YELLOW,self.th.F_MONO,angle=3)
        self._draw_tag='profile'
        self._sprite('profile')
        self.icon('screen',188,618,37,4,WHITE)
        self.text(235,584,'G32 控制台',19,WHITE,anchor='w',angle=4)
        self.text(235,617,a.v_state.get(),26,WHITE,anchor='w',angle=4,bold=True)
        self.line([(237,642),(412,628)],YELLOW,3)
        vdd=a.v_vdd.get().replace('    ',' / ')
        self.text(238,657,vdd[:30]+('…' if len(vdd)>30 else ''),9,'#bdc8b8',anchor='w',angle=4)
        self._draw_tag='hud'
        self.text(1036,546,'屏显 / '+a.OSD_NAMES[a.v_osd.get()],12,WHITE,angle=4,anchor='w')
        self.text(1034,566,a.lbl_orient_note.text.split('\n')[0],10,'#bfc8b7',angle=4,anchor='w')
        self.text(1030,606,'G32 DISPLAY CONSOLE',9,'#959e8d',self.th.F_MONO,angle=4,anchor='w')
        self.text(1030,631,a.v_hint.get(),10,'#bac3ad',anchor='nw',width=205*self.scale)
        self.text(711,676,'ENDFIELD',31,WHITE,self.th.F_DISPLAY,bold=True,angle=3)
        self.text(713,697,'I N D U S T R I E S   /   G 3 2',7,'#c6cebc',self.th.F_MONO,angle=3)
        # Footer remains a straight anchoring bar, as in the reference image.
        self._draw_tag='footer'
        self.poly([(0,701),(1280,701),(1280,720),(0,720)],'#292e2b')
        self.text(18,711,a.v_latest_event.get()[:64],9,'#cbd3bd',anchor='w')
        self.text(1258,711,'TAB  切换   /   ENTER  确认   /   SPACE  副屏开关   /   ESC  关闭子窗口',9,'#cbd3bd',anchor='e')
        self._apply_motion()
        if self.winfo_ismapped():self._resume_motion()
