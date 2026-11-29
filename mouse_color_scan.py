#!/usr/bin/env python3
"""
mouse_color_scan.py — сканирование заданного диапазона индексов подсветки.

Отправляет команды вида 07 <индекс> 03 ff 00 00 00 00 в цикле,
печатает каждый адрес. Пробел останавливает.

Запуск:
  python3 mouse_color_scan.py              # диапазон по умолчанию 00..2F
  python3 mouse_color_scan.py 00 2f        # свой диапазон (hex)
  python3 mouse_color_scan.py 0a 15 0.2    # диапазон + пауза в секундах
 
При отказе в доступе к /dev/hidraw* скрипт сам перезапускается через sudo.
Лог: /tmp/opencode/mouse_color_scan.log
"""
import fcntl
import glob
import os
import sys
import threading
import time

from evdev import InputDevice, ecodes

VID_PID = 'hid_id=0003:000018f8:00000f97'
LOG = '/tmp/opencode/mouse_color_scan.log'


def ioc(nr, size):
    return (3 << 30) | (ord('H') << 8) | nr | (size << 16)


def find_hidraw():
    for u in glob.glob('/sys/class/hidraw/hidraw*/device/uevent'):
        t = open(u, encoding='utf-8', errors='replace').read().lower()
        if VID_PID in t and 'input1' in t:
            return '/dev/' + u.split('/device/')[0].rsplit('/', 1)[-1]
    raise RuntimeError('hidraw мыши не найден')


def find_keyboard():
    for path in ['/dev/input/event3', '/dev/input/event4']:
        try:
            d = InputDevice(path)
        except OSError:
            continue
        if 'logitech' in (d.name or '').lower():
            return d
    for p in glob.glob('/dev/input/event*'):
        try:
            d = InputDevice(p)
            if ecodes.KEY_A in d.capabilities().get(ecodes.EV_KEY, []) \
                    and 'virtual' not in (d.name or '').lower():
                return d
        except OSError:
            pass
    raise RuntimeError('клавиатура не найдена')


def log(msg):
    with open(LOG, 'a') as f:
        f.write('%s %s\n' % (time.strftime('%H:%M:%S'), msg))
    print(msg, flush=True)


def main():
    # Синий подтверждён командой 07 16 03 ff 00 00 00 00
    # (опcode 0x16, p1=3, p2=0xff). Диапазон сведён к одному адресу.
    start = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x16
    end = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x16
    delay = float(sys.argv[3]) if len(sys.argv) > 3 else 0.15

    dev = find_hidraw()
    kb = find_keyboard()
    try:
        fd = os.open(dev, os.O_RDWR)
    except PermissionError:
        os.execvp('sudo', ['sudo', sys.executable,
                           os.path.abspath(__file__)] + sys.argv[1:])

    stop = threading.Event()

    def watch_space():
        try:
            for ev in kb.read_loop():
                if ev.type == ecodes.EV_KEY and ev.code == ecodes.KEY_SPACE and ev.value == 1:
                    stop.set()
                    return
        except Exception as e:
            log('KB ERR ' + str(e))

    threading.Thread(target=watch_space, daemon=True).start()

    with open(LOG, 'w') as f:
        f.write('start %s dev=%s range=%02x..%02x delay=%s\n'
                % (time.strftime('%H:%M:%S'), dev, start, end, delay))
    log('=== ДИАПАЗОН %02x..%02x, пауза %s с; ПРОБЕЛ — СТОП ===' % (start, end, delay))

    i = 0
    while not stop.is_set():
        op = start + (i % (end - start + 1))
        pkt = bytes([7, op, 3, 0xFF, 0, 0, 0, 0])
        fcntl.ioctl(fd, ioc(0x06, len(pkt)), bytearray(pkt), True)
        log('ADDR %s' % pkt.hex())
        i += 1
        time.sleep(delay)

    log('=== СТОП, отправлено %d команд ===' % i)
    os.close(fd)


if __name__ == '__main__':
    main()
