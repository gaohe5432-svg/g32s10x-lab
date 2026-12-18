"""UI regression checks with simulated I/O; never writes to a display/USB device."""
import importlib.util
from pathlib import Path
import threading
import time
import tkinter as tk
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('g32_theme_test', BASE / 'g32_console.py')
g = importlib.util.module_from_spec(spec)
import sys
sys.path.insert(0,str(BASE))
sys.modules[spec.name] = g
spec.loader.exec_module(g)

g.find_vdd_device = lambda: 'SIMULATED'
g.find_virtual_screen = lambda *a, **k: (1, {'width': 480, 'height': 854})
g.set_vdd_resolution = lambda *a, **k: (True, 'SIMULATED')
g.wait_vdd_size = lambda *a, **k: True
g.App.check_vdd = lambda self: self.v_vdd.set('SIMULATED / 480 × 854')
g.App._ensure_vdd_matches = lambda self: True

from hub_bridge import HubBridge
from hub_music import MusicService
HubBridge.start = lambda self: None
MusicService.start = lambda self: None
RealSender = g.Sender

class FakeSender(threading.Thread):
    def __init__(self, cfg, log, stats, stop_event, hub_bridge=None):
        super().__init__(daemon=True)
        self.cfg, self.stats, self.stop_event = cfg, stats, stop_event
        self.cap_closed = True
        self.osd = cfg.osd
        self.panel_power = []
        self.pending_power = None
    def request_panel_power(self, on, done):
        self.panel_power.append(on)
        self.pending_power = done
        return True
    def finish_panel_power(self, error=None):
        callback, self.pending_power = self.pending_power, None
        callback(error)
    def send_osd(self, mode):
        self.osd = mode
    def run(self):
        while not self.stop_event.wait(.05):
            self.stats(49.5, 2*1024*1024, 100, fsize=42000)
        self.stats(0, 0, 100, done=True)

root = tk.Tk()
root.attributes("-alpha", 0)
errors = []
root.report_callback_exception = lambda *args: errors.append(args)
app = g.App(root)
root.title('G32 UI SMOKE TEST / SIMULATED')

