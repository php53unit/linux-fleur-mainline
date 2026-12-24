"""Чистая модель заголовка старого CCCI FS. ABI MT6781 не подтверждён."""
import struct

HEADER = struct.Struct("<4I")
FS_RX = 14
FS_TX = 15
BUFFER_COUNT = 5
BUFFER_SIZE = 16388
MAX_PAYLOAD = BUFFER_SIZE - 4


def buffer_address(base, index):
    if not 0 <= index < BUFFER_COUNT:
        raise ValueError("индекс вне массива FS")
    address = base + index * BUFFER_SIZE
    if base <= 0 or address + BUFFER_SIZE > 1 << 32:
        raise ValueError("адрес FS вне 32-битного диапазона")
    return address


def decode_request(header, base):
    """Проверить заголовок относительно заранее подтверждённой базы MD."""
    if len(header) != HEADER.size:
        raise ValueError("неполный заголовок FS")
    address, size, channel, index = HEADER.unpack(header)
    if channel & 0xffff != FS_RX:
        raise ValueError("неверный канал FS")
    if not 4 <= size <= BUFFER_SIZE:
        raise ValueError("неверная длина FS")
    if address != buffer_address(base, index):
        raise ValueError("адрес FS не соответствует индексу")
    return index, size - 4


def encode_response(base, index, payload_length):
    """Сформировать заголовок модели. Запись в устройство не выполняется."""
    if not 0 <= payload_length <= MAX_PAYLOAD:
        raise ValueError("неверная длина ответа FS")
    return HEADER.pack(buffer_address(base, index), payload_length + 4,
                       FS_TX, index)
