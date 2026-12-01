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
        self.resize(440, 405)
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
            shoulders=(QPointF(197,211), QPointF(251,211))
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
        self.key_positions={}
        # 108-key full-size layout: standard 104 keys plus four macro keys.
        x0,y0=38,278
        p.setPen(QPen(QColor('#292725'),2)); p.setBrush(QColor('#34312E'))
        p.drawRoundedRect(QRectF(x0,y0,364,112),7,7)
        p.setPen(QPen(QColor('#5B554E'),.8)); p.setBrush(QColor('#514B44'))
        p.drawRoundedRect(QRectF(x0+3,y0+3,358,106),5,5)
        def key(label,x,y,w=9.2,h=9.0):
            rect=QRectF(x,y,w,h)
            pressed=(label.upper()==self.active_key and time.monotonic()<self.key_until)
            p.setPen(QPen(QColor('#211F1D'),.65))
            p.setBrush(QColor('#E7BE80') if pressed else QColor('#B5A99A'))
            p.drawRoundedRect(rect,1.5,1.5)
            p.setPen(QColor('#302A25')); p.setFont(QFont('Arial',4 if len(label)>3 else 5,QFont.Bold))
            p.drawText(rect,Qt.AlignCenter,label)
            self.key_positions[label.upper()]=QPointF(rect.center().x(),rect.center().y())
        # 16 function/system keys.
        fx=44
        for label in ['Esc']+[f'F{i}' for i in range(1,13)]+['Prt','Scr','Pau']:
            key(label,fx,y0+7,8.5,7.5); fx+=10.1
        # 61 alphanumeric keys in five staggered rows.
        rows=[
            ['~','1','2','3','4','5','6','7','8','9','0','-','=','Bksp'],
            ['Tab','Q','W','E','R','T','Y','U','I','O','P','[',']',chr(92)],
            ['Caps','A','S','D','F','G','H','J','K','L',';',chr(39),'Enter'],
            ['Shift','Z','X','C','V','B','N','M',',','.','/','Shift'],
            ['Ctrl','Win','Alt','Space','Alt','Fn','Menu','Ctrl']
        ]
        widths={'Bksp':16,'Tab':13,'Caps':16,'Enter':16,'Shift':19,'Space':48}
        row_y=y0+20
        for ri,row in enumerate(rows):
            total=sum(widths.get(v,9.2) for v in row)+1.1*(len(row)-1)
            xx=46+(174-total)/2
            for label in row:
                ww=widths.get(label,9.2); key(label,xx,row_y+ri*13,ww,10); xx+=ww+1.1
        # 10 navigation/arrow keys.
        nav_x=260
        for i,label in enumerate(['Ins','Home','PgU','Del','End','PgD']):
            key(label,nav_x+(i%3)*10.2,row_y+(i//3)*13,9.2,10)
        for label,x,y in [('Up',nav_x+10.2,row_y+39),('Left',nav_x,row_y+52),('Down',nav_x+10.2,row_y+52),('Right',nav_x+20.4,row_y+52)]:
            key(label,x,y,9.2,10)
        # 17 numeric keypad keys.
        num_x=302
        num_rows=[['Num','/','*'],['7','8','9'],['4','5','6'],['1','2','3'],['0','.','Ent']]
        for ri,row in enumerate(num_rows):
            for ci,label in enumerate(row): key(label,num_x+ci*10.2,row_y+ri*13,9.2,10)
        key('-',num_x+30.6,row_y,9.2,10)
        key('+',num_x+30.6,row_y+13,9.2,23)
        key('Ent',num_x+30.6,row_y+39,9.2,23)
        # Four macro keys complete the 108-key count.
        for i,label in enumerate(['M1','M2','M3','M4']):
            key(label,218+i*10.2,y0+7,9.2,7.5)

    def _draw_reaching_paws(self,p):
        # Continuous rounded foreleg strokes connect shoulder to the target key.
        shoulders=(QPointF(197,211),QPointF(251,211))
        for i,shoulder in enumerate(shoulders):
            reach=self.paw_reach[i]
            if reach.manhattanLength()<2:
                continue
            end=shoulder+reach
            bend=QPointF((shoulder.x()+end.x())*.5+(-7 if i==0 else 7),
                         (shoulder.y()+end.y())*.5-4)
            path=QPainterPath(shoulder); path.quadTo(bend,end)
            p.save()
            p.setPen(QPen(QColor('#563A2B'),15,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)); p.drawPath(path)
            p.setPen(QPen(QColor('#BD875B'),11,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)); p.drawPath(path)
            p.setPen(QPen(QColor('#D5A477'),2,Qt.SolidLine,Qt.RoundCap)); p.drawLine(shoulder,end)
            p.setPen(QPen(QColor('#4B3026'),1)); p.setBrush(QColor('#76503A'))
            p.drawEllipse(QRectF(end.x()-7,end.y()-4.5,14,9))
            p.restore()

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
        # Keep the original Chihuahua body stationary while the front legs reach.
        now=time.monotonic()
        bob=math.sin(self.breath_phase)*.7
        sway=math.sin(self.idle_sway_phase)*.25 if self.state=="idle" else 0.0
        if self.state=="typing" and now<self.tap_until: bob-=.45
        elif self.state=="mouse" and self.mouse_reach>.1:
            bob-=.5*self.mouse_reach
            sway=max(-1.5,min(1.5,(self.mouse_pos.x()-372)*.05))
        dog=QRectF(88+sway,2+bob,264,265)
        p.drawPixmap(dog,self.original,QRectF(self.original.rect()))
        self._draw_keyboard(p)
        self._draw_reaching_paws(p)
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
