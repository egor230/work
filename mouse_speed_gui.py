#!/usr/bin/env python3
"""
mouse_speed_gui.py — монитор скорости мыши с графическим интерфейсом.

- Измеряет скорость с разрешением 1 мс (сырые REL_X/REL_Y из /dev/input/event6).
- Рисует график за последнюю секунду (1000 отсчётов по 1 мс).
- Ползунок меняет чувствительность через X11 Coordinate Transformation Matrix
  (×(X) для всех приложений, включая игры через X11).
- Кнопка «1×» возвращает стандартную чувствительность.

Запуск (venv пользователя):
  ".../Project/myvenv/bin/python" ".../Project/mouse_speed_gui.py"
"""
import collections
import fcntl
import os
import subprocess
import sys
import time

from evdev import InputDevice, ecodes
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLCDNumber,
                             QMainWindow, QPushButton, QSlider, QVBoxLayout,
                             QWidget)

DEV = '/dev/input/event6'
SAMPLES = 1000           # 1000 миллисекунд = 1 секунда
HIDRAW = '/dev/hidraw4'  # FEATURE report 7 мыши


def ioc(nr, size):
    return (3 << 30) | (ord('H') << 8) | nr | (size << 16)


def hid_send(hexcmd):
    """Отправить HID FEATURE-команду мыши (нужны права root)."""
    try:
        fd = os.open(HIDRAW, os.O_RDWR)
        pkt = bytes.fromhex(hexcmd)
        fcntl.ioctl(fd, ioc(0x06, len(pkt)), bytearray(pkt), True)
        os.close(fd)
        return True
    except Exception as exc:
        print('HID send error:', exc)
        return False


class MouseReader(QThread):
    """Сэмплирует сырые отсчёты каждые 1 мс."""
    tick = pyqtSignal(int)   # имп/с за последнюю миллисекунду (обычно 0 или 125/250)

    def __init__(self):
        super().__init__()
        self.running = True

    def run(self):
        try:
            dev = InputDevice(DEV)
            dev.set_nonblocking(True)
        except Exception as exc:
            print('Не могу открыть', DEV, exc)
            return
        acc = 0
        while self.running:
            t0 = time.monotonic()
            try:
                for ev in dev.read():
                    if ev.type == ecodes.EV_REL and ev.code in (ecodes.REL_X, ecodes.REL_Y):
                        acc += abs(ev.value)
            except BlockingIOError:
                pass
            # скорость за 1 мс: 1 отсчёт за 1 мс = 1000 имп/с
            self.tick.emit(acc * 1000)
            acc = 0
            dt = time.monotonic() - t0
            if dt < 0.001:
                time.sleep(0.001 - dt)

    def stop(self):
        self.running = False
        self.wait(2000)


