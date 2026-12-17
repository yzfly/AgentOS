// Included after TokenCode's origin and cookie checks.
fn stream_media(req: &Request, out: &mut TcpStream, root: &Path, name: &str) -> std::io::Result<()> {
    use std::io::{Seek, SeekFrom};
    let reject = |sock: &mut TcpStream| write_response(sock, &Response::new(404, vec![], "text/plain"), true);
    let Ok(path) = root.join(name).canonicalize() else { return reject(out) };
    if !path.starts_with(root) || !path.is_file() { return reject(out) }
    let kind = match suffix(&path).as_str() {
        ".mp4" | ".m4v" => "video/mp4", ".webm" => "video/webm", ".ogv" => "video/ogg",
        ".mp3" => "audio/mpeg", ".ogg" | ".opus" => "audio/ogg", ".wav" => "audio/wav",
        ".flac" => "audio/flac", ".m4a" => "audio/mp4", _ => return reject(out),
    };
    let mut file = std::fs::File::open(&path)?;
    let len = file.metadata()?.len();
    let mut count = len;
    let mut status = "200 OK";
    let mut range = String::new();
    if let Some(raw) = req.header("Range") {
        let pair = raw.strip_prefix("bytes=").and_then(|b| b.split_once('-')).and_then(|(a,b)| {
            let end = len.checked_sub(1)?;
            if a.is_empty() { Some((len.saturating_sub(b.parse().ok()?), end)) }
            else { Some((a.parse::<u64>().ok()?, if b.is_empty() { end } else { end.min(b.parse().ok()?) })) }
        });
        let Some((a,b)) = pair.filter(|(a,b)| a <= b) else {
            return write!(out, "HTTP/1.1 416 Range Not Satisfiable\r\nContent-Range: bytes */{len}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        };
        file.seek(SeekFrom::Start(a))?;
        count = b - a + 1;
        status = "206 Partial Content";
        range = format!("Content-Range: bytes {a}-{b}/{len}\r\n");
    }
    write!(out, "HTTP/1.1 {status}\r\n{range}Content-Length: {count}\r\nContent-Type: {kind}\r\nAccept-Ranges: bytes\r\nX-Content-Type-Options: nosniff\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n")?;
    if req.method == "GET" { std::io::copy(&mut file.take(count), out)?; }
    Ok(())
}
