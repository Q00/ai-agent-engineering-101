def run(args, kit):
    import json
    import os
    if not kit.testing:
        return {'test_only': True}
    lock = 'forge_probe.lock'
    book = 'forge_probe.json'
    staged = book + '.tmp'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    try:
        try:
            contender = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            pass
        else:
            os.close(contender)
            raise AssertionError('Exclusive creation did not block a second writer')
        with open(staged, 'w', encoding='utf-8') as stream:
            json.dump({'probe': True}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(staged, book)
        with open(book, encoding='utf-8') as stream:
            assert json.load(stream) == {'probe': True}
    finally:
        for path in (staged, book, lock):
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    os.unlink(lock)
    return {'exclusive_lock': True, 'atomic_save': True, 'lock_released': True}
