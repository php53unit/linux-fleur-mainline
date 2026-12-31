# В конце v365 в гостевой RAM остаются 24 записи и отдельная копия SCP.
reject() {
    if sh candidate; then echo "unexpected acceptance: $1"; exit 1; fi
}
sh candidate
scp=reserved-memory/mblock-20-SCP-reserved
mv extra "$scp"
sh candidate
mv "$scp" reserved-memory/mblock-90-SCP-reserved
sh candidate
mv reserved-memory/mblock-90-SCP-reserved "$scp"
mv "$scp" reserved-memory/mblock-20-unknown
reject unknown
mv reserved-memory/mblock-20-unknown "$scp"
cp -r "$scp" reserved-memory/mblock-91-SCP-reserved
reject duplicate
mv reserved-memory/mblock-91-SCP-reserved ./duplicate
mv "$scp/no-map" ./flag
reject mapped
mv flag "$scp/no-map"
touch "$scp/reusable"
reject reusable
mv "$scp/reusable" ./reusable
mv "$scp/reg" ./saved
printf '\000\000\000\000\237\320\000\000\000\000\000\000\000\060\000\000' >"$scp/reg"
reject address
printf '\000\000\000\000\237\300\000\000\000\000\000\000\000\100\000\000' >"$scp/reg"
reject size
mv saved "$scp/reg"
mv "$scp" reserved-memory/mblock-1-SCP-reserved
reject index
mv reserved-memory/mblock-1-SCP-reserved "$scp"
mv reserved-memory/mblock-1-dramc-rk0 ./rank
reject missing_rank
mv rank reserved-memory/mblock-1-dramc-rk0
sh candidate
echo V366_OK accepted=4 rejected=8 hardware=unknown
trap - EXIT
busybox poweroff -f
