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
        Path("C:\\syst\\PCT\\PsExec.exe"),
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
        timeout=90
    )
    
    return success and "Office 2019" in output

def install_office_2019(host: str, username: str = None, password: str = None) -> tuple:
    """Устанавливает Office 2019 на удалённой машине."""
    # Проверяем, не установлен ли уже Office
    if check_office_installed(host, username, password):
        return True, "Office 2019 уже установлен"
    
    setup_path = r"c:\syst\Office_2019\Files\setup.exe"
    config_path = r"c:\syst\Office_2019\Files\configuration.xml"
    
    install_command = f'"{setup_path}" /configure "{config_path}"'
    
    success, output, error, code = run_remote_command(
        host=host,
        command=install_command,
        username=username,
        password=password,
        timeout=5400  # 90 минут на установку Office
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
            timeout=3000  # 30 минут на установку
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


def read_prepared_hosts(prepared_file: Path = Path("hosts_prepared.txt")) -> list:
    """Читает список подготовленных хостов."""
    hosts = []
    if prepared_file.exists():
        try:
            with prepared_file.open('r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        hosts.append(line)
        except Exception as e:
            print(f"[WARNING] Ошибка чтения подготовленных хостов: {e}")
    return hosts
    
    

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
    
    # Проверяем, есть ли подготовленные хосты
    
    prepared_file = Path("hosts_prepared.txt")
    if prepared_file.exists():
        print("[INFO] Использую подготовленные хосты из hosts_prepared.txt")
        # Читаем подготовленные хосты
        prepared_hosts = read_prepared_hosts(prepared_file)
        
        # Фильтруем hosts_to_process по подготовленным хостам
        hosts_to_process = [
            h for h in hosts_to_process 
            if h['host'] in prepared_hosts
        ]
        
        if not hosts_to_process:
            print("[WARNING] Нет совпадений между подготовленными хостами и hosts_for_psexec.txt")
            print("Запустите установку без подготовки или проверьте файлы.")
            choice = input("Продолжить со всеми хостами? (y/n): ")
            if choice.lower() != 'y':
                sys.exit(0)

    
    if not prepared_file.exists():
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
    
    
    
    
    
    
    
    
    
 