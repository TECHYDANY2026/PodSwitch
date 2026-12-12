import re, sys
from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal, QSettings, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
                               QFrame, QScrollArea, QStackedWidget, QButtonGroup, QListWidget, QListWidgetItem,
                               QFileDialog, QCheckBox, QLineEdit, QTextEdit, QDialog, QComboBox, QInputDialog,
                               QMessageBox, QProgressBar)
import cloud, tools
from converters import engines

STYLE = """
QWidget{background:#fff;color:#23232b;font-size:14px;font-family:'Segoe UI','Inter','Noto Sans',sans-serif}
#side{background:#f7f7fa;border-right:1px solid #ececf1}
#side QPushButton{text-align:left;background:transparent;color:#444;border:0;border-radius:10px;padding:11px 14px;font-weight:600}
#side QPushButton:hover{background:#ececf4}
#side QPushButton:checked{background:#23232b;color:#fff}
#side QLabel{background:transparent}
#logo{font-size:22px;font-weight:800;color:#23232b}
#chips QPushButton{background:#fff;border:1px solid #dcdce4;border-radius:18px;padding:9px 20px;font-weight:600}
#chips QPushButton:hover{border-color:#23232b}
#chips QPushButton:checked{background:#23232b;color:#fff;border-color:#23232b}
#card{border:1px solid #e4e4ec;border-radius:16px;background:#fff}
#card:hover{border:1.5px solid #23232b}
QPushButton{background:#fff;border:1px solid #d6d6df;border-radius:9px;padding:9px 16px;font-weight:600}
QPushButton:hover{border-color:#23232b}
QPushButton#primary{background:#23232b;color:#fff;border:0}
QPushButton#primary:disabled{background:#b5b5bf}
QLineEdit,QTextEdit,QListWidget,QComboBox{border:1px solid #dcdce4;border-radius:9px;padding:7px;background:#fff}
QProgressBar{border:0;border-radius:5px;background:#ececf1;height:10px;text-align:center;color:transparent}
QProgressBar::chunk{background:#ef6c4d;border-radius:5px}
QScrollArea{border:0}
"""


def outdir():
    p = Path(QSettings("Pod", "PodSwitch").value("out", str(Path.home() / "Downloads" / "PodSwitch")))
    p.mkdir(parents=True, exist_ok=True)
    return p


def pretty(n):
    n = int(n)
    return f"{n/1048576:.1f} MB" if n >= 1048576 else f"{n/1024:.0f} KB"


class Worker(QThread):
    log = Signal(str); done = Signal(object); fail = Signal(str)
    def __init__(self, fn, *a):
        super().__init__(); self.fn, self.a = fn, a
    def run(self):
        try:
            self.done.emit(self.fn(*self.a, self.log.emit))
        except Exception as e:
            self.fail.emit(str(e))


def spawn(owner, fn, *a, ok=None, bad=None, log=None):
    w = Worker(fn, *a)
    if ok: w.done.connect(ok)
    if bad: w.fail.connect(bad)
    if log: w.log.connect(log)
    owner._jobs = getattr(owner, "_jobs", []) + [w]
    w.start()


