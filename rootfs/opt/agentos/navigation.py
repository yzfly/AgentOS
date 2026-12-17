"""Desktop navigation controls shared by Android and the web pane. No dependency on icon themes."""
from functools import lru_cache
from gi.repository import Gtk,GdkPixbuf

PATHS={
    'cloud':'M6 18H5a4 4 0 0 1-.5-7.97A7.5 7.5 0 0 1 18.9 9a4.6 4.6 0 0 1-.6 9H17M12 10v4m0 3.6v.1',
    'forward':'M4 12h16m-7-7 7 7-7 7',
    'reload':'M20 10a8.2 8.2 0 1 0-.8 6M20 4v6h-6',
    'stop':'M6 6l12 12M6 18 18 6',
    'home':'M3 10l9-7 9 7v9q0 2-2 2h-5v-7h-4v7H5q-2 0-2-2Z',
    'link':'M9 15l6-6M10 6.5l2.3-2.3a5.3 5.3 0 0 1 7.5 7.5L17.5 14M14 17.5l-2.3 2.3a5.3 5.3 0 0 1-7.5-7.5L6.5 10',
    'close':'M8 8l8 8m-8 0 8-8M3 6q0-3 3-3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3Z',
    'back':'M20 12H4m7-7-7 7 7 7',
    'chat':'M5 17.5A8 8 0 0 1 2.5 12C2.5 7.1 6.5 3.3 12 3.3S21.5 7 21.5 12 17.4 20.4 12 20.4q-2 0-3.7-.7L3.5 21 5 17.5ZM8 11.9h.1m3.85 0h.1m3.85 0h.1',
    'more':'M5 12h.1M12 12h.1M19 12h.1',
    'reconnect':'M20.5 10a8.5 8.5 0 0 0-14.3-4L3.5 9m0-5v5h5M3.5 14a8.5 8.5 0 0 0 14.3 4l2.7-3m0 5v-5h-5',
    'open':'M13 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7M12 12l8-8m-5 0h5v5',
    'book':'M12 6q-4-2.7-9.5-1v14q5.5-1.7 9.5 1 4-2.7 9.5-1V5Q16 3.3 12 6v14M16 5v6l1.5-1 1.5 1V4.5',
    'note':'M18.5 13.5V18a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7.5a2 2 0 0 1 2-2h5M9 15l.7-3.1 8.1-8.1a1.9 1.9 0 0 1 2.7 2.7l-8.1 8.1L9 15Zm7.5-10L19 7.5',
    'app':'M5 3.5h14A1.5 1.5 0 0 1 20.5 5v14a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19V5A1.5 1.5 0 0 1 5 3.5ZM4 9h16',
}
@lru_cache(maxsize=24)
def picture(name,dark):
    color='#e6ebf9' if dark else '#28334b'
    if name in ('chat','book','app'):color='#99b6ff' if dark else '#3058df'
    if name=='note':color='#65dac6' if dark else '#087a72'
    if name=='close':color='#ffadb4' if dark else '#ba3445'
    if name=='cloud':color='#94b1ff' if dark else '#466bda'
    stroke=1.4 if name=='cloud' else 3.25 if name=='more' else 1.9
    loader=GdkPixbuf.PixbufLoader.new_with_type('svg')
    size=44 if name=='cloud' else 22
    loader.set_size(size,size)
    loader.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round"/></svg>'.encode())
    loader.close()
    return loader.get_pixbuf()

def style(widget,cls):
    widget.get_style_context().add_class(cls)
    return widget

class AdaptiveBar(Gtk.Box):
    # Let the window shrink before hiding the labels in the narrow layout.
    def do_get_preferred_width(self):
        minimum,natural=Gtk.Box.do_get_preferred_width(self)
        return min(280,minimum),natural

class Navigation:
    def icon(self,name):
        image=Gtk.Image()
        self.images.append((image,name))
        return image

    def button(self,label,icon,fn,caption=None,detail=None):
        b=Gtk.Button()
        b.get_accessible().set_name(label)
        b.set_focus_on_click(False)
        row=Gtk.Box(spacing=10 if detail else 6)
        row.set_halign(Gtk.Align.START if detail else Gtk.Align.CENTER)
        row.add(self.icon(icon))
        if detail:
            lines=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3)
            lines.add(Gtk.Label(label=label,xalign=0))
            lines.add(style(Gtk.Label(label=detail,xalign=0),'detail'))
            row.add(lines)
            b.get_accessible().set_description(detail)
        else:
            b.set_tooltip_text(label)
            b.caption=Gtk.Label(label=caption)
            row.add(b.caption)
        b.add(row)
        b.connect('clicked',lambda _:fn())
        return b

