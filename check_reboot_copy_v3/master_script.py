import subprocess
import sys
from pathlib import Path
import time
from datetime import datetime

def run_script(script_name, args, description):
    print(f"\n{'='*60}")
    print(f"ЭТАП: {description}")
    print(f"{'='*60}")
    print(f"Запуск: {script_name} {' '.join(args)}")
    print(f"Время начала: {datetime.now().strftime('%H:%M:%S')}")
    
    result = subprocess.run(
        ['python', script_name] + args,
        capture_output=True,
        text=True,
        encoding='utf-8'
    )
    
    print(result.stdout)
    if result.stderr:
        print(f"Ошибки:\n{result.stderr}")
    
    print(f"Код завершения: {result.returncode}")
    print(f"Время окончания: {datetime.now().strftime('%H:%M:%S')}")
    
    return result.returncode == 0

def main():
    if len(sys.argv) < 3:
        print("Использование: python master_script.py <путь> <пользователь> [пароль]")
        print("Пример: python master_script.py \"c$\\Program Files\" \"DOMAIN\\Admin\"")
        sys.exit(1)
    
    path = sys.argv[1]
    user = sys.argv[2]
    password = sys.argv[3] if len(sys.argv) > 3 else None
    
    # 1. Копирование
    copy_args = [path, user]
    if not run_script("copy_distrib.py", copy_args, "Копирование дистрибутивов"):
        print("[WARNING] Ошибки при копировании, продолжаем...")
    
    # 2. Подготовка
    prepare_args = [user]
    if password:
        prepare_args.append(password)
    prepare_args.extend(["5", "true"])  # 5 потоков, принудительная перезагрузка
    
    input("\nНажмите Enter для начала подготовки систем...")
    if not run_script("reboot_prepare.py", prepare_args, "Подготовка систем"):
        print("[ERROR] Критические ошибки при подготовке!")
        return
    
    # 3. Установка
    install_args = [user]
    if password:
        install_args.append(password)
    install_args.append("5")  # 5 потоков
    
    input("\nНажмите Enter для начала установки ПО...")
    if not run_script("psexec_install.py", install_args, "Установка ПО"):
        print("[WARNING] Ошибки при установке, проверьте логи")
    
    print(f"\n{'='*60}")
    print(f"ПОЛНЫЙ ЦИКЛ ЗАВЕРШЁН!")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()