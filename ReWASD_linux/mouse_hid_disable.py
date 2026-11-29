#!/usr/bin/env python3
"""
mouse_hid_disable.py — отключение подсветки и блокировка переключения DPI
на мыши [Maxxter] Optical Gaming Mouse [Xtrem] (VID 18F8 / PID 0F97).

Суть: у мыши есть скрытый vendor FEATURE report ID 7 (7 байт данных).
Прошивка использует только первые ТРИ байта данных: [opcode, p1, p2].

ВАЖНО (коррекция от 29.11.2026): команда из одних нулей и полная
последовательность из 20 команд НЕ являются надёжно подтверждённым
способом отключения — контрольные повторы эффект не воспроизвели.
Единственная пока подтверждённая команда управления подсветкой —
включение синего: `07 16 03 ff 00 00 00 00`. Команда выключения
ещё не найдена. Не используйте нулевую команду как рабочее «off».

Подробности и полная история экспериментов — в документе
`как отключить DPI на мышке.md`.

Запуск (обязательно root — /dev/hidraw* доступен только root):

    sudo python3 mouse_hid_disable.py disable        # полная последовательность (рецепт)
    sudo python3 mouse_hid_disable.py disable-simple # только нулевая команда
    sudo python3 mouse_hid_disable.py status         # прочитать текущий report 7
    sudo python3 mouse_hid_disable.py set 07 01 02 03 00 00 00 00

Чтобы вернуть исходное состояние, если оно было сохранено в EEPROM, —
переподключите мышь физически (отключить/включить USB). Программного
команды «включить обратно» надёжно не найдено.
"""
import fcntl
import glob
import os
import sys
import time

VID = 0x18F8
PID = 0x0F97
REPORT_ID = 7
REPORT_LEN = 8  # 1 байт ID + 7 байт данных
DISABLE = bytes([0x07, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])

# Точная последовательность, после которой пользователь наблюдал отключение
# подсветки (первая серия 28.11.2026, 11:51:57–11:52:20). Важно отправлять
# команды в этом порядке и с такими же интервалами — упрощённые повторы
# (только нули или только opcode) эффекта не давали.
DISABLE_SEQUENCE = [
    bytes(x) for x in (
        (0x07, 0x00, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x00, 0x02, 0xFF, 0x00, 0xFF, 0x00, 0x00),
        (0x07, 0x00, 0x03, 0xFF, 0x00, 0x00, 0xFF, 0x00),
        (0x07, 0x01, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x01, 0x02, 0xFF, 0x00, 0xFF, 0x00, 0x00),
        (0x07, 0x01, 0x03, 0xFF, 0x00, 0x00, 0xFF, 0x00),
        (0x07, 0x02, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x02, 0x02, 0xFF, 0x00, 0xFF, 0x00, 0x00),
        (0x07, 0x02, 0x03, 0xFF, 0x00, 0x00, 0xFF, 0x00),
        (0x07, 0x03, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x03, 0x02, 0xFF, 0x00, 0xFF, 0x00, 0x00),
        (0x07, 0x03, 0x03, 0xFF, 0x00, 0x00, 0xFF, 0x00),
        (0x07, 0x04, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x05, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x06, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x07, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x08, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x09, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x0A, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
        (0x07, 0x0F, 0x01, 0xFF, 0xFF, 0x00, 0x00, 0x00),
    )
]


def _ioc(nr, size):
    return (3 << 30) | (ord('H') << 8) | nr | (size << 16)


def find_hidraw():
    """Ищем hidraw-интерфейс мыши по VID/PID из sysfs."""
    result = []
    for uevent in glob.glob('/sys/class/hidraw/hidraw*/device/uevent'):
        try:
            text = open(uevent, encoding='utf-8', errors='replace').read().lower()
        except OSError:
            continue
        marker = 'hid_id=0003:%08x:%08x' % (VID, PID)
        if marker not in text:
            continue
        dev = '/dev/' + uevent.split('/device/')[0].rsplit('/', 1)[-1]
        iface = 'keyboard/vendor (input1)' if 'input1' in text else 'mouse (input0)'
        result.append((dev, iface))
    return result


def open_vendor_interface():
    found = find_hidraw()
    if not found:
        raise RuntimeError('мышь 18F8:0F97 не найдена среди hidraw-устройств')
    # Нужен именно интерфейс 1 — на нём висит FEATURE report 7.
    for dev, iface in found:
        if 'input1' in iface:
            return os.open(dev, os.O_RDWR), dev
    return os.open(found[0][0], os.O_RDWR), found[0][0]


def read_report(fd):
    buf = bytearray([REPORT_ID] + [0] * 31)
    n = fcntl.ioctl(fd, _ioc(0x07, len(buf)), buf, True)
    return bytes(buf[:n])


def write_report(fd, data):
    data = bytes(data)
    if not data or data[0] != REPORT_ID:
        data = bytes([REPORT_ID]) + data
    data = (data + bytes(REPORT_LEN))[:REPORT_LEN]
    fcntl.ioctl(fd, _ioc(0x06, len(data)), bytearray(data), True)
    return data


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1].lower()

    if os.geteuid() != 0:
        print('Ошибка: нужен root (sudo python3 mouse_hid_disable.py ...).')
        sys.exit(1)

    fd, dev = open_vendor_interface()
    try:
        print('HID-интерфейс:', dev)

        if cmd == 'status':
            print('report 7 =', read_report(fd).hex(' '))
            return

        if cmd == 'set':
            try:
                data = bytes(int(x, 16) for x in sys.argv[2:])
            except ValueError as exc:
                print('Ошибка разбора hex:', exc)
                sys.exit(1)
            print('SET ->', write_report(fd, data).hex(' '))
            print('GET <-', read_report(fd).hex(' '))
            return

        if cmd in ('disable', 'off', 'all', 'sequence'):
            print('Отключаем подсветку полной последовательностью '
                  '(20 команд + сброс), как в первом удачном опыте:', flush=True)
            for i, packet in enumerate(DISABLE_SEQUENCE, 1):
                write_report(fd, packet)
                print('%2d %s' % (i, packet.hex(' ')), flush=True)
                time.sleep(1.2)
            write_report(fd, DISABLE)
            print('сброс:', DISABLE.hex(' '), flush=True)
            print('report 7 после записи:', read_report(fd).hex(' '))
            print('Готово. Для восстановления — физическое переподключение мыши.')
            return

        if cmd in ('disable-simple', 'zero'):
            print('Отправляем только нулевую команду:', DISABLE.hex(' '))
            write_report(fd, DISABLE)
            write_report(fd, DISABLE)
            print('report 7 после записи:', read_report(fd).hex(' '))
            return

        print(__doc__)
    finally:
        os.close(fd)


if __name__ == '__main__':
    main()
