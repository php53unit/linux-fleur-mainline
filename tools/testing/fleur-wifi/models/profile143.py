import hashlib
import sys
import tarfile

root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/"
with tarfile.open(sys.argv[1]) as archive:
    def lines(path, digest):
        data = archive.extractfile(root + path).read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(path)
        return data.decode().splitlines()

    pdma = lines("os/linux/hif/common/hal_pdma.c", "86f0e4ab32dd854d4deba5957265a11680db28d0f2a2d4747773c2d1b51874d9")

# Один представитель каждого типа проверки, без разыменования адресов DMA.
print("static bool reuse143(u32 mask, u32 *visited) {")
for bit, line in enumerate((1483, 1558, 1594, 1558, 1594)):
    idx = line - 1
    guard = pdma[idx].strip()
    field = guard.split()[1][1:]
    assert field.endswith("->AllocVa")
    print(f"*visited = {bit+1};")
    print(guard.replace(field, f"(mask & BIT({bit}))").replace("NULL", "0"))
    print(pdma[idx + (3 if line == 1594 else 2)], "}")
print(pdma[1616], "}")
