# XIII (2003): проблема «быстрой загрузки» — полное описание для разработки модификации

> Документ подготовлен 2026-12-06 на реальной установке игры. Он описывает проблему,
> все проверенные факты, что уже пробовали и почему не вышло, и направления для новой
> модели/моддера. Задача: сделать так, чтобы после «сохранения где угодно» игра
> возвращала игрока именно в ту точку (и, в идеале, в то состояние мира).

---

## 1. Кратко

- В XIII **быстрое сохранение (F5) сохраняет только чекпоинт**, а не текущую позицию игрока.
  Быстрая загрузка (F9) грузит этот же слот и возвращает на последний чекпоинт (`#PlayerStart`).
- В движке **остался и стандартный механизм UE2** (`QuickSave` → `SaveGame 9` → `Save\Save9.usa`,
  `QuickLoad` → `?load=9`), но он **не работает**: сохранение уровня падает с ошибкой
  `Can't save ..\Save\Save9.usa: Graph is linked to external private object Package Transient`.
- Готового патча/мода, исправляющего это, нет. Нужна модификация (UnrealScript) или
  виртуальная машина со снимками.

---

## 2. Окружение

| Параметр | Значение |
|---|---|
| Игра | XIII (2003, Ubisoft), PC-версия, **русская локализация** (`Language=rut`, файлы `.rut`) |
| Движок | Unreal Engine 2, версия **829-145**, собрана `Mar 12 2004` |
| Патч | Unofficial Patch 1.4 by Opaquit уже установлен |
| ОС | Linux (Mint-подобная), AMD Radeon 780M (Mesa RADV), 16 CPU |
| Запуск | `wine XIII.exe -skipintro 1` из `system/XIII.sh` |
| Wine-префикс | `/home/egor/.wine` |
| Установка | `/mnt/807EB5FA7EB5E954/games/XIII` |
| Лог игры | `system/XIII.log` (русский текст в логе заменяется байтами `0x7F`!) |
| Консоль в игре | **F2** (`ConsoleKey=113` в `Default.ini`) |

В `system/` есть всё для моддинга: `UCC.exe` (компилятор UnrealScript версии **829-145**),
`XIIIEd.exe` + `Editor.dll` (редактор), исходные `*.u` пакеты. В `Maps/` — 64 карты `.unr`.

**Исходный код UnrealScript XIII опубликован:**
- https://github.com/pingwindev/xiii-unrealscript
- https://github.com/VideogameSources/XIII

---

## 3. Как устроена система сохранений XIII

### 3.1 Файл сохранения

`/mnt/807EB5FA7EB5E954/games/XIII/Save/XIII.pro` (25600 байт) =
**10 слотов × 2048 байт + 5120 байт конфига пользователя** (10×2048+5120 = 25600).

Из лога:
```
Log: Data saved in slot 0 took 292 bytes where 2048 could be used
Log: User config took 1642 bytes where 5120 could be used
```

- Слот 0 (смещение 0): чекпоинт-сохранение.
  Заголовок: `01 03 11 "Brighton Beach 1" 00 ...`, zlib-поток начинается с 0x22.
- Слоты 1–9: пустые (нули). Слот 9 начинается с `0x4800` (9×2048).
- Конфиг: с 20480. Формат: 6 байт заголовка (`68 19 a5 13 00 00`; второе u16 = размер
  распакованного блока + 1), затем zlib-поток (текст вида `DefUser.ini`), затем нули.
- **Важно:** при выходе из игры конфиг перезаписывается из памяти, поэтому править `.pro`
  можно только при закрытой игре.

Распакованное содержимое слота 0 (главное):
```
Plage00#PlayerStart  XIII
Class=XIII.XIIIPlayerPawn Name=XIIIPlayerPawn1
{
}
Class=XIII.XIIILeftHand Name=XIIILeftHand1
{
}
Class=XIII.XIIIThingsToSave Name=XIIIThingsToSave0
{
Health=150
XIIISaveGameTriggerTag=Debut
SpeedFactorLimit=1.000000
ObjectivesState=((bPrimary=True))
CheckpointNumber=1
}
```
**Позиции/поворота игрока в сохранении нет вообще.** URL сохранения — `карта#PlayerStart`.

