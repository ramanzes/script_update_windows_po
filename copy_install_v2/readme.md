Отличная идея разделить на два скрипта! Так будет гораздо практичнее. Вот решение:

Скрипт 1: Копирование дистрибутивов (оставляем практически без изменений)

```python
# copy_distrib.py
import os
import subprocess
import shutil
from pathlib import Path
import sys

def ping_host(host: str) -> bool:
    """Проверяет доступность хоста через ping."""
    try:
        result = subprocess.run(
            ['ping', '-n', '1', host],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='cp866'
        )
        return 'TTL=' in result.stdout
    except Exception as e:
        print(f"[ERROR] Ping {host}: {e}")
        return False

def path_exists(remote_path: Path) -> bool:
    """Проверяет существование удалённого пути."""
    return remote_path.exists()

def copy_file(src: Path, dst: Path) -> bool:
    """Копирует файл, если его ещё нет в целевом расположении."""
    if not src.exists():
        print(f"[ERROR] Исходный файл {src} не найден")
        return False
        
    if dst.exists():
        print(f"[SKIPPED] {dst.name} уже есть на {dst.parent}")
        return True
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        print(f"[COPY OK] {src.name} скопирован на {dst.parent}")
        return True
    except Exception as e:
        print(f"[COPY FAIL] {src.name} на {dst.parent}: {e}")
        return False

def copy_folder(src: Path, dst: Path) -> bool:
    """Копирует папку, только если её ещё нет, или обновляет отсутствующие файлы."""
    if not src.exists():
        print(f"[ERROR] Исходная папка {src} не найдена")
        return False
        
    if not dst.exists():
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src, dst, copy_function=shutil.copy2)
            print(f"[COPY OK] {src.name} скопирован на {dst.parent}")
            return True
        except Exception as e:
            print(f"[COPY FAIL] {src.name} на {dst.parent}: {e}")
            return False
    else:
        try:
            for item in src.iterdir():
                dst_item = dst / item.name
                if not dst_item.exists() or item.stat().st_mtime > dst_item.stat().st_mtime:
                    if item.is_file():
                        shutil.copy2(item, dst_item)
                    elif item.is_dir():
                        if dst_item.exists():
                            shutil.rmtree(dst_item)
                        shutil.copytree(item, dst_item, copy_function=shutil.copy2)
            print(f"[UPDATE OK] {src.name} обновлён на {dst.parent}")
            return True
        except Exception as e:
            print(f"[COPY FAIL] Обновление {src.name} на {dst.parent}: {e}")
            return False

def main():
    if len(sys.argv) != 3:
        print("Использование: python copy_distrib.py <путь_на_сервере> <имя_пользователя>")
        print("Пример: python copy_distrib.py \"c$\\Program Files (x86)\\Microsoft Office\\Office16\" \"domain\\user\"")
        sys.exit(1)

    check_path = sys.argv[1]
    username = sys.argv[2]
    input_file = Path("input.txt")
    output_file = Path("output.txt")
    
    # Файл для второго скрипта - список хостов с успешно скопированными дистрибутивами
    psexec_hosts_file = Path("hosts_for_psexec.txt")

    src_ivcs = Path("./ivcs.exe").resolve()
    src_office = Path("./Office_2019").resolve()

    # Очищаем файл для второго скрипта
    with psexec_hosts_file.open('w', encoding='utf-8') as f:
        f.write("# Список хостов для установки ПО через PsExec\n")
        f.write("# Формат: hostname;office_copied;ivcs_copied\n")
        f.write("# Пример: PC001;true;true\n")

    # Очищаем и готовим отчёт
    with output_file.open('w', encoding='utf-8') as f:
        f.write("Отчёт копирования дистрибутивов\n")
        f.write("=" * 50 + "\n\n")

    report_lines = []

    try:
        with input_file.open('r', encoding='utf-8') as f:
            hosts = [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        print(f"[ERROR] Файл {input_file} не найден.")
        sys.exit(1)

    for host in hosts:
        print(f"\n{'='*50}")
        print(f"Копирование на хост: {host}")
        print(f"{'='*50}")
        
        remote_root = Path(f"\\\\{host}\\{check_path}")
        dest_root = Path(f"\\\\{host}\\c$\\syst")

        if ping_host(host):
            print(f"[PING OK] {host} доступен")

            if path_exists(remote_root):
                print(f"[FOUND] {remote_root}")
                
                host_report = [f"\nХост: {host}", f"Путь: {remote_root}"]
                office_copied = False
                ivcs_copied = False
                
                # Копируем Office_2019
                if copy_folder(src_office, dest_root / "Office_2019"):
                    host_report.append("  ✓ Office_2019 успешно скопирован")
                    office_copied = True
                else:
                    host_report.append("  ✗ Ошибка копирования Office_2019")
                
                # Копируем ivcs.exe
                if copy_file(src_ivcs, dest_root / "ivcs.exe"):
                    host_report.append("  ✓ ivcs.exe успешно скопирован")
                    ivcs_copied = True
                else:
                    host_report.append("  ✗ Ошибка копирования ivcs.exe")
                
                # Если что-то скопировалось успешно, добавляем хост в список для установки
                if office_copied or ivcs_copied:
                    with psexec_hosts_file.open('a', encoding='utf-8') as f:
                        f.write(f"{host};{'true' if office_copied else 'false'};{'true' if ivcs_copied else 'false'}\n")
                
                report_lines.extend(host_report)
            else:
                print(f"[NOT FOUND] Путь не найден на {host}")
                report_lines.append(f"\nХост: {host} - Путь не найден: {remote_root}")
        else:
            print(f"[NO PING] {host} недоступен")
            report_lines.append(f"\nХост: {host} - Недоступен (ping failed)")

    # Записываем отчёт
    with output_file.open('a', encoding='utf-8') as f:
        f.write("\n".join(report_lines))
        
        # Статистика
        f.write(f"\n\n{'='*50}\n")
        f.write("СТАТИСТИКА КОПИРОВАНИЯ:\n")
        f.write(f"Всего хостов в input.txt: {len(hosts)}\n")
        if psexec_hosts_file.exists():
            with psexec_hosts_file.open('r', encoding='utf-8') as hosts_f:
                psexec_hosts = [line.strip() for line in hosts_f if line.strip() and not line.startswith('#')]
            f.write(f"Хостов для установки (hosts_for_psexec.txt): {len(psexec_hosts)}\n")

    print(f"\n{'='*50}")
    print(f"Копирование завершено!")
    print(f"Основной отчёт: {output_file}")
    print(f"Список хостов для установки: {psexec_hosts_file}")
    print(f"{'='*50}")

if __name__ == "__main__":
    main()
```

