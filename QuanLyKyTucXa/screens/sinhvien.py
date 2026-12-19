import csv
import re
import re
import sqlite3
import tkinter as tk
import unicodedata
from datetime import date, datetime, timedelta
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import database as db
from screens import xlsx_io
from screens.base import error, money, parse_date, pick_id
from screens.modal import form_modal
from screens.login import (BORDER, FONT, INPUT_BORDER, MUTED, NAVY, PAGE_BG, PLACEHOLDER, PRIMARY, SEL_BG, TEXT,
                           rounded_rect)

GREEN_FG, GREEN_BG = "#0E7A3B", "#E4F6EA"
LINE, HEAD_BG = "#E6ECF7", "#F3F7FD"
DANGER = "#C0392B"


def fold(text):
    """Bỏ dấu + chữ thường để tìm kiếm: 'Nguyễn Đức' -> 'nguyen duc'."""
    s = unicodedata.normalize("NFD", str(text or "").lower().replace("đ", "d"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _bg_of(widget):
    try:
        return widget.cget("bg")
    except tk.TclError:
        return PAGE_BG


# ====================================================================== thành phần giao diện dùng chung
class Card(tk.Frame):
    """Khung trắng viền mảnh. Đặt nội dung vào `card.inner`. Có thể ép chiều cao bằng card.config(height=...)."""

    def __init__(self, master):
        super().__init__(master, bg=BORDER)
        self.pack_propagate(False)
        self.inner = tk.Frame(self, bg="white")
        self.inner.pack(fill="both", expand=True, padx=1, pady=1)


class Chip(tk.Canvas):
    """Nút lọc dạng viên thuốc. chip.set(văn bản, đang chọn)."""
    H = 40

    def __init__(self, master, command):
        super().__init__(master, height=self.H, width=80, bg=_bg_of(master), highlightthickness=0, cursor="hand2")
        self.command, self.text, self.active = command, "", False
        self.font = tkfont.Font(family=FONT, size=10, weight="bold")
        self.bind("<Button-1>", lambda _e: self.command())

    def set(self, text, active=False):
        self.text, self.active = text, bool(active)
        self.config(width=self.font.measure(text) + 36)
        self._draw()

    def _draw(self):
        self.delete("all")
        w = int(self.cget("width"))
        on = self.active
        rounded_rect(self, 1, 1, w - 1, self.H - 1, 19, fill=SEL_BG if on else "white",
                     outline=PRIMARY if on else BORDER)
        self.create_text(w / 2, self.H / 2, text=self.text, font=self.font, fill=NAVY if on else "#33466A")


def draw_icon(cv, name, cx, cy, color):
    kw = dict(fill=color, width=2, capstyle="round", joinstyle="round")
    if name == "plus":
        cv.create_line(cx - 7, cy, cx + 7, cy, **kw)
        cv.create_line(cx, cy - 7, cx, cy + 7, **kw)
    elif name == "edit":
        cv.create_line(cx - 6, cy + 6, cx + 5, cy - 5, **dict(kw, width=3))
        cv.create_line(cx - 8, cy + 8, cx - 3, cy + 8, **kw)
    elif name == "trash":
        cv.create_line(cx - 8, cy - 4, cx + 8, cy - 4, **kw)
        cv.create_line(cx - 3, cy - 7, cx + 3, cy - 7, **kw)
        cv.create_line(cx - 5, cy - 2, cx - 4, cy + 8, cx + 4, cy + 8, cx + 5, cy - 2, **kw)
    elif name == "list":
        for dy in (-5, 0, 5):
            cv.create_line(cx - 7, cy + dy, cx + 7, cy + dy, **kw)
    elif name == "search":
        cv.create_oval(cx - 7, cy - 7, cx + 3, cy + 3, outline=color, width=2)
        cv.create_line(cx + 2, cy + 2, cx + 8, cy + 8, **kw)
    elif name == "eye":                                 # con mắt (xem)
        cv.create_oval(cx - 9, cy - 5, cx + 9, cy + 5, outline=color, width=2)
        cv.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=color, outline=color)
    elif name == "refresh":
        cv.create_arc(cx - 7, cy - 7, cx + 7, cy + 7, start=40, extent=270, style="arc", outline=color, width=2)
        cv.create_line(cx + 5, cy - 7, cx + 6, cy - 2, cx + 1, cy - 3, **kw)
    elif name in ("sheet", "pdf"):                     # tờ giấy + (lưới | chữ)
        cv.create_rectangle(cx - 6, cy - 8, cx + 6, cy + 8, outline=color, width=2)
        if name == "sheet":
            cv.create_line(cx - 6, cy, cx + 6, cy, fill=color, width=2)
            cv.create_line(cx, cy - 8, cx, cy + 8, fill=color, width=2)
        else:
            cv.create_line(cx - 3, cy - 2, cx + 3, cy - 2, fill=color, width=2)
            cv.create_line(cx - 3, cy + 3, cx + 3, cy + 3, fill=color, width=2)
    elif name == "print":
        cv.create_rectangle(cx - 8, cy - 2, cx + 8, cy + 6, outline=color, width=2)
        cv.create_rectangle(cx - 4, cy - 8, cx + 4, cy - 2, outline=color, width=2)
        cv.create_rectangle(cx - 4, cy + 3, cx + 4, cy + 8, outline=color, width=2)
    elif name == "chart":
        cv.create_line(cx - 7, cy + 8, cx - 7, cy + 1, **kw)
        cv.create_line(cx, cy + 8, cx, cy - 5, **kw)
        cv.create_line(cx + 7, cy + 8, cx + 7, cy - 1, **kw)
    elif name == "bell":
        cv.create_arc(cx - 7, cy - 8, cx + 7, cy + 6, start=0, extent=180, style="arc", outline=color, width=2)
        cv.create_line(cx - 7, cy - 1, cx - 7, cy + 5, cx + 7, cy + 5, cx + 7, cy - 1, **kw)
        cv.create_line(cx - 2, cy + 8, cx + 2, cy + 8, **kw)
    elif name in ("down", "up"):                       # mũi tên + khay
        d = 1 if name == "down" else -1
        cv.create_line(cx, cy - 7 * d, cx, cy + 3 * d, **kw)
        cv.create_line(cx - 4, cy - 1 * d, cx, cy + 3 * d, cx + 4, cy - 1 * d, **kw)
        cv.create_line(cx - 7, cy + 8 * d, cx + 7, cy + 8 * d, **kw)


class IconButton(tk.Canvas):
    """Nút có biểu tượng vẽ sẵn. style: primary | outline | danger. set_enabled(False) để làm mờ."""
    H = 44
    # bg, bg khi rê chuột, chữ, viền, chữ khi vô hiệu
    STYLES = {"primary": (PRIMARY, NAVY, "white", PRIMARY, "#9DB8E8"),
              "outline": ("white", "#EEF4FF", NAVY, INPUT_BORDER, "#9AA8C0"),
              "danger": ("white", "#FDECEC", DANGER, "#F0CFCB", "#E4A9A3")}

    def __init__(self, master, text, icon, command, style="outline", enabled=True):
        self.font = tkfont.Font(family=FONT, size=10, weight="bold")
        super().__init__(master, height=self.H, width=self.font.measure(text) + 62, bg=_bg_of(master),
                         highlightthickness=0)
        self.text, self.icon, self.command, self.style = text, icon, command, style
        self.enabled, self.hover = enabled, False
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", self._click)
        self._draw()

    def set_enabled(self, flag):
        self.enabled = bool(flag)
        self._draw()

    def _set_hover(self, flag):
        self.hover = flag
        self._draw()

    def _click(self, _e=None):
        if self.enabled:
            self.command()

    def _draw(self):
        bg, hover, fg, border, dis = self.STYLES[self.style]
        self.delete("all")
        self.config(cursor="hand2" if self.enabled else "arrow")
        w = int(self.cget("width"))
        if not self.enabled:
            fill, line, color = ("#EEF2F9" if self.style == "primary" else "white"), BORDER, dis
            if self.style == "primary":
                fill, line = "#BFD3F5", "#BFD3F5"
                color = "white"
        else:
            fill, line, color = (hover if self.hover else bg), border, fg
        rounded_rect(self, 1, 1, w - 1, self.H - 1, 10, fill=fill, outline=line)
        draw_icon(self, self.icon, 28, self.H / 2, color)
        self.create_text(46, self.H / 2, text=self.text, anchor="w", font=self.font, fill=color)


class SearchBox(tk.Frame):
    """Ô tìm kiếm dùng chung cho mọi trang: kính lúp, chữ gợi ý, nút xóa (×), Esc để xóa, Ctrl+F để nhảy vào ô.

    Gắn với tk.StringVar `var` (ghi đè var.set() vẫn hiển thị đúng). on_submit: hàm chạy khi nhấn Enter.
    """
    WIDTH, HEIGHT = 340, 46

    def __init__(self, master, var, placeholder, width=WIDTH, on_submit=None):
        super().__init__(master, bg=INPUT_BORDER, width=width, height=self.HEIGHT)
        self.pack_propagate(False)
        inner = tk.Frame(self, bg="white")
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        icon = tk.Canvas(inner, width=40, height=44, bg="white", highlightthickness=0)
        icon.create_oval(14, 14, 25, 25, outline=PLACEHOLDER, width=2)
        icon.create_line(24, 24, 30, 30, fill=PLACEHOLDER, width=2, capstyle="round")
        icon.pack(side="left")
        self.var = var
        self.clear_btn = tk.Label(inner, text="×", bg="white", fg=MUTED, font=(FONT, 14), cursor="hand2", width=2)
        self.clear_btn.pack(side="right", padx=(0, 4))
        self.clear_btn.bind("<Button-1>", lambda _e: self.clear())
        self.entry = tk.Entry(inner, textvariable=var, width=1, bd=0, relief="flat", font=(FONT, 11), bg="white",
                              fg=TEXT, insertbackground=TEXT, highlightthickness=0)
        self.entry.pack(side="left", fill="both", expand=True, pady=10)
        self.hint = tk.Label(inner, text=placeholder, bg="white", fg=PLACEHOLDER, font=(FONT, 10), anchor="w")
        self.hint.bind("<Button-1>", lambda _e: self.entry.focus_set())
        self.entry.bind("<Escape>", lambda _e: (self.clear(), "break")[1] if var.get() else None)
        self.entry.bind("<FocusIn>", lambda _e: self.config(bg=PRIMARY))
        self.entry.bind("<FocusOut>", lambda _e: self.config(bg=INPUT_BORDER))
        if on_submit:
            self.entry.bind("<Return>", lambda _e: (on_submit(), "break")[1])
        top = self.winfo_toplevel()
        for key in ("<Control-f>", "<Control-F>"):
            top.bind(key, self._focus)
        var.trace_add("write", lambda *_: self._sync())
        self._sync()

    def clear(self):
        self.var.set("")
        self.entry.focus_set()

    def _focus(self, _e=None):
        if self.winfo_exists():
            self.entry.focus_set()
            self.entry.select_range(0, "end")

    def _sync(self):
        try:
            if self.var.get():
                self.hint.place_forget()
                self.clear_btn.config(text="×", cursor="hand2")
            else:
                self.hint.place(in_=self.entry, x=0, rely=0.5, relwidth=1, anchor="w")
                self.clear_btn.config(text="", cursor="arrow")
        except tk.TclError:                              # widget đã bị hủy khi chuyển trang
            pass


def match(keyword, haystack):
    """True nếu MỌI từ của `keyword` đều có trong `haystack` (chuỗi đã fold). Không phân biệt hoa/thường, dấu."""
    return all(word in haystack for word in fold(keyword).split())


def page_header(master, title, subtitle, var, placeholder, padx=40, on_submit=None):
    """Đầu trang chuẩn: tiêu đề + mô tả bên trái, ô tìm kiếm bên phải (cùng vị trí, kích thước ở mọi trang)."""
    head = tk.Frame(master, bg=PAGE_BG)
    head.pack(fill="x", padx=padx, pady=(30, 0))
    search = SearchBox(head, var, placeholder, on_submit=on_submit)
    search.pack(side="right", anchor="n", padx=(16, 0))   # pack trước để không bị tiêu đề đẩy mất
    head.search = search
    box = tk.Frame(head, bg=PAGE_BG)
    box.pack(side="left", fill="x", expand=True)
    tk.Label(box, text=title, bg=PAGE_BG, fg=NAVY, font=(FONT, 20, "bold"), anchor="w").pack(fill="x")
    sub = tk.Label(box, text=subtitle, bg=PAGE_BG, fg=MUTED, font=(FONT, 10), anchor="w", justify="left")
    sub.pack(fill="x")
    box.bind("<Configure>", lambda e: sub.config(wraplength=max(e.width - 4, 100)))
    return head


class DataTable(tk.Frame):
    """Bảng vẽ bằng Canvas: cột radio chọn dòng, tiêu đề cố định, cuộn dọc, bấm đôi để mở.

    columns: [(khóa, tiêu đề, rộng tối thiểu, tỉ lệ giãn)]; key: tên cột khóa chính (vd. "MaPhong").
    Lớp con có thể ghi đè _draw_cell(key, row, x, cy, maxw, tag) -> True nếu tự vẽ ô đó.
    """
    HEAD_H, ROW_H, RADIO_W = 46, 47, 52
    bold_keys = ()
    navy_keys = ()
    NO_SORT = ("Thao", "ThaoTac", "Anh", "STT")      # cột nút bấm / ảnh / số thứ tự: không sắp xếp
    SORT_ALIAS = {}                                  # cột hiển thị -> trường dữ liệu dùng để sắp xếp

    def __init__(self, master, on_select, on_open, columns, key):
        super().__init__(master, bg="white")
        self.on_select, self.on_open, self.columns, self.key = on_select, on_open, columns, key
        self.rows, self.selected = [], None
        self.sort_key, self.sort_asc, self.on_sort, self._raw = None, True, None, []
        self.f_norm = tkfont.Font(family=FONT, size=10)
        self.f_bold = tkfont.Font(family=FONT, size=10, weight="bold")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.head = tk.Canvas(self, height=self.HEAD_H, bg=HEAD_BG, highlightthickness=0)
        self.head.grid(row=0, column=0, sticky="ew")
        self.head.config(cursor="hand2")
        self.head.bind("<Button-1>", self._head_sort)
        self.body = tk.Canvas(self, bg="white", highlightthickness=0, yscrollincrement=24, cursor="hand2")
        self.body.grid(row=1, column=0, sticky="nsew")
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.body.yview)
        self.body.configure(yscrollcommand=self._on_scroll)
        self.body.bind("<Configure>", lambda _e: self._draw())
        self.body.bind("<Button-1>", self._click)
        self.body.bind("<Double-1>", self._double)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.body.bind(ev, self._wheel)

    # ---- dữ liệu
    def load(self, rows):
        old_ids = [r[self.key] for r in self.rows]
        self._raw = list(rows)                   # thứ tự gốc, để bỏ sắp xếp thì trả về như cũ
        self.rows = self.sorted_rows(rows)
        if old_ids != [r[self.key] for r in self.rows]:
            self.body.yview_moveto(0)
        if self.selected is not None and all(r[self.key] != self.selected for r in self.rows):
            self.selected = None
            self.on_select(None)
        self._draw()

    # ---- sắp xếp (bấm tiêu đề: tăng dần -> giảm dần -> về thứ tự ban đầu)
    @staticmethod
    def sort_value(v):
        """Ngày dd/mm/yyyy -> theo thời gian, số / tiền ('600.000', '31%') -> theo giá trị, còn lại -> theo chữ không dấu."""
        if v is None or v == "":
            return None
        if isinstance(v, (int, float)):
            return (1, float(v))
        s = str(v).strip()
        m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", s)
        if m:
            return (0, int(m[3]) * 10000 + int(m[2]) * 100 + int(m[1]))
        try:
            return (1, float(s.replace(".", "").replace(",", ".").replace("đ", "").replace("%", "").strip()))
        except ValueError:
            return (2, fold(s))

    def sorted_rows(self, rows):
        """Trả về danh sách đã sắp theo cột đang chọn (giữ nguyên thứ tự nếu chưa chọn). Dùng TRƯỚC khi chia trang."""
        rows = list(rows)
        if not self.sort_key:
            return rows
        field = self.SORT_ALIAS.get(self.sort_key, self.sort_key)
        keyed = [(self.sort_value(r.get(field)), r) for r in rows]
        full = sorted((kr for kr in keyed if kr[0] is not None), key=lambda kr: kr[0], reverse=not self.sort_asc)
        return [r for _k, r in full] + [r for k, r in keyed if k is None]    # ô trống luôn xếp cuối

    def _head_sort(self, e):
        for (key, x, cw), col in zip(self._layout(max(self.body.winfo_width(), 1)), self.columns):
            if x <= e.x < x + cw and key not in self.NO_SORT:
                if self.sort_key != key:
                    self.sort_key, self.sort_asc = key, True
                elif self.sort_asc:
                    self.sort_asc = False
                else:
                    self.sort_key, self.sort_asc = None, True
                if self.on_sort:
                    self.on_sort()                   # trang có chia trang tự tải lại để sắp trên toàn bộ danh sách
                else:
                    self.load(self._raw)
                return "break"

    def _sort_mark(self, key, x, cy):
        """Mũi tên nhỏ cạnh tiêu đề cột đang sắp xếp (▲ tăng dần, ▼ giảm dần)."""
        if key != self.sort_key:
            return
        pts = [x, cy + 3, x + 8, cy + 3, x + 4, cy - 4] if self.sort_asc else [x, cy - 3, x + 8, cy - 3, x + 4, cy + 4]
        self.head.create_polygon(pts, fill=PRIMARY, outline=PRIMARY)

    def select(self, ident, scroll=False):
        old, self.selected = self.selected, ident
        self._draw()
        if scroll and ident is not None:
            idx = next((i for i, r in enumerate(self.rows) if r[self.key] == ident), None)
            total = max(len(self.rows) * self.ROW_H, 1)
            if idx is not None and total > self.body.winfo_height() > 1:
                top, h = self.body.canvasy(0), self.body.winfo_height()
                y1 = idx * self.ROW_H
                if y1 < top or y1 + self.ROW_H > top + h:
                    self.body.yview_moveto(max(0.0, min(y1 - self.ROW_H, total - h) / total))
        if old != ident:
            self.on_select(ident)

    # ---- vẽ
    def _layout(self, width):
        avail = max(width - self.RADIO_W, 1)
        mins = sum(c[2] for c in self.columns)
        extra = max(0, avail - mins)
        wsum = sum(c[3] for c in self.columns) or 1
        out, x = [], self.RADIO_W
        for key, _head, mn, wt in self.columns:
            w = mn + extra * wt / wsum
            out.append((key, x, w))
            x += w
        return out

    def _fit(self, text, maxw, font):
        text = "" if text is None else str(text)
        if font.measure(text) <= maxw:
            return text
        while text and font.measure(text + "…") > maxw:
            text = text[:-1]
        return text + "…" if text else ""

    def _badge(self, text, fg, fill, tx, cy, maxw, tag):
        text = self._fit(text, max(maxw - 24, 10), self.f_bold)
        bw = min(maxw, self.f_bold.measure(text) + 24)
        rounded_rect(self.body, tx, cy - 11, tx + bw, cy + 11, 11, fill=fill, outline=fill, tags=tag)
        self.body.create_text(tx + bw / 2, cy, text=text, font=self.f_bold, fill=fg, tags=tag)

    def _draw_cell(self, key, r, tx, cy, maxw, tag):
        return False

    def _draw(self):
        b, h = self.body, self.head
        b.delete("all")
        h.delete("all")
        w = max(b.winfo_width(), 1)
        cols = self._layout(w)
        for (key, x, cw), col in zip(cols, self.columns):
            h.create_text(x + 12, self.HEAD_H / 2, text=col[1], anchor="w", font=self.f_bold,
                          fill=PRIMARY if key == self.sort_key else "#3B4A6B")
            self._sort_mark(key, x + 12 + self.f_bold.measure(col[1]) + 6, self.HEAD_H / 2)
        h.create_line(0, self.HEAD_H - 1, w + 2000, self.HEAD_H - 1, fill=LINE)
        if not self.rows:
            b.create_text(w / 2, 60, text="Không có dữ liệu phù hợp.", fill=MUTED, font=self.f_norm)
            b.configure(scrollregion=(0, 0, w, 1))
            return
        for i, r in enumerate(self.rows):
            y, cy, tag = i * self.ROW_H, i * self.ROW_H + self.ROW_H / 2, f"row{i}"
            sel = r[self.key] == self.selected
            if sel:
                b.create_rectangle(0, y, w, y + self.ROW_H, fill=SEL_BG, outline=SEL_BG, tags=tag)
            b.create_oval(18, cy - 8, 34, cy + 8, outline=PRIMARY if sel else "#8A97B0", width=2, tags=tag)
            if sel:
                b.create_oval(22, cy - 4, 30, cy + 4, fill=PRIMARY, outline=PRIMARY, tags=tag)
            for key, x, cw in cols:
                tx, maxw = x + 12, max(cw - 24, 10)
                if self._draw_cell(key, r, tx, cy, maxw, tag):
                    continue
                bold = key in self.bold_keys
                font = self.f_bold if bold else self.f_norm
                b.create_text(tx, cy, text=self._fit(r.get(key), maxw, font), anchor="w", font=font, tags=tag,
                              fill=NAVY if key in self.navy_keys else TEXT)
            b.create_line(0, y + self.ROW_H - 1, w, y + self.ROW_H - 1, fill=LINE, tags=tag)
        b.configure(scrollregion=(0, 0, w, len(self.rows) * self.ROW_H))

    # ---- chuột
    def _row_at(self, e):
        i = int(self.body.canvasy(e.y) // self.ROW_H)
        return self.rows[i][self.key] if 0 <= i < len(self.rows) else None

    def _click(self, e):
        ident = self._row_at(e)
        if ident is not None:
            self.select(ident)

    def _double(self, e):
        ident = self._row_at(e)
        if ident is not None:
            self.select(ident)
            self.on_open()

    def _wheel(self, e):
        step = -1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1
        self.body.yview_scroll(step * 2, "units")

    def _on_scroll(self, first, last):
        self.sb.set(first, last)
        if float(first) > 0 or float(last) < 1:
            self.sb.grid(row=1, column=1, sticky="ns")
        else:
            self.sb.grid_remove()


# ====================================================================== dữ liệu sinh viên
FILTERS = ["Tất cả", "Đang ở KTX", "Chưa xếp phòng", "Vi phạm"]
STUDENT_COLS = [("MaSV", "Mã SV", 84, 0.7), ("HoTen", "Họ và tên", 160, 1.5), ("NgaySinh", "Ngày sinh", 104, 0.9),
                ("GioiTinh", "Giới tính", 84, 0.7), ("Lop", "Lớp", 110, 1.0), ("SDT", "SĐT", 112, 1.0),
                ("QueQuan", "Quê quán", 112, 1.1), ("Phong", "Phòng đang ở", 124, 1.0),
                ("ViPham", "Vi phạm", 96, 0.8)]
# các cột dữ liệu của một sinh viên (không gồm MaSV) - dùng chung cho form, INSERT/UPDATE và nhập Excel
SV_COLS = ("HoTen", "NgaySinh", "GioiTinh", "Lop", "SDT", "QueQuan", "CCCD", "Email")
SQL_INSERT = f"INSERT INTO SinhVien(MaSV,{','.join(SV_COLS)}) VALUES(?{',?' * len(SV_COLS)})"
SQL_INSERT_AUTO = f"INSERT INTO SinhVien({','.join(SV_COLS)}) VALUES(?{',?' * (len(SV_COLS) - 1)})"
SQL_UPDATE = f"UPDATE SinhVien SET {','.join(c + '=?' for c in SV_COLS)} WHERE MaSV=?"


PROVINCES = [
    "An Giang", "Bà Rịa - Vũng Tàu", "Bạc Liêu", "Bắc Giang", "Bắc Kạn", "Bắc Ninh", "Bến Tre", "Bình Dương",
    "Bình Định", "Bình Phước", "Bình Thuận", "Cà Mau", "Cần Thơ", "Cao Bằng", "Đà Nẵng", "Đắk Lắk", "Đắk Nông",
    "Điện Biên", "Đồng Nai", "Đồng Tháp", "Gia Lai", "Hà Giang", "Hà Nam", "Hà Nội", "Hà Tĩnh", "Hải Dương",
    "Hải Phòng", "Hậu Giang", "Hòa Bình", "Hưng Yên", "Khánh Hòa", "Kiên Giang", "Kon Tum", "Lai Châu",
    "Lâm Đồng", "Lạng Sơn", "Lào Cai", "Long An", "Nam Định", "Nghệ An", "Ninh Bình", "Ninh Thuận", "Phú Thọ",
    "Phú Yên", "Quảng Bình", "Quảng Nam", "Quảng Ngãi", "Quảng Ninh", "Quảng Trị", "Sóc Trăng", "Sơn La",
    "Tây Ninh", "Thái Bình", "Thái Nguyên", "Thanh Hóa", "Thừa Thiên Huế", "Tiền Giang", "TP. Hồ Chí Minh",
    "Trà Vinh", "Tuyên Quang", "Vĩnh Long", "Vĩnh Phúc", "Yên Bái"]
NO_ROOM = "Chưa xếp phòng"


def room_options(current=None):
    """Danh sách chọn phòng: 'Chưa xếp phòng' + các phòng còn chỗ (+ phòng sinh viên đang ở nếu đang sửa)."""
    opts = [NO_ROOM]
    for p in db.danh_sach_phong():
        if p["TinhTrang"] in ("Trống", "Còn chỗ") or p["MaPhong"] == current:
            opts.append(f"{p['MaPhong']} - {p['TenPhong']} (còn {max(p['SoGiuong'] - p['DangO'], 0)} chỗ)")
    return opts


def current_room(ma_sv):
    """Mã phòng sinh viên đang ở (hợp đồng 'Đang thuê'), None nếu chưa xếp phòng."""
    r = db.query("SELECT MaPhong FROM HopDong WHERE MaSV=? AND TrangThai='Đang thuê' LIMIT 1", (ma_sv,), one=True)
    return r["MaPhong"] if r else None


def assign_room(ma_sv, new_room):
    """Xếp sinh viên vào phòng new_room (None = trả phòng) bằng cách tạo / kết thúc hợp đồng - giống trang Hợp đồng.
    Hợp đồng mới bắt đầu hôm nay; hết hạn theo hợp đồng cũ (nếu còn hiệu lực) hoặc sau 12 tháng."""
    today = date.today()
    fmt = "%d/%m/%Y"
    conn = db.get_conn()
    try:
        with conn:
            cur = conn.execute("SELECT MaHD,MaPhong,NgayKetThuc FROM HopDong WHERE MaSV=? AND TrangThai='Đang thuê' "
                               "LIMIT 1", (ma_sv,)).fetchone()
            if cur and cur["MaPhong"] == new_room:
                return
            end = None
            if cur:
                conn.execute("UPDATE HopDong SET TrangThai='Đã kết thúc', NgayKetThuc=? WHERE MaHD=?",
                             (today.strftime(fmt), cur["MaHD"]))
                try:
                    old_end = datetime.strptime(cur["NgayKetThuc"], fmt).date()
                    end = old_end if old_end > today else None
                except (TypeError, ValueError):
                    end = None
            if new_room is not None:
                if end is None:
                    try:
                        end = today.replace(year=today.year + 1)
                    except ValueError:                       # 29/02
                        end = today.replace(year=today.year + 1, day=28)
                conn.execute("INSERT INTO HopDong(MaSV,MaPhong,NgayBatDau,NgayKetThuc) VALUES(?,?,?,?)",
                             (ma_sv, new_room, today.strftime(fmt), end.strftime(fmt)))
    finally:
        conn.close()


def student_fields(editing=False, rooms=None):
    """Các ô của hộp thoại Thêm / Cập nhật sinh viên (thứ tự và bố cục theo mẫu thiết kế).
    Khi sửa, Mã SV chỉ đọc vì nó là khóa chính, hợp đồng và yêu cầu đang tham chiếu tới.
    Chỉ Họ tên và Mã SV là bắt buộc; các ô còn lại để trống được, nhập thiếu số cũng được."""
    return [{"key": "HoTen", "label": "Họ và tên", "ph": "Nguyễn Văn A", "required": True},
            {"key": "MaSV", "label": "Mã sinh viên", "ph": "Nhập mã sinh viên", "required": True,
             "readonly": editing},
            {"key": "NgaySinh", "label": "Ngày sinh (dd/mm/yyyy)", "ph": "12/05/2005"},
            {"key": "GioiTinh", "label": "Giới tính", "kind": "combo", "opts": ["Nam", "Nữ"]},
            {"key": "CCCD", "label": "CCCD", "ph": "Số căn cước (có thể bỏ trống)"},
            {"key": "SDT", "label": "Số điện thoại", "ph": "09xxxxxxxx"},
            {"key": "Lop", "label": "Lớp", "ph": "DHKTPM17A"},
            {"key": "Email", "label": "Email", "ph": "ten@example.com"},
            {"key": "QueQuan", "label": "Quê quán (chọn tỉnh hoặc tự gõ)", "kind": "combo", "opts": PROVINCES,
             "editable": True},
            {"key": "PhongChon", "label": "Phòng", "kind": "combo", "opts": rooms or [NO_ROOM]}]



EXPORT_HEADERS = ["Mã SV", "Họ và tên", "Ngày sinh", "Giới tính", "Lớp", "SĐT", "Quê quán", "CCCD", "Email",
                  "Phòng đang ở"]
EXPORT_KEYS = ["MaSV", "HoTen", "NgaySinh", "GioiTinh", "Lop", "SDT", "QueQuan", "CCCD", "Email", "Phong"]
# tên cột (đã bỏ dấu) chấp nhận khi nhập file
ALIASES = {"MaSV": {"ma sv", "masv", "mssv", "ma sinh vien"},
           "HoTen": {"ho va ten", "ho ten", "hoten", "ten", "ten sinh vien"},
           "NgaySinh": {"ngay sinh", "ngaysinh"},
           "GioiTinh": {"gioi tinh", "gioitinh"},
           "Lop": {"lop"},
           "SDT": {"sdt", "so dien thoai", "dien thoai"},
           "QueQuan": {"que quan", "quequan", "dia chi"},
           "CCCD": {"cccd", "so cccd", "can cuoc cong dan", "can cuoc"},
           "Email": {"email", "e-mail", "mail", "thu dien tu"}}
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+")


def ensure_vipham():
    """Tạo bảng ViPham nếu file kytucxa.db cũ chưa có (an toàn khi chưa chép đè database.py mới)."""
    db.execute("""CREATE TABLE IF NOT EXISTS ViPham(
        MaVP INTEGER PRIMARY KEY AUTOINCREMENT, MaSV INTEGER NOT NULL REFERENCES SinhVien(MaSV),
        NgayVP TEXT NOT NULL, NoiDung TEXT NOT NULL,
        MucDo TEXT NOT NULL DEFAULT 'Nhẹ', TrangThai TEXT NOT NULL DEFAULT 'Chờ xử lý')""")


def ensure_columns():
    """Tự thêm cột CCCD, Email vào bảng SinhVien nếu file kytucxa.db cũ chưa có
    (để trang vẫn chạy được kể cả khi chưa chép đè database.py mới)."""
    ensure_vipham()
    have = {r["name"] for r in db.query("PRAGMA table_info(SinhVien)")}
    for col in ("CCCD", "Email"):
        if col not in have:
            db.execute(f"ALTER TABLE SinhVien ADD COLUMN {col} TEXT")


def load_students():
    """Danh sách sinh viên + phòng đang ở (Phong, '' nếu chưa xếp) + cờ DangO."""
    ensure_columns()
    out = []
    for r in db.query("""
            SELECT s.MaSV, s.HoTen, s.NgaySinh, s.GioiTinh, s.Lop, s.SDT, s.QueQuan, s.CCCD, s.Email,
                   (SELECT GROUP_CONCAT(p.TenPhong, ', ') FROM HopDong h JOIN Phong p ON p.MaPhong=h.MaPhong
                    WHERE h.MaSV=s.MaSV AND h.TrangThai='Đang thuê') AS Phong,
                   (SELECT COUNT(*) FROM ViPham v WHERE v.MaSV=s.MaSV) AS VP,
                   (SELECT COUNT(*) FROM ViPham v WHERE v.MaSV=s.MaSV AND v.TrangThai='Chờ xử lý') AS VPCho
            FROM SinhVien s ORDER BY s.MaSV"""):
        d = {k: ("" if v is None else v) for k, v in dict(r).items()}
        d["DangO"] = bool(d["Phong"])
        d["_hay"] = fold(f"{d['MaSV']} {d['HoTen']} {d['Lop']} {d['SDT']} {d.get('CCCD') or ''} {d.get('Email') or ''}")
        out.append(d)
    return out


def normalize_date(s):
    """Chấp nhận dd/mm/yyyy, yyyy-mm-dd, số serial của Excel. Trả về 'dd/mm/yyyy' hoặc None nếu sai."""
    s = (s or "").strip()
    if not s:
        return ""
    try:
        if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", s):
            d = parse_date(s)
        elif re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}([ T].*)?", s):
            d = datetime.strptime(re.split(r"[ T]", s)[0], "%Y-%m-%d")
        elif re.fullmatch(r"\d+(\.\d+)?", s) and 1 <= float(s) < 80000:
            d = datetime(1899, 12, 30) + timedelta(days=int(float(s)))
        else:
            return None
    except ValueError:
        return None
    if d.year < 1900 or d.date() > date.today():
        return None
    return d.strftime("%d/%m/%Y")