### 3.2 Чекпоинт

`XIII/Classes/XIIIThingsToSave.uc`:
```text
var travel int Health;
var travel name XIIISaveGameTriggerTag;
var travel float SpeedFactorLimit;
var travel array<XIIIGoals> ObjectivesState;
var travel int CheckpointNumber;
var travel sound SoundToLaunch;
```
`var travel`-поля и есть переносимое состояние. Координат среди них нет.

`XIII/Classes/XIIISaveGameTrigger.uc` (state GoSaving, DoSave):
```text
S = Spawn(class'XIIIThingsToSave',,,P.Location);
S.GiveTo(P);
S.XIIISaveGameTriggerTag = Tag;
S.Health = P.Health;
S.CheckpointNumber = GI.CheckpointNumber;   // GI.CheckpointNumber++
...
SaveAtCheckpoint(TeleporterName, St);        // native (Engine.Actor)
```

Загрузка (из лога):
```
Log: Browse: Plage00?... #PlayerStart
Log: Incoming travelling actor of class XIII.XIIIPlayerPawn
...
ScriptLog: ClientRestart Plage00.XIIIPlayerController2 Pawn=Plage00.XIIIPlayerPawn2
ScriptLog:   # TRIGGERING StartSpot.Event=Debut
```
То есть пешка получает `ClientRestart` на `StartSpot` (PlayerStart чекпоинта).

### 3.2 Клавиши F5/F9 (кастомный путь, слот 0)

`PC/xidinterf.u`, `XIDInterf.XIIIConsole.KeyEvent` (декомпиляция):
```text
if (Action == 1)
  if (Level.bLonePlayer && !(Level.Title == "mapmenu"))
    if (Key == 116)          // F5
      qsManager = Spawn(Class'xidinterf.XIIIQuickSLManager');
      ClientMessage(QuickSaveString); qsManager.RequestQuickSave();
    else if (Key == 120)     // F9
      qsManager = Spawn(...); qsManager.RequestQuickLoad();
```
F8 (119) не обрабатывается.

`XIIIQuickSLManager`:
```text
QuickSaving:  GUIController.RequestWriteSlot(0);  while(!IsWriteSlotFinished) Sleep(0.1);
QuickLoading: GUIController.RequestIsSlotEmpty(0); while(...) Sleep(0.1);
              if (ReturnCode==0 && IsEmpty==0) { GUIController.RequestReadSlot(0); ... }
```
**F5 и F9 работают с тем же слотом 0, куда пишет и чекпоинт.**

### 3.3 Стандартный механизм UE2 (слот 9) — всё ещё в движке

`Engine/Classes/PlayerController.uc` (есть и в установленной `engine.u`, проверено декомпиляцией):
```text
exec function QuickSave()
{
    if ((Pawn.Health > 0) && (Level.NetMode == NM_Standalone))
    {
        ClientMessage(QuickSaveString);
        ConsoleCommand("SaveGame 9");
    }
}
exec function QuickLoad()
{
    if (Level.NetMode == NM_Standalone)
        ClientTravel("?load=9", TRAVEL_Absolute, false);
}
```

В `Engine.dll` есть строки `SAVEGAME`, `%s\Save%i.usa`, `%s\Save%i.usa?load` — то есть
сохранение/загрузка через отдельные файлы `Save\Save9.usa`.

---

## 4. Что уже пробовали и почему не вышло

### 4.1 F5/F9 как есть
Работает, но это чекпоинт: другой информации в сохранении нет. Не лечится настройками.

### 4.2 Патчи
| Патч | Результат |
|---|---|
| Unofficial Patch 1.4 (Opaquit) | Уже стоит. Сохранения не меняет. |
| 1.4.2.1 / All-In-One Installer (ModDB) | Не меняет систему сохранений. |
| Mongoose Fix (github TGP482/XIII-MongooseFix) | Современные фиксы, `AllowCheats`, но сохранения не трогает. |

