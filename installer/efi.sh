#!/bin/bash
set -euo pipefail
cd /proj/.cache/v16/work
# Existing BIOS core occupies the first MiB. Append an EFI fallback partition.
disk=next.raw
if [ "$#" = 0 ]; then
[ "$(stat -c%s "$disk")" -eq 6442450944 ]
truncate -s +64M "$disk"
echo '12582912,131072,ef' |sfdisk --append --no-reread --no-tell-kernel "$disk"
else
  test "$1" = --replace-esp
  test "$(stat -c%s "$disk")" -eq 6509559808
fi
cat >uefi.cfg <<'CFG'
serial --unit=0 --speed=115200
terminal_output console serial
if search --no-floppy --file --set=system /boot/vmlinuz-virt; then
    set root=$system
    echo "Starting AgentOS from $root"
    linux /boot/vmlinuz-virt root=LABEL=AgentOS rootfstype=ext4 modules=virtio_blk,sd_mod,nvme,ext4 rw quiet console=tty0 console=ttyS0,115200n8
    initrd /boot/initramfs-virt
    boot
fi
echo "AgentOS root not found"
ls
ls (hd0,msdos1)/
sleep 60
halt
CFG
grub-mkstandalone -O x86_64-efi --modules="part_msdos part_gpt ext2 search search_fs_file normal linux serial" --locales="" --fonts="" -o BOOTX64.EFI "boot/grub/grub.cfg=uefi.cfg"
truncate -s 0 efi.img
truncate -s 64M efi.img
mkfs.vfat -F 32 efi.img
mmd -i efi.img ::/EFI ::/EFI/BOOT
mcopy -i efi.img BOOTX64.EFI ::/EFI/BOOT/
dd if=efi.img of="$disk" bs=1M seek=6144 conv=notrunc status=none