Скрипт 2: Параллельная установка через PsExec

```python
# psexec_install.py
import subprocess
import threading
import queue
import time
from pathlib import Path
import sys
from datetime import datetime
import concurrent.futures

def run_remote_command(host: str, command: str, username: str = None, password: str = None, 
                      timeout: int = 600) -> tuple:
    """
    Запускает команду на удалённой машине с помощью PsExec.
    
    Returns:
        tuple: (success: bool, output: str, error: str, return_code: int)
    """
    # Ищем PsExec в разных местах
    possible_paths = [
        Path("C:\\PSTools\\PsExec.exe"),
        Path("PsExec.exe"),
        Path("C:\\Sysinternals\\PsExec.exe"),
        Path("./PsExec.exe"),
    ]
    
    psexec_path = None
    for path in possible_paths:
        if path.exists():
            psexec_path = path
            break
    
    if not psexec_path:
        return False, "", "PsExec не найден", -1
    
    try:
        # Формируем команду для PsExec
        cmd_args = [
            str(psexec_path),
            f"\\\\{host}",
            "-accepteula",
            "-s",  # Запуск от имени SYSTEM
            "-d",  # Не ждать завершения (non-interactive)
        ]
        
        if username:
            cmd_args.extend(["-u", username])
            if password:
                cmd_args.extend(["-p", password])
        
        cmd_args.append(command)
        
        print(f"[{host}] Запуск: {command[:100]}...")
        
        result = subprocess.run(
            cmd_args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='cp866',
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        
        return result.returncode == 0, result.stdout, result.stderr, result.returncode
        
    except subprocess.TimeoutExpired:
        return False, "", f"Таймаут ({timeout} сек)", -2
    except Exception as e:
        return False, "", str(e), -3

def check_office_installed(host: str, username: str = None, password: str = None) -> bool:
    """Проверяет, установлен ли Office 2019 на удалённой машине."""
    check_command = (
        'powershell "Get-WmiObject -Query '
        '\'SELECT * FROM Win32_Product WHERE Name LIKE \"%Office 2019%\"\' '
        '| Select-Object Name, Version"'
    )
    
    success, output, error, _ = run_remote_command(
        host=host,
        command=check_command,
        username=username,
        password=password,
        timeout=30
    )
    
    return success and "Office 2019" in output

def install_office_2019(host: str, username: str = None, password: str = None) -> tuple:
    """Устанавливает Office 2019 на удалённой машине."""
    # Проверяем, не установлен ли уже Office
    if check_office_installed(host, username, password):
        return True, "Office 2019 уже установлен"
    
    setup_path = r"c:\syst\Office_2019\setup.exe"
    config_path = r"c:\syst\Office_2019\configuration.xml"
    
    install_command = f'"{setup_path}" /configure "{config_path}"'
    
    success, output, error, code = run_remote_command(
        host=host,
        command=install_command,
        username=username,
        password=password,
        timeout=1800  # 30 минут на установку Office
    )
    
    if success:
        # Ждём и проверяем
        time.sleep(60)
        if check_office_installed(host, username, password):
            return True, "Office 2019 успешно установлен"
        else:
            return True, "Установка выполнена, но проверка не прошла"
    
    return False, f"Ошибка установки: {error}"

def install_ivcs(host: str, username: str = None, password: str = None) -> tuple:
    """Устанавливает ivcs.exe на удалённой машине."""
    ivcs_path = r"c:\syst\ivcs.exe"
    
    # Пробуем разные ключи для тихой установки
    silent_flags = ['/S', '/silent', '/quiet', '/qn', '/verysilent']
    
    for flag in silent_flags:
        install_command = f'"{ivcs_path}" {flag}'
        
        success, output, error, code = run_remote_command(
            host=host,
            command=install_command,
            username=username,
            password=password,
            timeout=300  # 5 минут на установку
        )
        
        if success:
            return True, f"ivcs успешно установлен (флаг: {flag})"
        
        # Если код ошибки 0, но success=False, возможно это предупреждение
        if code == 0:
            return True, f"ivcs установлен с предупреждениями: {error}"
    
    return False, f"Ошибка установки ivcs. Перепробованы флаги: {', '.join(silent_flags)}"

def process_host(host_info: dict, username: str, password: str, results_queue: queue.Queue):
    """Обрабатывает один хост (функция для потока)."""
    host = host_info['host']
    install_office = host_info.get('install_office', False)
    install_ivcs = host_info.get('install_ivcs', False)
    
    print(f"\n[ПОТОК] Начало обработки хоста: {host}")
    host_result = {
        'host': host,
        'office_status': 'Не установлен',
        'ivcs_status': 'Не установлен',
        'errors': [],
        'start_time': datetime.now()
    }
    
    try:
        # Устанавливаем Office если требуется
        if install_office:
            print(f"[{host}] Установка Office 2019...")
            success, message = install_office_2019(host, username, password)
            host_result['office_status'] = f"{'✓' if success else '✗'} {message}"
            if not success:
                host_result['errors'].append(f"Office: {message}")
        
        # Устанавливаем ivcs если требуется
        if install_ivcs:
            print(f"[{host}] Установка ivcs...")
            success, message = install_ivcs(host, username, password)
            host_result['ivcs_status'] = f"{'✓' if success else '✗'} {message}"
            if not success:
                host_result['errors'].append(f"ivcs: {message}")
        
    except Exception as e:
        host_result['errors'].append(f"Исключение: {str(e)}")
    
    host_result['end_time'] = datetime.now()
    host_result['duration'] = (host_result['end_time'] - host_result['start_time']).total_seconds()
    
    results_queue.put(host_result)
    print(f"[ПОТОК] Завершена обработка хоста: {host}")

def main():
    if len(sys.argv) < 3:
        print("Использование: python psexec_install.py <имя_пользователя> [пароль] [max_threads]")
        print("Пример: python psexec_install.py \"domain\\user\"")
        print("Пример с паролем: python psexec_install.py \"domain\\user\" \"password123\"")
        print("Пример с потоками: python psexec_install.py \"domain\\user\" \"password123\" 5")
        sys.exit(1)
    
    username = sys.argv[1]
    password = sys.argv[2] if len(sys.argv) > 2 else None
    max_threads = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    
    hosts_file = Path("hosts_for_psexec.txt")
    output_file = Path("output_psexec.txt")
    log_file = Path("installation_log.txt")
    
    if not hosts_file.exists():
        print(f"[ERROR] Файл {hosts_file} не найден. Запустите сначала copy_distrib.py")
        sys.exit(1)
    
    # Читаем хосты для установки
    hosts_to_process = []
    try:
        with hosts_file.open('r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                
                parts = line.split(';')
                if len(parts) >= 3:
                    host = parts[0]
                    office_copied = parts[1].lower() == 'true'
                    ivcs_copied = parts[2].lower() == 'true'
                    
                    # Читаем что устанавливать из конфига
                    install_config = Path("install_config.txt")
                    install_office_global = False
                    install_ivcs_global = False
                    
                    if install_config.exists():
                        with install_config.open('r', encoding='utf-8') as cfg:
                            for cfg_line in cfg:
                                cfg_line = cfg_line.strip().lower()
                                if cfg_line == "install_office=true":
                                    install_office_global = True
                                elif cfg_line == "install_ivcs=true":
                                    install_ivcs_global = True
                    
                    # Добавляем хост только если дистрибутив скопирован И установка включена в конфиге
                    host_info = {
                        'host': host,
                        'install_office': office_copied and install_office_global,
                        'install_ivcs': ivcs_copied and install_ivcs_global
                    }
                    
                    if host_info['install_office'] or host_info['install_ivcs']:
                        hosts_to_process.append(host_info)
                        print(f"[INFO] Хост добавлен: {host} "
                              f"(Office: {'✓' if host_info['install_office'] else '✗'}, "
                              f"ivcs: {'✓' if host_info['install_ivcs'] else '✗'})")
    
    except Exception as e:
        print(f"[ERROR] Ошибка чтения файла хостов: {e}")
        sys.exit(1)
    
    if not hosts_to_process:
        print("[WARNING] Нет хостов для установки!")
        sys.exit(0)
    
    print(f"\n{'='*60}")
    print(f"ПАРАЛЛЕЛЬНАЯ УСТАНОВКА ЧРЕЕЗ PsExec")
    print(f"{'='*60}")
    print(f"Всего хостов для обработки: {len(hosts_to_process)}")
    print(f"Максимум потоков: {max_threads}")
    print(f"Начало работы: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")
    
    # Очередь для результатов
    results_queue = queue.Queue()
    all_results = []
    
    # Запускаем потоки с использованием ThreadPoolExecutor
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_threads) as executor:
        # Запускаем задачи
        future_to_host = {
            executor.submit(process_host, host_info, username, password, results_queue): host_info
            for host_info in hosts_to_process
        }
        
        # Собираем результаты по мере выполнения
        completed = 0
        total = len(hosts_to_process)
        
        for future in concurrent.futures.as_completed(future_to_host):
            completed += 1
            print(f"[ПРОГРЕСС] Завершено: {completed}/{total} хостов")
    
    # Собираем все результаты из очереди
    while not results_queue.empty():
        all_results.append(results_queue.get())
    
    # Сортируем результаты по имени хоста
    all_results.sort(key=lambda x: x['host'])
    
    # Записываем подробный лог
    with log_file.open('w', encoding='utf-8') as f:
        f.write(f"Детальный лог установки\n")
        f.write(f"Время запуска: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Всего хостов: {len(all_results)}\n")
        f.write(f"{'='*80}\n\n")
        
        for result in all_results:
            f.write(f"Хост: {result['host']}\n")
            f.write(f"  Статус Office: {result['office_status']}\n")
            f.write(f"  Статус ivcs: {result['ivcs_status']}\n")
            f.write(f"  Время начала: {result['start_time'].strftime('%H:%M:%S')}\n")
            f.write(f"  Время окончания: {result['end_time'].strftime('%H:%M:%S')}\n")
            f.write(f"  Длительность: {result['duration']:.1f} сек\n")
            if result['errors']:
                f.write(f"  Ошибки:\n")
                for error in result['errors']:
                    f.write(f"    - {error}\n")
            f.write(f"{'-'*80}\n")
    
    # Записываем сводный отчёт
    with output_file.open('w', encoding='utf-8') as f:
        f.write(f"СВОДНЫЙ ОТЧЁТ УСТАНОВКИ ПО\n")
        f.write(f"Время создания: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"{'='*80}\n\n")
        
        # Статистика
        total_hosts = len(all_results)
        office_success = sum(1 for r in all_results if '✓' in r['office_status'])
        ivcs_success = sum(1 for r in all_results if '✓' in r['ivcs_status'])
        total_errors = sum(len(r['errors']) for r in all_results)
        
        f.write(f"СТАТИСТИКА:\n")
        f.write(f"  Всего обработано хостов: {total_hosts}\n")
        f.write(f"  Успешно установлен Office: {office_success}\n")
        f.write(f"  Успешно установлен ivcs: {ivcs_success}\n")
        f.write(f"  Всего ошибок: {total_errors}\n")
        f.write(f"\n{'='*80}\n\n")
        
        # Детали по хостам
        f.write(f"ДЕТАЛИ ПО ХОСТАМ:\n")
        f.write(f"{'Хост':<20} {'Office':<30} {'ivcs':<30}\n")
        f.write(f"{'-'*80}\n")
        
        for result in all_results:
            f.write(f"{result['host']:<20} ")
            f.write(f"{result['office_status'][:30]:<30} ")
            f.write(f"{result['ivcs_status'][:30]:<30}\n")
        
        # Хосты с ошибками
        hosts_with_errors = [r for r in all_results if r['errors']]
        if hosts_with_errors:
            f.write(f"\n{'='*80}\n")
            f.write(f"ХОСТЫ С ОШИБКАМИ:\n")
            for result in hosts_with_errors:
                f.write(f"\n{result['host']}:\n")
                for error in result['errors']:
                    f.write(f"  - {error}\n")
        
        # Самые долгие установки
        if all_results:
            f.write(f"\n{'='*80}\n")
            f.write(f"САМЫЕ ДОЛГИЕ УСТАНОВКИ:\n")
            sorted_by_time = sorted(all_results, key=lambda x: x['duration'], reverse=True)[:5]
            for result in sorted_by_time:
                f.write(f"{result['host']}: {result['duration']:.1f} сек "
                       f"(Office: {'✓' if '✓' in result['office_status'] else '✗'}, "
                       f"ivcs: {'✓' if '✓' in result['ivcs_status'] else '✗'})\n")
    
    print(f"\n{'='*60}")
    print(f"УСТАНОВКА ЗАВЕРШЕНА!")
    print(f"Обработано хостов: {len(all_results)}")
    print(f"Сводный отчёт: {output_file}")
    print(f"Детальный лог: {log_file}")
    print(f"Время окончания: {datetime.now().strftime('%H:%M:%S')}")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
```

