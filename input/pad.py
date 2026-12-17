#!/usr/bin/env python3
"""Portable Dianmo text pad and GTK integration example for Linux touch devices."""
import ctypes, sys
from pathlib import Path
base=Path(__file__).resolve().parent
fc=ctypes.CDLL('libfontconfig.so.1')
fc.FcConfigAppFontAddDir(None,bytes(base/'fonts'))
import dianmo
from dianmo import Gtk,Gdk,GLib
def main():
    win=Gtk.Window(title='点墨 · Dianmo')
    win.set_default_size(960,680)
    win.connect('destroy',Gtk.main_quit)
    area=dianmo.box(True,0)
    win.add(area)
    header=dianmo.box()
    header.set_border_width(12)
    header.pack_start(dianmo.label('点墨   /   Dianmo','brand'),True,True,4)
    area.add(header)
    scroll=Gtk.ScrolledWindow()
    view=Gtk.TextView()
    view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    view.set_left_margin(22);view.set_right_margin(22);view.set_top_margin(18)
    view.set_pixels_below_lines(6)
    scroll.add(view);area.pack_start(scroll,True,True,0)
    buf=view.get_buffer()
    def copy():
        text=buf.get_text(*buf.get_bounds(),True)
        if text:
            clip=Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clip.set_text(text,-1);clip.store()
            copybtn.set_label('已复制')
            GLib.timeout_add(1300,lambda:copybtn.set_label('复制全文'))
    copybtn=dianmo.button('复制全文',copy)
    header.add(copybtn)
    header.add(dianmo.button('全选',lambda:buf.select_range(*buf.get_bounds())))
    header.add(dianmo.button('全屏',lambda:win.unfullscreen() if win.get_window().get_state() & Gdk.WindowState.FULLSCREEN else win.fullscreen()))
    css=Gtk.CssProvider()
    css.load_from_data(b'textview {font-family:sans-serif; font-size:22px;}')
    view.get_style_context().add_provider(css,700)
    kb=dianmo.Keyboard(win,area)
    kb.watch(view)
    win.show_all()
    win.present()
    view.grab_focus()
    kb.show()
    Gtk.main()
if __name__=='__main__':main()