def pump(seconds=.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(.01)

def inside(widget, ancestor):
    x = widget.winfo_rootx() - ancestor.winfo_rootx()
    y = widget.winfo_rooty() - ancestor.winfo_rooty()
    assert 0 <= x and 0 <= y, (str(widget), x, y)
    assert x + widget.winfo_width() <= ancestor.winfo_width() + 2, str(widget)
    assert y + widget.winfo_height() <= ancestor.winfo_height() + 2, str(widget)

try:
    pump()  # Build cached art; initialization time differs between runtimes.
    app.hub._pause_motion()
    app.hub._elapsed=0.
    app.hub._background_size=None
    app.hub.redraw()
    assert app.hub._terrain_frames
    assert any(not v for v in app.hub._group_visible.values())
    pump(1.7)
    assert all(app.hub._group_visible.values())
    assert not app.hub._terrain_frames
    labels=[app.hub.itemcget(i,'text') for i in app.hub.find_all() if app.hub.type(i)=='text']
    assert 'THE HUB' in labels and not any('枢纽' in t for t in labels)
    print('PASS: staggered entry completes and the center title is English only')
    for geometry in ('1440x810', '1120x630', '1280x840', '1440x900'):
        root.geometry(geometry)
        pump()
        inside(app.hub,root)
        for control in app.hub.controls:
            x0,y0,x1,y1=control.bounds()
            assert 0<=x0<x1<=1280 and 0<=y0<y1<=701, control.key
            # Transform round trip and actual hit testing must follow the visible shape.
            cx,cy=control.center
            ox,oy=app.hub._group_offsets['control:'+control.key]
            cx,cy=cx+ox,cy+oy
            sx,sy=app.hub.to_screen(cx,cy)
            dx,dy=app.hub.to_design(sx,sy)
            assert abs(dx-cx)<.001 and abs(dy-cy)<.001
            assert app.hub.control_at(dx,dy) is control, control.key
    print('PASS: scene bounds, polygon hit tests and resize transforms at four sizes')

    from types import SimpleNamespace
    hub=app.hub
    initial_items=hub.find_all()
    initial_rim=hub.coords('rim:0:0')
    raster_id=id(hub._background)
    x,y=hub.to_screen(1220,580)
    hub._motion(SimpleNamespace(x=x,y=y)); pump(.5)
    assert hub._group_offsets['banner'][0] > hub._group_offsets['world'][0] > 1
    assert hub.coords('rim:0:0') != initial_rim
    for b in hub.controls:
        dx,dy=hub._group_offsets['control:'+b.key]
        assert hub.control_at(b.center[0]+dx,b.center[1]+dy) is b
    assert id(hub._background)==raster_id
    # Idle animation updates retained items without allocating another scene.
    hub._leave(None); pump(.7)
    initial_items=hub.find_all()
    cpu_start=time.process_time(); start=time.perf_counter(); pump(1.0)
    print('INFO: idle animation CPU %.1f%% of one core' % (100*(time.process_time()-cpu_start)/(time.perf_counter()-start)))
    assert hub.find_all()==initial_items
    assert abs(hub._pointer[0]) < .01
    assert hub._animation_job is not None
    root.withdraw(); pump(.15)
    elapsed=hub._elapsed
    assert hub._animation_job is None
    pump(.1); assert hub._elapsed==elapsed
    root.deiconify(); pump(.2)
    assert hub._animation_job is not None and hub._elapsed>elapsed
    print('PASS: layered parallax, moving hit tests, retained animation and unmap/resume')

    app._toggle_adv(); pump()
    for t in app.toggles:
        inside(t, app.adv)
        old = t.var.get()
        t._activate()
        assert t.var.get() != old
        t._activate()
    app._toggle_adv()
    app._toggle_log(); app.log('UI test log'); pump()
    assert 'UI test log' in app.logbox.get('1.0', 'end')
    app._toggle_log()
    print('PASS: advanced variables and log window')

    app._toggle_osd();pump()
    for chip in app.osd_btns.values():inside(chip,app.osd_window)
    app._toggle_osd()
    # Mouse routing from actual display coordinates and keyboard routing share actions.
    from types import SimpleNamespace
    b=app.mode_btns['mirror']; ox,oy=app.hub._group_offsets['control:mirror']
    x,y=app.hub.to_screen(b.center[0]+ox,b.center[1]+oy)
    app.hub._click(SimpleNamespace(x=x,y=y));pump()
    assert app.v_mode.get()=='mirror'
    app.hub.focus_index=app.hub.controls.index(app.mode_btns['screen'])
    app.hub._key_activate();pump()
    assert app.v_mode.get()=='screen'
    assert app.hub._focus_next(1)=='break'
    print('PASS: OSD dialog, pointer activation and keyboard activation')

    for mode in ('mirror', 'screen'):
        app.mode_btns[mode]._activate(); pump()
        assert app.v_mode.get() == mode
        assert sum(b._sel for b in app.mode_btns.values()) == 1
        cfg = app._parse()
        assert cfg.source == ('virtual' if mode == 'screen' else 'main')
    for layout in ('land_rot', 'land_flat', 'portrait'):
        app.orient_btns[layout]._activate(); pump()
        assert app.v_rotate.get() == ('90' if layout == 'land_rot' else '0')
        assert sum(b._sel for b in app.orient_btns.values()) == 1
    print('PASS: modes and three orientation presets retain original config mapping')

    # Exercise the real idle command path without opening a device.
    writes = []
    def write(endpoint, packet, timeout):
        writes.append((endpoint, packet, timeout))
        return len(packet)

    device = SimpleNamespace(write=write)
    def open_control(sender, *, control_only=False):
        assert control_only and app._music.owner.locked()
        sender.dev, sender.ep_out = device, 3

    with patch.object(RealSender, '_open', open_control), \
            patch.object(g.usb.util, 'release_interface') as release, \
            patch.object(g.usb.util, 'dispose_resources') as dispose:
        panel = app.panel_power_btn
        previous_mode = app.v_mode.get()
        panel._activate(); pump(.3)
        assert panel._sel and panel.title == '副屏亮屏'
        root.focus_force()
        root.event_generate('<KeyPress-space>')
        root.event_generate('<KeyRelease-space>'); pump(.3)
        assert not panel._sel and panel.title == '副屏息屏'
        assert writes == [(3, bytes.fromhex('af 20 37 00'), 2000),
                          (3, bytes.fromhex('af 20 37 01'), 2000)]
        assert release.call_count == dispose.call_count == 2
        assert app.sender is None and app.v_mode.get() == previous_mode
        assert not app._music.owner.locked()
    print('PASS: idle panel power uses the USB lock and sends both commands')

    g.Sender = FakeSender
    app._toggle_run(); pump(.5)
    assert app._running and app.sender is not None
    sender = app.sender
    app.hub.focus_force()
    app.hub.focus_index = app.hub.controls.index(app.run_cv)
    for _ in range(3):
        app.hub.event_generate('<KeyPress-space>')
    assert sender.panel_power == []
    app.hub.event_generate('<KeyRelease-space>'); pump()
    assert panel.title == '正在切换' and sender.panel_power == [False]
    sender.finish_panel_power(); pump()
    assert panel.title == '副屏亮屏'
    panel._activate(); pump()
    sender.finish_panel_power('simulated USB failure'); pump()
    assert panel.title == '副屏亮屏' and 'simulated USB failure' in app.v_hint.get()
    app.hub.event_generate('<KeyPress-space>')
    app.hub.event_generate('<KeyRelease-space>'); pump()
    sender.finish_panel_power(); pump()
    assert panel.title == '副屏息屏' and sender.panel_power == [False, True, True]
    assert app.sender is sender and app._running and app.v_mode.get() == previous_mode
    print('PASS: live panel power handles failure and leaves the stream and layout intact')
    assert app.v_fps_readout.get() == '49.5'
    labels = [hub.itemcget(i,'text') for i in hub.find_all() if hub.type(i)=='text']
    assert 'THE HUB' in labels and any('STREAMING / 投屏中' in s for s in labels)
    assert not hub.winfo_children() and not hub.find_withtag('preview')
    for osd in range(5):
        app.osd_btns[osd]._activate()
        assert app.v_osd.get() == osd
        assert app.sender.osd == osd
    root.geometry('1120x760'); pump()
    inside(app.hub, root)
    app._toggle_run(); pump(.5)
    assert not app._running and app.sender is None
    assert app.v_fps_readout.get() == '—'
    print('PASS: stream status and metrics without desktop preview, start/stop and live OSD')
    assert not errors, errors
    print('PASS: no Tk callback exceptions')
finally:
    app.stop_event.set()
    root.destroy()
    assert not app.hub._alive and app.hub._animation_job is None
    assert not app.hub._trace_ids
