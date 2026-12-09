#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Запуск EXE через Wine и извлечение иконок из EXE.

Иконки извлекаются из ресурсов PE-файла (RT_GROUP_ICON + RT_ICON) так же,
как это делает icoextract в PortProton, но без внешних утилит и с «починкой»
EXE, у которых группа иконок ссылается на несуществующие номера картинок:
картинка в таком случае подбирается по размеру, разрешению и порядку.
"""
import os
import struct
import subprocess
import sys

RT_ICON = 3
RT_GROUP_ICON = 14
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
ICO_HEADER = struct.Struct('<HHH')
ICO_ENTRY = struct.Struct('<BBBBHHII')
GRP_HEADER = struct.Struct('<HHH')
GRP_ENTRY = struct.Struct('<BBBBHHIH')


def get_paths_file():  #  Получаем аргументы командной строки
  # num_args = len(sys.argv)# Получаем количество аргументов
  url = ""
  for arg in sys.argv[1:]:
    url += str(arg) + " "# Объединяем аргументы через цикл for

  url = url.strip()
  # url="/mnt/807EB5FA7EB5E954/games/GTA San Andreas ( REMASTER )/gta_sa.exe"
  directory = os.path.dirname(url)
  filename = os.path.basename(url)
  if '.' in filename:
    filename_without_extension = filename[:filename.rfind('.')]   # extension = filename[filename.rfind('.') + 1:]
  else:
    filename_without_extension = filename    # extension = None
  return url, directory, filename_without_extension, filename


full_path, directory, filename_without_extension, filename = get_paths_file()

file1=str(os.path.join(directory, filename)).replace('\'','')


# ---------------------------------------------------------------------------
# Разбор PE-ресурсов (только стандартная библиотека)
# ---------------------------------------------------------------------------

class PEFormatError(Exception):
  """Файл не является PE-файлом или повреждён."""


def _u16(data, offset):
  return struct.unpack_from('<H', data, offset)[0]


def _u32(data, offset):
  return struct.unpack_from('<I', data, offset)[0]


def _read_resource_string(data, offset):
  length = _u16(data, offset)
  raw = data[offset + 2:offset + 2 + length * 2]
  return raw.decode('utf-16-le', 'replace')


def _read_pe_resources(data):
  """Возвращает {(тип, имя, язык): bytes} для всех ресурсов PE-файла."""
  if len(data) < 0x40 or data[:2] != b'MZ':
    raise PEFormatError('не MZ-файл')
  pe_offset = _u32(data, 0x3C)
  if data[pe_offset:pe_offset + 4] != b'PE\0\0':
    raise PEFormatError('не PE-файл')

  coff = pe_offset + 4
  num_sections = _u16(data, coff + 2)
  optional_size = _u16(data, coff + 16)
  optional = coff + 20
  magic = _u16(data, optional)
  if magic == 0x10b:      # PE32
    data_dirs = optional + 96
  elif magic == 0x20b:    # PE32+
    data_dirs = optional + 112
  else:
    raise PEFormatError('неизвестный формат PE')

  resource_rva = _u32(data, data_dirs + 2 * 8)
  resource_size = _u32(data, data_dirs + 2 * 8 + 4)
  if not resource_rva or not resource_size:
    return {}

  sections = []
  section = optional + optional_size
  for index in range(num_sections):
    offset = section + index * 40
    virtual_size = _u32(data, offset + 8)
    virtual_address = _u32(data, offset + 12)
    raw_size = _u32(data, offset + 16)
    raw_offset = _u32(data, offset + 20)
    sections.append((virtual_address, max(virtual_size, raw_size),
                     raw_offset, raw_size))

  def rva_to_offset(rva):
    for virtual_address, span, raw_offset, raw_size in sections:
      if virtual_address <= rva < virtual_address + span:
        delta = rva - virtual_address
        if delta < raw_size:
          return raw_offset + delta
        return None
    return None

  base = rva_to_offset(resource_rva)
  if base is None:
    raise PEFormatError('ресурсы за пределами файла')

  resources = {}

  def read_directory(offset):
    named = _u16(data, offset + 12)
    ids = _u16(data, offset + 14)
    entries = []
    for index in range(named + ids):
      entry_offset = offset + 16 + index * 8
      name = _u32(data, entry_offset)
      child = _u32(data, entry_offset + 4)
      entries.append((name, child))
    return entries

  def walk(relative, path):
    for name, child in read_directory(base + relative):
      if name & 0x80000000:
        ident = _read_resource_string(data, base + (name & 0x7FFFFFFF))
      else:
        ident = name
      if child & 0x80000000:
        walk(child & 0x7FFFFFFF, path + [ident])
      else:
        entry = base + child
        rva = _u32(data, entry)
        size = _u32(data, entry + 4)
        file_offset = rva_to_offset(rva)
        if file_offset is not None and size:
          resources[tuple(path + [ident])] = data[file_offset:file_offset + size]

  walk(0, [])
  return resources


# ---------------------------------------------------------------------------
# Сборка .ico
# ---------------------------------------------------------------------------

def _parse_group_icon(blob):
  """Разбирает GRPICONDIR и возвращает список описаний картинок."""
  if len(blob) < GRP_HEADER.size:
    return []
  reserved, icon_type, count = GRP_HEADER.unpack_from(blob, 0)
  if icon_type != 1:
    return []
  entries = []
  for index in range(count):
    offset = GRP_HEADER.size + index * GRP_ENTRY.size
    if offset + GRP_ENTRY.size > len(blob):
      break
    width, height, colorcount, grp_reserved, planes, bitcount, size, icon_id = \
        GRP_ENTRY.unpack_from(blob, offset)
    entries.append({
        'width': width, 'height': height, 'colorcount': colorcount,
        'reserved': grp_reserved, 'planes': planes, 'bitcount': bitcount,
        'bytes': size, 'id': icon_id,
    })
  return entries


def _image_info(blob):
  """Возвращает (ширина, высота, битность) картинки иконки или None."""
  if blob.startswith(PNG_SIGNATURE) and len(blob) >= 26:
    width, height = struct.unpack('>II', blob[16:24])
    bit_depth, color_type = blob[24], blob[25]
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type, 4)
    return width, height, bit_depth * channels
  if len(blob) >= 12:
    header_size = _u32(blob, 0)
    if header_size == 12:  # BITMAPCOREHEADER
      width, height, _planes, bitcount = struct.unpack_from('<HHHH', blob, 4)
      return width, height, bitcount
    if header_size >= 16 and len(blob) >= 16:  # BITMAPINFOHEADER и новее
      width, height, _planes, bitcount = struct.unpack_from('<iiHH', blob, 4)
      if width > 0 and height != 0:
        return abs(width), abs(height) // 2, bitcount
  return None


def _build_ico(pairs):
  """pairs: [(описание из группы, bytes картинки)] -> содержимое .ico."""
  pairs = [(entry, image) for entry, image in pairs if image]
  if not pairs:
    return None
  directory = []
  payload = []
  offset = ICO_HEADER.size + ICO_ENTRY.size * len(pairs)
  for entry, image in pairs:
    directory.append(ICO_ENTRY.pack(
        entry['width'] % 256, entry['height'] % 256,
        entry.get('colorcount', 0), entry.get('reserved', 0),
        entry.get('planes', 1), entry.get('bitcount', 32),
        len(image), offset))
    payload.append(image)
    offset += len(image)
  return ICO_HEADER.pack(0, 1, len(pairs)) + b''.join(directory) + b''.join(payload)


def _icons_by_id(resources):
  """{(id, язык): bytes} для всех RT_ICON."""
  icons = {}
  for key, blob in resources.items():
    if len(key) >= 3 and key[0] == RT_ICON and isinstance(key[1], int):
      icons[(key[1], key[2])] = blob
  return icons


def _groups(resources):
  """{id группы: {язык: bytes GRPICONDIR}}."""
  groups = {}
  for key, blob in resources.items():
    if len(key) >= 3 and key[0] == RT_GROUP_ICON and isinstance(key[1], int):
      groups.setdefault(key[1], {})[key[2]] = blob
  return groups


def _fallback_score(entry, blob):
  """Насколько картинка подходит описанию из группы, если ID не совпал."""
  score = 0
  if len(blob) == entry['bytes']:
    score += 4
  info = _image_info(blob)
  if info:
    width, height, bitcount = info
    if width == (entry['width'] or 256) and height == (entry['height'] or 256):
      score += 2
    if bitcount == entry['bitcount']:
      score += 1
  return score


def _pair_images(entries, icons):
  """Сопоставляет описания из группы с реальными картинками RT_ICON."""
  available = [[icon_id, lang, blob, False] for (icon_id, lang), blob in icons.items()]
  pairs = []
  for entry in entries:
    chosen = None

    # 1. Точное совпадение по номеру (повторное использование разрешено).
    for item in available:
      if item[0] == entry['id']:
        chosen = item
        break

    # 2. Номер «битый»: подбираем по размеру/разрешению/битности.
    if chosen is None:
      unused = [item for item in available if not item[3]]
      if unused:
        chosen = max(unused, key=lambda item: _fallback_score(entry, item[2]))
        if _fallback_score(entry, chosen[2]) == 0:
          chosen = unused[0]

    if chosen is None:
      break
    chosen[3] = True
    pairs.append((entry, chosen[2]))
  return pairs


def _ico_from_icons(icons):
  """Запасной вариант: группа иконок отсутствует, собираем из RT_ICON."""
  pairs = []
  seen = set()
  for (icon_id, _lang), blob in icons.items():
    if icon_id in seen:
      continue
    seen.add(icon_id)
    info = _image_info(blob)
    if not info:
      continue
    width, height, bitcount = info
    pairs.append(({
        'width': width % 256, 'height': height % 256, 'colorcount': 0,
        'reserved': 0, 'planes': 1, 'bitcount': bitcount,
        'bytes': len(blob), 'id': icon_id,
    }, blob))
  pairs.sort(key=lambda pair: (pair[0]['width'] or 256), reverse=True)
  return _build_ico(pairs)


def _ico_from_resources(resources):
  icons = _icons_by_id(resources)
  groups = _groups(resources)

  # Как и icoextract, берём первую группу иконок (главную иконку программы).
  entries = None
  for group_id in sorted(groups):
    for blob in groups[group_id].values():
      entries = _parse_group_icon(blob)
      if entries:
        break
    if entries:
      break
  if entries:
    ico = _build_ico(_pair_images(entries, icons))
    if ico:
      return ico
  if icons:
    return _ico_from_icons(icons)
  return None


def _is_valid_ico(path):
  try:
    with open(path, 'rb') as file:
      data = file.read()
  except OSError:
    return False
  if len(data) < ICO_HEADER.size:
    return False
  reserved, icon_type, count = ICO_HEADER.unpack_from(data, 0)
  return reserved == 0 and icon_type == 1 and count > 0 and \
      len(data) >= ICO_HEADER.size + ICO_ENTRY.size * count


def extract_ico(exe_path, ico_path):
  """Извлекает иконку из EXE в ico_path. Возвращает True при успехе."""
  try:
    with open(exe_path, 'rb') as file:
      data = file.read()
  except OSError as error:
    print(f"Ошибка чтения {exe_path}: {error}")
    return False

  ico_data = None
  try:
    ico_data = _ico_from_resources(_read_pe_resources(data))
  except (PEFormatError, struct.error, IndexError, ValueError):
    ico_data = None

  if ico_data:
    with open(ico_path, 'wb') as file:
      file.write(ico_data)
    return True

  # Резервный вариант: внешний icoextract, если он вдруг установлен.
  try:
    subprocess.run(["icoextract", exe_path, ico_path],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    if _is_valid_ico(ico_path):
      return True
  except (OSError, subprocess.CalledProcessError):
    pass

  if os.path.exists(ico_path):
    os.remove(ico_path)
  return False


# ---------------------------------------------------------------------------
# Создание bash-скрипта для запуска игры
# ---------------------------------------------------------------------------
launch_script = '''#!/bin/bash
export LAUNCH_PARAMETERS="-dx11 -skipintro 1"
export WINDOWS_VER="10"
export DLL_INSTALL="vcrun2019 corefonts lucida"
export WINEDLLOVERRIDES="d3dx9_36,d3dx9_42=n,b;d3dx9_43=b;mfc120=b,n,d3d8,d3d9,ddraw,dinput8,dsound=n,b"
export VULKAN_USE="6"
export LC_ALL="ru_RU.UTF-8"
export LANG="ru_RU.UTF-8"
export VKD3D_FEATURE_LEVEL="12_2"
export LOCALE_SELECT="ru_RU.utf"
export FPS_LIMIT="90"
export PW_USE_US_LAYOUT="1"
export PW_USE_ESYNC="1"
export PW_USE_FSYNC="1"
export PW_USE_NTSYNC="1"
export USE_GAMEMODE="1"
export USE_D3D_EXTRAS="1"
export FIX_VIDEO_IN_GAME="1"
export USE_GSTREAMER="1"
export FORCE_LARGE_ADDRESS_AWARE="1"
export USE_SHADER_CACHE="1"
export USE_RUNTIME="1"
export AMD_VULKAN_USE="radv"
export MESA_VK_WSI_PRESENT_MODE="mailbox"
export WINE_FULLSCREEN_FSR="1"
export WINE_FULLSCREEN_FSR_STRENGTH="5"
export SOUND_DRIVER_USE="pulse"
export MANGOHUD_USER_CONF="1"
export MANGOHUD_CONFIG="fps_metrics,horizontal,horizontal_stretch,hud_compact,font_size=24"
ORIGIN_W=1920
ORIGIN_H=1080
SCALE=80
NEW_W=$(( ORIGIN_W * SCALE / 100 ))
NEW_H=$(( ORIGIN_H * SCALE / 100 ))
GAMESCOPE_ARGS="-f --force-windows-fullscreen -W ${{ORIGIN_W}} -H ${{ORIGIN_H}} -w ${{NEW_W}} -h ${{NEW_H}} -r 90 -S auto -F fsr --sharpness 20 --force-grab-cursor"
current_layout=$(xset -q | grep -A 0 'LED mask' | awk '{{print $10}}')
if [ "$current_layout" == "00000002" ]; then
    xdotool key super+space
fi
cd "{0}"

#export MANGOHUD="1" # Включаем MangoHud
#export WINEPREFIX="/home/egor/PortProton/data/prefixes/DEFAULT" # winetricks dxvk
#DXVK_HUD=fps gamescope $GAMESCOPE_ARGS wine \"{1}\" -skipintro 1 # --dx11 -skipintro 1
#gamescope $GAMESCOPE_ARGS -- env MANGOHUD=1 wine \"{1}\" -skipintro 1 # --dx11 -skipintro 1
#gamescope $GAMESCOPE_ARGS -- wine \"{1}\" -skipintro 1 #--dx11 -skipintro 1
#env MANGOHUD=1 wine \"{1}\" -skipintro 1 # --dx11 -skipintro 1
#DXVK_HUD=fps wine \"{1}\" -skipintro 1 # --dx11 -skipintro 1
wine "{1}" -skipintro 1
# portproton \"{1}\"
exit 0
'''.format(directory, filename)

script_path = os.path.join(directory, filename_without_extension + ".sh")
with open(script_path, 'w') as file:
  file.write(launch_script)
os.chmod(script_path, 0o755)

# --- Извлекаем иконку (.ico) из выбранного exe-файла ---
exe_path = os.path.join(directory, filename)
ico_path = os.path.join(directory, filename_without_extension + ".ico")
main_ico_ok = extract_ico(exe_path, ico_path)
if main_ico_ok:
  print(f"Извлечена иконка: {ico_path}")
else:
  print(f"Предупреждение: в {exe_path} не найдено иконок")

# --- Извлекаем иконки из всех exe-файлов рядом (для icons_for_wine) ---
output_dir = os.path.join(directory, "icons_for_wine")
os.makedirs(output_dir, exist_ok=True)

for root, dirs, files in os.walk(directory):
  # Пропускаем саму папку вывода, чтобы не обрабатывать её как источник
  dirs[:] = [name for name in dirs
             if os.path.abspath(os.path.join(root, name)) != os.path.abspath(output_dir)]
  for file in files:
    if not file.lower().endswith(".exe"):
      continue
    current_exe = os.path.join(root, file)
    # Формируем уникальное имя для иконки на основе относительного пути
    rel_path = os.path.relpath(current_exe, directory)
    safe_name = os.path.splitext(rel_path)[0].replace(os.sep, "_") + ".ico"
    current_ico = os.path.join(output_dir, safe_name)

    if extract_ico(current_exe, current_ico):
      print(f"Извлечена иконка: {current_ico}")
    else:
      print(f"Предупреждение: в {current_exe} не найдено иконок")

# --- Назначаем иконку эмблемой скрипта ---
if main_ico_ok and os.path.exists(ico_path):
  ico_uri = 'file://' + os.path.abspath(ico_path)
  try:
    subprocess.run(['gio', 'set', script_path, 'metadata::custom-icon', ico_uri])
  except OSError as error:
    print(f"Не удалось назначить иконку: {error}")

# --- Скрипт запуска через PortProton ---
show_list_id = '''#!/bin/bash
cd \"{0}\"
env "/home/egor/PortProton/data/scripts/start.sh" {1}
#portproton {1}
exit; '''.format(directory, filename)  # показать список устройств в терминале
portproton_script = os.path.join(
    directory, "script_steam_" + filename_without_extension + ".sh")
with open(portproton_script, 'w') as file:    # Записываем текст в файл
  file.write(show_list_id)
