from aipc.window_shape import _Corners

class Fake:
    def __init__(self, dwm=True):
        self.dwm=dwm;self.ok=True;self.calls=[];self.dims=(1164,741,96)
    def owned(self,h): return h==1
    def geometry(self,h): return self.dims
    def prefer_system(self,h,flat): self.calls.append(("dwm",flat));return self.dwm
    def region(self,h,size): self.calls.append(("region",size));return self.ok

def test_dwm_only_on_geometry_mode_change():
    a=Fake();s=_Corners(a)
    for st in ("Normal","Normal","Maximized","Maximized","Minimized","Normal"):
        s.change(1,st)
    assert a.calls==[("dwm",False),("dwm",True),("dwm",False)]

def test_fallback_dpi_resize_fullscreen_restore_no_repeat():
    a=Fake(False);s=_Corners(a);s.change(1,"Normal");s.change(1,"Normal")
    a.dims=(800,700,144);s.change(1,"Normal")
    s.change(1,"Normal",True);s.change(1,"Maximized");s.change(1,"Normal")
    assert a.calls==[("dwm",False),("region",(1164,741,96)),("region",a.dims),("region",None),("region",a.dims)]

def test_unknown_window_never_touched_and_failed_transfer_retried():
    a=Fake(False);s=_Corners(a)
    s.change(0,"Normal");s.change(2,"Normal");s.change(1,"Minimized")
    assert not a.calls
    a.ok=False;s.change(1,"Normal");assert not s.has_region
    a.ok=True;s.change(1,"Normal");assert s.has_region and len(a.calls)==3

def test_region_native_resource_ownership_on_failure_and_success():
    from aipc.window_shape import _System
    x=_System.__new__(_System);calls=[]
    x.make=lambda *args: calls.append(("make",args)) or 7
    x.drop=lambda r: calls.append(("drop",r))
    x.set=lambda h,r,repaint: False
    assert not x.region(1,(320,200,144))
    assert calls==[("make",(0,0,321,201,36,36)),("drop",7)]
    calls.clear();x.set=lambda *args:True
    assert x.region(1,(320,200,96))
    assert calls==[("make",(0,0,321,201,24,24))]
    assert not x.region(1,(65536,200,96))
