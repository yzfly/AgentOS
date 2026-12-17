#!/bin/bash
# Run inside the isolated build tools container. All disk operations target files.
set -euo pipefail
cd /proj
work=$PWD/.cache/iso16
base=$PWD/build/sysroot
k=$(basename "$base"/lib/modules/*)
mkdir -p "$work"/{disc/boot/grub,ram/{bin,sys,proc,dev,rw,cd,media,base,newroot,modules},payload}
cp /bin/busybox "$work/ram/bin/"
cp installer/init "$work/ram/init"
cp rootfs/opt/agentos/install.py "$work/ram/"
cp rootfs/opt/agentos/install_storage.py "$work/ram/storage.py"
mkdir -p "$work/ram/tools"
cp -a build/installer15/. "$work/ram/tools/"
chmod +x "$work/ram/init"
for mod in isofs sr_mod sd_mod virtio_blk virtio_scsi nvme loop overlay squashfs ext4 xhci_pci usb_storage uas; do
    modprobe --show-depends -d "$base" -S "$k" "$mod" || :
done |awk '/^insmod/ && !seen[$2]++ {print $2}' >"$work/modules"
n=0
while read -r path; do
  n=$((n+1))
  gzip -dc "$path" >"$work/ram/modules/$(printf %03d $n).ko"
done < "$work/modules"
cd "$work"
(cd ram && find . |cpio -o -H newc --owner=0:0 --quiet |gzip -1) >disc/boot/initrd
cp "$base/boot/vmlinuz-virt" disc/boot/linux
cat >disc/boot/grub/grub.cfg <<'CFG'
serial --unit=0 --speed=115200
terminal_output console serial
set timeout=3
menuentry "AgentOS 0.16 - Try or install" {
   linux /boot/linux agentos.install quiet console=tty0 console=ttyS0,115200n8
   initrd /boot/initrd
}
menuentry "AgentOS 0.16 - Software graphics" {
   linux /boot/linux agentos.install agentos.graphics=software quiet console=tty0 console=ttyS0,115200n8
   initrd /boot/initrd
}
menuentry "Power off" { halt }
CFG
if [ "$#" = 0 ]; then
    [ ../v16/work/next.raw -ef payload/system.raw ] || ln -f ../v16/work/next.raw payload/system.raw
    (cd payload && sha256sum system.raw > SHA256SUMS)
    mksquashfs payload disc/agentos.sfs -noappend -comp zstd -Xcompression-level 9 -b 1M -processors 3 -no-progress -all-root
fi
grub-mkrescue -o /proj/dist/AgentOS-0.16-x86_64.iso.part disc -- -volid AGENTOS_016
mv /proj/dist/AgentOS-0.16-x86_64.iso.part /proj/dist/AgentOS-0.16-x86_64.iso
