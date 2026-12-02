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
        self.body_layer = QPixmap(resource_path("body_layer.png"))
        self.paw_images = [
            QPixmap(resource_path("left_paw_layer.png")),
            QPixmap(resource_path("right_paw_layer.png")),
        ]
        self.mouse_paw = QPixmap(resource_path("mouse_paw_layer.png"))
        if (self.original.isNull() or self.body_layer.isNull()
                or any(paw.isNull() for paw in self.paw_images) or self.mouse_paw.isNull()):
            QMessageBox.critical(None, "素材丢失", "吉娃娃分层素材不完整，请重新安装。")
            raise SystemExit(1)
        self.resize(520, 420)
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
        self.mouse_target = QPointF(92, 354)
        self.mouse_pos = QPointF(92, 354)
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
            self.mouse_target=QPointF(max(424,min(476,tx)),max(318,min(354,ty)))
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
        self.mouse_target = QPointF(68.0 + nx * 42.0, 338.0 + ny * 24.0)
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
        """A conventional full-size keyboard facing the Chihuahua, with spacebar nearest the viewer."""
        self.key_positions={}
        # Compact keyboard centered below the dog; mouse is placed on its LEFT as in the supplied reference.
        p.save()
        p.translate(135,75)
        p.scale(.82,.82)
        x0,y0,w,h=24,282,400,112

        # Low-profile case with a slightly raised rear edge: the dog sits behind it.
        shell=QPolygonF([
            QPointF(x0+7,y0), QPointF(x0+w-7,y0),
            QPointF(x0+w,y0+h), QPointF(x0,y0+h)
        ])
        p.setPen(QPen(QColor("#211F1D"),2))
        p.setBrush(QColor("#292725"))
        p.drawPolygon(shell)
        inner=QPolygonF([
            QPointF(x0+10,y0+4), QPointF(x0+w-10,y0+4),
            QPointF(x0+w-5,y0+h-5), QPointF(x0+5,y0+h-5)
        ])
        p.setPen(QPen(QColor("#625B53"),.8))
        p.setBrush(QColor("#45413C"))
        p.drawPolygon(inner)

        unit=12.0
        gap=2.0
        key_h=11.0
        top=y0+8
        left=x0+9

        def draw_key(label,x,y,kw=unit,kh=key_h):
            rect=QRectF(x,y,kw,kh)
            pressed=(label.upper()==self.active_key and time.monotonic()<self.key_until)
            p.setPen(QPen(QColor("#211E1B"),.65))
            p.setBrush(QColor("#E8BD7E") if pressed else QColor("#C9BDAE"))
            p.drawRoundedRect(rect,1.8,1.8)
            p.setPen(QColor("#302A25"))
            font_size=4
            p.setFont(QFont("Arial",font_size,QFont.Bold))
            p.drawText(rect,Qt.AlignCenter,label)
            self.key_positions[label.upper()]=QPointF(135+rect.center().x()*.82,75+rect.center().y()*.82)

        # Function row: standard Esc, F1-F12, Print / Scroll / Pause.
        xx=left
        draw_key("Esc",xx,top,18); xx+=24
        for i in range(1,13):
            if i in (5,9): xx+=5
            draw_key(f"F{i}",xx,top,unit); xx+=unit+gap
        xx+=4
        for label in ("Prt","Scr","Pau"):
            draw_key(label,xx,top,17); xx+=19

        # Four ordinary typing rows, with standard modifier widths.
        rows=[
            [("~",unit),("1",unit),("2",unit),("3",unit),("4",unit),("5",unit),("6",unit),("7",unit),("8",unit),("9",unit),("0",unit),("-",unit),("=",unit),("Bksp",28)],
            [("Tab",21),("Q",unit),("W",unit),("E",unit),("R",unit),("T",unit),("Y",unit),("U",unit),("I",unit),("O",unit),("P",unit),("[",unit),("]",unit),("\\",21)],
            [("Caps",25),("A",unit),("S",unit),("D",unit),("F",unit),("G",unit),("H",unit),("J",unit),("K",unit),("L",unit),(";",unit),("'",unit),("Enter",29)],
            [("Shift",31),("Z",unit),("X",unit),("C",unit),("V",unit),("B",unit),("N",unit),("M",unit),(",",unit),(".",unit),("/",unit),("Shift",31)]
        ]
        row_y=top+16
        main_width=222
        for ri,row in enumerate(rows):
            total=sum(width for _,width in row)+gap*(len(row)-1)
            xx=left+(main_width-total)/2
            for label,width in row:
                draw_key(label,xx,row_y+ri*14,width,12)
                xx+=width+gap

        # Navigation cluster, separated from the typing block.
        nav_x=left+235
        for i,label in enumerate(("Ins","Home","PgU","Del","End","PgD")):
            draw_key(label,nav_x+(i%3)*14,row_y+(i//3)*14,12,12)
        for label,x,y in (
            ("Up",nav_x+14,row_y+42),
            ("Left",nav_x,row_y+56),
            ("Down",nav_x+14,row_y+56),
            ("Right",nav_x+28,row_y+56)
        ):
            draw_key(label,x,y,12,12)

        # Numeric keypad: conventional 4-column arrangement, no overlapping macro keys.
        num_x=left+285
        num_rows=[
            [("Num",12),("/",12),("*",12),("-",12)],
            [("7",12),("8",12),("9",12),("+",12)],
            [("4",12),("5",12),("6",12),("+",12)],
            [("1",12),("2",12),("3",12),("Ent",12)],
            [("0",26),(".",12),("Ent",12)]
        ]
        for ri,row in enumerate(num_rows):
            xx=num_x
            for ci,(label,width) in enumerate(row):
                if label=="+" and ri==2:
                    draw_key(label,xx,row_y+ri*14,12,26)
                elif label=="Ent" and ri==3:
                    draw_key(label,xx,row_y+ri*14,12,26)
                elif label=="+" and ri==1:
                    draw_key(label,xx,row_y+ri*14,12,12)
                elif label=="Ent" and ri==4:
                    continue
                else:
                    draw_key(label,xx,row_y+ri*14,width,12)
                xx+=width+gap

        # Spacebar and bottom modifiers sit nearest the viewer.
        bottom_y=top+16+4*14
        bottom=[("Ctrl",22),("Win",18),("Alt",18),("Space",88),("Alt",18),("Fn",18),("Ctrl",22)]
        total=sum(width for _,width in bottom)+gap*(len(bottom)-1)
        xx=left+(main_width-total)/2
        for label,width in bottom:
            draw_key(label,xx,bottom_y,width,12)
            xx+=width+gap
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
        """Mouse with a paw resting over it; pointer movement carries both together."""
        x,y=self.mouse_pos.x(),self.mouse_pos.y()
        angle=max(-12,min(12,self.mouse_delta.x()*.22))*self.mouse_reach
        p.save()
        p.translate(x,y); p.rotate(angle)
        p.setPen(QPen(QColor('#292725'),2,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        p.setBrush(QColor('#6D6963'))
        body=QPainterPath()
        body.moveTo(0,-22); body.cubicTo(-14,-22,-18,-12,-18,2)
        body.cubicTo(-18,17,-9,23,0,23); body.cubicTo(10,23,18,16,18,2)
        body.cubicTo(18,-12,14,-22,0,-22); body.closeSubpath()
        p.drawPath(body)
        p.setPen(QPen(QColor('#D0C1AC'),1.5)); p.drawLine(QPointF(0,-20),QPointF(0,-5))
        p.setPen(Qt.NoPen); p.setBrush(QColor('#DCC7A8'))
        p.drawRoundedRect(QRectF(-2.5,-17,5,7),2,2)
        # Reuse a crop of the same original paw artwork; no mouse-paw redraw.
        if self.mouse_reach>.08:
            p.drawPixmap(QRectF(-12,-4,24,22),self.mouse_paw,QRectF(self.mouse_paw.rect()))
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
        # Keep the original Chihuahua body stationary while the front legs reach.
        now=time.monotonic()
        bob=math.sin(self.breath_phase)*.7
        sway=math.sin(self.idle_sway_phase)*.25 if self.state=="idle" else 0.0
        if self.state=="typing" and now<self.tap_until: bob-=.45
        elif self.state=="mouse" and self.mouse_reach>.1:
            bob-=.5*self.mouse_reach
            sway=max(-1.5,min(1.5,(self.mouse_pos.x()-92)*.05))
        dog=QRectF(112+sway,2+bob,264,265)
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
