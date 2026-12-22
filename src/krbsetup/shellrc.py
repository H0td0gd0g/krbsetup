import shlex
from pathlib import Path

from krbsetup.utils import Host, KrbsetupError, debugMsg

START = "# >>>krbsetup>>>"
END = "# <<<krbsetup<<<"


def remove_block(text: str) -> str:
    out = []
    inside = False
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped == START:
            inside = True
            continue
        if stripped == END:
            inside = False
            continue
        if not inside:
            out.append(line)

    if inside:
        raise KrbsetupError(f"'{START}' found but '{END}' is missing. Fix it manually.")
    return "".join(out)


def find_krb5conf(text: str) -> Path | None:
    inside = False
    for line in text.splitlines():
        line = line.strip()
        if line in (START, END):
            inside = line == START
        elif inside and line.startswith("export KRB5_CONFIG="):
            try:
                value = shlex.split(line.split("=", 1)[1])
            except ValueError:
                return None
            return Path(value[0]) if value else None
    return None


def edit_shellrc(shellrc_path: Path, krb5conf_path: Path, host: Host) -> None:
    block = (
        f"{START}\n"
        f"export FQDN={host.fqdn}\n"
        f"export DN={host.dn}\n"
        f"export HN={host.hostname}\n"
        f"export KRB5_CONFIG={shlex.quote(str(krb5conf_path))}\n"
        f"{END}\n"
    )

    text = shellrc_path.read_text(encoding="utf-8") if shellrc_path.exists() else ""
    text = remove_block(text)
    if text and not text.endswith("\n"):
        text += "\n"
    shellrc_path.write_text(text + block, encoding="utf-8")
    debugMsg("success", f"shellrc edited: {shellrc_path}")


def cleanup_shellrc(shellrc_path: Path) -> Path | None:
    """Remove the block and return the krb5.conf path it pointed to."""
    if not shellrc_path.exists():
        debugMsg("warning", f"shellrc not found: {shellrc_path}")
        return None

    text = shellrc_path.read_text(encoding="utf-8")
    new_text = remove_block(text)
    if new_text == text:
        debugMsg("log", "no krbsetup block in shellrc")
        return None

    backup = shellrc_path.with_name(shellrc_path.name + ".krbsetup.bak")
    backup.write_text(text, encoding="utf-8")
    shellrc_path.write_text(new_text, encoding="utf-8")
    debugMsg("success", f"shellrc cleaned (backup: {backup})")
    return find_krb5conf(text)
