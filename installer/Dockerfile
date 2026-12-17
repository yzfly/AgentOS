FROM debian:trixie
RUN apt-get update && apt-get install -y --no-install-recommends \
    qemu-system-x86 qemu-utils e2fsprogs zstd python3 xvfb xauth fonts-noto-cjk \
    grub-common grub-pc-bin grub-efi-amd64-bin mtools dosfstools xorriso squashfs-tools \
    cpio kmod fdisk busybox-static ovmf && rm -rf /var/lib/apt/lists/*
