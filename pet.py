import sys, math, random, time
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QObject, Signal
from PySide6.QtGui import QPixmap, QAction, QActionGroup, QIcon, QPainter, QTransform, QFont, QColor, QCursor, QPen, QBrush, QPainterPath, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon, QMessageBox
from PySide6.QtCore import QSettings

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
        self.body_layer = QPixmap(resource_path("body_layer.png"))
        self.paw_images = [
            QPixmap(resource_path("left_paw_layer.png")),
            QPixmap(resource_path("right_paw_layer.png")),
        ]
        self.mouse_paw = QPixmap(resource_path("mouse_paw_layer.png"))
        self.mouse_image = QPixmap(resource_path("mouse_ref.png"))
        if (self.original.isNull() or self.body_layer.isNull()
                or any(paw.isNull() for paw in self.paw_images) or self.mouse_paw.isNull()
                or self.mouse_image.isNull()):
            QMessageBox.critical(None, "素材丢失", "吉娃娃分层素材不完整，请重新安装。")
            raise SystemExit(1)
        self.settings = QSettings("ChihuahuaDesktopPet", "IronTan")
        self.scale_factor = float(self.settings.value("petScale", 1.0))
        if self.scale_factor not in (0.7, 0.85, 1.0, 1.15, 1.3):
            self.scale_factor = 1.0
        self.resize(round(520*self.scale_factor), round(420*self.scale_factor))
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
        self.mouse_target = QPointF(82, 332)
        self.mouse_pos = QPointF(82, 332)
        self.breath_phase = random.uniform(0, math.tau)
        self.idle_sway_phase = random.uniform(0, math.tau)
        self.active_key = ""
        self.key_until = 0.0
        # Each front leg reaches from its shoulder; the body remains anchored.
        self.paw_reach = [QPointF(0, 0), QPointF(0, 0)]
        self.paw_reach_target = [QPointF(0, 0), QPointF(0, 0)]
        self.active_paw = 0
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

    def on_key(self,label):
        now=time.monotonic()
        label=label.upper()
        self.last_activity=now; self.active_key=label; self.key_until=now+.38
        kp=self.key_positions.get(label)
        if kp:
            shoulders=(QPointF(205,218), QPointF(265,218))
            side=0 if kp.x()<220 else 1
            self.active_paw=side
            shoulder=shoulders[side]
            self.paw_reach_target[side]=QPointF(kp.x()-shoulder.x(),kp.y()-shoulder.y())
            self.paw_reach_target[1-side]=QPointF(0,0)
        self.last_key_time=now; self.tap_side=1-self.tap_side; self.tap_until=now+.22
        self.state="typing"; self.state_until=now+.65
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
            self.mouse_target=QPointF(max(56,min(106,tx)),max(306,min(354,ty)))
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
        # Map the actual desktop cursor to a compact desk zone. The sprite
        # eases toward this target every frame; no opacity toggles or frame blinking.
        now = time.monotonic()
        current = (cursor.x(), cursor.y())
        if self.last_mouse_screen_pos is not None:
            dx = current[0] - self.last_mouse_screen_pos[0]
            dy = current[1] - self.last_mouse_screen_pos[1]
            if abs(dx) + abs(dy) > 1:
                self.mouse_delta = QPointF(max(-40, min(40, dx)), max(-30, min(30, dy)))
                self.mouse_target = QPointF(62.0 + nx * 38.0, 310.0 + ny * 43.0)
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
        # Smoothly interpolate the whole mouse sprite to eliminate jitter.
        self.mouse_pos += (self.mouse_target - self.mouse_pos) * 0.18
        if now>self.key_until:
            self.paw_reach_target=[QPointF(0,0),QPointF(0,0)]
        for i in range(2):
            self.paw_reach[i] += (self.paw_reach_target[i]-self.paw_reach[i])*.24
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
        """Draw a clean perspective keyboard from vector shapes (no raster cutout edges)."""
        # Outer chassis: dark graphite body with a subtle bevel.
        shell = QPolygonF([QPointF(105, 309), QPointF(414, 315),
                           QPointF(403, 382), QPointF(113, 377)])
        p.save()
        p.setPen(QPen(QColor("#17191d"), 2.0))
        p.setBrush(QColor("#34383e"))
        p.drawPolygon(shell)
        inner = QPolygonF([QPointF(111, 313), QPointF(408, 319),
                           QPointF(398, 376), QPointF(118, 371)])
        p.setPen(QPen(QColor("#555b63"), 1.0))
        p.setBrush(QColor("#22262c"))
        p.drawPolygon(inner)
        # Individual keys follow the same shallow perspective as the chassis.
        self.key_positions = {}
        rows = [
            (["ESC","1","2","3","4","5","6","7","8","9","0","-","="], 124, 319, 19.0, 8.0, 12.5, 8.0),
            (["Q","W","E","R","T","Y","U","I","O","P"], 130, 333, 23.0, 17.0, 12.5, 8.0),
            (["A","S","D","F","G","H","J","K","L"], 139, 347, 24.0, 18.0, 12.5, 8.0),
            (["Z","X","C","V","B","N","M"], 155, 361, 27.0, 19.0, 12.0, 8.0),
        ]
        for labels, x0, y, step, offset, kw, kh in rows:
            for i, label in enumerate(labels):
                x = x0 + i * step
                key_rect = QRectF(x, y + i * 0.12, kw, kh)
                pressed = label == self.active_key and time.monotonic() < self.key_until
                p.setPen(QPen(QColor("#111318"), 0.8))
                p.setBrush(QColor("#858b94") if pressed else QColor("#555c66"))
                p.drawRoundedRect(key_rect, 2.0, 2.0)
                p.setPen(QColor("#e4e7eb"))
                p.setFont(QFont("Arial", 5, QFont.Bold))
                p.drawText(key_rect, Qt.AlignCenter, label)
                self.key_positions[label] = QPointF(key_rect.center().x(), key_rect.center().y())
        # Modifier keys and spacebar complete the lower row.
        for label, rect in [
            ("CTRL", QRectF(145, 369, 31, 7)),
            ("ALT", QRectF(181, 370, 25, 7)),
            ("SPACE", QRectF(211, 370, 104, 7)),
            ("ALT", QRectF(320, 371, 25, 7)),
            ("CTRL", QRectF(349, 371, 34, 7)),
        ]:
            p.setPen(QPen(QColor("#111318"), 0.8))
            p.setBrush(QColor("#555c66"))
            p.drawRoundedRect(rect, 2.0, 2.0)
            self.key_positions[label] = QPointF(rect.center().x(), rect.center().y())
        p.setPen(QPen(QColor("#747b84"), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(118, 375), QPointF(397, 380))
        p.restore()

    def _draw_original_paws(self,p,dog):
        """Animate only paw pixels extracted from the supplied Chihuahua artwork."""
        anchors=(QPointF(dog.left()+414/1280*dog.width(),dog.top()+817/1199*dog.height()),
                 QPointF(dog.left()+741/1280*dog.width(),dog.top()+827/1199*dog.height()))
        for i,anchor in enumerate(anchors):
            reach=self.paw_reach[i]
            p.save()
            p.translate(anchor.x(),anchor.y())
            stretch=1.0+max(0.0,min(0.82,reach.y()/105.0))
            angle=max(-13.0,min(13.0,reach.x()*0.055))
            p.rotate(angle)
            p.scale(1.0,stretch)
            p.translate(-anchor.x(),-anchor.y())
            p.drawPixmap(dog,self.paw_images[i],QRectF(self.original.rect()))
            p.restore()

    def _draw_mouse(self,p):
        """Draw a fully opaque vector mouse; animate its position without fading/blinking."""
        mx, my = self.mouse_pos.x(), self.mouse_pos.y()
        p.save()
        p.setPen(QPen(QColor("#20242a"), 1.8))
        p.setBrush(QColor("#555d68"))
        body = QPainterPath()
        body.addRoundedRect(QRectF(mx-24, my-27, 48, 54), 21, 21)
        p.drawPath(body)
        p.setPen(QPen(QColor("#929aa5"), 1.2))
        p.drawLine(QPointF(mx, my-22), QPointF(mx, my-3))
        p.setPen(QPen(QColor("#171a1f"), 1.0))
        p.setBrush(QColor("#c4cbd3"))
        p.drawRoundedRect(QRectF(mx-2.5, my-19, 5, 10), 2, 2)
        # Paw reaches onto the mouse body by moving geometrically, never by alpha fading.
        reach = max(0.0, min(1.0, self.mouse_reach))
        if reach > 0.04:
            ext = 7.0 * reach
            p.setPen(QPen(QColor("#5b3828"), 1.0))
            p.setBrush(QColor("#b77b54"))
            p.drawEllipse(QRectF(mx-9, my-4-ext, 18, 15+ext))
            for i in range(3):
                p.drawEllipse(QRectF(mx-8+i*6, my-9-ext, 5, 8))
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
        # Scale the complete composition as one unit to preserve all relative positions.
        p.scale(self.scale_factor, self.scale_factor)
        # Keep the original Chihuahua body stationary while the front legs reach.
        now=time.monotonic()
        bob=math.sin(self.breath_phase)*.7
        sway=math.sin(self.idle_sway_phase)*.25 if self.state=="idle" else 0.0
        if self.state=="typing" and now<self.tap_until: bob-=.45
        elif self.state=="mouse" and self.mouse_reach>.1:
            bob-=.5*self.mouse_reach
        dog=QRectF(112+sway,85+bob,264,265)
        p.drawPixmap(dog,self.body_layer,QRectF(self.original.rect()))
        self._draw_keyboard(p)
        self._draw_original_paws(p,dog)
        self._draw_face_animation(p,dog)
        self._draw_mouse(p)
        # Key label floats briefly above the key row, without storing a typing history.
        if self.active_key and time.monotonic()<self.key_until:
            kp=self.key_positions.get(self.active_key,QPointF(220,300))
            label_rect=QRectF(kp.x()-20,kp.y()-30,40,17)
            p.setPen(QPen(QColor("#3A3127"),1)); p.setBrush(QColor(255,246,222,238))
            p.drawRoundedRect(label_rect,10,10)
            p.setFont(QFont("Microsoft YaHei UI",9,QFont.Bold))
            p.drawText(label_rect,Qt.AlignCenter,self.active_key)
        if self.state=="sleep":
            p.setPen(QColor("#4D4944")); p.setFont(QFont("Arial",12,QFont.Bold)); p.drawText(342,260,"Z z z")
        if time.monotonic()<self.bubble_until and self.bubble:
            p.setPen(QColor("#272727")); p.setBrush(QColor(255,248,225,238)); p.drawRoundedRect(QRectF(260,18,155,36),14,14)
            p.setFont(QFont("Microsoft YaHei UI",10,QFont.Bold)); p.drawText(QRectF(265,18,145,36),Qt.AlignCenter,self.bubble)
        p.end()

    def contextMenuEvent(self,event): self._menu().exec(event.globalPos())
    def _menu(self):
        m=QMenu(); title=QAction("铁包金吉娃娃",m); title.setEnabled(False); m.addAction(title); m.addSeparator()
        for label,state in [("坐好","idle"),("睡一会儿","sleep"),("开心一下","happy")]:
            a=QAction(label,m); a.triggered.connect(lambda checked=False,s=state:self.set_manual_state(s)); m.addAction(a)
        m.addSeparator()
        size_menu = m.addMenu("桌宠大小")
        size_group = QActionGroup(size_menu)
        size_group.setExclusive(True)
        for factor, label in ((0.7, "较小 · 70%"), (0.85, "偏小 · 85%"),
                              (1.0, "标准 · 100%"), (1.15, "偏大 · 115%"),
                              (1.3, "较大 · 130%")):
            action = QAction(label, size_menu)
            action.setCheckable(True)
            action.setChecked(abs(self.scale_factor-factor) < 0.001)
            size_group.addAction(action)
            size_menu.addAction(action)
            action.triggered.connect(lambda checked=False, value=factor: self.set_pet_scale(value))
        m.addSeparator()
        a=QAction("继续动画" if self.paused else "暂停动画",m); a.triggered.connect(self.toggle_pause); m.addAction(a)
        a=QAction("退出桌宠",m); a.triggered.connect(QApplication.quit); m.addAction(a)
        return m

    def set_pet_scale(self, factor):
        old_center = self.geometry().center()
        self.scale_factor = factor
        self.settings.setValue("petScale", factor)
        self.resize(round(520*factor), round(420*factor))
        self.move(old_center.x()-self.width()//2, old_center.y()-self.height()//2)
        self.update()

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
