#!/usr/bin/env python3
"""
mouse_speed_monitor.py — замер изменения координат мыши каждую секунду.

Каждую секунду печатает:
  RAW   — сырые отсчёты REL_X/REL_Y из /dev/input/event6 (до акселерации)
  CURSOR — изменение координат курсора X11 (после CTM и libinput)
  всего  — сумма отсчётов и пикселей с начала замера

Запуск:  python3 mouse_speed_monitor.py
Ctrl+C — остановка.
"""
import os
import subprocess
import sys
import time

from evdev import InputDevice, ecodes

DEV = '/dev/input/event6'


def xpos():
    try:
        out = subprocess.check_output(
            ['xdotool', 'getmouselocation', '--shell'], text=True, timeout=1)
        d = dict(line.partition('=')[::2] for line in out.splitlines() if '=' in line)
        return int(d['X']), int(d['Y'])
    except Exception:
        return None


def main():
    try:
        dev = InputDevice(DEV)
    except PermissionError:
        os.execvp('sudo', ['sudo', sys.executable,
                           os.path.abspath(__file__)] + sys.argv[1:])
    except OSError as exc:
        print('Не могу открыть %s: %s' % (DEV, exc))
        return

    prev = xpos()
    ax = ay = 0
    total_raw = total_px = 0
    peak = 0
    print('Замер запущен (%s). Двигайте мышь. Ctrl+C — остановка.' % dev.name, flush=True)
    print('%-10s %12s %14s %10s' % ('ВРЕМЯ', 'RAW имп/с', 'КУРСОР пикс/с', 'ПИК'),
          flush=True)

    t0 = time.monotonic()
    try:
        while True:
            try:
                for ev in dev.read():
                    if ev.type == ecodes.EV_REL:
                        if ev.code == ecodes.REL_X:
                            ax += ev.value
                        elif ev.code == ecodes.REL_Y:
                            ay += ev.value
            except BlockingIOError:
                pass

            if time.monotonic() - t0 >= 1.0:
                cur = xpos()
                raw = abs(ax) + abs(ay)
                if cur and prev:
                    dx, dy = cur[0] - prev[0], cur[1] - prev[1]
                    px = abs(dx) + abs(dy)
                else:
                    dx = dy = px = 0
                total_raw += raw
                total_px += px
                peak = max(peak, raw)
                print('%-10s %12d %14d %10d  (X%+d Y%+d / курсор %+d,%+d)'
                      % (time.strftime('%H:%M:%S'), raw, px, peak,
                         ax, ay, dx, dy), flush=True)
                ax = ay = 0
                prev = cur
                t0 = time.monotonic()
    except KeyboardInterrupt:
        print('\nИТОГО: RAW %d имп, КУРСОР %d пикс, пик %d имп/с'
              % (total_raw, total_px, peak), flush=True)


if __name__ == '__main__':
    main()