### 4.3 F6/F7 = стандартные QuickSave/QuickLoad (слот 9)
Были добавлены привязки `F6=QuickSave`, `F7=QuickLoad` в профиль (`XIII.pro`, блок конфига) и
`DefUser.ini`. Привязки работают, **но сохранение падает**:

```
Warning: LinkerSave Transient.LinkerSave0
Warning: ..\Save\Save9.usa: ... Package Transient
Log: Save=65.648743
Warning: Referencers of Package Transient:
Warning:    System Transient.System0
Warning:    WindowManager Transient.WindowManager0
Warning:    GameEngine Transient.GameEngine0
Warning:    XIIISaveMenuStack Transient.XIIISaveMenuStack0
...
```
Повторная попытка: `Save=84.055771` — тот же результат. `Save9.usa` не создаётся, остаётся
пустой `Save.tmp`.

`F7` при отсутствии файла уходит в бесконечный цикл:
```
Log: Browse: Index.unr?load=9?Name=XIII?Class=XIII.XIIIPlayerPawn?team=255
Log: Start LoadMap: ..\Save\Save9.usa?Name=XIII?...?load
Warning: '..\Save\Save9.usa': не найден ...
```
(на экране: «Ошибка загрузки… '..\Save\Save9.usa'»).

---

## 5. Ключевая ошибка и её причина

Точный текст из `system/Core.int`:
```
FailedSavePrivate=Can't save %s: Graph is linked to external private object %s
```
В нашем случае `%s` = `..\Save\Save9.usa` и объект `Package Transient`.

Механика:
1. `SaveGame 9` → движок сериализует **весь граф объектов уровня** в `Save9.usa`.
2. У XIII множество объектов создаётся в рантайме в служебном пакете `Transient`
   (GUI-меню, `XIIISaveMenuStack`, `LinkerLoad`, прокси-материалы и т.д.), и часть из них
   связана с объектами уровня.
3. Сериализатор UE2 отказывается писать объект, внешний пакет которого не входит в
   сохраняемый набор, и прерывает сохранение.

Именно поэтому Ubisoft заменила стандартную систему сохранений своей чекпоинтовой.

---

## 6. Альтернативы без модификации игры

| Способ | Работает? | Комментарий |
|---|---|---|
| Снапшот ВМ (QEMU/KVM и т.п.) | Да | Единственный честный «save anywhere»: снимок всей памяти. Нужна виртуалка с игрой. |
| CRIU (заморозка Wine-процесса) | Скорее нет | Не восстановит Vulkan/RADV-контекст, X11, звук. |
| `kill -STOP` | Пауза | Не сохраняет, только пауза. |

---

## 7. Направления модификации (для новой модели)

### A. «Телепорт после загрузки чекпоинта» (проще всего)
- Новый `Interaction`/`Mutator`-пакет (собирается UCC 829-145).
- По горячей клавише: сохранить `Pawn.Location/Rotation` (и `Controller.Rotation`) в `config`-переменные
  (`SaveConfig()` пишет в User.ini).
- После загрузки чекпоинта (хук в `PlayerController.ClientRestart` или `XIIIGameInfo.AcceptInventory`)
  телепортировать игрока: `SetLocation(SavedLocation + (0,0,øCollisionHeight))`, `SetRotation(...)`,
  `SetPhysics(PHYS_Walking)`, `Velocity = vect(0,0,0)`.
- **Ограничение:** мир остаётся на состоянии чекпоинта (враги, двери, скрипты). Это телепорт,
  а не полный снимок.

### B. Починить стандартный `SaveGame` (идеально, но сложно)
- Найти конкретный объект(ы) из `Transient`, на которые ссылается граф уровня, и отвязать/уничтожить
  их перед сохранением (например, GUI/меню-объекты), либо
- патчить проверку в `Core.dll` (бинарь, рискованно).
- Если сохранение удастся, `QuickLoad` восстановит **полное** состояние, включая позицию, врагов,
  двери и т.д. Это настоящий «save anywhere».

