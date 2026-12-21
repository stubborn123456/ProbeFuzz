"""Visual components for the ProbeFuzz Tk workspace. All artwork is drawn locally."""
from __future__ import annotations

from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

BG, PAPER, NAVY = "#F1F5FA", "#FFFFFF", "#11233F"
INK, BODY, MUTED = "#142743", "#364C68", "#62758F"
LINE, PALE, BLUE, TINT = "#DDE5EF", "#F4F7FB", "#235CDF", "#EAF1FF"
GOOD, BAD, AMBER = "#05765D", "#BD334C", "#99620E"
FONT = "Microsoft YaHei UI"
TEXT, SMALL, BOLD = (FONT, -14), (FONT, -13), (FONT, -14, "bold")


def _tutorial_icon():
    """A compact window and inspection lens, drawn at 3× for consistent edges."""
    image = Image.new("RGBA", (480, 252))
    draw = ImageDraw.Draw(image)
    draw.ellipse((50, 18, 421, 245), fill="#F2F6FF")
    for x, y, r, color in [(42, 92, 7, "#89E3CF"), (409, 40, 11, "#C7D9FF"), (60, 184, 4, BLUE)]:
        draw.ellipse((x-r, y-r, x+r, y+r), fill=color)
    draw.rounded_rectangle((108, 28, 369, 215), 21, fill="#DCE9FF")
    draw.rounded_rectangle((96, 15, 356, 201), 21, fill=PAPER, outline="#8CB0FA", width=5)
    draw.line((97, 57, 352, 57), fill="#BED2FF", width=4)
    for x in (120, 138, 156):
        draw.ellipse((x, 32, x+8, 40), fill="#799EEE")
    for y, end in ((88, 288), (123, 237), (158, 270)):
        draw.rounded_rectangle((124, y, 137, y+13), 4, fill="#2DB7A4")
        draw.rounded_rectangle((152, y, end, y+13), 6, fill="#D5E3FD")
    draw.line((360, 190, 404, 231), fill=BLUE, width=19)
    draw.ellipse((278, 100, 377, 199), fill=TINT, outline=BLUE, width=11)
    draw.line((306, 148, 320, 163, 349, 134), fill=BLUE, width=8, joint="curve")
    return image.resize((160, 84), Image.Resampling.LANCZOS)


def _rounded(fill, border=None, radius=7):
    # Tk tiles the center of a nine-slice element. A tiny tile makes large windows costly on Win32.
    n = 256 if radius >= 12 else 56
    image = Image.new("RGBA", (n * 4, n * 4))
    ImageDraw.Draw(image).rounded_rectangle((0, 0, n * 4 - 1, n * 4 - 1), radius * 4,
                                           fill=fill, outline=border, width=4)
    return image.resize((n, n), Image.Resampling.LANCZOS)


