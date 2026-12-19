import calendar
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import ttk

from screens.login import FONT, INPUT_BORDER, MUTED, NAVY, PLACEHOLDER, PRIMARY, SEL_BG, TEXT

FMT = "%d/%m/%Y"
WEEKDAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
CELL_W, CELL_H = 40, 34
GRID_W, GRID_H = 7 * CELL_W, 6 * CELL_H
FAINT, DISABLED = "#A9B6CE", "#C9D3E4"


def parse(text):
    """'dd/mm/yyyy' -> date, hoặc None nếu trống / sai."""
    try:
        return datetime.strptime((text or "").strip(), FMT).date()
    except ValueError:
        return None


def _rr(cv, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
           x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, **kw)


class DatePicker(tk.Toplevel):
    """Cửa sổ lịch nhỏ hiện ngay dưới ô nhập. Hoạt động được cả khi đang mở trong hộp thoại (modal)."""

    def __init__(self, anchor, selected=None, on_pick=None, on_clear=None, min_date=None, max_date=None, start=None):
        super().__init__(anchor.winfo_toplevel())
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg=INPUT_BORDER)
        self.anchor, self.on_pick, self.on_clear = anchor, on_pick, on_clear
        self.selected, self.min_date, self.max_date = selected, min_date, max_date
        self.today = date.today()
        base = selected or start or self.today
        self.year, self.month, self.mode = base.year, base.month, "day"
        self.cells, self._closed, self.prev_grab = [], False, None

        body = tk.Frame(self, bg="white")
        body.pack(padx=1, pady=1)
        head = tk.Frame(body, bg="white")
        head.pack(fill="x", padx=14, pady=(10, 2))
        for text, step, side in (("›", 1, "right"), ("‹", -1, "right")):
            b = tk.Label(head, text=text, bg="white", fg=MUTED, font=(FONT, 16), cursor="hand2", width=2)
            b.pack(side=side)
            b.bind("<Button-1>", lambda _e, s=step: self._shift(s))
            b.bind("<Enter>", lambda _e, w=b: w.config(fg=PRIMARY))
            b.bind("<Leave>", lambda _e, w=b: w.config(fg=MUTED))
        self.title_lbl = tk.Label(head, bg="white", fg=NAVY, font=(FONT, 11, "bold"), cursor="hand2", anchor="w")
        self.title_lbl.pack(side="left", fill="x", expand=True)
        self.title_lbl.bind("<Button-1>", lambda _e: self._up())

        self.week = tk.Canvas(body, width=GRID_W, height=24, bg="white", highlightthickness=0)
        self.week.pack(padx=10)
        self.cv = tk.Canvas(body, width=GRID_W, height=GRID_H, bg="white", highlightthickness=0, cursor="hand2")
        self.cv.pack(padx=10)
        self.cv.bind("<Motion>", self._hover)
        self.cv.bind("<Leave>", lambda _e: self.cv.delete("hov"))
        self.cv.bind("<Button-1>", self._click)

        tk.Frame(body, bg="#E9EEF8", height=1).pack(fill="x", padx=10, pady=(4, 0))
        foot = tk.Frame(body, bg="white")
        foot.pack(fill="x", padx=14, pady=8)
        today_lbl = tk.Label(foot, text="Hôm nay", bg="white", fg=PRIMARY, font=(FONT, 10, "bold"), cursor="hand2")
        today_lbl.pack(side="left")
        today_lbl.bind("<Button-1>", lambda _e: self._go_today())
        if on_clear:
            clear_lbl = tk.Label(foot, text="Xóa ngày", bg="white", fg=MUTED, font=(FONT, 10), cursor="hand2")
            clear_lbl.pack(side="right")
            clear_lbl.bind("<Button-1>", lambda _e: self._clear())

        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(seq, self._wheel)
        self.bind("<Escape>", lambda _e: self.close())
        self.bind("<Prior>", lambda _e: self._shift(-1))
        self.bind("<Next>", lambda _e: self._shift(1))
        self.bind("<ButtonPress-1>", self._outside)
        self._draw()
        self._show()

    # ---------------------------------------------------------------- hiển thị / đóng
    def _show(self):
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        a = self.anchor
        x, y = a.winfo_rootx(), a.winfo_rooty() + a.winfo_height() + 4
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if y + h > sh - 40:                                   # không đủ chỗ bên dưới -> mở lên trên
            y = max(a.winfo_rooty() - h - 4, 0)
        x = max(0, min(x, sw - w - 8))
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        self.update()
        try:
            self.prev_grab = a.grab_current()                 # nếu đang trong hộp thoại thì trả lại grab khi đóng
        except tk.TclError:
            self.prev_grab = None
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.focus_force()

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.grab_release()
        except tk.TclError:
            pass
        prev, anchor = self.prev_grab, self.anchor
        self.destroy()
        try:
            if prev is not None and prev.winfo_exists():
                prev.grab_set()
            anchor.focus_set()
        except tk.TclError:
            pass

    def _outside(self, e):
        x0, y0 = self.winfo_rootx(), self.winfo_rooty()
        if not (x0 <= e.x_root < x0 + self.winfo_width() and y0 <= e.y_root < y0 + self.winfo_height()):
            self.close()

    # ---------------------------------------------------------------- điều hướng
    def _ok(self, d):
        return not ((self.min_date and d < self.min_date) or (self.max_date and d > self.max_date))

    def _shift(self, step):
        if self.mode == "day":
            m = self.month - 1 + step
            self.year, self.month = self.year + m // 12, m % 12 + 1
        elif self.mode == "month":
            self.year += step
        else:
            self.year += 12 * step
        self.year = max(1, min(9998, self.year))
        self._draw()

    def _wheel(self, e):
        self._shift(-1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1)

    def _up(self):
        if self.mode == "day":
            self.mode = "month"
        elif self.mode == "month":
            self.mode = "year"
        self._draw()

    def _go_today(self):
        if self._ok(self.today):
            self._pick(self.today)
        else:
            self.year, self.month, self.mode = self.today.year, self.today.month, "day"
            self._draw()

    def _pick(self, d):
        cb = self.on_pick
        self.close()
        if cb:
            cb(d)

    def _clear(self):
        cb = self.on_clear
        self.close()
        if cb:
            cb()

    # ---------------------------------------------------------------- vẽ lưới
    def _draw(self):
        self.cv.delete("all")
        self.week.delete("all")
        self.cells = []
        if self.mode == "day":
            self.title_lbl.config(text=f"Tháng {self.month}, {self.year}")
            self.week.config(height=24)
            for i, name in enumerate(WEEKDAYS):
                self.week.create_text(i * CELL_W + CELL_W / 2, 12, text=name, fill=PLACEHOLDER, font=(FONT, 9, "bold"))
            first = date(self.year, self.month, 1)
            start = first - timedelta(days=first.weekday())
            for i in range(42):
                d = start + timedelta(days=i)
                r, c = divmod(i, 7)
                self._cell(c * CELL_W, r * CELL_H, CELL_W, CELL_H, str(d.day), d, self._ok(d),
                           faint=d.month != self.month, sel=d == self.selected, today=d == self.today, shape="oval")
        elif self.mode == "month":
            self.title_lbl.config(text=str(self.year))
            self.week.config(height=4)
            w, h = GRID_W / 3, GRID_H / 4
            for m in range(1, 13):
                r, c = divmod(m - 1, 3)
                last = date(self.year, m, calendar.monthrange(self.year, m)[1])
                ok = self._ok(last) or self._ok(date(self.year, m, 1))
                sel = bool(self.selected and (self.selected.year, self.selected.month) == (self.year, m))
                self._cell(c * w, r * h, w, h, f"Tháng {m}", m, ok, sel=sel,
                           today=(self.today.year, self.today.month) == (self.year, m), shape="pill")
        else:
            base = self.year - self.year % 12
            self.title_lbl.config(text=f"{base} – {base + 11}")
            self.week.config(height=4)
            w, h = GRID_W / 3, GRID_H / 4
            for i in range(12):
                y = base + i
                r, c = divmod(i, 3)
                ok = 1 <= y <= 9999 and (self._ok(date(y, 1, 1)) or self._ok(date(y, 12, 31)))
                self._cell(c * w, r * h, w, h, str(y), y, ok, sel=bool(self.selected and self.selected.year == y),
                           today=self.today.year == y, shape="pill")

    def _cell(self, x, y, w, h, text, value, enabled, faint=False, sel=False, today=False, shape="oval"):
        cx, cy = x + w / 2, y + h / 2
        if shape == "oval":
            r = min(w, h) / 2 - 3
            box = (cx - r, cy - r, cx + r, cy + r)
            if sel:
                self.cv.create_oval(*box, fill=PRIMARY, outline=PRIMARY)
            elif today:
                self.cv.create_oval(*box, outline=PRIMARY)
        else:
            box = (x + 8, y + 9, x + w - 8, y + h - 9)
            if sel:
                _rr(self.cv, *box, 8, fill=PRIMARY, outline=PRIMARY)
            elif today:
                _rr(self.cv, *box, 8, fill="white", outline=PRIMARY)
        if sel:
            color = "white"
        elif not enabled:
            color = DISABLED
        elif faint:
            color = FAINT
        else:
            color = PRIMARY if today else TEXT
        self.cv.create_text(cx, cy, text=text, fill=color, font=(FONT, 10, "bold" if sel or today else "normal"))
        self.cells.append((x, y, x + w, y + h, value, enabled, box, shape, sel))

    def _find(self, ex, ey):
        for cell in self.cells:
            if cell[0] <= ex < cell[2] and cell[1] <= ey < cell[3]:
                return cell
        return None

    def _hover(self, e):
        self.cv.delete("hov")
        cell = self._find(e.x, e.y)
        if cell and cell[5] and not cell[8]:
            box = cell[6]
            item = (self.cv.create_oval(*box, fill=SEL_BG, outline=SEL_BG, tags="hov") if cell[7] == "oval"
                    else _rr(self.cv, *box, 8, fill=SEL_BG, outline=SEL_BG, tags="hov"))
            self.cv.tag_lower(item)

    def _click(self, e):
        cell = self._find(e.x, e.y)
        if not cell or not cell[5]:
            return
        value = cell[4]
        if self.mode == "day":
            self._pick(value)
        elif self.mode == "month":
            self.month, self.mode = value, "day"
            self._draw()
        else:
            self.year, self.mode = value, "month"
            self._draw()


