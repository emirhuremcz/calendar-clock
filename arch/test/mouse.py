"""A mouse for a Sway without one: reads "X Y" lines and clicks there, "X Y -" only goes there, "X Y wheel" turns the wheel down there,
"X Y right" clicks with the right button."""
import os, sys, time, subprocess, tempfile
folder = tempfile.mkdtemp(); os.mkdir(folder + "/made")
subprocess.run([sys.executable, "-m", "pywayland.scanner", "-i", "/usr/share/wayland/wayland.xml", "/usr/share/wlr-protocols/unstable/wlr-virtual-pointer-unstable-v1.xml", "-o", folder + "/made"], check=True)
sys.path.insert(0, folder)
from pywayland.client import Display
from made.wayland import WlSeat
from made.wlr_virtual_pointer_unstable_v1 import ZwlrVirtualPointerManagerV1

WIDTH, HEIGHT = 1280, 900
display = Display(); display.connect(); registry, have = display.get_registry(), {}
kinds = {k.name: k for k in (WlSeat, ZwlrVirtualPointerManagerV1)}
registry.dispatcher["global"] = lambda r, number, name, version: have.update({name: r.bind(number, kinds[name], 1)}) if name in kinds else None
display.roundtrip()
pointer = have["zwlr_virtual_pointer_manager_v1"].create_virtual_pointer(have["wl_seat"]); display.roundtrip()
now = lambda: int(time.monotonic() * 1000) & 0xFFFFFFFF


def go(x, y): pointer.motion_absolute(now(), x, y, WIDTH, HEIGHT); pointer.frame(); display.roundtrip()


for line in iter(sys.stdin.readline, ""):
    x, y, *only = line.split()
    go(int(x) + 1, int(y)); time.sleep(0.05); go(int(x), int(y)); time.sleep(0.12)
    if only == ["wheel"]:
        for _ in range(3): pointer.axis_source(0); pointer.axis_discrete(now(), 0, 15.0, 1); pointer.frame(); display.roundtrip(); time.sleep(0.05)
    if not only or only == ["right"]:
        for state in (1, 0): pointer.button(now(), 0x111 if only else 0x110, state); pointer.frame(); display.roundtrip(); time.sleep(0.05)
