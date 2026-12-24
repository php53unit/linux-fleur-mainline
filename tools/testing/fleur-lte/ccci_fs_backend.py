"""Обработчики базовых операций CCCI FS для выделенного каталога.

Транспорт и заводские данные подключаются отдельно. По умолчанию запись запрещена.
"""
from contextlib import contextmanager
import errno
from fnmatch import fnmatchcase
import os
import stat
import struct
import time

import ccci_fs_packet as packet

I32 = struct.Struct("<i")
U32 = struct.Struct("<I")
FAIL = -1
MAX_READ = 16384
DISK_INFO_SIZE = 0x54
FIND_FIRST, FIND_NEXT, FIND_CLOSE = 0x1012, 0x1013, 0x1014
FIND_ENTRY_SIZE = 0x34
# ccci_mdinit, ветка 0x1976c. Пропускаем выходные поля и указатель MD.
CMPT_READ = 0x1022
CMPT_ARGS = struct.Struct("<I8xIIiI4xI4x")
CMPT_STATUS = struct.Struct("<Ii")
CMPT_OPEN, CMPT_SIZE, CMPT_SEEK, CMPT_DATA, CMPT_CLOSE = 1, 2, 4, 8, 16
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FLEUR_DRIVES = "ZXYV"


def integer(data):
    if len(data) != 4:
        raise ValueError("неверный размер целого FS")
    return I32.unpack(data)[0]


def result(value):
    return I32.pack(value)


def file_error(exc):
    return {errno.ENOENT: -9, errno.EACCES: -16, errno.EMFILE: -5}.get(exc.errno, -18)


def cmpt_response(done, error, size=0, data=b""):
    return (CMPT_STATUS.pack(done, error), U32.pack(size), U32.pack(len(data)), data)


def path_parts(data, drives, *, allow_directory=False, fleur=False):
    # Имя передаётся в UTF-16LE. Не допускаем выход из выделенного каталога.
    name = data.decode("utf-16-le", errors="strict")
    # ccci_mdinit завершает строку на нуле. Допускаем только нулевое
    # заполнение после конца строки, без скрытого второго пути.
    name = name.rstrip("\0") if fleur else name.removesuffix("\0")
    if "\0" in name or len(name) < 3 or name[1] != ":" or name[0].upper() not in drives:
        raise ValueError("неверный диск FS")
    if name[2] not in "/\\":
        raise ValueError("требуется абсолютный путь диска FS")
    drive = name[0].upper()
    if len(name) == 3:
        return drive, []
    parts = name[3:].replace("\\", "/").split("/")
    # Конечный разделитель требует каталога. Открываем и последний компонент
    # через O_DIRECTORY | O_NOFOLLOW, чтобы не разыменовать конечную ссылку.
    # В строке Xiaomi соседние разделители обрабатывает VFS. Корень
    # уже выбран по букве диска. Не превращаем последний "/" в имя файла.
    if fleur:
        parts = [part for part in parts[:-1] if part] + parts[-1:]
    if allow_directory and parts[-1] == "":
        parts[-1] = None
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("неверный путь FS")
    return drive, parts


def attributes(mode):
    # В ccci_mdinit проверяются биты режима 0444 и 0333, а не права root.
    readonly = bool(mode & 0o444) and not (mode & 0o333)
    return (0x10 if stat.S_ISDIR(mode) else 0) | int(readonly)


def find_record(info, attr, name, limit):
    # ccci_mdinit 0x24168 и 0x243f8. Один символ остаётся под терминатор.
    record = bytearray(FIND_ENTRY_SIZE)
    encoded = name.encode("utf-16-le")
    record[11] = attr
    record[12] = int(len(encoded) < limit * 2)
    for pos, stamp in ((14, info.st_atime), (22, info.st_mtime)):
        t = time.localtime(stamp)
        # В штатном коде секунды занимают младшие пять бит без деления.
        packed = ((t.tm_sec & 31) | t.tm_min << 5 | t.tm_hour << 11 |
                  t.tm_mday << 16 | (t.tm_mday & 15) << 21 |
                  ((t.tm_year - 1980) & 127) << 25)
        U32.pack_into(record, pos, packed)
    U32.pack_into(record, 28, info.st_size & 0xffffffff)
    if not record[12]:
        encoded = encoded[:2 * (limit - 1)]
        if encoded and 0xd8 <= encoded[-1] <= 0xdb:
            encoded = encoded[:-2]
    return bytes(record), encoded + b"\0\0" if encoded else b""