def check_student(d):
    """Chuẩn hóa + kiểm tra dữ liệu một sinh viên.
    Trả về (dữ liệu sạch, khóa ô bị lỗi, thông báo lỗi); không lỗi thì khóa và thông báo đều là None."""
    c = {k: re.sub(r"\s+", " ", str(d.get(k) or "")).strip() for k in SV_COLS}
    if not c["HoTen"]:
        return c, "HoTen", "Họ và tên không được để trống."
    nd = normalize_date(c["NgaySinh"])
    if nd is None:
        return c, "NgaySinh", "Ngày sinh không hợp lệ (định dạng dd/mm/yyyy, không ở tương lai)."
    c["NgaySinh"] = nd
    g = fold(c["GioiTinh"])
    if g in ("nam", "male", "m"):
        c["GioiTinh"] = "Nam"
    elif g in ("nu", "female", "f"):
        c["GioiTinh"] = "Nữ"
    elif g:
        return c, "GioiTinh", "Giới tính chỉ nhận 'Nam' hoặc 'Nữ'."
    # CCCD / SĐT: không bắt buộc đủ số, chỉ cần toàn chữ số (tối đa 12 / 11 số)
    cccd = re.sub(r"[ .\-]", "", c["CCCD"])
    if cccd and not re.fullmatch(r"\d{1,12}", cccd):
        return c, "CCCD", "CCCD chỉ gồm chữ số (tối đa 12 số)."
    c["CCCD"] = cccd
    phone = re.sub(r"[ .\-()]", "", c["SDT"])
    if phone and not re.fullmatch(r"\d{1,11}", phone):
        return c, "SDT", "Số điện thoại chỉ gồm chữ số (tối đa 11 số)."
    c["SDT"] = phone
    if c["Email"] and not EMAIL_RE.fullmatch(c["Email"]):
        return c, "Email", "Email cần có dạng ten@tenmien (có dấu @)."
    return c, None, None


