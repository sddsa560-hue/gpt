import sys, math, random, time, ctypes, threading, tempfile
from ctypes import wintypes
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QRect, QRectF, QPointF, QObject, Signal
from PySide6.QtGui import QPixmap, QImage, QAction, QActionGroup, QIcon, QPainter, QTransform, QFont, QColor, QCursor, QPen, QBrush, QPainterPath, QPolygonF, QLinearGradient
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon, QMessageBox
from PySide6.QtCore import QSettings

APP_NAME = "铁包金吉娃娃桌宠"
IDLE_SLEEP_SECONDS = 90

def resource_path(relative):
    root = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)
    return str(Path(root) / relative)

def _smoke_log(*items):
    line = " ".join(str(item) for item in items)
    try:
        if sys.stdout is not None:
            print(*items, flush=True)
    except Exception:
        pass
    try:
        log_path = Path(tempfile.gettempdir()) / "ChihuahuaDesktopPet-smoke.log"
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
    except Exception:
        pass


class InputBridge(QObject):
    key_pressed = Signal(str)
    mouse_moved = Signal(int, int)
    animation_tick = Signal()


class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", wintypes.BYTE), ("BlendFlags", wintypes.BYTE),
                ("SourceConstantAlpha", wintypes.BYTE), ("AlphaFormat", wintypes.BYTE)]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class Pet(QWidget):
    """A Chihuahua at a miniature desk. The original dog image is always drawn as one intact sprite."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)
        # Keep Qt's normal backing-store erase/composition path for this
        # translucent top-level window; WA_NoSystemBackground can expose a
        # one-frame transparent surface during rapid Windows repaints.
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        # On Windows the desktop pet is drawn only through a single native
        # layered surface. Disable Qt backing-store paints so they cannot
        # replace the native frame with a transient transparent buffer.
        if sys.platform == "win32":
            self.setUpdatesEnabled(False)
        self._layered_present_pending = False
        self._layered_present_count = 0
        self._layered_last_present_ok = False
        self._layered_last_present_error = None
        self._last_frame_alpha_samples = ()
        self._last_frame_size = (0, 0)
        # Reuse one top-down DIB surface for every Windows frame. Recreating
        # GDI objects 25 times per second adds avoidable churn and stutter.
        self._layered_memory_dc = None
        self._layered_dib = None
        self._layered_previous_bitmap = None
        self._layered_bits = None
        self._layered_bitmap_size = (0, 0)
        self._last_render_seconds = 0.0
        self._last_present_seconds = 0.0
        self._last_image_setup_seconds = 0.0
        self._last_scene_draw_seconds = 0.0
        self._last_painter_end_seconds = 0.0
        self._last_alpha_sample_seconds = 0.0
        self._smoke_capture_path = None
        self._smoke_capture_error = None
        self._animation_timeout_count = 0
        self._animation_emit_count = 0
        self._animation_thread_exception = None
        self._animation_early_return_count = 0
        self._animation_exception = None
        self.original = QPixmap(resource_path("a6451fb3-158c-4089-914c-857a3a529295.png"))
        self.body_layer = QPixmap(resource_path("body_layer.png"))
        self.paw_images = [
            QPixmap(resource_path("left_paw_layer.png")),
            QPixmap(resource_path("right_paw_layer.png")),
        ]
        self.mouse_paw = QPixmap(resource_path("mouse_paw_layer.png"))
        self.mouse_image = QPixmap(resource_path("mouse_ref.png"))
        self.keyboard_ref = QPixmap(resource_path("keyboard_ref.png"))
        self.foreleg_image = QPixmap(resource_path("front_arm.png"))
        if (self.original.isNull() or self.body_layer.isNull()
                or any(paw.isNull() for paw in self.paw_images) or self.mouse_paw.isNull()
                or self.mouse_image.isNull() or self.keyboard_ref.isNull()
                or self.foreleg_image.isNull()):
            QMessageBox.critical(None, "素材丢失", "吉娃娃分层素材不完整，请重新安装。")
            raise SystemExit(1)

        # Cache all frequently drawn character layers close to their final
        # desktop-pet size. Re-scaling 1312x1199 images on every animation
        # frame caused multi-second first-frame stalls on some Windows hosts.
        self.sprite_cache_size = (343, 345)  # enough for the largest 130% size
        cache_w, cache_h = self.sprite_cache_size
        self.body_layer = self.body_layer.scaled(
            cache_w, cache_h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation
        )
        # Keep only the true paw silhouettes in the animated paw sprites.
        # The source layers are full-canvas masks; drawing those full canvases
        # at the moving wrist shifts the tiny paw pixels and creates detached blocks.
        scaled_paws = [
            paw.scaled(cache_w, cache_h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            for paw in self.paw_images
        ]
        self.paw_images = [
            scaled_paws[0].copy(QRect(124, 283, 45, 31)),
            scaled_paws[1].copy(QRect(182, 283, 45, 31)),
        ]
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
        self.keyboard_cache = None
        self._build_keyboard_cache()
        self.bridge = InputBridge()
        self.bridge.key_pressed.connect(self.on_key)
        self.bridge.mouse_moved.connect(self.on_global_mouse)
        self._start_input_listeners()
        # Drive frame cadence from a small daemon clock thread and marshal each
        # tick to the GUI thread via a queued Qt signal. This avoids relying on a
        # flaky Windows GUI-runner QTimer delivery path; all drawing remains GUI-only.
        self._animation_interval_ms = 40
        self._animation_clock_active = True
        self._animation_stop_event = threading.Event()
        self.bridge.animation_tick.connect(self._on_animation_timeout, Qt.QueuedConnection)
        self._animation_thread = threading.Thread(
            target=self._animation_clock_loop,
            name="ChihuahuaAnimationClock",
            daemon=True,
        )
        self._animation_thread.start()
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
        raw_label=label.upper()
        aliases={
            "BACKSPACE":"⌫", "SHIFT_L":"SHIFT", "SHIFT_R":"SHIFT",
            "CTRL_L":"CTRL", "CTRL_R":"CTRL", "ALT_L":"ALT", "ALT_R":"ALT",
            "CAPS_LOCK":"CAPS", "RETURN":"ENTER",
        }
        label=aliases.get(raw_label, raw_label)
        self.last_activity=now
        self.active_key=label
        self.key_until=now+.38
        kp=self.key_positions.get(label)
        if kp:
            # The reference animation alternates paws for consecutive keystrokes,
            # rather than assigning a paw solely from the key's horizontal position.
            shoulders=(QPointF(205,218), QPointF(265,218))
            side=self.tap_side
            self.active_paw=side
            shoulder=shoulders[side]
            home=(QPointF(224,313), QPointF(284,313))[side]
            self.paw_reach_target[side]=QPointF(kp.x()-home.x(),kp.y()-home.y())
            self.paw_reach_target[1-side]=QPointF(0,0)
        self.tap_side=1-self.tap_side
        self.last_key_time=now
        self.tap_until=now+.22
        self.state="typing"
        self.state_until=now+.65
        self.frame_index=(self.frame_index+1)%4
        self.bubble_until=0
        self._request_render()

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
        self._request_render()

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
            # Ignore tiny 1-pixel cursor noise from Windows pointer rounding.
            # Without this dead zone, the desk can repeatedly re-enter its active
            # state as the cursor settles, making both sprites appear to flash.
            if (dx * dx + dy * dy) >= 9:
                self.mouse_delta = QPointF(max(-40, min(40, dx)), max(-30, min(30, dy)))
                self.mouse_target = QPointF(62.0 + nx * 38.0, 310.0 + ny * 43.0)
                self.last_mouse_activity = now
                self.last_activity = now
                self.mouse_reach = 1.0
                self.state = "mouse"
                self.state_until = now + .42
        self.last_mouse_screen_pos = current

    def _animation_clock_loop(self):
        interval = self._animation_interval_ms / 1000.0
        next_tick = time.monotonic() + interval
        while not self._animation_stop_event.wait(max(0.0, next_tick - time.monotonic())):
            try:
                self._animation_emit_count += 1
                self.bridge.animation_tick.emit()
            except Exception as exc:
                self._animation_thread_exception = repr(exc)
                break
            next_tick += interval
            now = time.monotonic()
            if next_tick < now - interval:
                next_tick = now + interval

    def _stop_animation_worker(self):
        self._animation_clock_active = False
        self._animation_stop_event.set()
        worker = getattr(self, "_animation_thread", None)
        if worker and worker.is_alive() and threading.current_thread() is not worker:
            worker.join(timeout=1.0)

    def _on_animation_timeout(self):
        if not self._animation_clock_active:
            return
        self._animation_timeout_count += 1
        try:
            self.animate()
        except Exception as exc:
            self._animation_exception = repr(exc)
            self._request_render()

    def animate(self):
        if self.paused or self.drag_offset is not None:
            self._animation_early_return_count += 1
            return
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
        # Stop exactly instead of asymptotically drifting through sub-pixel positions.
        # Tiny fractional repaint changes were making the stationary mouse shimmer.
        mouse_error = self.mouse_target - self.mouse_pos
        if abs(mouse_error.x()) < 0.55 and abs(mouse_error.y()) < 0.55:
            self.mouse_pos = QPointF(round(self.mouse_target.x() * 4) / 4,
                                     round(self.mouse_target.y() * 4) / 4)
        else:
            self.mouse_pos += mouse_error * 0.24
        if now>self.key_until:
            self.paw_reach_target=[QPointF(0,0),QPointF(0,0)]
        # In mouse mode the left foreleg follows the eased desktop-mouse sprite.
        # Its shoulder remains anchored to the Chihuahua body, so the arm never
        # appears as a detached paw floating beside the mouse.
        if self.state=="mouse" and self.mouse_reach>.08:
            left_shoulder=QPointF(205,218)
            self.paw_reach_target[0]=self.mouse_pos-QPointF(224,313)
            self.paw_reach_target[1]=QPointF(0,0)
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
        self._request_render()

    def _build_keyboard_cache(self):
        image = QImage(520, 420, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        # Build the hit-map from the reference keyboard geometry, then replace
        # the hand-drawn approximation with the exact keyboard pixels extracted
        # from the supplied reference video (same perspective and orientation).
        self._draw_keyboard(painter)
        painter.setCompositionMode(QPainter.CompositionMode_Clear)
        painter.fillRect(QRectF(92, 302, 332, 82), Qt.transparent)
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        painter.drawPixmap(QRectF(100, 308, 312, 67), self.keyboard_ref, QRectF(self.keyboard_ref.rect()))
        painter.end()
        self.keyboard_cache = QPixmap.fromImage(image)

    def _draw_keyboard(self,p):
        """Draw the static keyboard once; animation frames reuse its cached pixmap."""
        p.save()
        # The reference is a shallow trapezoid: narrow at the back, broad at the front.
        outer = QPolygonF([
            QPointF(123, 309), QPointF(390, 311),
            QPointF(408, 373), QPointF(105, 373)
        ])
        p.setPen(QPen(QColor("#17191b"), 1.8))
        p.setBrush(QColor("#25282b"))
        p.drawPolygon(outer)
        # Dark front lip gives the case the same thin, beveled profile as the GIF.
        lip = QPolygonF([
            QPointF(108, 367), QPointF(405, 367),
            QPointF(408, 373), QPointF(105, 373)
        ])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#111315"))
        p.drawPolygon(lip)
        deck = QPolygonF([
            QPointF(126, 312), QPointF(387, 314),
            QPointF(400, 365), QPointF(113, 365)
        ])
        p.setPen(QPen(QColor("#85817a"), 0.65))
        p.setBrush(QColor("#d8d4ca"))
        p.drawPolygon(deck)

        self.key_positions = {}
        rows = [
            (["ESC","1","2","3","4","5","6","7","8","9","0","-","=","⌫"], 129, 315, 18.0, 5.5, 16.2, 8.2),
            (["TAB","Q","W","E","R","T","Y","U","I","O","P","[","]"], 127, 325, 19.1, 5.8, 17.0, 8.1),
            (["CAPS","A","S","D","F","G","H","J","K","L",";","'"], 125, 335, 20.4, 6.0, 18.0, 8.1),
            (["SHIFT","Z","X","C","V","B","N","M",",",".","/"], 120, 345, 22.1, 6.4, 19.2, 8.0),
        ]
        for row_index, (labels, x0, y0, step, skew, kw, kh) in enumerate(rows):
            for i, label in enumerate(labels):
                x = x0 + i * step
                y = y0 + i * (0.12 if row_index < 2 else 0.16)
                # Slightly tapered keycaps follow the keyboard's perspective.
                poly = QPolygonF([
                    QPointF(x, y), QPointF(x + kw, y + 0.08),
                    QPointF(x + kw + 1.1, y + kh), QPointF(x - 0.7, y + kh - 0.05)
                ])
                accent = label in ("ESC", "ENTER", "SHIFT")
                p.setPen(QPen(QColor("#aaa69d"), 0.45))
                p.setBrush(QColor("#d8b66d") if accent else QColor("#f5f2e9"))
                p.drawPolygon(poly)
                p.setPen(QColor("#4b4944"))
                p.setFont(QFont("Arial", 4, QFont.Bold))
                p.drawText(QRectF(x, y+0.3, kw, kh-0.3), Qt.AlignCenter, label if len(label) <= 3 else label[:2])
                self.key_positions[label] = QPointF(x + kw/2, y + kh/2)

        # Bottom modifier row and long space bar.
        bottom = [
            ("CTRL", QRectF(120, 355, 28, 7.2)),
            ("FN", QRectF(149, 355, 19, 7.2)),
            ("WIN", QRectF(170, 355, 20, 7.2)),
            ("ALT", QRectF(192, 355, 20, 7.2)),
            ("SPACE", QRectF(214, 355, 105, 7.2)),
            ("ALT", QRectF(321, 355, 20, 7.2)),
            ("FN", QRectF(343, 355, 19, 7.2)),
            ("CTRL", QRectF(364, 355, 29, 7.2)),
        ]
        for label, r in bottom:
            poly = QPolygonF([
                QPointF(r.left(), r.top()), QPointF(r.right(), r.top()+0.1),
                QPointF(r.right()+0.8, r.bottom()), QPointF(r.left()-0.6, r.bottom())
            ])
            p.setPen(QPen(QColor("#aaa69d"), 0.45))
            p.setBrush(QColor("#f5f2e9"))
            p.drawPolygon(poly)
            if label != "SPACE":
                p.setPen(QColor("#57534d"))
                p.setFont(QFont("Arial", 3, QFont.Bold))
                p.drawText(r, Qt.AlignCenter, label)
            self.key_positions[label] = QPointF(r.center().x(), r.center().y())

        # A small warm accent key at the far right mirrors the reference's gold key.
        p.setPen(QPen(QColor("#b79555"), 0.45))
        p.setBrush(QColor("#d5ad62"))
        p.drawRoundedRect(QRectF(379, 355, 14, 7.2), 1.0, 1.0)
        p.restore()

    def _draw_original_paws(self, p, dog):
        """Move the original paw cutouts as compact sprites attached to a fur limb."""
        shoulders = (QPointF(205, 218), QPointF(265, 218))
        # Paw centers in the composition's idle pose, measured from the
        # original 1312x1199 Chihuahua artwork and the 264x265 display rect.
        home_centers = (QPointF(dog.x() + 112, dog.y() + 228),
                        QPointF(dog.x() + 172, dog.y() + 228))
        paw_size = (34.0, 23.0)

        for i, shoulder in enumerate(shoulders):
            reach = self.paw_reach[i]
            dx, dy = reach.x(), reach.y()
            distance = math.hypot(dx, dy)
            home = home_centers[i]
            paw = self.paw_images[i]

            if distance < 4.0:
                p.drawPixmap(QRectF(home.x()-paw_size[0]/2, home.y()-paw_size[1]/2,
                                    paw_size[0], paw_size[1]),
                             paw, QRectF(paw.rect()))
                continue

            # A tapered, curved foreleg replaces the old stretched rectangular
            # sprite. The upper end overlaps the chest; the narrow end meets the
            # extracted original paw, so no detached stick-shaped limb appears.
            wrist = QPointF(home.x() + dx, home.y() + dy)
            vx, vy = wrist.x()-shoulder.x(), wrist.y()-shoulder.y()
            length = max(1.0, math.hypot(vx, vy))
            nx, ny = -vy/length, vx/length
            bend = max(-10.0, min(10.0, vx * 0.12))
            upper_half, lower_half = 13.5, 9.5
            shoulder_l = QPointF(shoulder.x()+nx*upper_half,
                                 shoulder.y()+ny*upper_half)
            shoulder_r = QPointF(shoulder.x()-nx*upper_half,
                                 shoulder.y()-ny*upper_half)
            wrist_l = QPointF(wrist.x()+nx*lower_half,
                              wrist.y()+ny*lower_half)
            wrist_r = QPointF(wrist.x()-nx*lower_half,
                              wrist.y()-ny*lower_half)
            c1 = QPointF(shoulder_l.x()+vx*.34+bend,
                         shoulder_l.y()+vy*.34)
            c2 = QPointF(wrist_l.x()-vx*.28+bend,
                         wrist_l.y()-vy*.28)
            c3 = QPointF(wrist_r.x()-vx*.28+bend,
                         wrist_r.y()-vy*.28)
            c4 = QPointF(shoulder_r.x()+vx*.34+bend,
                         shoulder_r.y()+vy*.34)

            limb = QPainterPath()
            limb.moveTo(shoulder_l)
            limb.cubicTo(c1, c2, wrist_l)
            limb.quadTo(wrist, wrist_r)
            limb.cubicTo(c3, c4, shoulder_r)
            limb.closeSubpath()

            p.save()
            p.setPen(QPen(QColor(35, 33, 35, 235), 1.5,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            fur = QLinearGradient(shoulder, wrist)
            fur.setColorAt(0.0, QColor("#383538"))
            fur.setColorAt(0.52, QColor("#302d30"))
            fur.setColorAt(1.0, QColor("#252326"))
            p.setBrush(QBrush(fur))
            p.drawPath(limb)

            # Soft inner fur highlight follows the limb rather than forming a
            # hard-edged stripe; it visually blends into the chest artwork.
            highlight = QPainterPath()
            highlight.moveTo(QPointF(shoulder.x()+nx*4.0,
                                     shoulder.y()+ny*4.0))
            highlight.cubicTo(
                QPointF(shoulder.x()+vx*.34+nx*4.0+bend,
                        shoulder.y()+vy*.34+ny*4.0),
                QPointF(wrist.x()-vx*.28+nx*2.0+bend,
                        wrist.y()-vy*.28+ny*2.0),
                QPointF(wrist.x()+nx*2.0, wrist.y()+ny*2.0))
            p.setPen(QPen(QColor(105, 94, 91, 75), 2.0,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(highlight)
            p.restore()

            angle = math.degrees(math.atan2(vy, vx)) - 90.0
            p.save()
            p.translate(wrist)
            p.rotate(angle * 0.12)
            p.drawPixmap(QRectF(-paw_size[0]/2, -paw_size[1]/2,
                                paw_size[0], paw_size[1]),
                         paw, QRectF(paw.rect()))
            p.restore()

    def _draw_mouse(self,p):
        """Draw the exact mouse sprite cropped from the reference video."""
        mx,my=self.mouse_pos.x(),self.mouse_pos.y()
        p.save()
        p.translate(mx,my)
        tilt=max(-3.0,min(3.0,self.mouse_delta.x()*0.05))
        p.rotate(tilt)
        p.drawPixmap(QRectF(-27.5,-27.5,55,55),
                     self.mouse_image,QRectF(self.mouse_image.rect()))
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

    def paintEvent(self, event):
        # Windows frames are updated independently through UpdateLayeredWindow;
        # no QWidget backing-store frame is painted over the native surface.
        if sys.platform == "win32":
            return
        painter = QPainter(self)
        self._draw_scene(painter)
        painter.end()

    def _draw_scene(self, p):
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
        mouse_lean = self.mouse_reach if self.state=="mouse" else 0.0
        dog=QRectF(112+sway-5.0*mouse_lean,85+bob+1.5*mouse_lean,264,265)

        # The dog now has visible but restrained idle motion: breathing, a gentle
        # whole-body weight shift, occasional head-tilt poses, and a happy bounce.
        pose_angle = math.sin(self.idle_sway_phase * 0.72) * 1.15
        pose_scale = 1.0
        if self.state == "tilt":
            pose_angle += math.sin((self.state_until-now) * 3.8) * 4.0
        elif self.state == "happy":
            pose_angle += math.sin(self.breath_phase * 2.2) * 2.0
            pose_scale += max(0.0, math.sin(self.breath_phase * 2.2)) * 0.012
        elif self.state == "yawn":
            pose_angle += math.sin((self.state_until-now) * 2.0) * 1.1
        elif self.state == "sleep":
            pose_angle = -1.8 + math.sin(self.breath_phase * 0.7) * 0.45
        elif self.state == "typing":
            pose_angle *= 0.25
        elif self.state == "mouse":
            pose_angle += 2.4 * mouse_lean

        # Draw the Chihuahua body behind the desk, then composite the extracted
        # original paws above the keyboard. This keeps the forepaws visibly resting
        # on the keycaps instead of disappearing underneath the keyboard layer.
        p.save()
        center = dog.center()
        p.translate(center.x(), center.y())
        p.rotate(pose_angle)
        p.scale(pose_scale, pose_scale)
        p.translate(-center.x(), -center.y())
        p.drawPixmap(dog,self.body_layer,QRectF(self.body_layer.rect()))
        self._draw_face_animation(p,dog)
        p.restore()

        # The keyboard is a pre-rendered static layer; only the active key
        # highlight below changes during typing.
        p.drawPixmap(0, 0, self.keyboard_cache)

        # Draw the mouse below the reaching forepaw so the Chihuahua visibly
        # rests its paw on the mouse instead of the mouse covering the paw.
        self._draw_mouse(p)

        # Reapply exactly the same body transform for the anchored forelegs.
        p.save()
        p.translate(center.x(), center.y())
        p.rotate(pose_angle)
        p.scale(pose_scale, pose_scale)
        p.translate(-center.x(), -center.y())
        self._draw_original_paws(p,dog)
        p.restore()
        # A small overlay highlights the currently pressed key without redrawing
        # the complete keyboard or its text labels on every frame.
        if self.active_key and time.monotonic() < self.key_until:
            key_point = self.key_positions.get(self.active_key)
            if key_point is not None:
                flash = QRectF(key_point.x()-8.5, key_point.y()-5.5, 17.0, 11.0)
                p.setPen(QPen(QColor("#8b6737"), 0.8))
                p.setBrush(QColor(201, 156, 80, 175))
                p.drawRoundedRect(flash, 1.5, 1.5)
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

    @staticmethod
    def _win32_api():
        cached = getattr(Pet, "_win32_api_cache", None)
        if cached is not None:
            return cached
        if sys.platform != "win32":
            raise RuntimeError("The layered-window presenter is available only on Windows.")

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        handle = ctypes.c_void_p
        bool_type = wintypes.BOOL

        # Explicit pointer-sized signatures are required on 64-bit Windows.
        user32.GetWindowLongPtrW.argtypes = [handle, ctypes.c_int]
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.SetWindowLongPtrW.argtypes = [handle, ctypes.c_int, ctypes.c_ssize_t]
        user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.GetWindowRect.argtypes = [handle, ctypes.POINTER(_RECT)]
        user32.GetWindowRect.restype = bool_type
        user32.IsWindowVisible.argtypes = [handle]
        user32.IsWindowVisible.restype = bool_type
        user32.SetWindowPos.argtypes = [handle, handle, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.SetWindowPos.restype = bool_type
        user32.UpdateLayeredWindow.argtypes = [
            handle, handle, ctypes.POINTER(_POINT), ctypes.POINTER(_SIZE), handle,
            ctypes.POINTER(_POINT), wintypes.DWORD,
            ctypes.POINTER(_BLENDFUNCTION), wintypes.DWORD,
        ]
        user32.UpdateLayeredWindow.restype = bool_type

        gdi32.CreateCompatibleDC.argtypes = [handle]
        gdi32.CreateCompatibleDC.restype = handle
        gdi32.DeleteDC.argtypes = [handle]
        gdi32.DeleteDC.restype = bool_type
        gdi32.CreateDIBSection.argtypes = [
            handle, ctypes.POINTER(_BITMAPINFO), wintypes.UINT,
            ctypes.POINTER(handle), handle, wintypes.DWORD,
        ]
        gdi32.CreateDIBSection.restype = handle
        gdi32.SelectObject.argtypes = [handle, handle]
        gdi32.SelectObject.restype = handle
        gdi32.DeleteObject.argtypes = [handle]
        gdi32.DeleteObject.restype = bool_type

        cached = {"user32": user32, "gdi32": gdi32}
        Pet._win32_api_cache = cached
        return cached

    def _request_render(self):
        if sys.platform == "win32":
            if self.isVisible():
                self._render_and_present_layered()
        else:
            self.update()

    def _render_and_present_layered(self):
        if not self.isVisible():
            return
        started = time.perf_counter()
        try:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            width = max(1, round(self.width() * dpr))
            height = max(1, round(self.height() * dpr))
            stage = time.perf_counter()
            frame = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
            frame.setDevicePixelRatio(dpr)
            frame.fill(Qt.transparent)
            self._last_image_setup_seconds = time.perf_counter() - stage

            painter = QPainter(frame)
            stage = time.perf_counter()
            self._draw_scene(painter)
            self._last_scene_draw_seconds = time.perf_counter() - stage

            stage = time.perf_counter()
            painter.end()
            self._last_painter_end_seconds = time.perf_counter() - stage

            if self._smoke_capture_path:
                if not frame.save(self._smoke_capture_path):
                    self._smoke_capture_error = "Unable to save " + self._smoke_capture_path

            stage = time.perf_counter()
            mouse_sample = (
                max(0, min(width-1, round(self.mouse_pos.x() * dpr))),
                max(0, min(height-1, round(self.mouse_pos.y() * dpr))),
            )
            points = (
                (round(240 * dpr), round(210 * dpr)),
                (round(250 * dpr), round(350 * dpr)),
                mouse_sample,
            )
            self._last_frame_alpha_samples = tuple(
                frame.pixelColor(x, y).alpha() for x, y in points
            )
            self._last_alpha_sample_seconds = time.perf_counter() - stage
            self._last_frame_size = (frame.width(), frame.height())
            self._present_layered_frame(frame)
        except Exception as exc:
            self._layered_last_present_ok = False
            self._layered_last_present_error = repr(exc)
        finally:
            self._last_render_seconds = time.perf_counter() - started

    def _release_layered_surface(self):
        if sys.platform != "win32":
            return
        memory_dc = self._layered_memory_dc
        dib = self._layered_dib
        previous_bitmap = self._layered_previous_bitmap
        if memory_dc:
            api = self._win32_api()
            gdi32 = api["gdi32"]
            if previous_bitmap:
                gdi32.SelectObject(memory_dc, previous_bitmap)
            if dib:
                gdi32.DeleteObject(dib)
            gdi32.DeleteDC(memory_dc)
        self._layered_memory_dc = None
        self._layered_dib = None
        self._layered_previous_bitmap = None
        self._layered_bits = None
        self._layered_bitmap_size = (0, 0)

    def _ensure_layered_surface(self, width, height):
        if (self._layered_memory_dc and self._layered_dib and self._layered_bits
                and self._layered_bitmap_size == (width, height)):
            return
        self._release_layered_surface()

        api = self._win32_api()
        gdi32 = api["gdi32"]
        bitmap_info = _BITMAPINFO()
        bitmap_info.bmiHeader = _BITMAPINFOHEADER(
            ctypes.sizeof(_BITMAPINFOHEADER), width, -height, 1, 32, 0,
            width * height * 4, 0, 0, 0, 0,
        )
        memory_dc = gdi32.CreateCompatibleDC(None)
        if not memory_dc:
            raise ctypes.WinError(ctypes.get_last_error())

        dib = None
        previous_bitmap = None
        bits = ctypes.c_void_p()
        try:
            dib = gdi32.CreateDIBSection(
                memory_dc, ctypes.byref(bitmap_info), 0, ctypes.byref(bits), None, 0
            )
            if not dib or not bits.value:
                raise ctypes.WinError(ctypes.get_last_error())
            previous_bitmap = gdi32.SelectObject(memory_dc, dib)
            if not previous_bitmap or previous_bitmap == ctypes.c_void_p(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
        except Exception:
            if previous_bitmap:
                gdi32.SelectObject(memory_dc, previous_bitmap)
            if dib:
                gdi32.DeleteObject(dib)
            gdi32.DeleteDC(memory_dc)
            raise

        self._layered_memory_dc = memory_dc
        self._layered_dib = dib
        self._layered_previous_bitmap = previous_bitmap
        self._layered_bits = bits
        self._layered_bitmap_size = (width, height)

    def _present_layered_frame(self, image):
        started = time.perf_counter()
        api = self._win32_api()
        user32 = api["user32"]
        hwnd = ctypes.c_void_p(int(self.winId()))
        if not hwnd.value:
            raise RuntimeError("The desktop-pet window handle is null.")

        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_NOACTIVATE = 0x0010
        SWP_FRAMECHANGED = 0x0020
        style = int(user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE))
        if not (style & WS_EX_LAYERED):
            ctypes.set_last_error(0)
            previous_style = user32.SetWindowLongPtrW(
                hwnd, GWL_EXSTYLE, ctypes.c_ssize_t(style | WS_EX_LAYERED).value
            )
            error = ctypes.get_last_error()
            if previous_style == 0 and error:
                raise ctypes.WinError(error)
            changed = user32.SetWindowPos(
                hwnd, None, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
            )
            if not changed:
                raise ctypes.WinError(ctypes.get_last_error())

        rect = _RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise ctypes.WinError(ctypes.get_last_error())

        width, height = image.width(), image.height()
        if width <= 0 or height <= 0:
            raise RuntimeError("The rendered frame has an invalid size.")
        self._ensure_layered_surface(width, height)

        # QImage.constBits() is a Python memoryview in PySide6; copy it into
        # an owned byte buffer before writing to the persistent GDI DIB.
        source_bytes = bytes(image.constBits())
        expected_size = image.sizeInBytes()
        if len(source_bytes) != expected_size:
            raise RuntimeError(
                f"QImage buffer size mismatch: {len(source_bytes)} != {expected_size}"
            )
        ctypes.memmove(self._layered_bits, source_bytes, expected_size)

        destination = _POINT(rect.left, rect.top)
        source = _POINT(0, 0)
        size = _SIZE(width, height)
        blend = _BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER | AC_SRC_ALPHA
        ok = user32.UpdateLayeredWindow(
            hwnd, None, ctypes.byref(destination), ctypes.byref(size),
            self._layered_memory_dc, ctypes.byref(source), 0,
            ctypes.byref(blend), 0x00000002,  # ULW_ALPHA
        )
        self._last_present_seconds = time.perf_counter() - started
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
        self._layered_present_count += 1
        self._layered_last_present_ok = True
        self._layered_last_present_error = None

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
        self._request_render()

    def set_manual_state(self,state):
        self.state=state; self.state_until=time.monotonic()+3
        self.last_activity=time.monotonic(); self._request_render()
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
            self.drag_offset=None; self.setCursor(Qt.ArrowCursor); self._request_render()

def main():
    smoke_test = "--smoke-test" in sys.argv
    app=QApplication(sys.argv); app.setApplicationName(APP_NAME); app.setQuitOnLastWindowClosed(False)
    pet=Pet(); pet.show()
    if sys.platform == "win32":
        QTimer.singleShot(0, pet._render_and_present_layered)
    app.aboutToQuit.connect(pet._stop_animation_worker)
    if sys.platform == "win32":
        app.aboutToQuit.connect(pet._release_layered_surface)
    if smoke_test:
        def finish_smoke_test():
            try:
                # Snapshot continuous-runtime diagnostics before freezing the
                # worker clock for deterministic keyboard/mouse visual checks.
                animation_snapshot = {
                    "frame_count": pet._layered_present_count,
                    "animation_ticks": pet.tick,
                    "timeout_signals": pet._animation_timeout_count,
                    "worker_emits": pet._animation_emit_count,
                    "worker_alive": pet._animation_thread.is_alive(),
                    "worker_exception": pet._animation_thread_exception,
                    "timer_active": pet._animation_thread.is_alive(),
                    "render_ms": round(pet._last_render_seconds * 1000, 2),
                }
                pet._stop_animation_worker()
                pet.paused = True

                qa_dir = Path.cwd() / "runtime_qa"
                qa_dir.mkdir(parents=True, exist_ok=True)

                def capture(name):
                    pet._smoke_capture_path = str(qa_dir / name)
                    pet._render_and_present_layered()
                    pet._smoke_capture_path = None

                # Idle reference frame.
                pet.state = "idle"
                pet.paw_reach = [QPointF(0, 0), QPointF(0, 0)]
                pet.paw_reach_target = [QPointF(0, 0), QPointF(0, 0)]
                capture("idle.png")

                # Consecutive keys must be assigned to opposite forepaws.
                pet.on_key("A")
                first_side = pet.active_paw
                first_target = pet.paw_reach_target[first_side]
                pet.paw_reach[first_side] = first_target
                capture("typing-left.png")

                pet.on_key("D")
                second_side = pet.active_paw
                second_target = pet.paw_reach_target[second_side]
                pet.paw_reach[0] = QPointF(0, 0)
                pet.paw_reach[1] = QPointF(0, 0)
                pet.paw_reach[second_side] = second_target
                capture("typing-right.png")

                # Simulate a real mouse movement and place the connected paw
                # over the mouse position for a deterministic visual snapshot.
                start_mouse = QPointF(pet.mouse_target)
                pet.last_mouse_screen_pos = None
                pet.mouse_delta = QPointF(0, 0)
                pet.on_global_mouse(100, 100)
                pet.on_global_mouse(130, 120)
                mouse_target_moved = (
                    abs(pet.mouse_target.x()-start_mouse.x()) > 1 or
                    abs(pet.mouse_target.y()-start_mouse.y()) > 1
                )
                pet.mouse_pos = QPointF(pet.mouse_target)
                pet.mouse_reach = 1.0
                pet.state = "mouse"
                pet.paw_reach_target[0] = pet.mouse_pos - QPointF(224, 313)
                pet.paw_reach_target[1] = QPointF(0, 0)
                pet.paw_reach[0] = pet.paw_reach_target[0]
                pet.paw_reach[1] = QPointF(0, 0)
                capture("mouse-reach.png")

                api = Pet._win32_api()
                user32 = api["user32"]
                hwnd = ctypes.c_void_p(int(pet.winId()))
                style = int(user32.GetWindowLongPtrW(hwnd, -20))
                rect = _RECT()
                rect_ok = bool(user32.GetWindowRect(hwnd, ctypes.byref(rect)))

                checks = {
                    "window_visible": bool(pet.isVisible() and user32.IsWindowVisible(hwnd)),
                    "layered_style": bool(style & 0x00080000),
                    "continuous_animation_frames": (
                        animation_snapshot["frame_count"] >= 40 and
                        animation_snapshot["animation_ticks"] >= 40 and
                        animation_snapshot["timeout_signals"] >= 40
                    ),
                    "animation_timer_running": animation_snapshot["timer_active"],
                    "render_under_40ms": animation_snapshot["render_ms"] < 40,
                    "keyboard_paws_alternate": (
                        first_side in (0, 1) and second_side in (0, 1) and
                        first_side != second_side and
                        math.hypot(first_target.x(), first_target.y()) > 5 and
                        math.hypot(second_target.x(), second_target.y()) > 5
                    ),
                    "mouse_moves_and_activates": bool(
                        pet.state == "mouse" and mouse_target_moved and pet.mouse_reach > .5
                    ),
                    "mouse_forepaw_tracks_mouse": (
                        pet.paw_reach[0].manhattanLength() > 20 and
                        pet.paw_reach[1].manhattanLength() < 1
                    ),
                    "dog_keyboard_mouse_pixels": (
                        len(pet._last_frame_alpha_samples) == 3 and
                        all(a > 0 for a in pet._last_frame_alpha_samples)
                    ),
                    "runtime_qa_captures": all(
                        (qa_dir/name).is_file() and (qa_dir/name).stat().st_size > 1000
                        for name in ("idle.png", "typing-left.png", "typing-right.png", "mouse-reach.png")
                    ),
                    "native_window_rect": rect_ok and rect.right > rect.left and rect.bottom > rect.top,
                    "last_present_ok": pet._layered_last_present_ok,
                    "animation_exception": pet._animation_exception is None,
                }
                diagnostics = {
                    **animation_snapshot,
                    "animation_early_returns": pet._animation_early_return_count,
                    "timer_interval_ms": pet._animation_interval_ms,
                    "timer_is_daemon": pet._animation_thread.daemon,
                    "worker_native_id": getattr(pet._animation_thread, "native_id", None),
                    "paused_for_interaction_test": pet.paused,
                    "mouse_target": (round(pet.mouse_pos.x(), 1), round(pet.mouse_pos.y(), 1)),
                    "mouse_arm_length": round(pet.paw_reach[0].manhattanLength(), 1),
                    "scene_draw_ms": round(pet._last_scene_draw_seconds * 1000, 2),
                    "present_ms": round(pet._last_present_seconds * 1000, 2),
                    "last_present_error": pet._layered_last_present_error,
                    "smoke_capture_error": pet._smoke_capture_error,
                }
                _smoke_log("WINDOWS_LAYERED_SMOKE_TEST", checks)
                _smoke_log("WINDOWS_LAYERED_DIAGNOSTICS", diagnostics)
                if not all(checks.values()):
                    _smoke_log("LAYERED_RENDER_ERROR", pet._layered_last_present_error)
                    app.exit(2)
                else:
                    app.exit(0)
            except Exception as exc:
                _smoke_log("WINDOWS_LAYERED_SMOKE_TEST_FAILED", repr(exc))
                app.exit(3)
        # Do not take the animation snapshot at a fixed short delay. The first
        # layered frame can be expensive on a cold Windows runner (font and
        # Qt image caches are initialized on that frame). A fixed 2.5 s timer
        # could therefore fire before the GUI thread has serviced the worker's
        # queued animation signals. Wait non-blockingly for real rendered
        # frames, with a hard timeout so a broken animation loop still fails.
        smoke_deadline = time.monotonic() + 20.0

        def wait_for_animation():
            enough_frames = (
                pet._layered_present_count >= 40
                and pet.tick >= 40
                and pet._animation_timeout_count >= 40
            )
            if enough_frames or time.monotonic() >= smoke_deadline:
                finish_smoke_test()
            else:
                QTimer.singleShot(50, wait_for_animation)

        QTimer.singleShot(50, wait_for_animation)
    sys.exit(app.exec())

if __name__=="__main__": main()