### C. Гибрид через `XIIIThingsToSave`
- Добавить `var travel vector SavedLocation; var travel rotator SavedRotation;` и восстанавливать
  в `XIIIGameInfo.AcceptInventory` (там же, где восстанавливаются Health/Objectives).
- Формат `.pro` не ломается (travel-поля сериализуются как остальные), но мир всё равно
  чекпоинтовый.

---

## 8. Полезные технические детали

### 8.1 Сборка `.u`
- `system/UCC.exe` версии **829-145** (ровно версия игры).
- `UCC.log` (2004): `Critical: MisingIni / appInit` — компилятор требует корректных ini.
  Стоит попробовать `ucc make` с `-ini=...` и правильным `Default.ini`.
- Версия пакетов игры: `Package Version:100/58` (UELib), `Build:XIII`.

### 8.2 Разбор `.pro` (Python)
```python
import zlib, pathlib
data = pathlib.Path("Save/XIII.pro").read_bytes()
# слот N: data[N*2048 : N*2048+2048]  (zlib-поток внутри слота)
# конфиг: заголовок 6 байт с 20480, zlib с 20486
d = zlib.decompressobj(); print(d.decompress(data[20486:]).decode("latin1"))
```

### 8.3 Декомпиляция `.u`
- UELib: https://github.com/EliotVU/Unreal-Library (`dotnet build CLI` → `obj decompile <Class.Function>`).
- Классы: `Engine.PlayerController.QuickSave/QuickLoad`, `XIDInterf.XIIIConsole.KeyEvent`,
  `XIDInterf.XIIIQuickSLManager.QuickSaving/QuickLoading`, `XIII.XIIIGameInfo.AcceptInventory`.

### 8.4 Прочее
- `Default.ini`: `AllowCheatCodes=False`, `ConsoleKey=113 (F2)`.
- Читы можно включить Mongoose Fix (`AllowCheats=1`).
- Игра под Wine иногда зависает на загрузке при запуске из скрипта (у автора документа);
  у владельца машины обычно работает.

---

## 9. Состояние файлов на этой машине (что изменено)

- `Save/XIII.pro` — в потоке конфига добавлены `F6=QuickSave`, `F7=QuickLoad`; значения
  float укорочены (`DesiredFOV=85`, `DefaultFOV=85`, `fCrosshairSize=2`, `Bob=0.016`,
  `MouseSmoothThreshold=0.07`) так, чтобы размер блока не изменился. **Данные слота 0 не тронуты.**
- `system/DefUser.ini` — добавлены те же две строки F6/F7.
- Резервные копии: `backup_before_2026-12-06/` в этой же папке игры
  (`XIII.pro.orig`, `XIII.pro.pre_bind`, `DefUser.ini.pre_bind`).
  Откат: скопировать `XIII.pro.pre_bind` → `Save/XIII.pro` (при закрытой игре).

---

## 10. Ссылки

- PCGamingWiki XIII: https://www.pcgamingwiki.com/wiki/XIII
- Исходники UnrealScript: https://github.com/pingwindev/xiii-unrealscript
- All-In-One Installer: https://www.moddb.com/games/xiii/downloads/xiii-all-in-one-installer
- Opaquit (патч 1.4): https://xiii.opaquit.com/downloads.php
- Mongoose Fix: https://github.com/TGP482/XIII-MongooseFix
- Сохранения с чекпоинтов: https://xiii.opaquit.com/savegames.php
- UELib: https://github.com/EliotVU/Unreal-Library

---

## 11. Открытые вопросы

1. Какой именно объект из `Transient` отвязывает сейвер, и можно ли его уничтожить до сохранения?
2. Работает ли `SaveGame 9` на «чистой» карте сразу после загрузки (до открытия меню)?
3. Можно ли собрать пакет через UCC 829-145 и подгрузить его без пересборки `XIII.u`?
4. Достаточно ли `var travel`-полей в `XIIIThingsToSave` для восстановления позиции на загрузке,
   или `ClientRestart` перезапишет позицию после `AcceptInventory`?
