set -euo pipefail
umask 022
export LC_ALL=C.UTF-8
mkdir -p payload proof
cp -r "${BOOT_INPUT:-/newboot}" disc
truncate -s 6143M root.ext4
mke2fs -q -F -t ext4 -b 4096 -I 256 -L AgentOS -E root_owner=0:0,lazy_itable_init=0,lazy_journal_init=0 -d tree root.ext4
python3 -IBu /build/fs.py
e2fsck -fn root.ext4
disk=payload/system.raw
truncate -s 6208M "$disk"
printf 'label: dos\n2048,12580864,83,*\n12582912,131072,ef\n' |sfdisk --no-reread --no-tell-kernel "$disk" >proof/layout.log
grub-mkimage -O i386-pc -p '(hd0,msdos1)/boot/grub' -o bios.img biosdisk part_msdos ext2 normal linux serial configfile
python3 -IB - <<'PY'
import struct
from pathlib import Path
mbr=Path('/usr/lib/grub/i386-pc/boot.img').read_bytes()
core=bytearray(Path('bios.img').read_bytes())
assert len(mbr)==512 and struct.unpack_from('<Q',mbr,92)==(1,)
sectors=(len(core)+511)//512
assert 1<sectors<2047
assert struct.unpack_from("<QHH",core,500)==(2,sectors-1,0x820)
with open('payload/system.raw','r+b') as disk:
 disk.write(mbr[:440]);disk.seek(512);disk.write(core)
print('GRUB_BIOS_SECTORS',sectors)
PY
grub-mkstandalone -O x86_64-efi --modules="part_msdos part_gpt ext2 search search_fs_file normal linux serial configfile" --locales="" --fonts="" -o BOOTX64.EFI "boot/grub/grub.cfg=/uefi.cfg"
truncate -s 64M efi.img
mkfs.vfat -F 32 efi.img
mmd -i efi.img ::/EFI ::/EFI/BOOT
mcopy -i efi.img BOOTX64.EFI ::/EFI/BOOT/
dd if=root.ext4 of="$disk" bs=1M seek=1 conv=sparse,notrunc status=none
dd if=efi.img of="$disk" bs=1M seek=6144 conv=sparse,notrunc status=none
sfdisk --verify "$disk"
(cd payload; sha256sum system.raw >SHA256SUMS;cat SHA256SUMS)
mksquashfs payload disc/agentos.sfs -noappend -comp zstd -Xcompression-level 5 -b 1M -processors 3 -all-root -no-progress >proof/squash.log
grub-mkrescue -o rebuilt.iso disc -- -volid AGENTOS_H443P2 >proof/rescue.log 2>&1
xorriso -indev rebuilt.iso -report_el_torito plain >proof/boot.txt 2>&1
for type in BIOS UEFI;do grep -E "El Torito boot img.* $type +y " proof/boot.txt;done
sha256sum rebuilt.iso >proof/ISO.sha256
cat proof/ISO.sha256
