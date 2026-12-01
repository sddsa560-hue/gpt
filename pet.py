import sys, math, random, time
from pathlib import Path
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QAction, QIcon, QPainter, QTransform, QFont, QColor, QCursor
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon, QMessageBox

APP_NAME = "铁包金吉娃娃桌宠"
IDLE_SLEEP_SECONDS = 75

def resource_path(relative):
    root = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)
    return str(Path(root) / relative)

class Pet(QWidget):
    """Keyboard activity updates a timestamp only; key values are never read or stored."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.original = QPixmap(resource_path("a6451fb3-158c-4089-914c-857a3a529295.png"))
        if self.original.isNull():
            QMessageBox.critical(None, "素材丢失", "找不到吉娃娃图片素材，请重新安装。")
            raise SystemExit(1)
        self.scale = .34
        self._apply_size()
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right()-self.width()-35, screen.bottom()-self.height()-45)
        self.base_y = self.y()
        self.drag_offset = None
        self.paused = False
        self.tick = 0
        self.state = "idle"
        self.state_until = 0.0
        self.last_activity = time.monotonic()
        self.last_mouse_react = 0.0
        self.bubble = ""
        self.bubble_until = 0.0
        self._start_keyboard_activity_monitor()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)
        self.timer.start(40)
        self.tray = None
        self._make_tray()

    def _start_keyboard_activity_monitor(self):
        try:
            from pynput import keyboard
            def on_press(_key):
                self.last_activity = time.monotonic()
                if self.state == "sleep":
                    self._set_state("wake", 1.8, "嗯？醒啦！")
                elif self.state == "tap":
                    self._set_state("react", .7, random.choice(["哒哒！", "继续加油！", "汪！"]))
            self.keyboard_listener = keyboard.Listener(on_press=on_press)
            self.keyboard_listener.daemon = True
            self.keyboard_listener.start()
        except Exception:
            self.keyboard_listener = None

    def _apply_size(self):
        w=max(160,int(self.original.width()*self.scale)); h=max(150,int(self.original.height()*self.scale))
        self.resize(w+46,h+82); self.pet_rect=(23,54,w,h)

    def _make_tray(self):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(QIcon(self.original),self)
            self.tray.setContextMenu(self._menu()); self.tray.setToolTip(APP_NAME); self.tray.show()

    def _say(self,text,seconds=2):
        self.bubble=text; self.bubble_until=time.monotonic()+seconds; self.update()

    def _set_state(self,state,duration=2,bubble=None):
        self.state=state; self.state_until=time.monotonic()+duration
        if bubble: self._say(bubble,min(duration,2.5))
        self.update()

    def animate(self):
        if self.paused or self.drag_offset is not None: return
        now=time.monotonic(); self.tick+=1
        if self.state not in ("sleep","idle") and now>=self.state_until: self.state="idle"
        if now-self.last_activity>IDLE_SLEEP_SECONDS and self.state=="idle":
            self._set_state("sleep",999999,"Zzz…")
        inside=self.geometry().adjusted(-45,-45,45,45).contains(QCursor.pos())
        if inside and now-self.last_mouse_react>2.8 and self.state not in ("sleep","drag"):
            self.last_mouse_react=now; self._set_state("react",1,random.choice(["看我干嘛？","汪？","盯——"]))
        elif self.state=="idle" and random.random()<.003:
            self._set_state(random.choice(["yawn","tilt","happy"]),random.uniform(1.5,2.5),random.choice(["啊——哈……","？","嘿嘿！"]))
        self.update()
        self.move(self.x(),self.base_y+round(math.sin(self.tick/17)*(1 if self.state=="sleep" else 2)))

    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.Antialiasing)
        x,y,w,h=self.pet_rect; now=time.monotonic(); phase=self.tick/5
        sx=sy=1.; angle=lift=0.
        if self.state=="sleep": sx,sy=1+.008*math.sin(phase/2),1-.008*math.sin(phase/2)
        elif self.state in ("react","wake"): sx,sy=1+.025*math.sin(phase*2),1-.02*math.sin(phase*2); lift=-5*abs(math.sin(phase))
        elif self.state=="yawn": sy=1+.025*abs(math.sin(phase))
        elif self.state=="tilt": angle=4*math.sin(phase)
        elif self.state=="happy": lift=-7*abs(math.sin(phase*1.5))
        elif self.state=="tap": sx,sy=1+.018*math.sin(phase*3),1-.018*math.sin(phase*3)
        t=QTransform(); t.translate(x+w/2,y+h/2+lift); t.rotate(angle); t.scale(sx,sy); t.translate(-(x+w/2),-(y+h/2))
        p.setTransform(t); p.drawPixmap(x,y,w,h,self.original); p.resetTransform()
        if now<self.bubble_until and self.bubble:
            p.setPen(QColor("#272727")); p.setBrush(QColor(255,248,225,238)); p.drawRoundedRect(12,5,self.width()-24,42,17,17)
            p.setFont(QFont("Microsoft YaHei UI",11,QFont.Bold)); p.drawText(self.rect().adjusted(15,5,-15,-self.height()+4),Qt.AlignCenter,self.bubble)
        p.end()

    def contextMenuEvent(self,event): self._menu().exec(event.globalPos())

    def _menu(self):
        m=QMenu(); title=QAction("铁包金吉娃娃",m); title.setEnabled(False); m.addAction(title); m.addSeparator()
        for label,state,duration,bubble in [("打个哈欠","yawn",2.2,"啊——哈……"),("开心一下","happy",2,"好耶！"),("歪头看看","tilt",2,"？"),("摸摸脑袋","happy",1.8,"舒服～"),("睡一会儿","sleep",999999,"Zzz…")]:
            a=QAction(label,m); a.triggered.connect(lambda checked=False,s=state,d=duration,b=bubble:self._set_state(s,d,b)); m.addAction(a)
        m.addSeparator()
        a=QAction("继续动画" if self.paused else "暂停动画",m); a.triggered.connect(self.toggle_pause); m.addAction(a)
        a=QAction("放大",m); a.triggered.connect(lambda:self.change_scale(.05)); m.addAction(a)
        a=QAction("缩小",m); a.triggered.connect(lambda:self.change_scale(-.05)); m.addAction(a)
        a=QAction("退出桌宠",m); a.triggered.connect(QApplication.quit); m.addAction(a)
        return m

    def toggle_pause(self): self.paused=not self.paused; self.base_y=self.y()
    def change_scale(self,amount):
        c=self.geometry().center(); self.scale=min(.65,max(.16,self.scale+amount)); self._apply_size()
        self.move(c.x()-self.width()//2,c.y()-self.height()//2); self.base_y=self.y()
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            if self.state=="sleep": self._set_state("wake",1.5,"醒啦！")
            else: self._set_state("happy",.8,"嗯哼！")
            self.drag_offset=e.globalPosition().toPoint()-self.frameGeometry().topLeft()
            self.state="drag"; self.setCursor(Qt.ClosedHandCursor); e.accept()
    def mouseMoveEvent(self,e):
        if self.drag_offset is not None and e.buttons()&Qt.LeftButton:
            self.move(e.globalPosition().toPoint()-self.drag_offset); self.base_y=self.y(); e.accept()
    def mouseReleaseEvent(self,e):
        if self.drag_offset is not None:
            self.drag_offset=None; self.setCursor(Qt.OpenHandCursor); self.base_y=self.y(); self._set_state("happy",1.4,"出发！")
    def mouseDoubleClickEvent(self,e):
        self._set_state("yawn" if random.random()<.5 else "happy",2,random.choice(["啊呜～","嘿嘿！","汪！"]))

def main():
    app=QApplication(sys.argv); app.setApplicationName(APP_NAME); app.setQuitOnLastWindowClosed(False)
    pet=Pet(); pet.show(); sys.exit(app.exec())

if __name__=="__main__": main()
