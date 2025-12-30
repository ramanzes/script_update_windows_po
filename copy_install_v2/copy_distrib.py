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


# если true будет копировать в любом случае не смотря на условия наличия искомого каталога
# иначе будет копировать только если искомый каталог, переданный в аргументах, существует на хосте
copyGlobal = True

def main():
    if len(sys.argv) != 3:
        print("Использование: python copy_distrib.py <проверяемый путь на хосте> <имя_пользователя>")       
        print("в файл input.txt запишите имена нужных хостов, каждый на новой строке")
        
        print("Пример: python copy_distrib.py \"c$\\Program Files (x86)\\Microsoft Office\\Office16\" \"tn.tngrp.ru\\sakhnora-w\"")
        sys.exit(1)

    check_path = sys.argv[1]
    username = sys.argv[2]
    input_file = Path("input.txt")
    output_file = Path("output.txt")
    
    # Файл для второго скрипта - список хостов с успешно скопированными дистрибутивами
    psexec_hosts_file = Path("hosts_for_psexec.txt")

    src_ivcs = Path("c:/syst/ivcs.exe").resolve()
    src_office = Path("c:/syst/Office_2019").resolve()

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

            if path_exists(remote_root) or copyGlobal:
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