def clean_student(d):
    """Như check_student nhưng trả về (dữ liệu sạch, thông báo lỗi hoặc None) - dùng cho nhập Excel."""
    c, _key, err = check_student(d)
    return c, err


# ====================================================================== bảng + màn hình
class StudentTable(DataTable):
    bold_keys, navy_keys = ("MaSV", "HoTen"), ("HoTen",)
    SORT_ALIAS = {"ViPham": "VP"}

    def __init__(self, master, on_select, on_open):
        super().__init__(master, on_select, on_open, STUDENT_COLS, "MaSV")

    def _draw_cell(self, key, r, tx, cy, maxw, tag):
        if key == "ViPham":                              # huy hiệu cam: còn vi phạm chờ xử lý; xám: đã xử lý hết
            if r["VP"]:
                fg, fill = ("#8A5A00", "#FFF0D0") if r["VPCho"] else ("#5A6785", "#EEF2F9")
                self._badge(f"{r['VP']} lần", fg, fill, tx, cy, maxw, tag)
            else:
                self.body.create_text(tx, cy, text="—", anchor="w", font=self.f_norm, fill=MUTED, tags=tag)
            return True
        if key == "Phong":
            if r["Phong"]:
                self._badge(r["Phong"], GREEN_FG, GREEN_BG, tx, cy, maxw, tag)
            else:
                self.body.create_text(tx, cy, text="—", anchor="w", font=self.f_norm, fill=MUTED, tags=tag)
            return True
        return False