class Login(QDialog):
    def __init__(self):
        super().__init__(); self.setWindowTitle("PodSwitch"); self.setFixedWidth(390)
        l = QVBoxLayout(self); l.setContentsMargins(32, 28, 32, 28); l.setSpacing(10)
        t = QLabel("PodSwitch"); t.setObjectName("logo")
        s = QLabel("Sign in to sync files, workflows and AI tools"); s.setStyleSheet("color:#777")
        self.email = QLineEdit(); self.email.setPlaceholderText("Email")
        self.pw = QLineEdit(); self.pw.setPlaceholderText("Password"); self.pw.setEchoMode(QLineEdit.Password)
        self.msg = QLabel(""); self.msg.setWordWrap(True); self.msg.setStyleSheet("color:#c0392b")
        self.b1 = QPushButton("Sign in"); self.b1.setObjectName("primary")
        self.b2 = QPushButton("Create account"); self.b3 = QPushButton("Continue with GitHub")
        self.b1.clicked.connect(lambda: self.go(lambda log: cloud.sign_in(self.email.text().strip(), self.pw.text())))
        self.b2.clicked.connect(lambda: self.go(lambda log: cloud.sign_up(self.email.text().strip(), self.pw.text())))
        self.b3.clicked.connect(lambda: self.go(lambda log: cloud.sign_in_github()))
        for w in (t, s, self.email, self.pw, self.msg, self.b1, self.b2, self.b3): l.addWidget(w)

    def go(self, fn):
        for b in (self.b1, self.b2, self.b3): b.setEnabled(False)
        self.msg.setText("Working...")
        spawn(self, fn, ok=self.ok, bad=self.bad)

    def ok(self, r):
        if cloud.S["token"]: self.accept()
        else: self.bad(r if isinstance(r, str) else "Check your email, then sign in.")

    def bad(self, e):
        self.msg.setText(e)
        for b in (self.b1, self.b2, self.b3): b.setEnabled(True)


class Card(QFrame):
    clicked = Signal()
    def __init__(self, t):
        super().__init__(); self.setObjectName("card"); self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(160)
        l = QVBoxLayout(self); l.setContentsMargins(22, 20, 22, 20)
        ic = QLabel(t["glyph"]); ic.setFixedSize(48, 48); ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet(f"background:{t['color']};color:#fff;border-radius:11px;font-weight:800;font-size:17px")
        ti = QLabel(t["title"]); ti.setStyleSheet("font-size:17px;font-weight:700")
        d = QLabel(t["desc"]); d.setWordWrap(True); d.setStyleSheet("color:#777")
        l.addWidget(ic); l.addSpacing(6); l.addWidget(ti); l.addWidget(d); l.addStretch()
    def mouseReleaseEvent(self, e): self.clicked.emit()


