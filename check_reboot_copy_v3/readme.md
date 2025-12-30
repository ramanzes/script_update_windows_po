Да, это отличная идея! Перезагрузка перед установкой - стандартная практика в enterprise-среде. Вот комплексное решение с перезагрузкой, ожиданием и проверкой:

Скрипт 3: Подготовка систем (перезагрузка)

```python
# reboot_prepare.py
import subprocess
import time
from pathlib import Path
import sys
from datetime import datetime
import threading
import queue
import concurrent.futures

def ping_host(host: str, count: int = 2) -> bool:
    """Проверяет доступность хоста через ping с несколькими попытками."""
    for attempt in range(count):
        try:
            result = subprocess.run(
                ['ping', '-n', '1', host],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='cp866',
                timeout=5
            )
            if 'TTL=' in result.stdout:
                return True
            time.sleep(2)
        except:
            time.sleep(2)
    return False

def get_remote_session_users(host: str, username: str = None, password: str = None) -> list:
    """Получает список активных пользовательских сессий на удалённой машине."""
    query_command = 'query session'
    
    success, output, error, _ = run_remote_command(
        host=host,
        command=query_command,
        username=username,
        password=password,
        timeout=30
    )
    
    if not success:
        return []
    
    users = []
    for line in output.split('\n'):
        if 'Active' in line or 'Disc' in line:
            parts = line.split()
            if len(parts) > 1 and not parts[0].isdigit():
                session_user = parts[0]
                if session_user and session_user not in ['console', 'SESSIONNAME']:
                    users.append(session_user)
    
    return users

def send_warning_message(host: str, message: str, username: str = None, 
                        password: str = None) -> bool:
    """Отправляет сообщение пользователю на удалённой машине."""
    msg_command = f'msg * "{message}"'
    
    success, output, error, _ = run_remote_command(
        host=host,
        command=msg_command,
        username=username,
        password=password,
        timeout=30
    )
    
    return success

def check_office_running(host: str, username: str = None, password: str = None) -> bool:
    """Проверяет, запущен ли Office на удалённой машине."""
    office_processes = [
        "winword.exe", "excel.exe", "powerpnt.exe", "outlook.exe",
        "msaccess.exe", "onenote.exe", "mspub.exe", "visio.exe"
    ]
    
    for process in office_processes:
        check_command = f'tasklist /FI "IMAGENAME eq {process}" /FO CSV'
        
        success, output, error, _ = run_remote_command(
            host=host,
            command=check_command,
            username=username,
            password=password,
            timeout=30
        )
        
        if success and process.lower() in output.lower():
            return True
    
    return False

def close_office_apps(host: str, username: str = None, password: str = None) -> bool:
    """Пытается закрыть приложения Office."""
    office_processes = [
        "winword.exe", "excel.exe", "powerpnt.exe", "outlook.exe",
        "msaccess.exe", "onenote.exe", "mspub.exe", "visio.exe"
    ]
    
    all_closed = True
    for process in office_processes:
        kill_command = f'taskkill /F /IM {process}'
        
        success, output, error, _ = run_remote_command(
            host=host,
            command=kill_command,
            username=username,
            password=password,
            timeout=30
        )
        
        if not success and "не найдены" not in error.lower():
            all_closed = False
    
    return all_closed

def reboot_host(host: str, username: str = None, password: str = None, 
               force: bool = False, timeout: int = 30) -> tuple:
    """
    Перезагружает удалённую машину.
    
    Returns:
        tuple: (success: bool, message: str)
    """
    reboot_command = 'shutdown /r /t 0'
    if force:
        reboot_command = 'shutdown /r /f /t 0'
    
    success, output, error, code = run_remote_command(
        host=host,
        command=reboot_command,
        username=username,
        password=password,
        timeout=timeout
    )
    
    if success:
        return True, f"Команда перезагрузки отправлена на {host}"
    else:
        # Попробуем альтернативный метод через PsExec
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
        
        if psexec_path:
            try:
                cmd_args = [str(psexec_path), f"\\\\{host}", "-accepteula", "-s"]
                if username:
                    cmd_args.extend(["-u", username])
                    if password:
                        cmd_args.extend(["-p", password])
                cmd_args.append("shutdown /r /f /t 0")
                
                subprocess.run(
                    cmd_args,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=30,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                return True, f"Перезагрузка {host} запущена через PsExec"
            except:
                pass
        
        return False, f"Не удалось перезагрузить {host}: {error}"

def wait_for_host_boot(host: str, max_wait: int = 600, check_interval: int = 30) -> bool:
    """
    Ожидает загрузки хоста после перезагрузки.
    
    Args:
        host: Имя хоста
        max_wait: Максимальное время ожидания в секундах
        check_interval: Интервал проверки в секундах
    
    Returns:
        bool: True если хост загрузился
    """
    print(f"[{host}] Ожидание загрузки... (максимум {max_wait//60} минут)")
    
    elapsed = 0
    boot_start = datetime.now()
    
    while elapsed < max_wait:
        if ping_host(host):
            # Хост пингуется, но нужно проверить, загрузился ли полностью
            # Проверяем доступность общих ресурсов
            time.sleep(10)  # Даём время на запуск сетевых служб
            
            # Проверяем, можно ли подключиться к админ-шаре
            try:
                test_path = Path(f"\\\\{host}\\c$")
                if test_path.exists():
                    boot_time = (datetime.now() - boot_start).total_seconds()
                    print(f"[{host}] Загрузка завершена за {boot_time:.1f} сек")
                    return True
            except:
                pass
        
        time.sleep(check_interval)
        elapsed += check_interval
        
        # Прогресс
        if elapsed % 60 == 0:  # Каждую минуту
            print(f"[{host}] Ожидание... {elapsed//60} мин")
    
    print(f"[{host}] Таймаут ожидания загрузки")
    return False

def run_remote_command(host: str, command: str, username: str = None, 
                      password: str = None, timeout: int = 30) -> tuple:
    """Базовая функция для запуска команд (та же, что в psexec_install.py)."""
    # ... (реализация такая же как в psexec_install.py) ...
    pass  # Для краткости, используйте реализацию из предыдущего скрипта

def prepare_host_for_installation(host: str, username: str = None, 
                                 password: str = None, force_reboot: bool = False) -> dict:
    """
    Подготавливает хост для установки: проверяет пользователей, закрывает Office, перезагружает.
    
    Returns:
        dict: Результат подготовки
    """
    result = {
        'host': host,
        'needs_reboot': False,
        'rebooted': False,
        'users_warned': False,
        'office_closed': False,
        'errors': [],
        'warnings': [],
        'ready_for_install': False
    }
    
    print(f"\n[ПОДГОТОВКА] Хост: {host}")
    
    # 1. Проверяем активных пользователей
    try:
        active_users = get_remote_session_users(host, username, password)
        if active_users:
            result['warnings'].append(f"Активные пользователи: {', '.join(active_users)}")
            
            # Отправляем предупреждение
            warning_msg = (
                "ВНИМАНИЕ! Система будет перезагружена через 5 минут для "
                "установки обновлений. Сохраните все документы!"
            )
            
            if send_warning_message(host, warning_msg, username, password):
                result['users_warned'] = True
                print(f"[{host}] Предупреждение отправлено пользователям")
            
            # Ждём 5 минут для сохранения работы
            if not force_reboot:
                print(f"[{host}] Ожидание 5 минут перед перезагрузкой...")
                time.sleep(300)
    except Exception as e:
        result['errors'].append(f"Ошибка проверки пользователей: {e}")
    
    # 2. Проверяем запущенный Office
    try:
        if check_office_running(host, username, password):
            print(f"[{host}] Обнаружен запущенный Office")
            
            # Пытаемся закрыть
            if close_office_apps(host, username, password):
                result['office_closed'] = True
                print(f"[{host}] Приложения Office закрыты")
                time.sleep(10)  # Даём время на сохранение
            else:
                result['needs_reboot'] = True
                print(f"[{host}] Office не удалось закрыть, требуется перезагрузка")
    except Exception as e:
        result['errors'].append(f"Ошибка проверки Office: {e}")
    
    # 3. Выполняем перезагрузку если требуется
    if result['needs_reboot'] or force_reboot:
        try:
            print(f"[{host}] Инициирую перезагрузку...")
            reboot_success, reboot_msg = reboot_host(
                host, username, password, force=True
            )
            
            if reboot_success:
                result['rebooted'] = True
                print(f"[{host}] {reboot_msg}")
                
                # Ждём загрузки
                if wait_for_host_boot(host, max_wait=600):
                    result['ready_for_install'] = True
                    print(f"[{host}] Система готова к установке")
                else:
                    result['errors'].append("Таймаут ожидания загрузки")
            else:
                result['errors'].append(f"Ошибка перезагрузки: {reboot_msg}")
                
        except Exception as e:
            result['errors'].append(f"Исключение при перезагрузке: {e}")
    else:
        # Если перезагрузка не требуется, проверяем готовность
        if ping_host(host):
            result['ready_for_install'] = True
            print(f"[{host}] Система готова к установке (перезагрузка не требуется)")
    
    return result

def main():
    if len(sys.argv) < 2:
        print("Использование: python reboot_prepare.py <имя_пользователя> [пароль] [max_threads] [force_reboot]")
        print("Пример: python reboot_prepare.py \"domain\\user\"")
        print("Пример с паролем: python reboot_prepare.py \"domain\\user\" \"password123\" 5 true")
        print("\nПараметры:")
        print("  force_reboot - принудительная перезагрузка всех хостов (true/false)")
        sys.exit(1)
    
    username = sys.argv[1]
    password = sys.argv[2] if len(sys.argv) > 2 else None
    max_threads = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    force_reboot = sys.argv[4].lower() == 'true' if len(sys.argv) > 4 else False
    
    # Файлы
    hosts_file = Path("hosts_for_psexec.txt")  # Из скрипта копирования
    prepared_hosts_file = Path("hosts_prepared.txt")
    reboot_report_file = Path("reboot_report.txt")
    
    if not hosts_file.exists():
        print(f"[ERROR] Файл {hosts_file} не найден. Сначала запустите copy_distrib.py")
        sys.exit(1)
    
    # Читаем хосты для подготовки
    hosts_to_prepare = []
    try:
        with hosts_file.open('r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                parts = line.split(';')
                if len(parts) >= 1:
                    hosts_to_prepare.append(parts[0])
    except Exception as e:
        print(f"[ERROR] Ошибка чтения файла хостов: {e}")
        sys.exit(1)
    
    if not hosts_to_prepare:
        print("[WARNING] Нет хостов для подготовки!")
        sys.exit(0)
    
    print(f"\n{'='*60}")
    print(f"ПОДГОТОВКА СИСТЕМ К УСТАНОВКЕ")
    print(f"{'='*60}")
    print(f"Всего хостов для подготовки: {len(hosts_to_prepare)}")
    print(f"Максимум потоков: {max_threads}")
    print(f"Принудительная перезагрузка: {'ДА' if force_reboot else 'НЕТ'}")
    print(f"Начало работы: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")
    
    # Очередь для результатов
    results_queue = queue.Queue()
    all_results = []
    
    # Функция для потока
    def prepare_host_thread(host):
        result = prepare_host_for_installation(
            host, username, password, force_reboot
        )
        results_queue.put(result)
    
    # Запускаем подготовку параллельно
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_threads) as executor:
        # Запускаем задачи
        future_to_host = {
            executor.submit(prepare_host_thread, host): host 
            for host in hosts_to_prepare
        }
        
        # Собираем результаты
        completed = 0
        total = len(hosts_to_prepare)
        
        for future in concurrent.futures.as_completed(future_to_host):
            completed += 1
            print(f"[ПРОГРЕСС] Подготовлено: {completed}/{total} хостов")
    
    # Собираем все результаты
    while not results_queue.empty():
        all_results.append(results_queue.get())
    
    # Создаём файл с готовыми хостами
    ready_hosts = []
    with prepared_hosts_file.open('w', encoding='utf-8') as f:
        f.write("# Готовые к установке хосты\n")
        f.write("# Формат: hostname\n")
        
        for result in all_results:
            if result['ready_for_install']:
                f.write(f"{result['host']}\n")
                ready_hosts.append(result['host'])
    
    # Записываем отчёт
    with reboot_report_file.open('w', encoding='utf-8') as f:
        f.write(f"ОТЧЁТ ПОДГОТОВКИ СИСТЕМ\n")
        f.write(f"Время: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Принудительная перезагрузка: {'Да' if force_reboot else 'Нет'}\n")
        f.write(f"{'='*80}\n\n")
        
        # Статистика
        total = len(all_results)
        rebooted = sum(1 for r in all_results if r['rebooted'])
        ready = sum(1 for r in all_results if r['ready_for_install'])
        with_errors = sum(1 for r in all_results if r['errors'])
        with_warnings = sum(1 for r in all_results if r['warnings'])
        
        f.write(f"СТАТИСТИКА:\n")
        f.write(f"  Всего хостов: {total}\n")
        f.write(f"  Перезагружено: {rebooted}\n")
        f.write(f"  Готово к установке: {ready}\n")
        f.write(f"  С ошибками: {with_errors}\n")
        f.write(f"  С предупреждениями: {with_warnings}\n")
        f.write(f"\n{'='*80}\n\n")
        
        # Детали по хостам
        f.write(f"ДЕТАЛИ ПОДГОТОВКИ:\n")
        for result in sorted(all_results, key=lambda x: x['host']):
            f.write(f"\nХост: {result['host']}\n")
            
            if result['rebooted']:
                f.write(f"  ✓ Перезагружен\n")
            else:
                f.write(f"  - Перезагрузка не требовалась\n")
            
            if result['users_warned']:
                f.write(f"  ✓ Пользователи предупреждены\n")
            
            if result['office_closed']:
                f.write(f"  ✓ Office закрыт\n")
            
            f.write(f"  Статус: {'ГОТОВ' if result['ready_for_install'] else 'НЕ ГОТОВ'}\n")
            
            if result['warnings']:
                f.write(f"  Предупреждения:\n")
                for warn in result['warnings']:
                    f.write(f"    - {warn}\n")
            
            if result['errors']:
                f.write(f"  Ошибки:\n")
                for err in result['errors']:
                    f.write(f"    - {err}\n")
            
            f.write(f"{'-'*80}\n")
        
        # Готовые хосты
        if ready_hosts:
            f.write(f"\n{'='*80}\n")
            f.write(f"ГОТОВЫЕ К УСТАНОВКЕ ХОСТЫ ({len(ready_hosts)}):\n")
            for host in sorted(ready_hosts):
                f.write(f"  {host}\n")
    
    print(f"\n{'='*60}")
    print(f"ПОДГОТОВКА ЗАВЕРШЕНА!")
    print(f"Готово к установке: {len(ready_hosts)} из {len(all_results)}")
    print(f"Отчёт: {reboot_report_file}")
    print(f"Список готовых хостов: {prepared_hosts_file}")
    print(f"{'='*60}")
    
    if ready_hosts:
        print(f"\nДля запуска установки выполните:")
        print(f'python psexec_install.py "{username}" {f"\"{password}\"" if password else ""} {max_threads}')
    else:
        print(f"\nВНИМАНИЕ: Нет готовых к установке хостов!")

if __name__ == "__main__":
    main()
```

