// Verified input archive only. Never restore paths, owners, permissions or links from tar.
use bzip2::read::BzDecoder;
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fs::{self, File, OpenOptions};
use std::io::{self, BufReader, Read, Write};
use std::path::Path;

const BASE: &str = "sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25";
const EXPECTED: &str = include_str!("../files.txt");

fn invalid() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, "unexpected ASR model data")
}

fn files() -> BTreeMap<&'static str, (u64, &'static str)> {
    EXPECTED
        .lines()
        .map(|row| {
            let mut items = row.split_whitespace();
            let path = items.next().unwrap();
            let size = items.next().unwrap().parse().unwrap();
            (path, (size, items.next().unwrap()))
        })
        .collect()
}

fn check(
    mut source: impl Read,
    mut dest: impl Write,
    (size, digest): (u64, &str),
    mut progress: u64,
) -> io::Result<u64> {
    let mut hash = Sha256::new();
    let mut total = 0u64;
    let mut buffer = [0; 128 * 1024];
    loop {
        let n = source.read(&mut buffer)?;
        if n == 0 {
            break;
        }
        total += n as u64;
        if total > size {
            return Err(invalid());
        }
        hash.update(&buffer[..n]);
        dest.write_all(&buffer[..n])?;
        if (progress >> 23) != ((progress + n as u64) >> 23) {
            println!("{}", (progress + n as u64) >> 20);
        }
        progress += n as u64;
    }
    if total != size || format!("{:x}", hash.finalize()) != digest {
        return Err(invalid());
    }
    Ok(progress)
}

fn unpack(data: impl Read) -> io::Result<()> {
    let mut missing = files();
    fs::create_dir("tokenizer")?;
    let mut pack = tar::Archive::new(data);
    let mut progress = 0;
    for entry in pack.entries()? {
        let mut entry = entry?;
        let path = entry.path()?.into_owned();
        let name = path
            .strip_prefix(BASE)
            .map_err(|_| invalid())?
            .to_str()
            .ok_or_else(invalid)?;
        let Some((safe_name, spec)) = missing.remove_entry(name) else {
            continue;
        };
        if !entry.header().entry_type().is_file() || entry.size() != spec.0 {
            return Err(invalid());
        }
        let mut out = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(safe_name)?;
        progress = check(&mut entry, &mut out, spec, progress)?;
        out.sync_all()?;
    }
    if !missing.is_empty() {
        return Err(invalid());
    }
    Ok(())
}

fn main() -> io::Result<()> {
    match std::env::args().nth(1).as_deref() {
        Some("unpack") => {
            let file = File::open(std::env::args_os().nth(2).ok_or_else(invalid)?)?;
            unpack(BzDecoder::new(BufReader::with_capacity(262144, file)))
        }
        Some("verify") => {
            let mut done = 0;
            for (name, spec) in files() {
                if !Path::new(name).symlink_metadata()?.is_file() {
                    return Err(invalid());
                }
                done = check(File::open(name)?, io::sink(), spec, done)?;
            }
            Ok(())
        }
        _ => Err(invalid()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exact_length_and_content() {
        let value = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
        for (s, valid) in [
            ("abc", true),
            ("ab", false),
            ("abd", false),
            ("abcd", false),
        ] {
            assert_eq!(
                check(s.as_bytes(), io::sink(), (3, value), 0).is_ok(),
                valid
            );
        }
    }
}