class Graph(QWidget):
    def __init__(self):
        super().__init__()
        self.data = collections.deque([0] * SAMPLES, maxlen=SAMPLES)
        self.setMinimumHeight(180)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#1b1b20'))
        w, h = self.width(), self.height()
        mx = max(1000, max(self.data) if self.data else 1000)
        pen = QPen(QColor('#F8C000'))
        pen.setWidth(1)
        p.setPen(pen)
        x0 = w - len(self.data)
        prev_y = h - 2
        for i, v in enumerate(self.data):
            x = x0 + i
            y = h - 2 - int((v / mx) * (h - 8))
            if i:
                p.drawLine(x - 1, prev_y, x, y)
            prev_y = y
        p.setPen(QPen(QColor('#666666')))
        p.drawText(8, 16, 'последняя секунда, 1 мс/точка, пик %d имп/с' % mx)
        p.end()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Mouse Speed Monitor')
        self.setGeometry(300, 200, 720, 360)

        self.lcd = QLCDNumber()
        self.lcd.setDigitCount(7)
        self.lcd.setStyleSheet('color: #F8C000; background: #1b1b20;')
        self.lcd.display(0)
        self.label = QLabel('имп/с (сырые отсчёты мыши)')
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.graph = Graph()

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(25, 800)     # 0.25× … 8.00×
        self.slider.setValue(100)         # 1×
        self.slider.setSingleStep(25)
        self.slider.valueChanged.connect(self.on_slider)

        self.sl_label = QLabel('Чувствительность: 1.00×')
        self.sl_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.btn_reset = QPushButton('1×')
        self.btn_reset.clicked.connect(lambda: self.slider.setValue(100))

        # Второй ползунок — ускорение libinput (Accel Speed, -1.0 … +1.0)
        self.accel_slider = QSlider(Qt.Orientation.Horizontal)
        self.accel_slider.setRange(-100, 100)
        self.accel_slider.setValue(-73)   # текущее значение на этой машине
        self.accel_slider.valueChanged.connect(self.on_accel)
        self.accel_label = QLabel('Ускорение: -0.73')
        self.accel_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_off = QPushButton('Подсветка ВЫКЛ')
        self.btn_off.clicked.connect(lambda: hid_send('07 09 03 ff 00 00 00 00'))
        self.btn_red = QPushButton('Красный')
        self.btn_red.clicked.connect(lambda: hid_send('07 20 03 ff 00 00 00 00'))
        self.btn_blue = QPushButton('Синий')
        self.btn_blue.clicked.connect(lambda: hid_send('07 16 03 ff 00 00 00 00'))

        sl_layout = QHBoxLayout()
        sl_layout.addWidget(QLabel('0.25×'))
        sl_layout.addWidget(self.slider)
        sl_layout.addWidget(QLabel('8×'))
        sl_layout.addWidget(self.btn_reset)

        led_layout = QHBoxLayout()
        led_layout.addWidget(QLabel('Подсветка:'))
        led_layout.addWidget(self.btn_off)
        led_layout.addWidget(self.btn_red)
        led_layout.addWidget(self.btn_blue)

        lay = QVBoxLayout()
        lay.addWidget(self.lcd)
        lay.addWidget(self.label)
        lay.addWidget(self.graph)
        lay.addLayout(sl_layout)
        lay.addWidget(self.sl_label)
        lay.addWidget(self.accel_slider)
        lay.addWidget(self.accel_label)
        lay.addLayout(led_layout)

        w = QWidget()
        w.setLayout(lay)
        self.setCentralWidget(w)

        self.reader = MouseReader()
        self.reader.tick.connect(self.on_tick)
        self.reader.start()

        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()

    def on_tick(self, value):
        self.graph.data.append(value)

    def refresh(self):
        data = list(self.graph.data)
        # усреднение за последние ~50 мс для читаемости
        recent = data[-50:]
        avg = int(sum(recent) / len(recent)) if recent else 0
        self.lcd.display(avg)
        self.graph.update()

    def on_slider(self, value):
        mult = value / 100.0
        self.sl_label.setText('Чувствительность: %.2f×' % mult)
        try:
            subprocess.run(['xinput', 'set-prop', '6', '180',
                            str(mult), '0', '0', '0', str(mult), '0', '0', '0', '1'],
                           check=False, capture_output=True, timeout=2)
        except Exception as exc:
            self.sl_label.setText('Ошибка xinput: %s' % exc)

    def on_accel(self, value):
        speed = value / 100.0
        self.accel_label.setText('Ускорение: %+.2f' % speed)
        try:
            subprocess.run(['xinput', 'set-prop', '6', '313', str(speed)],
                           check=False, capture_output=True, timeout=2)
        except Exception as exc:
            self.accel_label.setText('Ошибка xinput: %s' % exc)

    def closeEvent(self, event):
        self.reader.stop()
        super().closeEvent(event)


def main():
    # Кнопки подсветки пишут в /dev/hidraw4 (только root).
    # Если прав нет — перезапускаем себя от sudo (xinput под sudo работает).
    if not os.access(HIDRAW, os.R_OK | os.W_OK):
        os.execvp('sudo', ['sudo', '-n', sys.executable,
                           os.path.abspath(__file__)] + sys.argv[1:])
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    win.raise_()
    win.activateWindow()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