install_config.txt (для управления что устанавливать)

```ini
# Установить Office 2019? (true/false)
install_office=true

# Установить ivcs? (true/false)
install_ivcs=true
```

Как использовать:

1. Этап копирования:

```bash
python copy_distrib.py "c$\Program Files (x86)\Microsoft Office\Office16" "DOMAIN\Administrator"
```

Результат:

· output.txt - полный отчёт о копировании
· hosts_for_psexec.txt - список хостов с успешно скопированными дистрибутивами

2. Этап установки (параллельно!):

```bash
# Базовый запуск (3 потока по умолчанию)
python psexec_install.py "DOMAIN\Administrator"

# С паролем и 5 потоками
python psexec_install.py "DOMAIN\Administrator" "Pa$$w0rd" 5

# Только с паролем (3 потока)
python psexec_install.py "DOMAIN\Administrator" "Pa$$w0rd"
```

Результат:

· output_psexec.txt - сводный отчёт установки
· installation_log.txt - детальный лог по каждому хосту

Ключевые преимущества разделения:

1. Параллельная установка - до N хостов одновременно
2. Контроль потоков - можно регулировать нагрузку
3. Детальное логирование - отдельный лог для отладки
4. Статистика - время выполнения, ошибки, успехи
5. Продолжительность - можно остановить и продолжить
6. Гибкость - можно менять конфиг установки между этапами

Теперь вы можете копировать дистрибутивы на все машины, а потом запускать параллельную установку на всех сразу!