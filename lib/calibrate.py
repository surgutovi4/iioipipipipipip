import json
import os
import time
import pygame

CAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gamepad_calibrations.json')
DEFAULT_DEADZONE = 0.08

NAMED_CONTROLS = [
    ("left_x",  "Двинь ЛЕВЫЙ стик ВПРАВО"),
    ("left_y",  "Двинь ЛЕВЫЙ стик ВПЕРЁД (от себя)"),
    ("right_x", "Двинь ПРАВЫЙ стик ВПРАВО"),
    ("right_y", "Двинь ПРАВЫЙ стик ВПЕРЁД (от себя)"),
    ("lt",      "Нажми ЛЕВЫЙ триггер (LT/L2) до упора"),
    ("rt",      "Нажми ПРАВЫЙ триггер (RT/R2) до упора"),
]


def _load_all():
    if not os.path.exists(CAL_FILE):
        return {}
    try:
        with open(CAL_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _save_all(data):
    with open(CAL_FILE, "w", encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def normalize(raw, cal):
    if not cal:
        return max(-1.0, min(1.0, raw))
    v = raw - cal["center"]
    dz = cal["deadzone"]

    if abs(v) < dz:
        return 0.0

    if v > 0:
        rng = cal["max"] - cal["center"] - dz
        if rng <= 0:
            return 0.0
        return max(-1.0, min(1.0, (v - dz) / rng))
    else:
        rng = cal["center"] - cal["min"] - dz
        if rng <= 0:
            return 0.0
        return max(-1.0, min(1.0, (v + dz) / rng))


class CalibratedJoystick:
    def __init__(self, joystick, require_calibration=False):
        self.js = joystick
        if not joystick.get_init():
            joystick.init()

        name = joystick.get_name()
        guid = joystick.get_guid() if hasattr(joystick, 'get_guid') else name
        all_cal = _load_all()
        cal_data = all_cal.get(guid) or all_cal.get(name)

        if cal_data is None:
            msg = f"[Gamepads] [!] Калибровка для '{name}' не найдена. Используются дефолты."
            if require_calibration:
                raise RuntimeError(msg)
            print(msg)
            self.axes_cal = {}
            self.mapping = {
                "left_x": {"axis": 0, "sign": 1},
                "left_y": {"axis": 1, "sign": -1},
                "right_x": {"axis": 2 if self.js.get_numaxes() > 2 else 0, "sign": 1},
                "right_y": {"axis": 3 if self.js.get_numaxes() > 3 else 1, "sign": -1},
                "lt": {"axis": 4 if self.js.get_numaxes() > 4 else 2, "sign": 1},
                "rt": {"axis": 5 if self.js.get_numaxes() > 5 else 3, "sign": 1},
            }
        else:
            self.axes_cal = cal_data.get("axes", {})
            self.mapping = cal_data.get("mapping", {})

    def get_axis(self, i):
        try:
            raw = self.js.get_axis(i)
            cal = self.axes_cal.get(str(i))
            return normalize(raw, cal) if cal else raw
        except Exception:
            return 0.0

    def get(self, name):
        try:
            m = self.mapping.get(name)
            if m is None:
                return 0.0
            return self.get_axis(m["axis"]) * m["sign"]
        except Exception:
            return 0.0

    def get_button(self, i):
        try:
            return self.js.get_button(i)
        except Exception:
            return 0

    def get_name(self):
        try:
            return self.js.get_name()
        except Exception:
            return "Unknown Joystick"

    def get_numaxes(self):
        try:
            return self.js.get_numaxes()
        except Exception:
            return 0


def _pump_sample(js, duration):
    n = js.get_numaxes()
    samples = [[] for _ in range(n)]
    end = time.time() + duration
    while time.time() < end:
        pygame.event.pump()
        for i in range(n):
            samples[i].append(js.get_axis(i))
        time.sleep(0.02)
    return samples


def _identify(js, centers, prompt):
    inp = input(f"  {prompt}\n  Двинь, удерживай, и жми Enter (или 's' = пропустить): ").strip().lower()
    if inp == 's':
        print("  -> пропущено")
        return None

    samples = _pump_sample(js, 0.8)
    deviations = []
    for i in range(js.get_numaxes()):
        avg = sum(samples[i]) / len(samples[i])
        deviations.append((i, avg - centers[i]))

    best_axis, dev = max(deviations, key=lambda x: abs(x[1]))
    if abs(dev) < 0.25:
        print(f"  [!] Слишком слабое отклонение ({dev:+.2f}), пропускаю.")
        return None

    sign = 1 if dev > 0 else -1
    print(f"  -> ось {best_axis}, знак {'+' if sign > 0 else '-'} (отклонение {dev:+.2f})")
    return {"axis": best_axis, "sign": sign}


def run_calibration():
    pygame.init()
    pygame.joystick.init()

    count = pygame.joystick.get_count()
    if count == 0:
        print("❌ Джойстики не найдены. Подключите геймпад по Bluetooth или USB.")
        return

    print(f"\nНайдено подключенных джойстиков: {count}")
    for i in range(count):
        j = pygame.joystick.Joystick(i)
        j.init()
        print(f"  [{i}] {j.get_name()} (осей: {j.get_numaxes()}, кнопок: {j.get_numbuttons()})")

    choice = 0
    if count > 1:
        try:
            choice = int(input(f"\nВыберите номер джойстика для калибровки (0..{count-1}): "))
        except ValueError:
            choice = 0

    js = pygame.joystick.Joystick(choice)
    js.init()
    name = js.get_name()
    guid = js.get_guid() if hasattr(js, 'get_guid') else name
    n = js.get_numaxes()
    print(f"\n=== Калибровка: {name} (GUID: {guid}) ===\n")

    input("Шаг 1/3. ОТПУСТИ все стики и триггеры в нейтраль. Нажми Enter для замера центра (3 сек)...")
    centers = [sum(s) / len(s) for s in _pump_sample(js, 3)]
    print(f"  Центры: {[f'{c:+.2f}' for c in centers]}\n")

    print("Шаг 2/3. Идентификация осей.")
    mapping = {}
    for key, prompt in NAMED_CONTROLS:
        result = _identify(js, centers, prompt)
        if result is not None:
            mapping[key] = result

    input("\nШаг 3/3. Нажми Enter, затем 6 сек КРУТИ ВСЕ стики по кругу и жми триггеры до упора...")
    rng = _pump_sample(js, 6)
    mins = [min(s) for s in rng]
    maxs = [max(s) for s in rng]

    axes = {}
    for i in range(n):
        axes[str(i)] = {
            "center": round(centers[i], 4),
            "min": round(mins[i], 4),
            "max": round(maxs[i], 4),
            "deadzone": DEFAULT_DEADZONE,
        }

    all_cal = _load_all()
    all_cal[guid] = {"name": name, "axes": axes, "mapping": mapping}
    all_cal[name] = {"guid": guid, "axes": axes, "mapping": mapping}
    _save_all(all_cal)
    print(f"\n✅ Калибровка успешно сохранена навсегда в {CAL_FILE}!")


if __name__ == "__main__":
    run_calibration()
