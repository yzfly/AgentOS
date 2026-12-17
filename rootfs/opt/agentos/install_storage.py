"""Install a checked AgentOS image on an exclusively held blank disk."""
from contextlib import contextmanager
from pathlib import Path
import fcntl
import hashlib
import os
import stat
import struct
import subprocess

IMAGE = Path('/installer/system.raw')
TOOLS = Path('/installer-tools')
MIB = 1024 ** 2
SECTOR = 512
ROOT_START = MIB
EFI_START = 6144 * MIB
EFI_BYTES = 64 * MIB
MAX_DISK = 2 ** 41  # MBR, 512 byte logical sectors
BLOCK = 4 * MIB
BLKGETSIZE64 = 0x80081272
LOOP_CONFIGURE = 0x4C0A
LOOP_CTL_GET_FREE = 0x4C82
LO_FLAGS_AUTOCLEAR = 4


def layout(size, expand):
    if not EFI_START + EFI_BYTES <= size <= MAX_DISK or size % SECTOR:
        raise ValueError('不支持此磁盘容量')
    return (size // MIB) * MIB - EFI_BYTES if expand else EFI_START


def disk_id(entry):
    return ((entry/'dev').read_text().strip(), int((entry/'diskseq').read_text()))


def capacity(fd):
    return struct.unpack('=Q', fcntl.ioctl(fd, BLKGETSIZE64, bytes(8)))[0]


def check_identity(fd, expected):
    info = os.fstat(fd)
    if not stat.S_ISBLK(info.st_mode):
        raise ValueError('需要块设备')
    dev = f'{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}'
    entry = Path('/sys/dev/block')/dev
    if (capacity(fd), disk_id(entry)) != expected or (entry/'partition').exists():
        raise ValueError('磁盘已变更，请重新检测')


def chs(lba):
    cylinder, track = divmod(lba, 255 * 63)
    if cylinder > 1023:
        return bytes.fromhex('feffff')
    head, sector = divmod(track, 63)
    return bytes((head, (sector + 1) | ((cylinder >> 2) & 0xc0), cylinder & 0xff))


def header(original, esp):
    if len(original) != SECTOR or original[510:] != b'\x55\xaa' or any(original[478:510]):
        raise ValueError('安装镜像分区表异常')
    result = bytearray(original)
    for idx, flag, kind, start, length, new, end in (
        (446, 128, 0x83, ROOT_START, EFI_START-ROOT_START, ROOT_START, esp),
        (462, 0, 0xef, EFI_START, EFI_BYTES, esp, esp + EFI_BYTES)
    ):
        if struct.unpack_from('<B3xB3xII', original, idx) != (flag,kind,start//SECTOR,length//SECTOR):
            raise ValueError('安装镜像分区布局不匹配')
        if esp != EFI_START:
            first, last = new // SECTOR, end // SECTOR - 1
            struct.pack_into('<B3sB3sII',result,idx,flag,chs(first),kind,chs(last),first,last-first+1)
    return result


def scan_blank(fd, size, notify):
    blank = bytes(BLOCK)
    offset = 0
    while offset < size:
        buf = os.pread(fd, min(BLOCK, size-offset), offset)
        if not buf or buf != blank[:len(buf)]:
            raise ValueError('磁盘中已有数据或读取失败，已停止安装')
        offset += len(buf)
        if offset % (64*MIB) == 0:
            notify('检查空白磁盘', .25*offset/size)


@contextmanager
def filesystem(fd, length):
    # Bind the ext4 range only, using the SAME exclusive descriptor. No device
    # is discovered by filesystem label, and no partition table is live yet.
    with open('/dev/loop-control','rb',buffering=0) as ctl:
        n = fcntl.ioctl(ctl, LOOP_CTL_GET_FREE)
    path = '/dev/loop'+str(n)
    with open(path,'r+b',buffering=0) as loop:
        config = bytearray(304)  # struct loop_config in Linux uapi/loop.h
        struct.pack_into('=I',config,0,fd)
        struct.pack_into('=QQ',config,32,ROOT_START,length)
        struct.pack_into('=I',config,60,LO_FLAGS_AUTOCLEAR)
        fcntl.ioctl(loop,LOOP_CONFIGURE,config)
        if capacity(loop.fileno()) != length:
            raise ValueError('无法确认系统分区大小')
        yield path


def tool(name, *args):
    result = subprocess.run([str(TOOLS/name),*args],text=True,errors='replace',
                            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            env={'PATH':'/sbin:/usr/sbin:/bin:/usr/bin','LD_LIBRARY_PATH':str(TOOLS)})
    print('AgentOS | storage',name,result.returncode,result.stdout.strip()[-460:],flush=True)
    if result.returncode:
        raise ValueError('扩容检查未通过，未启用启动分区')


def copy_payload(src, dest, esp, notify):
    src.seek(0)
    blank = bytes(BLOCK)
    offset = 0
    while offset < EFI_START + EFI_BYTES:
        buf = src.read(BLOCK)
        if len(buf) != BLOCK:
            raise ValueError('安装镜像读取失败')
        # Reserve the MBR until all writes and filesystem checks succeed.
        target = offset if offset < EFI_START else esp + offset - EFI_START
        if not offset:
            buf, target = buf[SECTOR:], SECTOR
        if buf != blank and os.pwrite(dest, buf, target) != len(buf):
            raise OSError('磁盘写入不完整')
        offset += BLOCK
        if offset % (32*MIB) == 0:
            notify('写入系统',.45+.43*offset/(EFI_START+EFI_BYTES))
    os.fsync(dest)


def write_disk(fd, identity, expand, notify):
    size = identity[0]
    esp = layout(size, expand)
    check_identity(fd, identity)
    with IMAGE.open('rb') as src:
        if os.fstat(src.fileno()).st_size != EFI_START + EFI_BYTES:
            raise ValueError('安装镜像大小不匹配')
        first = header(src.read(SECTOR), esp)
        scan_blank(fd, size, notify)
        expected = IMAGE.with_name('SHA256SUMS').read_text().split()[0]
        src.seek(0)
        digest = hashlib.sha256()
        while data := src.read(BLOCK):
            digest.update(data)
            if src.tell() % (64*MIB) == 0:
                notify('校验安装介质',.25+.20*src.tell()/(EFI_START+EFI_BYTES))
        if digest.hexdigest() != expected:
            raise ValueError('安装介质校验失败，请更换后重试')
        check_identity(fd, identity)
        if esp != EFI_START:
            for name in ('e2fsck','resize2fs'):
                if not os.access(TOOLS/name,os.X_OK):
                    raise ValueError('安装介质缺少扩容工具')
            with filesystem(fd,esp-ROOT_START) as path:
                copy_payload(src,fd,esp,notify)
                notify('检查系统分区',.89)
                tool('e2fsck','-fn',path)
                notify('扩展可用空间',.92)
                tool('resize2fs','-f',path)
                notify('校验文件系统',.97)
                tool('e2fsck','-fn',path)
        else:
            copy_payload(src,fd,esp,notify)
    check_identity(fd,identity)
    os.fsync(fd)
    if os.pwrite(fd,first,0) != SECTOR:
        raise OSError('无法写入启动记录')
    os.fsync(fd)
    if os.pread(fd,SECTOR,0) != first:
        raise OSError('启动记录校验失败')
    print('AgentOS | storage ready',size,esp-ROOT_START,esp,flush=True)
    notify('安装完成',1.)
