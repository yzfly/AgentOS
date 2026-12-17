#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
disk=${AGENTOS_IMAGE:-dist/AgentOS-0.16-H4.43p2-user.qcow2}
media=()
if [[ ${1:-} == --install || ${1:-} == --try ]]; then
    if [[ $1 == --try ]]; then disk=; fi
    shift
    iso=${AGENTOS_ISO:?请使用 ./agentos --install 或 --try}
    if [[ -n $disk ]];then
        # Link a fresh image atomically. Never truncate another launcher's disk.
        tmp=$(mktemp -d "$(dirname "$disk")/.new.XXXXXXXX")
        trap 'rm -f "$tmp/blank";rmdir "$tmp"' EXIT
        qemu-img create -f qcow2 "$tmp/blank" 16G
        ln "$tmp/blank" "$disk" || { echo '已有个人盘，取消安装。' >&2;exit 1; }
        rm "$tmp/blank";rmdir "$tmp";trap - EXIT
    fi
    media=(-boot once=d -cdrom "$iso")
fi
[[ -z $disk || -f $disk ]] || { echo "Run ./run.sh --install to create your virtual disk" >&2; exit 1; }
if [[ -r /dev/kvm && -w /dev/kvm ]]; then
    accel=(-accel kvm -cpu host)
elif [[ $(uname -sm) == "Darwin x86_64" ]]; then
    accel=(-accel hvf -cpu host)
else
    echo '当前使用软件模拟，首次进入桌面需要更多时间。' >&2
    accel=(-accel tcg,thread=multi -cpu max)
fi
boot=()
graphics=(-vga virtio -device qemu-xhci -device usb-tablet)
screen=(-display gtk)
audio=${AGENTOS_AUDIO:-pa}
if [[ $(uname -s) == Darwin ]]; then
    screen=(-display cocoa)
    audio=${AGENTOS_AUDIO:-coreaudio}
fi
case "${1:-}" in
    --console) shift; screen=(-display none -monitor none -fw_cfg name=opt/agentos/console,string=serial); graphics=(-vga none); audio=none;;
    --headless) shift; screen=(-display none); audio=none;;
    --vnc)
        shift
        umask 077
        socket=$(mktemp -d)/agentos.sock
        echo "Private VNC socket: $socket"
        screen=(-display none -vnc "unix:$socket")
        audio=none;;
esac
sound=()
devices=$(qemu-system-x86_64 -device help 2>&1 || :)
if [[ "$devices" == *virtio-sound-pci* || ( "$devices" == *intel-hda* && "$devices" == *hda-duplex* ) ]]; then
    if [[ $audio == pa && -z ${AGENTOS_AUDIO:-} && -z ${PULSE_SERVER:-} && ! -S ${XDG_RUNTIME_DIR:-/run/user/$UID}/pulse/native ]]; then
        echo '未检测到宿主音频服务，本次静音启动。' >&2
        audio=none
    fi
    if [[ "$devices" == *virtio-sound-pci* ]];then
        sound=(-audiodev "$audio,id=sound" -device virtio-sound-pci,audiodev=sound)
    else
        sound=(-audiodev "$audio,id=sound" -device intel-hda -device hda-duplex,audiodev=sound)
        echo '当前 QEMU 采用兼容声卡 Intel HD Audio。' >&2
    fi
else
    echo 'QEMU 缺少可用的虚拟声卡，本次静音启动。' >&2
fi
extra=()
if [[ -n $disk ]]; then extra+=(-drive "file=$disk,format=qcow2,if=virtio"); fi
if [[ -n ${AGENTOS_SHARE:-} ]]; then
    [[ -d "$AGENTOS_SHARE" && "$AGENTOS_SHARE" != *,* ]] || { echo 'Choose a folder without commas' >&2; exit 2; }
    extra+=(-virtfs "local,path=$AGENTOS_SHARE,mount_tag=AgentInbox,security_model=none,readonly=on")
fi
if [[ -n ${AGENTOS_MODEL:-} ]]; then
    port=${AGENTOS_PORT:-8080}
    [[ $AGENTOS_MODEL =~ ^[a-zA-Z0-9:._/-]+$ && $port =~ ^[1-9][0-9]{0,4}$ && $port -le 65535 ]] || exit 2
    extra+=(-fw_cfg "name=opt/agentos/model,string=$port $AGENTOS_MODEL")
fi
exec qemu-system-x86_64 "${accel[@]}" -name AgentOS -m "${AGENTOS_MEMORY:-4096}" -smp 2 \
    "${graphics[@]}" -device virtio-rng-pci \
    "${sound[@]}" \
    -nic user,model=virtio-net-pci -serial stdio "${media[@]}" "${boot[@]}" "${screen[@]}" "${extra[@]}" "$@"