class Home(QWidget):
    open_tool = Signal(dict); open_wf = Signal()
    def __init__(self):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(34, 26, 34, 0)
        h = QLabel("Every tool you need to switch files"); h.setStyleSheet("font-size:28px;font-weight:800")
        v.addWidget(h); v.addSpacing(10)
        bar = QWidget(); bar.setObjectName("chips"); r = QHBoxLayout(bar); r.setContentsMargins(0, 0, 0, 0)
        self.g = QButtonGroup(self)
        for i, c in enumerate(tools.CATS):
            b = QPushButton(c); b.setCheckable(True); self.g.addButton(b, i); r.addWidget(b)
        r.addStretch(); v.addWidget(bar); v.addSpacing(8)
        self.g.button(0).setChecked(True); self.g.idClicked.connect(self.pick)
        self.area = QScrollArea(); self.area.setWidgetResizable(True); v.addWidget(self.area)
        self.fill("All")

    def pick(self, i):
        c = tools.CATS[i]
        if c == "Workflows": self.open_wf.emit(); self.g.button(0).setChecked(True); self.fill("All")
        else: self.fill(c)

    def fill(self, cat):
        w = QWidget(); g = QGridLayout(w); g.setSpacing(18); g.setContentsMargins(0, 8, 8, 20)
        items = [t for t in tools.TOOLS if cat == "All" or t["cat"] == cat]
        for i, t in enumerate(items):
            c = Card(t); c.clicked.connect(lambda t=t: self.open_tool.emit(t)); g.addWidget(c, i // 3, i % 3)
        for k in range(3): g.setColumnStretch(k, 1)
        g.setRowStretch(len(items) // 3 + 1, 1)
        self.area.setWidget(w)


class ToolPage(QWidget):
    def __init__(self, main):
        super().__init__(); self.m, self.files, self.t = main, [], None; self.setAcceptDrops(True)
        v = QVBoxLayout(self); v.setContentsMargins(40, 28, 40, 24); v.setSpacing(10)
        back = QPushButton("← All tools"); back.setFixedWidth(120); back.clicked.connect(lambda: main.go(0))
        self.title = QLabel(); self.title.setStyleSheet("font-size:28px;font-weight:800")
        self.desc = QLabel(); self.desc.setStyleSheet("color:#777"); self.desc.setWordWrap(True)
        self.list = QListWidget(); self.list.setMaximumHeight(160)
        row = QHBoxLayout(); a = QPushButton("Select files"); a.clicked.connect(self.browse)
        c = QPushButton("Clear"); c.clicked.connect(self.clear); row.addWidget(a); row.addWidget(c); row.addStretch()
        self.optl = QLabel(); self.opt = QLineEdit()
        self.cloud = QCheckBox("Also save the result to my cloud files")
        self.run = QPushButton("Run"); self.run.setObjectName("primary"); self.run.clicked.connect(self.go)
        self.log = QTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(130)
        self.ob = QPushButton("Open output folder"); self.ob.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(outdir()))))
        for w in (back, self.title, self.desc, self.list): v.addWidget(w)
        v.addLayout(row)
        for w in (self.optl, self.opt, self.cloud, self.run, self.log, self.ob): v.addWidget(w)
        v.addStretch()

    def open(self, t):
        self.t = t; self.title.setText(t["title"]); self.desc.setText(t["desc"]); self.clear(); self.log.clear()
        o = t.get("opt"); self.optl.setVisible(bool(o)); self.opt.setVisible(bool(o))
        if o: self.optl.setText(o[0]); self.opt.setText(o[1])
        self.run.setEnabled(True)

    def clear(self): self.files = []; self.list.clear()
    def add(self, paths):
        for p in paths:
            if p not in self.files: self.files.append(p); self.list.addItem(Path(p).name)
    def browse(self):
        p, _ = QFileDialog.getOpenFileNames(self, "Select files", "", self.t.get("filter", "All files (*)")); self.add(p)
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.accept()
    def dropEvent(self, e): self.add([u.toLocalFile() for u in e.mimeData().urls()])

    def go(self):
        if not self.files: self.log.append("Select a file first."); return
        steps = [{"tool": self.t["id"], "opt": self.opt.text()}]
        def job(files, out, up, log):
            res = tools.run_steps(steps, files, out, log)
            if up:
                for r in res: log(f"Uploading {r.name}..."); cloud.upload(r)
            return res
        self.run.setEnabled(False); self.log.append("Working...")
        spawn(self, job, list(self.files), str(outdir()), self.cloud.isChecked(), log=self.log.append,
              ok=lambda r: (self.log.append("Done: " + ", ".join(p.name for p in r)), self.run.setEnabled(True)),
              bad=lambda e: (self.log.append("Error: " + e), self.run.setEnabled(True)))


