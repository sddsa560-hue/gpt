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
    """A Chihuahua at a miniature desk. The original dog image is always drawn as one intact sprite."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.original = QPixmap(resource_path("a6451fb3-158c-4089-914c-857a3a529295.png"))
        if self.original.isNull():
            QMessageBox.critical(None, "素材丢失", "找不到吉娃娃图片素材，请重新安装。")
            raise SystemExit(1)
        # Paw sprites are cropped from the original illustration and masked to its own contours.
        self.paw_left = self._make_paw_sprite(QRectF(300,850,330,250), 'left')
        self.paw_right = self._make_paw_sprite(QRectF(680,850,330,250), 'right')
        self.resize(440, 360)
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
        self.mouse_target = QPointF(372, 286)
        self.mouse_pos = QPointF(372, 286)
        self.breath_phase = random.uniform(0, math.tau)
        self.idle_sway_phase = random.uniform(0, math.tau)
        self.active_key = ""
        self.key_until = 0.0
        self.active_paw = -1
        self.paw_home = [QPointF(181,236), QPointF(258,236)]
        self.paw_pos = [QPointF(self.paw_home[0]), QPointF(self.paw_home[1])]
        self.paw_target = [QPointF(self.paw_home[0]), QPointF(self.paw_home[1])]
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
        # Keyboard events use pynput. Mouse animation does NOT depend on a
        # global pynput hook; animate() polls QCursor.pos() directly instead.
        self.keyboard_listener = None
        self.mouse_listener = None
        try:
            from pynput import keyboard
            def key_down(key):
                try:
                    label = key.char if key.char else str(key).replace("Key.", "").upper()
                except Exception:
                    label = str(key).replace("Key.", "").upper()
                self.bridge.key_pressed.emit(label[:12])
            self.keyboard_listener = keyboard.Listener(on_press=key_down)
            self.keyboard_listener.daemon = True
            self.keyboard_listener.start()
        except Exception as exc:
            self.listener_error = str(exc)

    def _make_paw_sprite(self, crop_rect, side):
        src=self.original.copy(crop_rect.toRect())
        mask=QPixmap(src.size()); mask.fill(Qt.transparent)
        mp=QPainter(mask); mp.setRenderHint(QPainter.Antialiasing)
        mp.setPen(Qt.NoPen); mp.setBrush(QColor(255,255,255,255))
        path=QPainterPath()
        if side=='left':
            path.moveTo(8,75); path.cubicTo(38,25,105,10,175,35); path.cubicTo(245,58,300,130,315,190); path.cubicTo(325,232,285,249,225,249); path.cubicTo(145,250,48,246,18,215); path.cubicTo(-2,185,-5,115,8,75)
        else:
            path.moveTo(12,75); path.cubicTo(42,25,112,8,180,34); path.cubicTo(250,58,305,130,320,190); path.cubicTo(328,230,286,249,225,249); path.cubicTo(145,250,48,246,18,215); path.cubicTo(-2,185,-5,115,12,75)
        path.closeSubpath(); mp.drawPath(path); mp.end()
        out=QPixmap(src.size()); out.fill(Qt.transparent)
        op=QPainter(out); op.drawPixmap(0,0,src); op.setCompositionMode(QPainter.CompositionMode_DestinationIn); op.drawPixmap(0,0,mask); op.end()
        return out

    def on_key(self,label):
        now=time.monotonic()
        self.last_activity=now; self.active_key=label; self.key_until=now+.42
        kp=self.key_positions.get(label.upper())
        if kp:
            side=0 if label.upper() in 'QWERTASDFGZXCVB' else 1
            self.active_paw=side
            self.paw_target[side]=QPointF(kp.x(),kp.y()+11)
            self.paw_target[1-side]=QPointF(self.paw_home[1-side])
        self.last_key_time=now; self.tap_side=1-self.tap_side; self.tap_until=now+.26
        self.state="typing"; self.state_until=now+.8
        self.frame_index=(self.frame_index+1)%4
        self.bubble_until=0
        self.update()

    def on_global_mouse(self,x,y):
        now=time.monotonic()
        if self.last_mouse_screen_pos:
            dx=x-self.last_mouse_screen_pos[0]; dy=y-self.last_mouse_screen_pos[1]
            self.mouse_delta=QPointF(max(-40,min(40,dx)),max(-30,min(30,dy)))
        self.last_mouse_screen_pos=(x,y)
        self.mouse_screen_pos=(x,y)
        self.last_mouse_activity=now; self.last_activity=now
        if self.mouse_delta.manhattanLength()>1:
            tx=self.mouse_target.x()+max(-24,min(24,dx))*.16
            ty=self.mouse_target.y()+max(-20,min(20,dy))*.14
            self.mouse_target=QPointF(max(322,min(382,tx)),max(266,min(315,ty)))
            self.mouse_reach=1.0
            self.state="mouse"; self.state_until=now+.55
        self.update()

    def _make_tray(self):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(QIcon(self.original),self)
            self.tray.setContextMenu(self._menu()); self.tray.setToolTip(APP_NAME); self.tray.show()

    def _say(self,text,seconds=2):
        self.bubble=text; self.bubble_until=time.monotonic()+seconds

    def _poll_cursor_for_mouse(self):
        # Map the real Windows cursor position to a clearly visible desk area.
        # Polling avoids silent pynput mouse-hook failures and tiny delta drift.
        cursor = QCursor.pos()
        screen = QApplication.screenAt(cursor) or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.geometry()
        nx = 0.0 if area.width() <= 1 else (cursor.x() - area.left()) / float(area.width() - 1)
        ny = 0.0 if area.height() <= 1 else (cursor.y() - area.top()) / float(area.height() - 1)
        nx = max(0.0, min(1.0, nx))
        ny = max(0.0, min(1.0, ny))
        # Keep the illustrated mouse to the right of the keyboard, but let it
        # travel a visible 52 x 18 px range as the real pointer moves.
        self.mouse_target = QPointF(346.0 + nx * 52.0, 278.0 + ny * 18.0)
        now = time.monotonic()
        current = (cursor.x(), cursor.y())
        if self.last_mouse_screen_pos is not None:
            dx = current[0] - self.last_mouse_screen_pos[0]
            dy = current[1] - self.last_mouse_screen_pos[1]
            if abs(dx) + abs(dy) > 1:
                self.mouse_delta = QPointF(max(-40, min(40, dx)), max(-30, min(30, dy)))
                self.last_mouse_activity = now
                self.last_activity = now
                self.mouse_reach = 1.0
                self.state = "mouse"
                self.state_until = now + .42
        self.last_mouse_screen_pos = current

    def animate(self):
        if self.paused or self.drag_offset is not None: return
        self._poll_cursor_for_mouse()
        now=time.monotonic(); self.tick+=1
        if now>self.state_until and self.state not in ("sleep","idle"):
            self.state="idle"
        if now-self.last_activity>IDLE_SLEEP_SECONDS and self.state=="idle":
            self.state="sleep"
        # The mouse paw eases back naturally when the user's pointer stops.
        target=1.0 if now-self.last_mouse_activity<.22 and self.state=="mouse" else 0.0
        self.mouse_reach += (target-self.mouse_reach)*.12
        self.mouse_pos += (self.mouse_target-self.mouse_pos)*.34
        self.breath_phase += .055
        self.idle_sway_phase += .026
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
        self.key_positions={}
        # Compact keyboard sits under the original front paws.
        x0,y0,w,h=112,247,185,49
        shell=QPolygonF([QPointF(x0,y0),QPointF(x0+w-8,y0),QPointF(x0+w,y0+h-5),QPointF(x0+5,y0+h-5)])
        p.setPen(QPen(QColor('#34302D'),2)); p.setBrush(QColor('#373431')); p.drawPolygon(shell)
        rows=[['Q','W','E','R','T','Y','U','I','O','P'],['A','S','D','F','G','H','J','K','L'],['Z','X','C','V','B','N','M']]
        for ri,row in enumerate(rows):
            keyw=13; gap=3; roww=len(row)*keyw+(len(row)-1)*gap
            left=x0+(w-roww)/2+ri*1.5
            for ci,label in enumerate(row):
                xx=left+ci*(keyw+gap); yy=y0+4+ri*13
                rect=QRectF(xx,yy,keyw,10)
                pressed=(label==self.active_key and time.monotonic()<self.key_until)
                self.key_positions[label]=QPointF(xx+keyw/2,yy+5)
                p.setPen(QPen(QColor('#201F1E'),.7)); p.setBrush(QColor('#E4C18A') if pressed else QColor('#A49A8D'))
                p.drawRoundedRect(rect,2,2); p.setPen(QColor('#302B26')); p.setFont(QFont('Arial',6,QFont.Bold)); p.drawText(rect,Qt.AlignCenter,label)
        p.setPen(Qt.NoPen); p.setBrush(QColor('#A49A8D')); p.drawRoundedRect(QRectF(x0+62,y0+44,62,3),2,2)

    def _draw_paws(self,p):
        if time.monotonic()>self.key_until:
            self.paw_target=[QPointF(self.paw_home[0]),QPointF(self.paw_home[1])]
            self.active_paw=-1
        for i in (0,1):
            self.paw_pos[i]+=(self.paw_target[i]-self.paw_pos[i])*.38
            sprite=self.paw_left if i==0 else self.paw_right
            p.save(); p.translate(self.paw_pos[i]); p.drawPixmap(QRectF(-31,-24,62,47),sprite,QRectF(sprite.rect())); p.restore()

    def _draw_mouse(self,p):
        # The illustrated mouse follows real global pointer deltas with eased motion.
        x,y=self.mouse_pos.x(),self.mouse_pos.y()
        angle=max(-12,min(12,self.mouse_delta.x()*.22))*self.mouse_reach
        p.save()
        p.translate(x,y)
        p.rotate(angle)
        p.setPen(QPen(QColor('#292725'),2,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        p.setBrush(QColor('#6D6963'))
        body=QPainterPath()
        body.moveTo(0,-24)
        body.cubicTo(-14,-24,-18,-14,-18,1)
        body.cubicTo(-18,18,-9,25,0,25)
        body.cubicTo(10,25,18,17,18,1)
        body.cubicTo(18,-14,14,-24,0,-24)
        body.closeSubpath()
        p.drawPath(body)
        p.setPen(QPen(QColor('#D0C1AC'),1.5))
        p.drawLine(QPointF(0,-22),QPointF(0,-6))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#DCC7A8'))
        p.drawRoundedRect(QRectF(-2.5,-19,5,8),2,2)
        if self.mouse_reach>.35:
            p.setPen(QPen(QColor(226,205,170,170),1.5,Qt.DashLine,Qt.RoundCap))
            p.drawLine(QPointF(-29,0),QPointF(-35,4))
            p.drawLine(QPointF(29,0),QPointF(35,4))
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
        p=QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(),QColor(0,0,0,0))
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        # Keep the dog, forelegs and paws in one uninterrupted image.
        # A tiny whole-body weight shift suggests interaction without detached limbs.
        now=time.monotonic()
        bob=math.sin(self.breath_phase)*1.15
        sway=math.sin(self.idle_sway_phase)*.45 if self.state=="idle" else 0.0
        if self.state=="typing" and now<self.tap_until:
            bob-=1.15 if self.tap_side==0 else .35
        elif self.state=="mouse" and self.mouse_reach>.1:
            bob-=.8*self.mouse_reach
            # Move/lean the WHOLE original Chihuahua sprite together. No paw cutouts.
            sway=max(-3.0,min(3.0,(self.mouse_pos.x()-372)*.10))
        dog=QRectF(88+sway,2+bob,264,265)
        p.save()
        p.translate(220,250)
        p.rotate(sway*.55)
        p.translate(-220,-250)
        p.drawPixmap(dog,self.original,QRectF(self.original.rect()))
        p.restore()
        self._draw_keyboard(p)
        self._draw_paws(p)
        self._draw_face_animation(p,dog)
        self._draw_mouse(p)
        # Key label floats briefly above the key row, without storing a typing history.
        if self.active_key and time.monotonic()<self.key_until:
            kp=self.key_positions.get(self.active_key,QPointF(180,285))
            label_rect=QRectF(kp.x()-20,kp.y()-30,40,17)
            p.setPen(QPen(QColor("#3A3127"),1)); p.setBrush(QColor(255,246,222,238))
            p.drawRoundedRect(label_rect,10,10)
            p.setFont(QFont("Microsoft YaHei UI",9,QFont.Bold))
            p.drawText(label_rect,Qt.AlignCenter,self.active_key)
        if self.state=="sleep":
            p.setPen(QColor("#4D4944")); p.setFont(QFont("Arial",12,QFont.Bold)); p.drawText(342,260,"Z z z")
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