# ====================================================================== xem thông tin đầy đủ + hồ sơ vi phạm
MUC_DO = {"Nhẹ": ("#B45309", "#FFF0D0"), "Nặng": ("#B42318", "#FDE8E8")}
VP_STATUS = {"Chờ xử lý": ("#8A5A00", "#FFF0D0"), "Đã xử lý": (GREEN_FG, GREEN_BG)}


def load_violations(ma_sv):
    """Lịch sử vi phạm của một sinh viên, mới nhất trước."""
    ensure_vipham()
    rows = [dict(r) for r in db.query("SELECT * FROM ViPham WHERE MaSV=?", (ma_sv,))]

    def when(r):
        try:
            return parse_date(r["NgayVP"])
        except (TypeError, ValueError):
            return datetime.min
    return sorted(rows, key=lambda r: (when(r), r["MaVP"]), reverse=True)


def current_contract(ma_sv):
    """Hợp đồng đang thuê (kèm phòng, loại phòng, giá) hoặc None."""
    return db.query("""SELECT p.TenPhong, p.ToaNha, p.Tang, l.TenLoai, l.GiaThue, h.NgayBatDau, h.NgayKetThuc
                       FROM HopDong h JOIN Phong p ON p.MaPhong=h.MaPhong JOIN LoaiPhong l ON l.MaLoai=p.MaLoai
                       WHERE h.MaSV=? AND h.TrangThai='Đang thuê' LIMIT 1""", (ma_sv,), one=True)