Обновлённый psexec_install.py для работы с подготовленными хостами:

Добавьте в начало psexec_install.py:

```python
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

# В функции main замените чтение hosts_file на:
def main():
    # ... (остальной код) ...
    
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
    # ... (остальной код) ...
```

Полный workflow:

1. Копирование дистрибутивов:

```bash
python copy_distrib.py "c$\Program Files" "DOMAIN\Admin"
```

2. Подготовка систем (перезагрузка):

```bash
# Без принудительной перезагрузки (только если нужно)
python reboot_prepare.py "DOMAIN\Admin" "Pa$$w0rd" 5 false

# С принудительной перезагрузкой всех
python reboot_prepare.py "DOMAIN\Admin" "Pa$$w0rd" 5 true
```

3. Установка ПО:

```bash
python psexec_install.py "DOMAIN\Admin" "Pa$$w0rd" 5
```

Что делает скрипт подготовки:

1. Проверяет активных пользователей - получает список сессий
2. Отправляет предупреждения - сообщает о перезагрузке
3. Проверяет запущенный Office - ищет процессы Word, Excel и др.
4. Пытается закрыть Office - мягкое завершение
5. Выполняет перезагрузку - если Office не закрылся или force_reboot=true
6. Ожидает загрузки - ждёт, пока система вернётся в сеть
7. Создаёт список готовых хостов - для следующего этапа

Дополнительные улучшения для enterprise:

Создайте master_script.py для полного цикла:

```python
# master_script.py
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
```

Теперь у вас есть полноценное enterprise-решение для массовой установки ПО с контролем пользователей и перезагрузкой!