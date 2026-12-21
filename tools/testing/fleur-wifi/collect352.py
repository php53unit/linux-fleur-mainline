"""Ожидание USB ACM с протоколом MIEL351, MIEL375, MIEL377, MIEL378, MIEL381, MIEL383, MIEL384, MIEL385, MIEL386, MIEL387, MIEL388, MIEL389, MIEL390, MIEL391, MIEL392, MIEL393, MIEL394, MIEL395, MIEL396, MIEL397, MIEL398, MIEL399, MIEL400, MIEL401, MIEL402, MIEL403 или MIEL404 и сохранение проверенного кадра."""
import argparse
import errno
import os
from pathlib import Path
import tempfile
import termios
import time

from receive345 import receive

USB = {"idVendor": "1d6b", "idProduct": "0104", "manufacturer": "Miel lab",
       "product": "Miel v351 ACM"}


def discover(root, usb_path=None):
    ports = []
    for tty in root.glob("ttyACM[0-9]*"):
        try:
            for parent in (tty / "device").resolve(strict=True).parents:
                if (parent / "idVendor").exists():
                    if all((parent / k).read_text().strip() == v for k, v in USB.items()):
                        if usb_path is not None and parent != usb_path:
                            raise RuntimeError("ACM появился на другом USB-порту")
                        major, minor = map(int, (tty / "dev").read_text().split(":"))
                        ports.append((tty.name, os.makedev(major, minor)))
                    break
        except FileNotFoundError:
            continue
    if len(ports) > 1:
        raise RuntimeError("Обнаружено несколько подходящих портов ACM")
    return ports[0] if ports else None


def collect(directory, timeout=120, root=Path("/sys/class/tty"), devices=Path("/dev"), usb_path=None, *, protocol=351):
    if protocol not in (351, 375, 377, 378, 381, 383, 384, 385, 386, 387, 388, 389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406):
        raise ValueError(protocol)
    if not directory.is_dir():
        raise NotADirectoryError(directory)
    deadline = time.monotonic() + timeout
    while (left := deadline - time.monotonic()) > 0:
        port = discover(root, usb_path)
        if not port:
            time.sleep(min(.2, left))
            continue
        try:
            fd = os.open(devices / port[0], os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
            try:
                # После переподключения номер tty может быть назначен другому устройству.
                if os.fstat(fd).st_rdev != port[1] or discover(root, usb_path) != port:
                    raise OSError(errno.ENODEV, "Порт изменился")
                frame = receive(fd, deadline - time.monotonic(), f"MIEL{protocol} ".encode())
            finally:
                os.close(fd)
        except (OSError, termios.error, EOFError) as exc:
            if not isinstance(exc, EOFError) and exc.args[0] not in (
                    errno.EIO, errno.ENOENT, errno.ENODEV, errno.ENXIO, errno.EAGAIN):
                raise
            time.sleep(.1)
            continue
        with tempfile.NamedTemporaryFile(dir=directory, prefix=f"miel{protocol}-", suffix=".txt",
                                         delete=False) as output:
            output.write(frame + b"\n")
            # Устройство может перезагрузиться сразу после отправки кадра.
            output.flush()
            os.fsync(output.fileno())
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return Path(output.name)
    raise TimeoutError(f"Не получен кадр MIEL{protocol}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--protocol", type=int, choices=(351, 375, 377, 378, 381, 383, 384, 385, 386, 387, 388, 389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406), default=351)
    args = parser.parse_args()
    try:
        result = collect(args.directory, args.timeout, protocol=args.protocol)
    except (OSError, RuntimeError, termios.error) as exc:
        parser.exit(1, f"{exc}\n")
    print(result)
    print(result.read_text().strip())
