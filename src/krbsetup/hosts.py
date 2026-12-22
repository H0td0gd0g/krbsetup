from pathlib import Path

from krbsetup.utils import Host, debugMsg, run_privileged

HOSTS_PATH = Path("/etc/hosts")
MARKER = "# krbsetup"


def is_managed(line: str) -> bool:
    return line.rstrip().endswith(MARKER)


def parse_line(line: str) -> tuple[str, list[str]]:
    fields = line.split("#", 1)[0].split()
    return (fields[0], [n.lower() for n in fields[1:]]) if fields else ("", [])


def add_entry(text: str, h: Host) -> str:
    names = [h.fqdn, h.dn, h.hostname]
    kept = []
    for line in text.splitlines(keepends=True):
        ip, existing = parse_line(line)
        if ip == h.ip and set(names) <= set(existing):
            return text
        # replace our own stale entry for the same host
        if is_managed(line) and h.fqdn in existing:
            continue
        if ip != h.ip and h.fqdn in existing:
            debugMsg("warning", f"{h.fqdn} is already mapped to {ip} in {HOSTS_PATH}")
        kept.append(line)

    new = "".join(kept)
    if new and not new.endswith("\n"):
        new += "\n"
    return new + f"{h.ip}\t{' '.join(names)} {MARKER}\n"


def remove_entries(text: str) -> str:
    return "".join(l for l in text.splitlines(keepends=True) if not is_managed(l))


def write_hosts(old: str, new: str) -> None:
    path = str(HOSTS_PATH)
    if new.startswith(old):
        run_privileged(["tee", "-a", path], new[len(old):])
        return
    run_privileged(["cp", "-p", path, f"{path}.krbsetup.bak"])
    run_privileged(["tee", path], new)


def setup_hosts(h: Host) -> None:
    old = HOSTS_PATH.read_text(encoding="utf-8")
    new = add_entry(old, h)
    if new == old:
        debugMsg("log", f"entry already exists in {HOSTS_PATH}")
        return
    write_hosts(old, new)
    debugMsg("success", f"hosts edited: {HOSTS_PATH}")


def cleanup_hosts() -> None:
    old = HOSTS_PATH.read_text(encoding="utf-8")
    new = remove_entries(old)
    if new == old:
        debugMsg("log", f"no krbsetup entry in {HOSTS_PATH}")
        return
    write_hosts(old, new)
    debugMsg("success", f"hosts cleaned: {HOSTS_PATH}")
