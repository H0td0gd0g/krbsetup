from pathlib import Path
from typing import Any

from krbsetup.connections import prepareDataRemote
from krbsetup.hosts import cleanup_hosts, setup_hosts
from krbsetup.krb5conf import cleanup_krb5conf, setupKrb5conf
from krbsetup.shellrc import cleanup_shellrc, edit_shellrc
from krbsetup.timesync import sync_time
from krbsetup.utils import Host, debugMsg, prepareDataLocal


def apply_setup(host: Host, config: dict[str, Any]) -> None:
    shell_rc = Path(config["shell_rc"]).expanduser()
    krb5_dir = Path.cwd() / Path(config["krb5_dir"]).expanduser()

    krb5_path = setupKrb5conf(host, krb5_dir)
    edit_shellrc(shell_rc, krb5_path, host)
    setup_hosts(host)
    sync_time(host)
    debugMsg("log", f"To apply to the current shell: source {shell_rc}")


def setup_local(args, config: dict[str, Any]) -> None:
    debugMsg("log", "start setup local")
    apply_setup(prepareDataLocal(args), config)


def setup_remote(args, config: dict[str, Any]) -> None:
    debugMsg("log", "start setup remote")
    apply_setup(prepareDataRemote(args.ip), config)


def cleanup(args, config: dict[str, Any]) -> None:
    debugMsg("log", "start cleanup")
    krb5_path = cleanup_shellrc(Path(config["shell_rc"]).expanduser())
    if krb5_path is not None:
        cleanup_krb5conf(krb5_path)
        debugMsg("log", "To apply to the current shell: unset FQDN DN HN KRB5_CONFIG")
    cleanup_hosts()