def _glyph(key, color, size):
    # Small vector paths share a 24-unit grid.
    image = Image.new("RGBA", (96, 96))
    d = ImageDraw.Draw(image)

    def coords(xs):
        return tuple(round(i * 4) for i in xs)

    def line(*points, fill=color, width=1.9):
        d.line(coords(points), fill=fill, width=round(width * 4), joint="curve")

    def box(*points, fill=None, outline=color, r=2):
        d.rounded_rectangle(coords(points), r * 4, outline=outline, fill=fill, width=7)

    def oval(*points, fill=None, outline=color):
        d.ellipse(coords(points), fill=fill, outline=outline, width=7)

    if key == "logo":
        box(0, 0, 24, 24, fill="#306AF3", outline=None, r=6)
        line(3, 13, 7, 13, 10, 6, 14, 18, 17, 11, 21, 11, fill="white", width=1.9)
        oval(17.8, 8.8, 22, 13, fill="#7DFFE1", outline=None)
    elif key == "folder":
        line(2.5, 19, 2.5, 5, 9, 5, 11.5, 7.5, 20, 7.5, 20, 10)
        line(2, 20, 5, 10.5, 22, 10.5, 19, 20, 2, 20)
    elif key == "samples":
        for x in (3, 13.5):
            for y in (3, 13.5):
                box(x, y, x + 7.5, y + 7.5, r=1.5)
    elif key == "settings":
        for x, y in ((9, 5), (16, 12), (8, 19)):
            line(2, y, 22, y)
            oval(x - 2.5, y - 2.5, x + 2.5, y + 2.5, fill=PAPER)
    elif key == "pulse":
        line(1, 12, 6, 12, 10, 4, 14, 20, 18, 12, 23, 12)
    elif key == "play":
        d.polygon(coords((6, 3, 21, 12, 6, 21)), fill=color)
    elif key == "stop":
        box(4, 4, 20, 20, fill=color, r=2)
    elif key == "inspect":
        oval(2, 2, 17, 17)
        line(15, 15, 22, 22, width=2.5)
    elif key == "edit":
        line(3, 16, 16, 3, 21, 8, 8, 21, 2, 22, 3, 16)
        line(13, 6, 18, 11)
        line(13, 21, 22, 21)
    elif key == "list":
        for y in (5, 12, 19):
            line(8, y, 22, y)
            oval(2, y-1, 4, y+1, fill=color)
    elif key == "plus":
        line(3, 12, 21, 12)
        line(12, 3, 12, 21)
    elif key == "back":
        line(11, 5, 4, 12, 11, 19)
        line(4, 12, 21, 12)
    elif key == "compare":
        line(3, 7, 20, 7)
        line(15, 2, 20, 7, 15, 12)
        line(21, 17, 4, 17)
        line(9, 12, 4, 17, 9, 22)
    elif key == "report":
        line(5, 2, 14, 2, 20, 8, 20, 22, 5, 22, 5, 2, 7, 2)
        line(14, 2, 14, 8, 20, 8)
        line(8, 13, 17, 13)
        line(8, 17, 14, 17)
    elif key in ("reload", "replay"):
        d.arc(coords((3, 3, 21, 21)), 205, 516, fill=color, width=8)
        line(3, 3, 3, 9, 9, 9)
    elif key == "check":
        oval(2, 2, 22, 22)
        line(7, 12, 10, 15, 17, 8)
    elif key in ("checked", "unchecked"):
        box(2, 2, 21, 21, fill=color if key == "checked" else PAPER, r=4)
        if key == "checked":
            line(6, 12, 10, 16, 17, 8, width=2.3, fill=PAPER)
    elif key == "warning":
        line(12, 2.5, 22, 21, 2, 21, 12, 2.5)
        line(12, 9, 12, 14, width=2)
        oval(11, 16, 13, 18, fill=color)
    elif key == "clock":
        oval(2, 2, 22, 22)
        line(12, 6, 12, 12, 16, 14)
    elif key == "arrow":
        line(9, 5, 16, 12, 9, 19)
    return image.resize((size, size), Image.Resampling.LANCZOS)


