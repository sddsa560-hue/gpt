import sys, math, random, time
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QObject, Signal
from PySide6.QtGui import QPixmap, QAction, QIcon, QPainter, QTransform, QFont, QColor, QCursor, QPen, QBrush, QPainterPath, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon, QMessageBox

APP_NAME = "铁包金吉娃娃桌宠"
IDLE_SLEEP_SECONDS = 90

def resource_path(relative):
    root = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)
    return str(Path(root) / relative)

class InputBridge(QObject):
    key_pressed = Signal(str)
    mouse_moved = Signal(int, int)

class Pet(QWidget):
    """A Chihuahua at a miniature keyboard and mouse desk, with independent paw choreography."""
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
        # Reuse the original drawing's own front paws instead of painting crude replacement paws.
        iw, ih = self.original.width(), self.original.height()
        self.left_paw = self.original.copy(int(iw*.285), int(ih*.705), int(iw*.205), int(ih*.235))
        self.right_paw = self.original.copy(int(iw*.535), int(ih*.705), int(iw*.205), int(ih*.235))
        self.resize(570, 500)
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right()-self.width()-28, screen.bottom()-self.height()-32)
        self.drag_offset = None
        self.paused = False
        self.tick = 0
        self.state = "idle"
        self.state_until = 0.0
        self.last_activity = time.monotonic()
        self.last_mouse_activity = 0.0
        self.mouse_screen_pos = None
        self.key_positions = {}
        self.mouse_delta = QPointF(0, 0)
        self.last_mouse_screen_pos = None
        self.mouse_reach = 0.0
        self.active_key = ""
        self.key_until = 0.0
        self.key_flash_index = -1
        self.last_key_time = 0.0
        self.tap_side = 0
        self.tap_until = 0.0
        self.next_blink = time.monotonic()+random.uniform(2.5,5.0)
        self.blink_frame = 0
        self.blink_clock = 0
        self.frame_index = 0
        self.bubble = ""
        self.bubble_until = 0.0
        self.bridge = InputBridge()
        self.bridge.key_pressed.connect(self.on_key)
        self.bridge.mouse_moved.connect(self.on_global_mouse)
        self._start_input_listeners()
        self.timer=QTimer(self); self.timer.timeout.connect(self.animate); self.timer.start(33)
        self.tray=None; self._make_tray()

    def _start_input_listeners(self):
        try:
            from pynput import keyboard, mouse
            def key_down(key):
                try:
                    label = key.char if key.char else str(key).replace("Key.", "").upper()
                except Exception:
                    label = str(key).replace("Key.", "").upper()
                self.bridge.key_pressed.emit(label[:12])
            def mouse_move(x,y):
                self.bridge.mouse_moved.emit(int(x),int(y))
            self.keyboard_listener=keyboard.Listener(on_press=key_down)
            self.mouse_listener=mouse.Listener(on_move=mouse_move)
            self.keyboard_listener.daemon=True; self.mouse_listener.daemon=True
            self.keyboard_listener.start(); self.mouse_listener.start()
        except Exception:
            self.keyboard_listener=None; self.mouse_listener=None

    def on_key(self,label):
        now=time.monotonic()
        self.last_activity=now; self.active_key=label; self.key_until=now+.62
        self.last_key_time=now; self.tap_side=1-self.tap_side; self.tap_until=now+.26
        self.state="typing"; self.state_until=now+.8
        self.frame_index=(self.frame_index+1)%4
        self.bubble_until=0
        self.update()

    def on_global_mouse(self,x,y):
        now=time.monotonic()
        if self.last_mouse_screen_pos:
            dx=x-self.last_mouse_screen_pos[0]; dy=y-self.last_mouse_screen_pos[1]
            self.mouse_delta=QPointF(max(-32,min(32,dx*.7)),max(-22,min(22,dy*.45)))
        self.last_mouse_screen_pos=(x,y)
        self.mouse_screen_pos=(x,y)
        self.last_mouse_activity=now; self.last_activity=now
        local=self.mapFromGlobal(QPoint(x,y))
        mouse_rect=QRectF(405,350,145,125)
        if self.mouse_delta.manhattanLength()>1:
            self.mouse_reach=1.0
            self.state="mouse"; self.state_until=now+.45
        self.update()

    def _make_tray(self):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(QIcon(self.original),self)
            self.tray.setContextMenu(self._menu()); self.tray.setToolTip(APP_NAME); self.tray.show()

    def _say(self,text,seconds=2):
        self.bubble=text; self.bubble_until=time.monotonic()+seconds

    def animate(self):
        if self.paused or self.drag_offset is not None: return
        now=time.monotonic(); self.tick+=1
        if now>self.state_until and self.state not in ("sleep","idle"):
            self.state="idle"
        if now-self.last_activity>IDLE_SLEEP_SECONDS and self.state=="idle":
            self.state="sleep"
        # The mouse paw eases back naturally when the user's pointer stops.
        target=1.0 if now-self.last_mouse_activity<.22 and self.state=="mouse" else 0.0
        self.mouse_reach += (target-self.mouse_reach)*.22
        if self.state=="idle" and now>=self.next_blink:
            self.blink_frame=1; self.blink_clock=0
            self.next_blink=now+random.uniform(2.5,5.0)
        if self.blink_frame:
            self.blink_clock+=1
            if self.blink_clock in (2,3): self.blink_frame=2
            elif self.blink_clock>=5: self.blink_frame=0
        if self.state=="idle" and random.random()<.0018:
            self.state=random.choice(["tilt","yawn","happy"]); self.state_until=now+random.uniform(1.2,2.0)
        self.update()

    def _draw_keyboard(self,p):
        # Small perspective keyboard, positioned in front of the Chihuahua like the reference project.
        top=QPolygonF([QPointF(32,355),QPointF(374,355),QPointF(408,461),QPointF(8,461)])
        desk=QPolygonF([QPointF(0,292),QPointF(570,292),QPointF(570,500),QPointF(0,500)])
        p.setPen(QPen(QColor("#6D5945"),2)); p.setBrush(QColor("#B99B78")); p.drawPolygon(desk)
        p.setPen(QPen(QColor("#A88966"),1))
        for gy in (367,486): p.drawLine(QPointF(0,gy),QPointF(570,gy))
        p.setPen(QPen(QColor("#292827"),3,Qt.SolidLine,Qt.RoundJoin))
        p.setBrush(QColor("#4A4846")); p.drawPolygon(top)
        self.key_positions={}
        p.setPen(QPen(QColor("#77716A"),1.2))
        rows=[
            ["ESC","1","2","3","4","5","6","7","8","9","0","⌫"],
            ["TAB","Q","W","E","R","T","Y","U","I","O","P"],
            ["SHIFT","A","S","D","F","G","H","J","K","L","↵"],
            ["CTRL","Z","X","C","V","B","N","M","ALT","SPACE"]
        ]
        for ri,row in enumerate(rows):
            y=365+ri*22
            left=22+ri*7
            available=370-ri*14
            kw=(available-(len(row)-1)*3)/len(row)
            for ci,label in enumerate(row):
                x=left+ci*(kw+3)
                rect=QRectF(x,y,kw,17)
                pressed=(label==self.active_key and time.monotonic()<self.key_until)
                self.key_positions[label]=QPointF(x+kw/2,y+8)
                p.setPen(QPen(QColor("#242322"),1))
                p.setBrush(QColor("#D7B47F") if pressed else QColor("#77716B"))
                p.drawRoundedRect(rect,3,3)
                p.setPen(QColor("#282725") if not pressed else QColor("#fff5df"))
                p.setFont(QFont("Arial",6 if len(label)>3 else 7,QFont.Bold))
                p.drawText(rect,Qt.AlignCenter,label)

    def _draw_mouse(self,p):
        # A compact desk mouse beside the keyboard; it shifts with the pointer's motion.
        dx=self.mouse_delta.x()*self.mouse_reach
        dy=self.mouse_delta.y()*self.mouse_reach
        p.save(); p.translate(dx,dy)
        p.setPen(QPen(QColor("#292827"),3,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        p.setBrush(QColor("#5A5753"))
        body=QPainterPath(); body.moveTo(462,375)
        body.cubicTo(430,375,418,403,422,432)
        body.cubicTo(426,464,451,477,474,464)
        body.cubicTo(497,451,501,410,484,389)
        body.cubicTo(478,380,470,375,462,375); body.closeSubpath()
        p.drawPath(body)
        p.setPen(QPen(QColor("#BBA27E"),2))
        p.drawLine(QPointF(462,379),QPointF(462,421))
        p.setPen(QPen(QColor("#282725"),1)); p.setBrush(QColor("#D6B17D"))
        p.drawRoundedRect(QRectF(457,384,10,19),4,4)
        p.restore()

    def _paw_pose(self,side):
        now=time.monotonic()
        if self.state=="sleep": return (104+side*122,343,0,0)
        if self.mouse_reach>.12 and side==1:
            return (458+self.mouse_delta.x()*.5,365+self.mouse_delta.y()*.5,-18*self.mouse_reach, self.mouse_reach)
        if self.state=="typing" and now<self.tap_until and side==self.tap_side:
            keypos=self.key_positions.get(self.active_key)
            target_x=keypos.x() if keypos else 104+side*122
            target_y=keypos.y()-19 if keypos else 344
            return (target_x,target_y,-12 if side==0 else 12,1)
        # Subtle independent idle movement, with different phase and timing per paw.
        phase=self.tick*.12+side*1.8
        lift=3+abs(math.sin(phase))*3
        return (104+side*122,337-lift,math.sin(phase)*3,0)

    def _draw_paw_sprite(self,p,side):
        sprite=self.left_paw if side==0 else self.right_paw
        x,y,angle,active=self._paw_pose(side)
        # Original paw artwork is reused; no generic vector-paw redraw.
        p.save(); p.translate(x,y); p.rotate(angle)
        target=QRectF(-43,-37,86,76)
        p.drawPixmap(target,sprite,QRectF(sprite.rect()))
        p.restore()

    def _draw_face_animation(self,p,dog_rect):
        # Minimal eyelid overlay is only for blinks; keep the original face drawing intact.
        frame=2 if self.state=="sleep" else self.blink_frame
        if not frame: return
        x,y,w,h=dog_rect
        p.save()
        pen=QPen(QColor("#292929"),3,Qt.SolidLine,Qt.RoundCap)
        p.setPen(pen); p.setBrush(QColor("#383634"))
        for cx,cy,ew,eh in ((.365,.355,.085,.05),(.635,.35,.085,.05)):
            r=QRectF(x+(cx-ew/2)*w,y+(cy-eh/2)*h,ew*w,eh*h)
            if frame==1: p.drawArc(r,0,180*16)
            else: p.drawLine(r.left(),r.center().y(),r.right(),r.center().y())
        p.restore()

    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        # Main Chihuahua drawing stays faithful to the uploaded original.
        dog=QRectF(78,4,355,324)
        p.drawPixmap(dog,self.original,QRectF(self.original.rect()))
        self._draw_face_animation(p,dog)
        self._draw_keyboard(p)
        self._draw_mouse(p)
        # Independent front paws are layered over the keys, like a pet actually typing.
        self._draw_paw_sprite(p,0); self._draw_paw_sprite(p,1)
        # Key label floats briefly above the key row, without storing a typing history.
        if self.active_key and time.monotonic()<self.key_until:
            kp=self.key_positions.get(self.active_key,QPointF(100,370))
            label_rect=QRectF(kp.x()-34,kp.y()-54,68,25)
            p.setPen(QPen(QColor("#3A3127"),1)); p.setBrush(QColor(255,246,222,238))
            p.drawRoundedRect(label_rect,10,10)
            p.setFont(QFont("Microsoft YaHei UI",9,QFont.Bold))
            p.drawText(label_rect,Qt.AlignCenter,self.active_key)
        if self.state=="sleep":
            p.setPen(QColor("#4D4944")); p.setFont(QFont("Arial",16,QFont.Bold)); p.drawText(405,330,"Z z z")
        if time.monotonic()<self.bubble_until and self.bubble:
            p.setPen(QColor("#272727")); p.setBrush(QColor(255,248,225,238)); p.drawRoundedRect(QRectF(205,18,155,36),14,14)
            p.setFont(QFont("Microsoft YaHei UI",10,QFont.Bold)); p.drawText(QRectF(210,18,145,36),Qt.AlignCenter,self.bubble)
        p.end()

    def contextMenuEvent(self,event): self._menu().exec(event.globalPos())
    def _menu(self):
        m=QMenu(); title=QAction("铁包金吉娃娃",m); title.setEnabled(False); m.addAction(title); m.addSeparator()
        for label,state in [("坐好","idle"),("睡一会儿","sleep"),("开心一下","happy")]:
            a=QAction(label,m); a.triggered.connect(lambda checked=False,s=state:self.set_manual_state(s)); m.addAction(a)
        m.addSeparator()
        a=QAction("继续动画" if self.paused else "暂停动画",m); a.triggered.connect(self.toggle_pause); m.addAction(a)
        a=QAction("退出桌宠",m); a.triggered.connect(QApplication.quit); m.addAction(a)
        return m

    def set_manual_state(self,state):
        self.state=state; self.state_until=time.monotonic()+3
        self.last_activity=time.monotonic(); self.update()
    def toggle_pause(self): self.paused=not self.paused
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.drag_offset=e.globalPosition().toPoint()-self.frameGeometry().topLeft()
            self.setCursor(Qt.ClosedHandCursor); e.accept()
    def mouseMoveEvent(self,e):
        if self.drag_offset is not None and e.buttons()&Qt.LeftButton:
            self.move(e.globalPosition().toPoint()-self.drag_offset); e.accept()
    def mouseReleaseEvent(self,e):
        if self.drag_offset is not None:
            self.drag_offset=None; self.setCursor(Qt.ArrowCursor); self.update()

def main():
    app=QApplication(sys.argv); app.setApplicationName(APP_NAME); app.setQuitOnLastWindowClosed(False)
    pet=Pet(); pet.show(); sys.exit(app.exec())

if __name__=="__main__": main()
