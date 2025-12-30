# encoding_fix.py
import locale

def get_system_encoding():
    """Определяет системную кодировку Windows."""
    try:
        # Для русской Windows обычно 'cp1251' или 'cp866'
        return locale.getpreferredencoding()
    except:
        return 'cp866'

def decode_output(byte_output, errors='ignore'):
    """Декодирует вывод команд Windows."""
    if isinstance(byte_output, str):
        return byte_output
    
    encodings_to_try = ['cp866', 'cp1251', 'utf-8']
    
    for encoding in encodings_to_try:
        try:
            return byte_output.decode(encoding, errors=errors)
        except UnicodeDecodeError:
            continue
    
    # Если ничего не подошло, пробуем с игнорированием ошибок
    return byte_output.decode('cp866', errors='ignore')

# Или используйте готовое решение:
def run_command_with_encoding(cmd_args, **kwargs):
    """Запускает команду с правильной кодировкой."""
    kwargs['text'] = False
    kwargs.setdefault('stdout', subprocess.PIPE)
    kwargs.setdefault('stderr', subprocess.PIPE)
    
    result = subprocess.run(cmd_args, **kwargs)
    
    result.stdout = decode_output(result.stdout)
    result.stderr = decode_output(result.stderr)
    
    return result