# ====================================================================== gắn lịch vào ô nhập
def _calendar_icon(parent, command):
    cv = tk.Canvas(parent, width=26, height=26, bg="white", highlightthickness=0, cursor="hand2")

    def draw(color):
        cv.delete("all")
        cv.create_rectangle(5, 8, 21, 21, outline=color, width=1.5)
        cv.create_line(5, 12, 21, 12, fill=color, width=1.5)
        cv.create_line(9, 5, 9, 9, fill=color, width=2, capstyle="round")
        cv.create_line(17, 5, 17, 9, fill=color, width=2, capstyle="round")
        for gx, gy in ((9, 15), (13, 15), (17, 15), (9, 18), (13, 18)):
            cv.create_rectangle(gx, gy, gx + 1.5, gy + 1.5, fill=color, outline=color)
    draw(PLACEHOLDER)
    cv.bind("<Enter>", lambda _e: draw(PRIMARY))
    cv.bind("<Leave>", lambda _e: draw(PLACEHOLDER))
    cv.bind("<Button-1>", lambda _e: command())
    return cv


def attach_date(field, entry=None, on_change=None, min_date=None, max_date=None, start=None):
    """Gắn lịch chọn ngày vào `field` (có get()/set(), hoặc chính là tk/ttk Entry).
    on_change(): gọi sau khi chọn hoặc xóa ngày. start: ngày lịch mở ra khi ô còn trống."""
    entry = entry or getattr(field, "entry", field)
    if getattr(entry, "_date_attached", False):
        return
    entry._date_attached = True

    def put(text):
        if hasattr(field, "set") and field is not entry:
            field.set(text)
        else:
            entry.delete(0, "end")
            entry.insert(0, text)
        if on_change:
            on_change()

    def current():
        return field.get() if hasattr(field, "get") else entry.get()

    def open_picker(_e=None):
        if str(entry.cget("state")) != "normal":              # ô chỉ đọc / bị khóa thì không mở lịch
            return
        DatePicker(entry, selected=parse(current()), start=start, min_date=min_date, max_date=max_date,
                   on_pick=lambda d: put(d.strftime(FMT)), on_clear=lambda: put(""))

    icon = _calendar_icon(entry.master, open_picker)
    icon.place(in_=entry, relx=1.0, x=-4, rely=0.5, anchor="e")
    entry.bind("<Button-1>", lambda _e: entry.after(10, open_picker), add="+")