class FilesPage(QWidget):
    def __init__(self):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(40, 28, 40, 24); v.setSpacing(10)
        h = QLabel("My files"); h.setStyleSheet("font-size:28px;font-weight:800")
        self.use = QLabel(""); self.bar = QProgressBar(); self.bar.setRange(0, 1000)
        self.list = QListWidget(); self.st = QLabel(""); self.st.setStyleSheet("color:#777")
        row = QHBoxLayout()
        for txt, fn in (("Upload", self.up), ("Download", self.down), ("Delete", self.rm), ("Refresh", self.refresh)):
            b = QPushButton(txt); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        for w in (h, self.use, self.bar, self.list): v.addWidget(w)
        v.addLayout(row); v.addWidget(self.st)

    def refresh(self):
        self.st.setText("Loading...")
        spawn(self, lambda log: (cloud.list_files(), cloud.used()), ok=self.show_, bad=lambda e: self.st.setText(e))

    def show_(self, r):
        files, used = r; self.list.clear()
        for f in files:
            it = QListWidgetItem(f"{re.sub(r'^\d+_', '', f['name'])}   ({pretty(f['size'])})")
            it.setData(Qt.UserRole, f["name"]); self.list.addItem(it)
        self.use.setText(f"{pretty(used)} of 500 MB used"); self.bar.setValue(int(1000 * used / cloud.QUOTA)); self.st.setText("")

    def up(self):
        p, _ = QFileDialog.getOpenFileNames(self, "Upload files")
        if p: self.st.setText("Uploading...")
        if p: spawn(self, lambda f, log: [cloud.upload(x) for x in f], p, ok=lambda r: self.refresh(), bad=lambda e: self.st.setText(e))

    def down(self):
        it = self.list.currentItem()
        if not it: return
        name = it.data(Qt.UserRole); dest = outdir() / re.sub(r"^\d+_", "", name)
        spawn(self, lambda n, d, log: cloud.download(n, d), name, str(dest),
              ok=lambda r: self.st.setText(f"Saved to {dest}"), bad=lambda e: self.st.setText(e))

    def rm(self):
        it = self.list.currentItem()
        if it and QMessageBox.question(self, "Delete", "Delete this file from the cloud?") == QMessageBox.Yes:
            spawn(self, lambda n, log: cloud.delete(n), it.data(Qt.UserRole), ok=lambda r: self.refresh(), bad=lambda e: self.st.setText(e))


class WfDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent); self.setWindowTitle("Create workflow"); self.setMinimumWidth(420); self.steps = []
        v = QVBoxLayout(self); self.name = QLineEdit(); self.name.setPlaceholderText("Workflow name")
        self.combo = QComboBox()
        for t in tools.TOOLS: self.combo.addItem(t["title"], t["id"])
        add = QPushButton("Add step"); add.clicked.connect(self.add)
        self.list = QListWidget(); rm = QPushButton("Remove selected"); rm.clicked.connect(self.rm)
        save = QPushButton("Save workflow"); save.setObjectName("primary"); save.clicked.connect(self.save)
        r = QHBoxLayout(); r.addWidget(self.combo, 1); r.addWidget(add)
        for w in (self.name,): v.addWidget(w)
        v.addLayout(r)
        for w in (self.list, rm, save): v.addWidget(w)

    def add(self):
        t = tools.BY_ID[self.combo.currentData()]; opt = ""
        if t.get("opt"):
            opt, ok = QInputDialog.getText(self, t["title"], t["opt"][0], text=t["opt"][1])
            if not ok: return
        self.steps.append({"tool": t["id"], "opt": opt}); self.list.addItem(f"{len(self.steps)}. {t['title']}")
    def rm(self):
        i = self.list.currentRow()
        if i >= 0:
            self.steps.pop(i); self.list.clear()
            for n, s in enumerate(self.steps, 1): self.list.addItem(f"{n}. {tools.BY_ID[s['tool']]['title']}")
    def save(self):
        if self.name.text().strip() and self.steps: self.accept()