class Theme:
    """Keeps Tk images alive and gives native ttk widgets rounded borders."""

    def __init__(self, root):
        self.root = root
        self.images = {}
        s = self.style = ttk.Style(root)
        s.theme_use("clam")
        root.configure(background=BG)
        root.option_add("*TCombobox*Listbox.font", TEXT)
        root.option_add("*TCombobox*Listbox.background", PAPER)
        root.option_add("*TCombobox*Listbox.selectBackground", TINT)
        root.option_add("*TCombobox*Listbox.selectForeground", BLUE)
        root.option_add("*Menu.font", TEXT)
        root.iconphoto(True, self.icon("logo", size=48))
        s.configure(".", font=TEXT, foreground=INK, background=PAPER)
        s.configure("TFrame", background=PAPER)
        s.configure("Body.TFrame", background=BG)
        s.configure("Header.TFrame", background=NAVY)
        s.configure("TLabel", background=PAPER, foreground=BODY)
        self._surface("Card", PAPER, LINE, 12)
        self._surface("Segment", "#EBF0F7", None, 8)
        self._surface("Note", PALE, None, 8)
        self._surface("Hover", TINT, "#C7D7FA", 8)
        self._button("Primary", BLUE, "white", "#194DCA", "#143DA8", font=BOLD, pad=(14, 11))
        self._button("HeaderPrimary", BLUE, "white", "#194DCA", "#143DA8", font=BOLD, pad=(14, 11), dark=True)
        self._button("History", PAPER, BODY, PALE, TINT, border="#CED9E8", surface=BG)
        self._button("Danger", "#C8334E", "white", "#AB2740", "#932138", font=BOLD, pad=(14, 11))
        self._button("Outline", PAPER, BODY, PALE, TINT, border="#CED9E8")
        self._button("Inspect", PAPER, BLUE, TINT, "#DFE9FF", border="#C7D7FA", pad=(12, 11), font=BOLD)
        self._button("Soft", TINT, BLUE, "#DFE9FF", "#D4E2FF")
        self._button("Link", PAPER, BLUE, TINT, "#DAE5FB", pad=(9, 6))
        self._button("Nav", "#1B3253", "#F5F9FF", "#294770", "#203B61",
                     border="#395274", pad=(13, 8), dark=True)
        self._button("Pick", "#EBF0F7", BODY, "#F6F9FE", "#E5EFFF", pad=(6, 7), radio=True)
        self._button("Tab", PAPER, MUTED, PALE, TINT, pad=(10, 9), font=BOLD, radio=True, tab=True)
        s.layout("Field.TCheckbutton", [("Checkbutton.padding", {"children": [
            ("Checkbutton.label", {"sticky": "w"})]})])
        s.configure("Field.TCheckbutton", font=TEXT, padding=(0, 1), background=PAPER)
        s.map("Field.TCheckbutton", foreground=[("disabled", "#8797AE"), ("focus", BLUE), ("active", BLUE)],
              background=[("disabled", PAPER), ("focus", TINT), ("active", PALE)])
        for name in ("TCombobox", "TEntry"):
            s.configure(name, fieldbackground=PAPER, foreground=INK, bordercolor="#CBD6E5",
                        lightcolor=PAPER, darkcolor=PAPER, background=PAPER, padding=(8, 7),
                        arrowcolor=BODY, arrowsize=14, insertcolor=INK)
            s.map(name, bordercolor=[("focus", BLUE), ("active", "#8DA6CE")],
                  lightcolor=[("readonly", PAPER)], darkcolor=[("readonly", PAPER)],
                  fieldbackground=[("disabled", PALE), ("readonly", PAPER)],
                  foreground=[("disabled", MUTED), ("readonly", INK)],
                  background=[("disabled", PALE), ("readonly", PAPER)],
                  selectforeground=[("readonly", INK)], selectbackground=[("readonly", PAPER)])
        s.configure("Treeview", rowheight=39, background=PAPER, fieldbackground=PAPER,
                    borderwidth=0, foreground=BODY, relief="flat", font=TEXT)
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Treeview.Heading", foreground=MUTED, font=(FONT, -13, "bold"), relief="flat",
                    background=PALE, borderwidth=0, padding=(6, 8))
        s.map("Treeview.Heading", background=[("active", PALE)])
        s.map("Treeview", foreground=[("selected", "#1342A8")], background=[("selected", "#E5EEFF")])
        s.configure("TScrollbar", background="#CFDAE8", troughcolor=PALE, arrowsize=11,
                    bordercolor=PALE, darkcolor=PALE, lightcolor=PALE, arrowcolor=MUTED)
        s.map("TButton", background=[])

    def _image(self, key, source):
        if key not in self.images:
            self.images[key] = ImageTk.PhotoImage(source(), master=self.root)
        return self.images[key]

    def icon(self, name, color=BLUE, size=18):
        return self._image((name, color, size), lambda: _glyph(name, color, size))

    def tutorial_icon(self):
        return self._image("tutorial", _tutorial_icon)

    def _bg(self, fill, edge=None, radius=7):
        return self._image((fill, edge, radius), lambda: _rounded(fill, edge, radius))

    def _surface(self, name, fill, edge, radius):
        base = name + ".surface"
        self.style.element_create(base, "image", self._bg(fill, edge, radius), border=radius,
                                  width=2 * radius, height=2 * radius, sticky="nsew")
        self.style.layout(name + ".TFrame", [(base, {"sticky": "nsew", "children": [
            ("Frame.padding", {"sticky": "nsew"})]})])
        self.style.configure(name + ".TFrame", background=BG if name == "Card" else PAPER)

    def _button(self, name, fill, fg, hover, pressed, border=None, pad=(10, 7),
                font=TEXT, radio=False, tab=False, dark=False, surface=PAPER):
        s = self.style
        base = name + ".surface"
        widget = "Radiobutton" if radio else "Button"
        style = name + ".T" + widget
        inactive = "#253954" if dark else "#EDF1F7"
        disabled = "#9AACC6" if dark else "#8797AE"
        states = []
        if radio:
            states.extend([("selected", "focus", self._bg(TINT if tab else PAPER, "#80A6FF")),
                           ("selected", self._bg(TINT if tab else PAPER, None if tab else "#D8E2F0"))])
        states.extend([("disabled", self._bg(inactive)), ("pressed", self._bg(pressed, border)),
                       ("focus", self._bg(hover, "#739BFA")), ("active", self._bg(hover, border))])
        s.element_create(base, "image", self._bg(fill, border), *states, border=7, width=14, height=14,
                         padding=0, sticky="nsew")
        s.layout(style, [(base, {"sticky": "nsew", "children": [
            (widget + ".padding", {"sticky": "nsew", "children": [
                (widget + ".label", {"sticky": "nsew"})]})]})])
        background = NAVY if dark else (fill if radio else surface)
        s.configure(style, foreground=fg, background=background,
                    padding=pad, font=font, anchor="center", width=0)
        s.map(style, foreground=[("disabled", disabled), ("selected", BLUE)],
              background=[("disabled", background)])