def is_date_field(key="", label="", ph=""):
    """Trường nào là ngày: nhãn/gợi ý có 'dd/mm/yyyy' hoặc khóa bắt đầu bằng 'Ngay' (NgayBatDau, NgaySinh...)."""
    return "dd/mm/yyyy" in f"{label} {ph}".lower() or str(key).startswith("Ngay")


def date_options(key, label=""):
    """Gợi ý riêng cho từng loại trường: ngày sinh mở lịch ở năm 2005 và không cho chọn ngày tương lai."""
    if "sinh" in f"{key} {label}".lower():
        return {"start": date(date.today().year - 20, 1, 1), "max_date": date.today()}
    return {}


# ====================================================================== giao diện ô chọn (combobox)
def apply_theme(root):
    """Dùng một theme ttk duy nhất và làm ô chọn (Loại phòng, Trạng thái, Tháng...) nền trắng, viền xanh nhạt
    thay cho nền xám mặc định. Danh sách thả xuống cũng cùng màu với toàn giao diện."""
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure("TCombobox", fieldbackground="white", background="#EEF4FF", foreground=TEXT,
                 bordercolor=INPUT_BORDER, lightcolor="white", darkcolor="white", arrowcolor=PRIMARY,
                 arrowsize=14, padding=(8, 4), selectbackground="white", selectforeground=TEXT)
    st.map("TCombobox",
           fieldbackground=[("disabled", "#F1F4FA"), ("readonly", "white")],
           foreground=[("disabled", MUTED)],
           bordercolor=[("focus", PRIMARY), ("active", PRIMARY)],
           background=[("active", SEL_BG), ("pressed", SEL_BG)],
           selectbackground=[("readonly", "white")], selectforeground=[("readonly", TEXT)])
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.background", "white")
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", PRIMARY)
    root.option_add("*TCombobox*Listbox.selectForeground", "white")
