// The address stored by 0.12 denotes the native AgentOS model, never a TCP fallback.
use std::io::{self, BufRead, BufReader, Read, Write};
use std::os::unix::{fs::MetadataExt, net::UnixStream};
use std::os::fd::AsRawFd;
use std::path::PathBuf;
use std::time::Duration;

const ORIGIN: &str = "http://127.0.0.1:17418";
pub fn reserved(url: &str) -> bool {
    url.strip_prefix(ORIGIN).is_some_and(|tail| tail.is_empty() || tail.starts_with('/'))
}

pub struct Reply {
    pub status: u16,
    pub content_type: String,
    pub reader: Box<dyn Read + Send>,
}

fn connect() -> io::Result<UnixStream> {
    let dir = PathBuf::from(std::env::var_os("XDG_RUNTIME_DIR").ok_or(io::ErrorKind::NotFound)?);
    let meta = dir.symlink_metadata()?;
    let uid = unsafe { libc::geteuid() };
    if !dir.is_absolute() || !meta.is_dir() || meta.uid() != uid || meta.mode() & 0o077 != 0 {
        return Err(io::ErrorKind::PermissionDenied.into());
    }
    let stream = UnixStream::connect(dir.join("agentos-chat.sock"))?;
    let mut peer = libc::ucred { pid: 0, uid: 0, gid: 0 };
    let size = std::mem::size_of_val(&peer) as libc::socklen_t;
    let mut len = size;
    // Linux SO_PEERCRED binds the connected socket to the serving process.
    let rc = unsafe {
        libc::getsockopt(stream.as_raw_fd(), libc::SOL_SOCKET, libc::SO_PEERCRED,
            (&mut peer as *mut libc::ucred).cast(), &mut len)
    };
    if rc != 0 || len != size || peer.uid != uid {
        return Err(io::ErrorKind::PermissionDenied.into());
    }
    Ok(stream)
}

pub fn request(url: &str, data: Option<&[u8]>, timeout: Duration) -> io::Result<Reply> {
    let invalid = io::ErrorKind::InvalidData;
    let route = match (url.strip_prefix(ORIGIN), data.is_some()) {
        (Some("/v1/chat/completions"), true) => "POST /v1/chat/completions",
        (Some("/v1/models"), false) => "GET /v1/models",
        _ => return Err(io::ErrorKind::InvalidInput.into()),
    };
    let mut stream = connect()?;
    stream.set_read_timeout(Some(timeout))?;
    stream.set_write_timeout(Some(timeout))?;
    let body = data.unwrap_or_default();
    write!(stream, "{route} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n", body.len())?;
    stream.write_all(body)?;
    let mut reader = BufReader::new(stream);
    let mut headers = (&mut reader).take(65536).lines();
    let status_line = headers.next().ok_or(invalid)??;
    let mut fields = status_line.split_ascii_whitespace();
    if !matches!(fields.next(), Some("HTTP/1.1" | "HTTP/1.0")) { return Err(invalid.into()); }
    let status = fields.next().and_then(|v| v.parse::<u16>().ok()).ok_or(invalid)?;
    let mut content_type = String::new();
    let mut chunked = false;
    let mut length = None;
    loop {
        let line = headers.next().ok_or(invalid)??;
        if line.is_empty() { break; }
        let (key, value) = line.split_once(':').ok_or(invalid)?;
        let value = value.trim();
        if key.eq_ignore_ascii_case("content-type") { content_type = value.to_owned(); }
        if key.eq_ignore_ascii_case("transfer-encoding") {
            if !value.eq_ignore_ascii_case("chunked") { return Err(invalid.into()); }
            chunked = true;
        }
        if key.eq_ignore_ascii_case("content-length") {
            length = Some(value.parse::<u64>().map_err(|_| invalid)?);
        }
    }
    let reader: Box<dyn Read + Send> = match (chunked, length) {
        (true, None) => Box::new(chunked_transfer::Decoder::new(reader)),
        (false, Some(n)) => Box::new(reader.take(n)),
        (false, None) => Box::new(reader),
        _ => return Err(invalid.into()),
    };
    Ok(Reply { status, content_type, reader })
}