def _box(parent):
    """Khung trắng viền mảnh tự co theo nội dung (Card cố định chiều cao nên không dùng ở đây)."""
    outer = tk.Frame(parent, bg=BORDER)
    inner = tk.Frame(outer, bg="white")
    inner.pack(fill="both", expand=True, padx=1, pady=1)
    return outer, inner


def _pill(parent, text, fg, bg):
    return tk.Label(parent, text=text, fg=fg, bg=bg, font=(FONT, 9, "bold"), padx=10, pady=2)


class StudentDetail(tk.Toplevel):
    """Hộp thoại xem toàn bộ thông tin một sinh viên: cá nhân, nơi ở, hồ sơ vi phạm (thêm / đánh dấu đã xử lý / xóa)."""
    W, H = 900, 760

    def __init__(self, screen, ma_sv):
        super().__init__(screen, bg=PAGE_BG)
        self.screen, self.ma = screen, ma_sv
        self.title("Thông tin sinh viên")
        self.resizable(False, False)
        self.transient(screen.winfo_toplevel())
        self._build_frame()
        self.render()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _e: self.destroy())
        top = screen.winfo_toplevel()
        self.update_idletasks()
        x = max(0, min(top.winfo_rootx() + (top.winfo_width() - self.W) // 2, self.winfo_screenwidth() - self.W))
        y = max(0, min(top.winfo_rooty() + (top.winfo_height() - self.H) // 2, self.winfo_screenheight() - self.H - 60))
        self.geometry(f"{self.W}x{self.H}+{x}+{y}")

    def show(self):
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        self.wait_window()

    # ---- khung cố định: tiêu đề trên, nút dưới, thân cuộn được
    def _build_frame(self):
        self.head = tk.Frame(self, bg="white")
        self.head.pack(fill="x")
        foot = tk.Frame(self, bg=PAGE_BG)
        foot.pack(side="bottom", fill="x", padx=30, pady=(10, 20))
        close = tk.Frame(foot, bg=BORDER, padx=1, pady=1)
        close.pack(side="right")
        c = tk.Label(close, text="Đóng", bg="white", fg=NAVY, font=(FONT, 11, "bold"), cursor="hand2", width=9)
        c.pack(ipady=9)
        c.bind("<Button-1>", lambda _e: self.destroy())
        c.bind("<Enter>", lambda _e: c.config(bg="#EEF4FF"))
        c.bind("<Leave>", lambda _e: c.config(bg="white"))
        IconButton(foot, "Sửa thông tin", "edit", self.on_edit, "outline").pack(side="right", padx=(0, 10))

        wrap = tk.Frame(self, bg=PAGE_BG)
        wrap.pack(fill="both", expand=True, padx=(30, 12), pady=(18, 0))
        self.cv = tk.Canvas(wrap, bg=PAGE_BG, highlightthickness=0, yscrollincrement=24)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.cv, bg=PAGE_BG)
        win = self.cv.create_window(0, 0, window=self.body, anchor="nw")
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(win, width=e.width - 18))
        self.body.bind("<Configure>", lambda _e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(ev, self._wheel)

    def _wheel(self, e):
        if self.body.winfo_reqheight() > self.cv.winfo_height():
            self.cv.yview_scroll(-2 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 2, "units")

    # ---- nội dung (vẽ lại mỗi khi dữ liệu đổi)
    def render(self):
        s = next((r for r in load_students() if r["MaSV"] == self.ma), None)
        if s is None:
            return self.destroy()
        for w in list(self.head.winfo_children()) + list(self.body.winfo_children()):
            w.destroy()
        self._header(s)
        self._personal(s)
        self._housing(s)
        self._violations(s)

    def _header(self, s):
        box = tk.Frame(self.head, bg=BORDER, padx=1, pady=1)
        box.pack(side="right", padx=(0, 30), pady=24)
        x = tk.Label(box, text="×", bg="white", fg=NAVY, font=(FONT, 16), width=3, cursor="hand2")
        x.pack(ipady=4)
        x.bind("<Button-1>", lambda _e: self.destroy())
        x.bind("<Enter>", lambda _e: x.config(bg="#EEF4FF"))
        x.bind("<Leave>", lambda _e: x.config(bg="white"))
        txt = tk.Frame(self.head, bg="white")
        txt.pack(side="left", padx=32, pady=(22, 18))
        line = tk.Frame(txt, bg="white")
        line.pack(fill="x")
        tk.Label(line, text=s["HoTen"], bg="white", fg=NAVY, font=(FONT, 20, "bold")).pack(side="left")
        if s["Phong"]:
            _pill(line, s["Phong"], GREEN_FG, GREEN_BG).pack(side="left", padx=(12, 0))
        tk.Label(txt, text=f"Mã sinh viên: {s['MaSV']}" + (f"  ·  Lớp {s['Lop']}" if s["Lop"] else ""),
                 bg="white", fg=MUTED, font=(FONT, 10), anchor="w").pack(fill="x")

    def _section(self, title):
        tk.Label(self.body, text=title, bg=PAGE_BG, fg=NAVY, font=(FONT, 12, "bold"), anchor="w").pack(
            fill="x", pady=(0, 8))
        outer, inner = _box(self.body)
        outer.pack(fill="x", pady=(0, 20))
        return inner

    @staticmethod
    def _grid_info(parent, pairs):
        parent.columnconfigure(0, weight=1, uniform="c")
        parent.columnconfigure(1, weight=1, uniform="c")
        for i, (label, value) in enumerate(pairs):
            cell = tk.Frame(parent, bg="white")
            cell.grid(row=i // 2, column=i % 2, sticky="ew", padx=20, pady=10)
            tk.Label(cell, text=label, bg="white", fg=MUTED, font=(FONT, 9), anchor="w").pack(fill="x")
            tk.Label(cell, text=value or "—", bg="white", fg=TEXT if value else "#B0B8C8", font=(FONT, 11, "bold"),
                     anchor="w", justify="left", wraplength=340).pack(fill="x")

    def _personal(self, s):
        inner = self._section("Thông tin cá nhân")
        self._grid_info(inner, [("Mã sinh viên", str(s["MaSV"])), ("Họ và tên", s["HoTen"]),
                                ("Ngày sinh", s["NgaySinh"]), ("Giới tính", s["GioiTinh"]),
                                ("CCCD", s["CCCD"]), ("Số điện thoại", s["SDT"]),
                                ("Email", s["Email"]), ("Lớp", s["Lop"]), ("Quê quán", s["QueQuan"])])

    def _housing(self, s):
        inner = self._section("Nơi ở tại ký túc xá")
        c = current_contract(s["MaSV"])
        if not c:
            tk.Label(inner, text="Sinh viên chưa được xếp phòng.", bg="white", fg=MUTED, font=(FONT, 10),
                     anchor="w").pack(fill="x", padx=20, pady=16)
            return
        self._grid_info(inner, [("Phòng", f"{c['TenPhong']} – {c['ToaNha'] + ', ' if c['ToaNha'] else ''}tầng {c['Tang']}"), ("Loại phòng", c["TenLoai"]),
                                ("Giá thuê", money(c["GiaThue"]) + " đ/người/tháng"),
                                ("Thời hạn hợp đồng", f"{c['NgayBatDau']} → {c['NgayKetThuc']}")])

    def _violations(self, s):
        tk.Label(self.body, text="HỒ SƠ VI PHẠM SINH VIÊN", bg=PAGE_BG, fg=NAVY, font=(FONT, 12, "bold"),
                 anchor="w").pack(fill="x", pady=(0, 8))
        outer, inner = _box(self.body)
        outer.pack(fill="x", pady=(0, 10))
        vps = load_violations(s["MaSV"])
        pending = sum(1 for v in vps if v["TrangThai"] == "Chờ xử lý")

        stats = tk.Frame(inner, bg="white")
        stats.pack(fill="x", padx=20, pady=(16, 6))
        for col, (num, label, color) in enumerate([(len(vps), "Tổng vi phạm", "#D64545"),
                                                   (pending, "Chờ xử lý", "#E07B16")]):
            stats.columnconfigure(col, weight=1, uniform="s")
            f = tk.Frame(stats, bg="white")
            f.grid(row=0, column=col, sticky="w")
            tk.Label(f, text=f"{num:02d}", bg="white", fg=color, font=(FONT, 24, "bold")).pack(anchor="w")
            tk.Label(f, text=label, bg="white", fg=MUTED, font=(FONT, 10)).pack(anchor="w")

        tk.Label(inner, text="Lịch sử vi phạm", bg="white", fg=NAVY, font=(FONT, 11, "bold"), anchor="w").pack(
            fill="x", padx=20, pady=(12, 6))
        tbl = tk.Frame(inner, bg="white")
        tbl.pack(fill="x", padx=20)
        tbl.columnconfigure(1, weight=1)
        for c, h in enumerate(("Ngày", "Nội dung", "Mức độ", "Trạng thái", "")):
            tk.Label(tbl, text=h, bg=HEAD_BG, fg="#3B4A6B", font=(FONT, 10, "bold"), anchor="w", padx=10,
                     pady=9).grid(row=0, column=c, sticky="ew")
        if not vps:
            tk.Label(tbl, text="Sinh viên chưa có vi phạm nào.", bg="white", fg=MUTED, font=(FONT, 10),
                     pady=16).grid(row=1, column=0, columnspan=5)
        for i, v in enumerate(vps, start=1):
            tk.Label(tbl, text=v["NgayVP"], bg="white", fg=TEXT, font=(FONT, 10), anchor="w", padx=10, pady=10
                     ).grid(row=i * 2 - 1, column=0, sticky="ew")
            tk.Label(tbl, text=v["NoiDung"], bg="white", fg=TEXT, font=(FONT, 10), anchor="w", justify="left",
                     wraplength=300, padx=10).grid(row=i * 2 - 1, column=1, sticky="ew")
            fg, bg = MUC_DO.get(v["MucDo"], MUC_DO["Nhẹ"])
            _pill(tbl, v["MucDo"], fg, bg).grid(row=i * 2 - 1, column=2, sticky="w", padx=10)
            fg, bg = VP_STATUS.get(v["TrangThai"], VP_STATUS["Chờ xử lý"])
            _pill(tbl, v["TrangThai"], fg, bg).grid(row=i * 2 - 1, column=3, sticky="w", padx=10)
            act = tk.Frame(tbl, bg="white")
            act.grid(row=i * 2 - 1, column=4, sticky="e", padx=(6, 6))
            if v["TrangThai"] == "Chờ xử lý":
                self._link(act, "Đã xử lý", GREEN_FG, lambda m=v["MaVP"]: self.on_resolve(m))
            self._link(act, "Xóa", DANGER, lambda m=v["MaVP"]: self.on_del_violation(m))
            tk.Frame(tbl, bg=LINE, height=1).grid(row=i * 2, column=0, columnspan=5, sticky="ew")

        add = tk.Label(inner, text="+  Thêm vi phạm", bg="#EEF4FF", fg=NAVY, font=(FONT, 11, "bold"), cursor="hand2",
                       pady=12)
        add.pack(fill="x", padx=20, pady=16)
        add.bind("<Button-1>", lambda _e: self.on_add_violation(s))
        add.bind("<Enter>", lambda _e: add.config(bg="#DCE9FB"))
        add.bind("<Leave>", lambda _e: add.config(bg="#EEF4FF"))

    @staticmethod
    def _link(parent, text, color, cmd):
        lb = tk.Label(parent, text=text, bg="white", fg=color, font=(FONT, 9, "bold"), cursor="hand2")
        lb.pack(side="left", padx=(0, 10))
        lb.bind("<Button-1>", lambda _e: cmd())

    # ---- thao tác
    def on_edit(self):
        self.screen.sel = self.ma
        self.screen.on_edit(parent=self)
        self.render()

    @staticmethod
    def _vp_fields():
        return [{"key": "NgayVP", "label": "Ngày vi phạm (dd/mm/yyyy)", "ph": "15/12/2026", "required": True},
                {"key": "MucDo", "label": "Mức độ", "kind": "combo", "opts": list(MUC_DO)},
                {"key": "NoiDung", "label": "Nội dung vi phạm", "ph": "Ví dụ: Gây ồn sau giờ nghỉ", "required": True,
                 "span": 2},
                {"key": "TrangThai", "label": "Trạng thái", "kind": "combo", "opts": list(VP_STATUS), "span": 2}]

    @staticmethod
    def _vp_check(v):
        nd = normalize_date(v["NgayVP"])
        if not nd:
            return None, ("NgayVP", "Ngày vi phạm không hợp lệ (dd/mm/yyyy, không ở tương lai).")
        if not v["NoiDung"]:
            return None, ("NoiDung", "Nội dung vi phạm không được để trống.")
        if len(v["NoiDung"]) > 200:
            return None, ("NoiDung", "Nội dung tối đa 200 ký tự.")
        return dict(v, NgayVP=nd), None

    def on_add_violation(self, s):
        d = form_modal(self, "Thêm vi phạm", self._vp_fields(),
                       {"NgayVP": date.today().strftime("%d/%m/%Y"), "TrangThai": "Chờ xử lý"},
                       validate=self._vp_check, width=540)
        if not d:
            return
        db.execute("INSERT INTO ViPham(MaSV,NgayVP,NoiDung,MucDo,TrangThai) VALUES(?,?,?,?,?)",
                   (self.ma, d["NgayVP"], d["NoiDung"], d["MucDo"], d["TrangThai"]))
        db.ghi_nhat_ky("sv", f"Ghi nhận vi phạm ({d['MucDo'].lower()}) của **{s['HoTen']}**: {d['NoiDung']}")
        self.render()

    def on_resolve(self, ma_vp):
        db.execute("UPDATE ViPham SET TrangThai='Đã xử lý' WHERE MaVP=?", (ma_vp,))
        self.render()

    def on_del_violation(self, ma_vp):
        if messagebox.askyesno("Xác nhận", "Bạn có chắc chắn muốn xóa vi phạm này?", parent=self):
            db.execute("DELETE FROM ViPham WHERE MaVP=?", (ma_vp,))
            self.render()


class SinhVienScreen(tk.Frame):
    def __init__(self, master, user=None):
        super().__init__(master, bg=PAGE_BG)
        self.user = user
        self.filter, self.sel = FILTERS[0], None
        self.rows, self.shown, self.counts = [], [], {n: 0 for n in FILTERS}
        self.kw = tk.StringVar(master=self)              # main.goto() điền sẵn ô tìm kiếm qua biến này
        self._build()
        self.refresh()
        self.kw.trace_add("write", lambda *_: self.apply())

    # ---- dựng giao diện
    def _build(self):
        pad = dict(padx=40)
        page_header(self, "Quản lý sinh viên", "Danh sách sinh viên đăng ký ở ký túc xá", self.kw,
                    "Tìm theo tên, mã SV, lớp, SĐT...")

        bar = tk.Frame(self, bg=PAGE_BG)
        bar.pack(fill="x", pady=(16, 0), **pad)
        IconButton(bar, "Thêm", "plus", self.on_add, "primary").pack(side="left", padx=(0, 10))
        self.btn_view = IconButton(bar, "Xem", "eye", self.on_view, "outline", enabled=False)
        self.btn_view.pack(side="left", padx=(0, 10))
        self.btn_edit = IconButton(bar, "Sửa", "edit", self.on_edit, "outline", enabled=False)
        self.btn_edit.pack(side="left", padx=(0, 10))
        self.btn_del = IconButton(bar, "Xóa", "trash", self.on_delete, "danger", enabled=False)
        self.btn_del.pack(side="left")
        IconButton(bar, "Xuất Excel", "up", self.on_export, "outline").pack(side="right")
        IconButton(bar, "Nhập Excel", "down", self.on_import, "outline").pack(side="right", padx=(0, 10))

        chips = tk.Frame(self, bg=PAGE_BG)
        chips.pack(fill="x", pady=(14, 14), **pad)
        self.chips = {}
        for name in FILTERS:
            self.chips[name] = Chip(chips, lambda n=name: self.set_filter(n))
            self.chips[name].pack(side="left", padx=(0, 10))

        card = Card(self)
        card.pack(fill="both", expand=True, padx=40, pady=(0, 30))
        foot = tk.Frame(card.inner, bg="white")
        foot.pack(side="bottom", fill="x")
        tk.Frame(foot, bg=LINE, height=1).pack(fill="x")
        row = tk.Frame(foot, bg="white")
        row.pack(fill="x", padx=16, pady=10)
        self.foot_l = tk.Label(row, bg="white", fg=MUTED, font=(FONT, 9))
        self.foot_l.pack(side="left")
        tk.Label(row, text="Bấm một dòng để chọn, bấm đúp (hoặc nút Xem) để xem thông tin đầy đủ", bg="white", fg=MUTED,
                 font=(FONT, 9)).pack(side="right")
        self.table = StudentTable(card.inner, self._on_pick, self.on_view)
        self.table.pack(fill="both", expand=True)

    # ---- dữ liệu / bộ lọc
    def refresh(self):
        self.rows = load_students()
        self.counts = {"Tất cả": len(self.rows),
                       "Đang ở KTX": sum(1 for r in self.rows if r["DangO"]),
                       "Chưa xếp phòng": sum(1 for r in self.rows if not r["DangO"]),
                       "Vi phạm": sum(1 for r in self.rows if r["VP"])}
        self.apply()

    def set_filter(self, name):
        if name in FILTERS:
            self.filter = name
            self.apply()

    def apply(self):
        kw = self.kw.get()
        self.shown = [r for r in self.rows
                      if (self.filter == "Tất cả"
                          or (self.filter == "Vi phạm" and r["VP"])
                          or (self.filter in ("Đang ở KTX", "Chưa xếp phòng") and r["DangO"] == (self.filter == "Đang ở KTX")))
                      and match(kw, r["_hay"])]
        for name, chip in self.chips.items():
            chip.set(f"{name} ({self.counts[name]})", name == self.filter)
        self.table.selected = self.sel
        self.table.load(self.shown)
        self.foot_l.config(text=f"Hiển thị {len(self.shown)} / {len(self.rows)} sinh viên")

    def _on_pick(self, ma):
        self.sel = ma
        self.btn_view.set_enabled(ma is not None)
        self.btn_edit.set_enabled(ma is not None)
        self.btn_del.set_enabled(ma is not None)

    def on_view(self):
        """Xem toàn bộ thông tin sinh viên đang chọn (và hồ sơ vi phạm); không phải hộp thoại sửa."""
        if self._student(self.sel):
            StudentDetail(self, self.sel).show()
            self.refresh()

    def _student(self, ma):
        return next((r for r in self.rows if r["MaSV"] == ma), None)

    # ---- thêm / sửa / xóa
    @staticmethod
    def _validator(editing_ma=None, cur_room=None):
        """Hàm kiểm tra cho hộp thoại. editing_ma=None: đang THÊM (phải nhập + kiểm tra Mã SV mới);
        có giá trị: đang SỬA sinh viên mang mã đó (Mã SV bị khóa, CCCD chỉ so với các sinh viên khác).
        cur_room: mã phòng sinh viên đang ở (khi sửa) - giữ nguyên phòng này thì không cần kiểm tra chỗ trống."""
        def check(v):
            ma = None
            if editing_ma is None:
                raw = v.get("MaSV", "").strip()
                if not raw:
                    return None, ("MaSV", "Mã sinh viên không được để trống.")
                if not (raw.isascii() and raw.isdigit() and 0 < int(raw) <= 9_999_999_999):
                    return None, ("MaSV", "Mã sinh viên chỉ gồm chữ số (ví dụ: 2100006).")
                ma = int(raw)
                if db.query("SELECT 1 FROM SinhVien WHERE MaSV=?", (ma,), one=True):
                    return None, ("MaSV", f"Mã sinh viên {ma} đã tồn tại.")
            clean, key, err = check_student(v)
            if err:
                return None, (key, err)
            # CCCD đủ 12 số thì không được trùng người khác (nhập thiếu số thì không so sánh)
            if len(clean["CCCD"]) == 12 and db.query("SELECT 1 FROM SinhVien WHERE CCCD=? AND MaSV<>?",
                                                     (clean["CCCD"], editing_ma or 0), one=True):
                return None, ("CCCD", "CCCD này đã được dùng cho sinh viên khác.")
            # phòng: "Chưa xếp phòng" -> None; còn lại phải còn chỗ (trừ khi giữ nguyên phòng đang ở)
            choice = v.get("PhongChon", NO_ROOM)
            clean["MaPhong"] = None if choice == NO_ROOM else pick_id(choice)
            if clean["MaPhong"] is not None and clean["MaPhong"] != cur_room:
                p = next((x for x in db.danh_sach_phong() if x["MaPhong"] == clean["MaPhong"]), None)
                if p is None or p["TinhTrang"] not in ("Trống", "Còn chỗ"):
                    return None, ("PhongChon", "Phòng này đã đầy hoặc đang bảo trì, hãy chọn phòng khác.")
            if ma is not None:
                clean["MaSV"] = ma
            return clean, None
        return check

    def on_add(self):
        d = form_modal(self, "Thêm sinh viên", student_fields(False, room_options()), validate=self._validator())
        if not d:
            return
        try:
            db.execute(SQL_INSERT, (d["MaSV"],) + tuple(d[c] for c in SV_COLS))
        except sqlite3.IntegrityError:
            return error("Không lưu được: mã sinh viên đã tồn tại.")
        db.ghi_nhat_ky("sv", f"Thêm sinh viên **{d['HoTen']}**")
        self._save_room(d)
        self.filter = FILTERS[0]
        self.kw.set("")
        self.refresh()
        self.table.select(d["MaSV"], scroll=True)

    def on_edit(self, parent=None):
        r = self._student(self.sel)
        if not r:
            return
        cur = current_room(r["MaSV"])
        opts = room_options(cur)
        values = dict(r, PhongChon=next((o for o in opts if cur is not None and o.startswith(f"{cur} - ")), NO_ROOM))
        d = form_modal(parent or self, "Cập nhật sinh viên", student_fields(True, opts), values,
                       validate=self._validator(r["MaSV"], cur))
        if not d:
            return
        d["MaSV"] = r["MaSV"]
        db.execute(SQL_UPDATE, tuple(d[c] for c in SV_COLS) + (r["MaSV"],))
        db.ghi_nhat_ky("sv", f"Cập nhật sinh viên **{d['HoTen']}**")
        self._save_room(d, cur)
        self.refresh()

    @staticmethod
    def _save_room(d, old_room=None):
        """Ghi phòng đã chọn trong hộp thoại thành hợp đồng (tạo mới / chuyển phòng / trả phòng)."""
        if d["MaPhong"] == old_room:
            return
        assign_room(d["MaSV"], d["MaPhong"])
        if d["MaPhong"] is not None:
            ten = db.query("SELECT TenPhong FROM Phong WHERE MaPhong=?", (d["MaPhong"],), one=True)["TenPhong"]
            db.ghi_nhat_ky("phong", f"Đăng ký phòng {ten} – **{d['HoTen']}**")

    def on_delete(self):
        r = self._student(self.sel)
        if not r:
            return
        if r["DangO"]:
            return error(f"Sinh viên {r['HoTen']} đang ở phòng {r['Phong']}.\n"
                         "Hãy kết thúc hợp đồng của sinh viên này trước khi xóa.")
        if not messagebox.askyesno("Xác nhận", f"Bạn có chắc chắn muốn xóa sinh viên {r['HoTen']}?"):
            return
        conn = db.get_conn()
        try:
            with conn:                                   # xóa hồ sơ vi phạm cùng lúc; lỗi thì không mất gì
                conn.execute("DELETE FROM ViPham WHERE MaSV=?", (r["MaSV"],))
                conn.execute("DELETE FROM SinhVien WHERE MaSV=?", (r["MaSV"],))
        except sqlite3.IntegrityError:
            return error("Không thể xóa vì sinh viên này còn hợp đồng cũ hoặc yêu cầu liên quan.")
        finally:
            conn.close()
        db.ghi_nhat_ky("sv", f"Xóa sinh viên **{r['HoTen']}**")
        self.refresh()

    # ---- xuất / nhập Excel
    def on_export(self):
        if not self.shown:
            return messagebox.showinfo("Thông báo", "Không có dữ liệu để xuất.")
        path = filedialog.asksaveasfilename(
            parent=self, defaultextension=".xlsx", initialfile=f"sinh_vien_{date.today():%Y%m%d}.xlsx",
            filetypes=[("Excel", "*.xlsx"), ("CSV", "*.csv")])
        if not path:
            return
        data = [[r[k] for k in EXPORT_KEYS] for r in self.shown]
        try:
            if path.lower().endswith(".csv"):
                with open(path, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.writer(f)
                    w.writerow(EXPORT_HEADERS)
                    w.writerows(data)
            else:
                xlsx_io.write_xlsx(path, EXPORT_HEADERS, data, widths=[10, 26, 14, 11, 14, 14, 18, 16, 28, 16],
                                   sheet_name="Sinh viên")
        except OSError as e:
            return error(f"Không ghi được file: {e}")
        messagebox.showinfo("Thành công", f"Đã xuất {len(data)} sinh viên ra file:\n{path}")

    @staticmethod
    def _read_table(path):
        if path.lower().endswith(".xlsx"):
            return xlsx_io.read_xlsx(path)
        raw = open(path, "rb").read()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1258", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return [[c.strip() for c in row] for row in csv.reader(text.splitlines(), dialect)]

    def on_import(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Excel / CSV", "*.xlsx *.csv"), ("Tất cả", "*.*")])
        if not path:
            return
        try:
            table = self._read_table(path)
        except (OSError, ValueError, csv.Error) as e:
            return error(f"Không đọc được file: {e}")
        # tìm dòng tiêu đề trong 5 dòng đầu
        colmap, start = {}, 0
        for i, row in enumerate(table[:5]):
            m = {k: j for j, cell in enumerate(row) for k, names in ALIASES.items() if fold(cell).strip() in names}
            if "HoTen" in m:
                colmap, start = m, i + 1
                break
        if not colmap:
            return error("Không tìm thấy dòng tiêu đề có cột 'Họ và tên'.\n"
                         "Hãy dùng file do nút 'Xuất Excel' tạo ra làm mẫu.")
        added = updated = 0
        errors = []
        conn = db.get_conn()
        try:
            with conn:
                for n, row in enumerate(table[start:], start=start + 1):
                    if not any(str(c).strip() for c in row):
                        continue
                    raw = {k: (row[j] if j < len(row) else "") for k, j in colmap.items()}
                    d, err = clean_student(raw)
                    if err:
                        errors.append(f"Dòng {n}: {err}")
                        continue
                    ma = raw.get("MaSV", "").strip()
                    ma = int(ma) if ma.isdigit() and int(ma) > 0 else None
                    vals = tuple(d[c] for c in SV_COLS)
                    if ma and conn.execute("SELECT 1 FROM SinhVien WHERE MaSV=?", (ma,)).fetchone():
                        # chỉ cập nhật các cột CÓ trong file, tránh xóa trắng CCCD/Email của file mẫu cũ
                        cols = [c for c in SV_COLS if c in colmap]
                        conn.execute(f"UPDATE SinhVien SET {','.join(c + '=?' for c in cols)} WHERE MaSV=?",
                                     tuple(d[c] for c in cols) + (ma,))
                        updated += 1
                    elif ma:
                        conn.execute(SQL_INSERT, (ma,) + vals)
                        added += 1
                    else:
                        conn.execute(SQL_INSERT_AUTO, vals)
                        added += 1
        except sqlite3.Error as e:
            return error(f"Lỗi cơ sở dữ liệu, không có dòng nào được lưu:\n{e}")
        finally:
            conn.close()
        if added or updated:
            db.ghi_nhat_ky("sv", f"Nhập Excel: thêm **{added}**, cập nhật **{updated}** sinh viên")
        self.refresh()
        msg = f"Đã thêm {added} và cập nhật {updated} sinh viên."
        if errors:
            msg += f"\n\nBỏ qua {len(errors)} dòng lỗi:\n" + "\n".join(errors[:8]) + ("\n..." if len(errors) > 8 else "")
        (messagebox.showwarning if errors else messagebox.showinfo)("Kết quả nhập", msg)