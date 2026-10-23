import socket
import json
import os
import time

_CONF_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'network_conf.json')

def _load_config():
    try:
        with open(_CONF_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"[DS] Файл {_CONF_FILE} не найден, используются значения по умолчанию.")
        return {}
    except json.JSONDecodeError as e:
        print(f"[DS] Ошибка парсинга network_conf.json: {e}")
        return {}

_conf = _load_config()
ROBOT_IP = _conf.get("robot_ip", "192.168.4.1")
PORT     = _conf.get("port", 65432)


def send_command(command, timeout=10):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect((ROBOT_IP, PORT))
            s.sendall(command.encode('utf-8'))
            return s.recv(1024).decode('utf-8')
    except Exception as e:
        return f"Ошибка связи: {e}"


def run_program():
    raw_list = send_command("GET_LIST")

    if "Error" in raw_list or "Ошибка" in raw_list:
        print(raw_list)
        return

    files = raw_list.split(',')
    if not files or files == ['']:
        print("Папка пуста.")
        return

    print("\nДоступные программы:")
    for i, file in enumerate(files):
        print(f"  {i + 1}. {file}")

    try:
        choice = int(input("\nВыберите номер программы для запуска: ")) - 1
        if 0 <= choice < len(files):
            selected_file = files[choice]
            print(f"Инициализация: {selected_file}")
            res1 = send_command(f"INIT:{selected_file}")
            print(f"Ответ INIT: {res1}")
            time.sleep(0.3)
            print("Старт программы...")
            res2 = send_command("START")
            print(f"Ответ START: {res2}")
        else:
            print("Неверный номер.")
    except ValueError:
        print("Введите число.")


def stop_program():
    print("Отправка команды остановки...")
    response = send_command("STOP")
    print(f"Ответ робота: {response}")


def get_status():
    response = send_command("STATUS")
    print(f"Статус робота: {response}")


def pair_gamepad():
    mac = input("Введите MAC геймпада (AA:BB:CC:DD:EE:FF): ").strip()
    if not mac:
        print("MAC не указан.")
        return

    print("\n[1/2] Переведите джойстик в режим сопряжения (pairing mode)...")
    print(f"[2/2] Отправка команды роботу для сопряжения с {mac}...\n")

    response = send_command(f"BT_PAIR:{mac}", timeout=90)
    print(f"Ответ робота: {response}")


def main():
    print(f"--- Eternity Driver Station ---")
    print(f"[DS] Подключение к роботу: {ROBOT_IP}:{PORT}")
    while True:
        print("\n1. Запустить программу на роботе")
        print("2. Остановить программу")
        print("3. Статус робота")
        print("4. Подключить геймпад по Bluetooth")
        print("0. Выход")
        choice = input("Выбор: ").strip()

        if choice == "1":
            run_program()
        elif choice == "2":
            stop_program()
        elif choice == "3":
            get_status()
        elif choice == "4":
            pair_gamepad()
        elif choice == "0":
            break
        else:
            print("Неверный выбор.")


if __name__ == "__main__":
    main()