class Backend:
    def __init__(self, root, drive, writable=False):
        self.writable = writable
        self.fleur = drive is None
        self.handles = {}
        self.searches = {}
        self.roots = {}
        if drive is not None:
            if len(drive) != 1 or not "A" <= drive <= "Z":
                raise ValueError("неверная буква диска")
            self.roots[drive] = os.open(root, DIR_FLAGS)
        else:
            # Одно пространство дескрипторов для всех четырёх дисков модема.
            parent = os.open(root, DIR_FLAGS)
            try:
                for letter in FLEUR_DRIVES:
                    self.roots[letter] = os.open(letter, DIR_FLAGS, dir_fd=parent)
            except OSError:
                self.close()
                raise
            finally:
                os.close(parent)

    def new_handle(self):
        # Оба вида дескрипторов используют общий диапазон 1..128.
        for handle in range(1, 129):
            if handle not in self.handles and handle not in self.searches:
                return handle
        raise OSError(errno.EMFILE, "нет свободных дескрипторов FS")

    def close_handles(self):
        for search in self.searches.values():
            search.close()
        self.searches.clear()
        for fd in self.handles.values():
            os.close(fd)
        self.handles.clear()

    def close(self):
        self.close_handles()
        for fd in self.roots.values():
            os.close(fd)
        self.roots.clear()

    @contextmanager
    def parent(self, path, *, allow_directory=False):
        drive, parts = path_parts(path, self.roots, allow_directory=allow_directory,
                                  fleur=self.fleur)
        if not parts and not allow_directory:
            raise ValueError("недопустимая операция с корнем диска")
        parent = os.dup(self.roots[drive])
        try:
            for part in parts[:-1]:
                next_fd = os.open(part, DIR_FLAGS, dir_fd=parent)
                os.close(parent)
                parent = next_fd
            yield parent, parts[-1] if parts else None
        finally:
            os.close(parent)

    def open_file(self, path, flags):
        # В ccci_mdinit флаги создания имеют приоритет над 0x100.
        # Прочие биты модема не передаются в open(2).
        create = bool(flags & (0x10000 | 0x20000))
        readonly = bool(flags & 0x100) and not create
        if not self.writable and not readonly:
            raise PermissionError("запись FS запрещена")
        mode = os.O_RDONLY if readonly else os.O_RDWR
        if create:
            mode |= os.O_CREAT
        if flags & 0x20000:
            mode |= os.O_TRUNC
        handle = self.new_handle()
        with self.parent(path, allow_directory=readonly) as (parent, name):
            if name is None:
                self.handles[handle] = os.dup(parent)
                return handle
            fd = os.open(name, mode | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, 0o600,
                         dir_fd=parent)
            try:
                kind = os.fstat(fd).st_mode
                if not stat.S_ISREG(kind) and not (readonly and stat.S_ISDIR(kind)):
                    raise PermissionError("недопустимый тип объекта FS")
            except OSError:
                os.close(fd)
                raise
            self.handles[handle] = fd
            return handle

    def get_attributes(self, path):
        with self.parent(path, allow_directory=True) as (parent, name):
            if name is None:
                info = os.fstat(parent)
            else:
                info = os.stat(name, dir_fd=parent, follow_symlinks=False)
        mode = info.st_mode
        if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
            raise PermissionError("недопустимый тип объекта FS")
        return attributes(mode)

    def matching_entries(self, path, required, excluded):
        with self.parent(path) as (parent, pattern):
            # dup корневого fd разделяет позицию каталога с другими поисками.
            # Для каждого запроса нужен независимый курсор.
            directory = os.open(".", DIR_FLAGS, dir_fd=parent)
            try:
                # В маске Xiaomi специальные только "*" и "?".
                pattern = pattern.replace("[", "[[]")
                with os.scandir(directory) as entries:
                    for item in entries:
                        if "\\" in item.name or not fnmatchcase(item.name, pattern):
                            continue
                        try:
                            info = item.stat(follow_symlinks=False)
                        except FileNotFoundError:
                            continue
                        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                            continue
                        attr = attributes(info.st_mode)
                        if required & ~attr or excluded & attr:
                            continue
                        yield item.name, info, attr
            finally:
                os.close(directory)

    def find(self, operation, args):
        first = operation == FIND_FIRST
        search = None
        try:
            if first:
                if len(args) != 4 or len(args[1]) != 1 or len(args[2]) != 1:
                    raise ValueError("аргументы FindFirst")
                handle = self.new_handle()
                search = self.matching_entries(args[0], args[1][0], args[2][0])
            else:
                if len(args) != 2:
                    raise ValueError("аргументы FindNext")
                handle = integer(args[0])
                search = self.searches[handle]
            limit = integer(args[-1])
            if not 1 <= limit <= 4096:
                raise ValueError("длина имени FS")
            name, info, attr = next(search)
            record, encoded = find_record(info, attr, name, limit)
            if first:
                self.searches[handle] = search
            return result(handle if first else 0), record, encoded
        except StopIteration:
            error = -6
        except KeyError:
            error = -10
        except (ValueError, OverflowError):
            error = -18
        except OSError as exc:
            error = file_error(exc)
        finally:
            # После конца FindNext штатная прошивка ещё вызывает FindClose.
            if first and search is not None and handle not in self.searches:
                search.close()
        return result(error), bytes(FIND_ENTRY_SIZE), b""

    def disk_info(self):
        # GetDiskInfo в ccci_mdinit всегда обращается к первой записи (Z).
        # Аргументы MD не задают путь в файловой системе хоста.
        root = self.roots["Z"] if "Z" in self.roots else next(iter(self.roots.values()))
        info = os.fstatvfs(root)
        if not 512 <= info.f_bsize <= 0x7fffffff or info.f_bsize % 512:
            raise ValueError("неверный размер блока FS")
        data = bytearray(DISK_INFO_SIZE)
        # В +56 передаётся общее число блоков, а не объём свободного места.
        struct.pack_into("<III", data, 48, 512, info.f_bsize >> 9, info.f_blocks & 0xffffffff)
        U32.pack_into(data, 64, 512)
        return bytes(data)

    def path_operation(self, operation, args):
        if not self.writable:
            raise PermissionError("запись FS запрещена")
        if operation == 0x100b:
            src_drive, _ = path_parts(args[0], self.roots, fleur=self.fleur)
            dst_drive, _ = path_parts(args[1], self.roots, fleur=self.fleur)
            if src_drive != dst_drive:
                raise ValueError("переименование между дисками запрещено")
            with self.parent(args[0]) as (src, source), self.parent(args[1]) as (dst, target):
                os.rename(source, target, src_dir_fd=src, dst_dir_fd=dst)
        else:
            with self.parent(args[0]) as (parent, name):
                if operation == 0x1007:
                    os.mkdir(name, mode=0o700, dir_fd=parent)
                elif operation == 0x1008:
                    os.rmdir(name, dir_fd=parent)
                elif operation == 0x100f:
                    os.unlink(name, dir_fd=parent)
                else:
                    raise ValueError("неподдерживаемая операция FS")
        return [result(0)]

    def cmpt_read(self, args):
        # Завершаем один составной запрос даже при ошибке промежуточного шага.
        if len(args) != 2 or len(args[1]) != CMPT_ARGS.size:
            return cmpt_response(0, -18)
        mask, flags, size, offset, whence, length = CMPT_ARGS.unpack(args[1])
        required = CMPT_OPEN | CMPT_CLOSE
        if (mask & required != required or mask & ~0x1f or
                (mask & CMPT_DATA and length > MAX_READ) or
                (mask & CMPT_SEEK and whence not in (0, 1, 2))):
            return cmpt_response(0, -18)

        done = error = 0
        data = b""
        handle = None
        try:
            handle = self.open_file(args[0], flags)
            fd = self.handles[handle]
            done = CMPT_OPEN
            if mask & CMPT_SIZE:
                actual = os.fstat(fd).st_size
                if not 0 <= actual <= 0xffffffff:
                    raise ValueError("размер вне диапазона FS")
                size = actual
                done |= CMPT_SIZE
            if mask & CMPT_SEEK:
                if os.lseek(fd, offset, whence) > 0x7fffffff:
                    raise ValueError("позиция вне диапазона FS")
                done |= CMPT_SEEK
            if mask & CMPT_DATA:
                data = os.read(fd, length)
                done |= CMPT_DATA
        except OSError as exc:
            error = file_error(exc)
        except (ValueError, OverflowError):
            error = -18
        finally:
            # Аварийное закрытие не входит в маску успешных операций MD.
            if handle is not None:
                try:
                    os.close(self.handles.pop(handle))
                except OSError as exc:
                    error = error or file_error(exc)
                else:
                    if not error:
                        done |= CMPT_CLOSE
        return cmpt_response(done, error, size, data)

    def dispatch(self, data):
        operation, args = packet.decode(data)
        if operation in (FIND_FIRST, FIND_NEXT):
            return packet.encode(operation, self.find(operation, args), response=True)
        if operation == CMPT_READ:
            return packet.encode(operation, self.cmpt_read(args), response=True)
        error = FAIL
        values = None
        try:
            if (operation == 0x1001 and len(args) == 2 or
                    operation == 0x1011 and len(args) == 3 and len(args[2]) == 8):
                values = [result(self.open_file(args[0], integer(args[1]) & 0xffffffff))]
                if operation == 0x1011:
                    values.append(args[2])
            elif operation == 0x1010 and len(args) == 1:
                values = [result(self.get_attributes(args[0]))]
            elif operation == 0x100e and len(args) == 2 and len(args[1]) == 4:
                values = [result(0), self.disk_info()]
            elif operation == 0x101b and len(args) == 1:
                # GetClusterSize принимает код буквы, не строковый путь.
                letter = integer(args[0])
                if letter not in map(ord, self.roots):
                    error = -4
                else:
                    try:
                        size = os.fstatvfs(self.roots[chr(letter)]).f_bsize
                    except OSError:
                        error = -18
                    else:
                        if 0 < size <= 0x7fffffff:
                            values = [result(size)]
            elif operation == 0x1009 and len(args) == 1:
                # Запрос содержит дескриптор, поэтому работает и после rename.
                info = os.fstat(self.handles[integer(args[0])])
                if not 0 <= info.st_size <= 0xffffffff:
                    raise ValueError("размер вне диапазона FS")
                values = [result(0), U32.pack(info.st_size)]
            elif operation == 0x1002 and len(args) == 3:
                fd = self.handles[integer(args[0])]
                offset, whence = integer(args[1]), integer(args[2])
                if whence not in (0, 1, 2):
                    raise ValueError("неверный режим seek")
                position = os.lseek(fd, offset, whence)
                if position > 0x7fffffff:
                    raise ValueError("позиция вне диапазона FS")
                values = [result(position)]
            elif operation == 0x1003 and len(args) == 2:
                fd = self.handles[integer(args[0])]
                size = integer(args[1])
                # Ответ содержит статус, длину и данные с выравниванием.
                if not 0 <= size <= MAX_READ:
                    raise ValueError("неверная длина чтения FS")
                data_out = os.read(fd, size)
                values = [result(0), result(len(data_out)), data_out]
            elif operation == 0x1004 and len(args) == 3:
                if not self.writable:
                    raise PermissionError("запись FS запрещена")
                fd = self.handles[integer(args[0])]
                size = integer(args[2])
                if not 0 <= size <= min(MAX_READ, len(args[1])):
                    raise ValueError("неверная длина записи FS")
                written = os.write(fd, args[1][:size])
                values = [result(0), result(written)]
            elif operation == FIND_CLOSE and len(args) == 1:
                self.searches.pop(integer(args[0])).close()
                values = [result(0)]
            elif operation == 0x1005 and len(args) == 1:
                fd = self.handles.pop(integer(args[0]))
                os.close(fd)
                values = [result(0)]
            elif (operation in (0x1007, 0x1008, 0x100f) and len(args) == 1
                  or operation == 0x100b and len(args) == 2):
                values = self.path_operation(operation, args)
            elif operation == 0x1006 and not args:
                self.close_handles()
                values = [result(0)]
        except KeyError:
            error = -10
        except OSError as exc:
            if operation in (0x1001, 0x1010, 0x1011) and exc.errno is not None:
                error = file_error(exc)
        except (ValueError, OverflowError):
            pass
        if values is None:
            # При ошибках размер и число возвращённых байт равны нулю.
            values = [result(error)]
            if operation in (0x1003, 0x1004, 0x1009):
                values.append(result(0))
            if operation == 0x1003:
                values.append(b"")
            if operation == 0x100e:
                values.append(bytes(DISK_INFO_SIZE))
            if operation == 0x1011:
                values.append(args[2] if len(args) == 3 and len(args[2]) == 8 else bytes(8))
        return packet.encode(operation, values, response=True)
