import sys, math, random, time
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QPixmap, QAction, QIcon, QPainter, QTransform, QFont, QColor, QCursor, QPen, QBrush, QPainterPath
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon, QMessageBox

APP_NAME = "铁包金吉娃娃桌宠"
IDLE_SLEEP_SECONDS = 75

def resource_path(relative):
    root = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)
    return str(Path(root) / relative)

class Pet(QWidget):
    """Animated Chihuahua desktop pet. Keyboard activity is observed without reading key values."""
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
        self.frame_index = 0
        self.frame_clock = 0
        self.state = "idle"
        self.state_until = 0.0
        self.last_activity = time.monotonic()
        self.last_mouse_react = 0.0
        self.next_blink = time.monotonic() + random.uniform(2.0, 4.5)
        self.blink_frame = 0
        self.blink_clock = 0
        self.paw_frame = 0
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
        self.frame_index=0; self.frame_clock=0
        if bubble: self._say(bubble,min(duration,2.5))
        self.update()

    def animate(self):
        if self.paused or self.drag_offset is not None: return
        now=time.monotonic(); self.tick+=1
        # Discrete animation frames: each pose is held for 3 ticks (~120 ms).
        self.frame_clock += 1
        if self.frame_clock >= 3:
            self.frame_clock=0
            self.frame_index=(self.frame_index+1)%6
        if self.state not in ("sleep","idle") and now>=self.state_until:
            self.state="idle"; self.frame_index=0
        if now-self.last_activity>IDLE_SLEEP_SECONDS and self.state=="idle":
            self._set_state("sleep",999999,"Zzz…")
        inside=self.geometry().adjusted(-45,-45,45,45).contains(QCursor.pos())
        if inside and now-self.last_mouse_react>2.8 and self.state not in ("sleep","drag"):
            self.last_mouse_react=now; self._set_state("react",1,random.choice(["看我干嘛？","汪？","盯——"]))
        elif self.state=="idle" and random.random()<.003:
            self._set_state(random.choice(["yawn","tilt","happy"]),random.uniform(1.5,2.5),random.choice(["啊——哈……","？","嘿嘿！"]))
        # Independent left/right paw cycles, deliberately out of phase.
        self.paw_frame=(self.paw_frame+1)%12
        if self.state=="idle" and now>=self.next_blink:
            self.blink_frame=1; self.blink_clock=0
            self.next_blink=now+random.uniform(2.0,4.5)
        if self.blink_frame:
            self.blink_clock+=1
            if self.blink_clock in (2,3): self.blink_frame=2
            elif self.blink_clock>=4: self.blink_frame=0
        self.update()
        self.move(self.x(),self.base_y+round(math.sin(self.tick/17)*(1 if self.state=="sleep" else 2)))

    def _draw_eye_frames(self,p,w,h):
        # Discrete eyelid drawings over the supplied illustration create actual blink/expression frames.
        if self.state=="sleep":
            frame=2
        elif self.state=="yawn":
            frame=(0,1,2,1,0,0)[self.frame_index]
        elif self.state=="happy":
            frame=(1,2,1,0,1,2)[self.frame_index]
        elif self.state in ("react","wake"):
            frame=(0,0,1,0,0,0)[self.frame_index]
        else:
            frame=self.blink_frame
        if frame==0: return
        p.save()
        p.setPen(QPen(QColor("#292929"),max(2,w*.006),Qt.SolidLine,Qt.RoundCap))
        p.setBrush(QColor("#353535"))
        # Eye centers and widths are relative to the original reference image.
        for cx,cy,ew,eh in ((.365,.355,.085,.050),(.635,.350,.085,.050)):
            r=QRectF((cx-ew/2)*w,(cy-eh/2)*h,ew*w,eh*h)
            if frame==1:
                p.drawPie(r,0*16,180*16)
                p.drawArc(r,0*16,180*16)
            else:
                p.drawLine(QPointF(r.left(),r.center().y()),QPointF(r.right(),r.center().y()))
        p.restore()

    def _draw_paws(self,p,w,h):
        # Cover the original front-paw silhouettes with the dark coat tone, then redraw
        # two separately animated tan paws. Each paw has its own phase and lift.
        p.save()
        p.setPen(Qt.NoPen); p.setBrush(QColor("#343434"))
        for cx in (.425,.625):
            patch=QPainterPath()
            patch.moveTo((cx-.075)*w,.775*h)
            patch.cubicTo((cx-.09)*w,.815*h,(cx-.09)*w,.91*h,(cx-.035)*w,.925*h)
            patch.cubicTo((cx+.025)*w,.94*h,(cx+.085)*w,.91*h,(cx+.075)*w,.84*h)
            patch.lineTo((cx+.055)*w,.775*h); patch.closeSubpath()
            p.drawPath(patch)
        # Left and right paw animation have different timing, so they never move as one rigid piece.
        for i,cx in enumerate((.425,.625)):
            phase=(self.paw_frame+(0 if i==0 else 5))%12
            lift=0.0
            if self.state=="happy": lift=abs(math.sin((self.tick/3)+(i*1.7)))*.018
            elif self.state=="tap": lift=(.035 if phase in (0,1,2) else 0)
            elif self.state=="react": lift=(.018 if phase in (0,1,2,3) else 0)
            elif self.state=="sleep": lift=abs(math.sin(self.tick/12+i))*.004
            else: lift=(.012 if phase in (0,1,2) and i==0 else 0)
            p.save()
            p.translate(cx*w,(.865-lift)*h)
            p.rotate((-7 if i==0 else 7)*math.sin(self.tick/5+i))
            paw=QPainterPath()
            paw.moveTo(-.060*h,.010*h)
            paw.cubicTo(-.072*h,-.045*h,-.045*h,-.092*h,0,-.088*h)
            paw.cubicTo(.050*h,-.092*h,.073*h,-.045*h,.060*h,.012*h)
            paw.cubicTo(.050*h,.050*h,-.050*h,.050*h,-.060*h,.010*h)
            p.setBrush(QColor("#F2C98E"))
            p.setPen(QPen(QColor("#292929"),max(2,w*.006),Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            p.drawPath(paw)
            p.setPen(QPen(QColor("#292929"),max(1,w*.0035),Qt.SolidLine,Qt.RoundCap))
            for toe in (-.027,0,.027):
                p.drawLine(QPointF(toe*h,.020*h),QPointF(toe*h,.039*h))
            p.restore()
        p.restore()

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
        # Facial frame animation is drawn after the reference art; paw animation is independent per limb.
        p.save(); p.translate(x,y); p.scale(w,h)
        self._draw_eye_frames(p,w,h)
        self._draw_paws(p,w,h)
        p.restore()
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
