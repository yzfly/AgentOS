"""Inventory the public DP1 binary inputs, then apply the editable source tree."""
from pathlib import Path
import hashlib, json, os, shutil, stat, subprocess
root = Path("tree")
names = sorted(str((Path(d) / n).relative_to(root))
               for d, dirs, files in os.walk(root) for n in dirs + files)
assert len(names) == 29190
dirs = ["."] + [n for n in names if stat.S_ISDIR((root/n).lstat().st_mode)]
assert not any(set(n).intersection('"\r\n\\') for n in dirs)
Path("query").write_text("".join('ls -p "/' + n + '"\n' for n in dirs))
rows = subprocess.check_output(["debugfs", "-f", "query", "base.ext4"], text=True)
attributes = {}
for line in rows.splitlines():
    if line.startswith('debugfs: ls -p "/'):
        parent = Path(line.split('"/', 1)[1][:-1])
        continue
    if not line:
        continue
    _, ino, mode, uid, gid, name, size, _ = line.split("/")
    if not int(ino) or name in (".", ".."):
        continue
    key = str(parent/name)
    p = root/key
    mode = int(mode, 8)
    assert key not in attributes and stat.S_IFMT(mode) == stat.S_IFMT(p.lstat().st_mode), key
    attributes[key] = [mode, int(uid), int(gid), os.readlink(p) if stat.S_ISLNK(mode) else ""]
assert sorted(attributes) == names
Path("attributes.json").write_text(json.dumps(attributes, sort_keys=True))
def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
files = [n for n in names if stat.S_ISREG(attributes[n][0])]
assert len(files) == 23587
with Path("before.sha256").open("w") as out:
    for n in files:
        print(digest(root/n), n, sep="  ", file=out)
assert digest(Path("before.sha256")) == Path("/build/tree.digest").read_text().strip()
print("BASE_FILE_HASHES_VERIFIED", len(files))
# Only overwrite actual regular files. Do not follow user-supplied links or add local files.
src = Path("/source/rootfs")
changed = []
applied = 0
for name in files:
    source = src/name
    if not source.is_file():
        continue
    assert source.resolve() == source
    dest = root/name
    if digest(dest) != digest(source):
        changed.append(name)
    os.chmod(dest, 0o600)
    shutil.copyfile(source, dest)
    os.chmod(dest, stat.S_IMODE(attributes[name][0]))
    applied += 1
print("PUBLIC_OVERLAY", applied, "MODIFIED", changed)
assert applied > 0
