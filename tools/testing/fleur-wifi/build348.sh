# Вызывается из build344.sh. Модель владельца остаётся только в overlay.
mkdir -p gps348
cp "$lab"/{gps-api343.h,gps348.h,miel-gps348.c,model348.c} gps348/
printf 'obj-m := miel-gps348.o model348.o\n' >gps348/Makefile
make -s -C "$KDIR" M="$out/gps348" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
sed -i '/^mkdir \/run\/miel-v344/a insmod /miel-gps348.ko || exit 1
s/342|343)/342|343|348)/' diag344
# Повторно собираем гостевой модуль без SMC, с проверкой живого пути symbol_get.
mkdir -p v343/guest348
cp v343/guest343/{*.h,Makefile,miel-preflight343.c} v343/guest348/
cp "$lab"/{gps343,owner342}.h v343/guest348/
echo "ccflags-y += -DTEST348" >>v343/guest348/Makefile
make -s -C "$KDIR" M="$out/v343/guest348" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$out/v343/emi/wmt.symvers" modules
sed 's|/miel-preflight343.ko|/guest348.ko|' v343/once343.c >guest348.c
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror guest348.c -o once348
