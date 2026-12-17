#!/bin/bash
# Preserve upstream font bytes and ship their original notices with the system.
set -euo pipefail
cd "$(dirname "$0")/.."
cache=$PWD/.cache/type
dest=$PWD/build/type
mkdir -p "$cache" "$dest"
fetch(){
    local name=$1 sum=$2 url=$3
    if [ ! -s "$cache/$name" ];then
        curl -fLsS --connect-timeout 10 --retry 4 --max-time 300 "$url" -o "$cache/$name.part"
        echo "$sum  $cache/$name.part"|sha256sum -c -
        mv "$cache/$name.part" "$cache/$name"
    fi
    echo "$sum  $cache/$name"|sha256sum -c -
}
fetch InterVariable.ttf 4989b125924991b90d05b2d16e0e388c48f7d5bb8b30539bbf9c755278d0ccaf https://raw.githubusercontent.com/rsms/inter/v4.1/docs/font-files/InterVariable.ttf
fetch LICENSE.txt 262481e844521b326f5ecd053e59b98c8b2da78c8ee1bdbb6e8174305e54935a https://raw.githubusercontent.com/rsms/inter/v4.1/LICENSE.txt
fetch mi.pdf 4a93a27cd2bd81b3b5ecfd0a853144a876fa26938a93a68443c67d74172fcb86 https://hyperos.mi.com/font-download/MiSans%E5%AD%97%E4%BD%93%E7%9F%A5%E8%AF%86%E4%BA%A7%E6%9D%83%E8%AE%B8%E5%8F%AF%E5%8D%8F%E8%AE%AE.pdf
fetch mi.zip b6aa1fc827035922612df8edf36e5609bca1c5441e25cd57572204569b7b81d9 https://hyperos.mi.com/font-download/MiSans.zip
unzip -p "$cache/mi.zip" 'MiSans/可变字体/MiSansVF.ttf' >"$dest/MiSansVF.tmp"
echo "0ddef90648998900175cfdca9a6f087a2544c182f130b0ad4f7e94a03a115e79  $dest/MiSansVF.tmp"|sha256sum -c -
mv "$dest/MiSansVF.tmp" "$dest/MiSansVF.ttf"
install -m644 "$cache/InterVariable.ttf" "$dest/"
install -m644 "$cache/mi.pdf" "$dest/MiSans-LICENSE.pdf"
install -m644 "$cache/LICENSE.txt" "$dest/Inter-OFL.txt"
cat >"$dest/NOTICE.txt" <<'NOTICE'
AgentOS 使用小米 MiSans VF 字体。MiSans VF 4.009，原版未修改。
Copyright © 2020-2025 Beijing Xiaomi Mobile Software Co.,Ltd. All Rights Reserved.
MiSans-LICENSE.pdf    https://hyperos.mi.com/font/download

Inter Variable 4.1    https://github.com/rsms/inter
Copyright (c) 2016 The Inter Project Authors (https://github.com/rsms/inter)
SIL Open Font License 1.1    Inter-OFL.txt
NOTICE
