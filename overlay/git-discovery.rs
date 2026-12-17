// Quiet desktop folders have no repository. Git normally walks their parents
// on every overview, trust check, and session creation. Never cache the result:
// an init, a worktree or an ancestor repository must take effect immediately.
fn plain_folder(cwd: &Path) -> bool {
    if std::env::var_os("GIT_DIR").is_some() || std::env::var_os("GIT_WORK_TREE").is_some() {
        return false;
    }
    let Ok(here) = cwd.canonicalize() else { return false };
    here.ancestors().all(|dir| {
        [".git", "HEAD"].iter().all(|name| {
            matches!(dir.join(name).symlink_metadata(), Err(e) if e.kind() == std::io::ErrorKind::NotFound)
        })
    })
}
