#!/usr/bin/env bash
# Run without privileges inside the documented build container. Mount a new work directory.
set -euo pipefail
umask 022
export LC_ALL=C.UTF-8
test "$PWD" = /work && test -z "$(ls -A .)" || { echo 'Use an empty /work directory'; exit 2; }
echo 'aed1fdf0e9f41b81d863200a2cb00c27a94ec8fc4ff35406e0d357e6e90097dd  /release.iso' | sha256sum -c -
mkdir -p base/boot/grub ram tree
xorriso -osirrox on -indev /release.iso -extract /agentos.sfs payload.sfs \
  -extract /boot/linux base/boot/linux -extract /boot/initrd source.gz \
  -extract /boot/grub/grub.cfg base/boot/grub/grub.cfg >extract.log 2>&1
unsquashfs -processors 2 -cat payload.sfs system.raw |dd of=base.ext4 bs=1M iflag=fullblock skip=1 conv=sparse status=none
rm payload.sfs
truncate -s 6143M base.ext4
e2fsck -fn base.ext4
# An ordinary uid cannot chown files. Restore the guest owner and mode using debugfs
# on the fresh ext4 image, never by changing the host uid or mounting a block device.
debugfs -R 'rdump / tree' base.ext4 >read.log 2>&1
python3 -IBu /build/bootstrap.py
rm base.ext4
(cd ram; gzip -dc ../source.gz |cpio --quiet --no-absolute-filenames -idm)
install -m755 /source/installer/init ram/init
install -m644 /source/rootfs/opt/agentos/install.py ram/install.py
install -m644 /source/rootfs/opt/agentos/install_storage.py ram/storage.py
(cd ram;find . -print0|LC_ALL=C sort -z|cpio -0 -o -H newc --owner=0:0 --quiet|gzip -n -1) >base/boot/initrd
BOOT_INPUT=/work/base bash /build/image.sh