class WorkflowsPage(QWidget):
    def __init__(self):
        super().__init__(); self.items = []
        v = QVBoxLayout(self); v.setContentsMargins(40, 28, 40, 24); v.setSpacing(10)
        h = QLabel("Workflows"); h.setStyleSheet("font-size:28px;font-weight:800")
        self.sub = QLabel("Chain tools together and reuse them any time."); self.sub.setStyleSheet("color:#777")
        self.list = QListWidget(); self.log = QTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(110)
        row = QHBoxLayout()
        for txt, fn, pri in (("Create workflow", self.new, True), ("Run", self.runwf, False), ("Delete", self.rm, False)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if pri: b.setObjectName("primary")
            row.addWidget(b)
        row.addStretch()
        for w in (h, self.sub, self.list): v.addWidget(w)
        v.addLayout(row); v.addWidget(self.log)

    def refresh(self):
        spawn(self, lambda log: cloud.workflows(), ok=self.show_, bad=lambda e: self.log.append(e))

    def show_(self, r):
        self.items = r; self.list.clear(); self.sub.setText(f"{len(r)} of 6 workflows used")
        for w in r: self.list.addItem(f"{w['name']}   —   " + " → ".join(tools.BY_ID[s['tool']]['title'] for s in w["steps"] if s["tool"] in tools.BY_ID))

    def new(self):
        d = WfDialog(self)
        if d.exec():
            spawn(self, lambda n, s, log: cloud.save_workflow(n, s), d.name.text().strip(), d.steps,
                  ok=lambda r: self.refresh(), bad=lambda e: self.log.append("Error: " + e))

    def runwf(self):
        i = self.list.currentRow()
        if i < 0: return
        files, _ = QFileDialog.getOpenFileNames(self, "Choose input files")
        if files:
            self.log.append("Running..."); steps = self.items[i]["steps"]
            spawn(self, lambda f, o, log: tools.run_steps(steps, f, o, log), files, str(outdir()), log=self.log.append,
                  ok=lambda r: self.log.append("Done: " + ", ".join(p.name for p in r)), bad=lambda e: self.log.append("Error: " + e))

    def rm(self):
        i = self.list.currentRow()
        if i >= 0: spawn(self, lambda w, log: cloud.delete_workflow(w), self.items[i]["id"], ok=lambda r: self.refresh())


class Main(QWidget):
    def __init__(self):
        super().__init__(); self.setWindowTitle("PodSwitch"); self.resize(1200, 780)
        root = QHBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        side = QFrame(); side.setObjectName("side"); side.setFixedWidth(220)
        sl = QVBoxLayout(side); sl.setContentsMargins(14, 20, 14, 14); sl.setSpacing(4)
        logo = QLabel("PodSwitch"); logo.setObjectName("logo"); sl.addWidget(logo); sl.addSpacing(14)
        self.nav = QButtonGroup(self)
        for i, n in enumerate(["Home", "Workflows", "My files"]):
            b = QPushButton(n); b.setCheckable(True); self.nav.addButton(b, i); sl.addWidget(b)
        self.nav.button(0).setChecked(True); self.nav.idClicked.connect(self.go); sl.addStretch()
        who = QLabel(cloud.S["email"] or ""); who.setStyleSheet("color:#777;font-size:12px"); who.setWordWrap(True)
        eng = QLabel("Engines: " + (", ".join(engines()) or "built-in only")); eng.setStyleSheet("color:#999;font-size:11px"); eng.setWordWrap(True)
        so = QPushButton("Sign out"); so.clicked.connect(self.signout)
        for w in (who, eng, so): sl.addWidget(w)
        self.home, self.wf, self.files = Home(), WorkflowsPage(), FilesPage()
        self.tool = ToolPage(self); self.stack = QStackedWidget()
        for p in (self.home, self.wf, self.files, self.tool): self.stack.addWidget(p)
        self.home.open_tool.connect(lambda t: (self.tool.open(t), self.stack.setCurrentIndex(3)))
        self.home.open_wf.connect(lambda: (self.nav.button(1).setChecked(True), self.go(1)))
        root.addWidget(side); root.addWidget(self.stack, 1)

    def go(self, i):
        self.nav.button(min(i, 2)).setChecked(True); self.stack.setCurrentIndex(i)
        if i == 1: self.wf.refresh()
        if i == 2: self.files.refresh()

    def signout(self):
        cloud.sign_out(); QSettings("Pod", "PodSwitch").remove("rt"); QApplication.quit()


def start():
    a = QApplication(sys.argv); a.setStyleSheet(STYLE); st = QSettings("Pod", "PodSwitch"); ok = False
    if st.value("rt", ""):
        try: cloud.refresh(st.value("rt")); ok = True
        except Exception: pass
    if not ok and not Login().exec(): sys.exit(0)
    st.setValue("rt", cloud.S["refresh"]); w = Main(); w.show(); sys.exit(a.exec())


if __name__ == "__main__":
    start()
