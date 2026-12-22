import os
import shutil
import subprocess

from krbsetup.utils import Host, KrbsetupError, debugMsg, run_privileged

COMMANDS = [["ntpdate", "-b"], ["rdate", "-n"]]


def ntp_enabled() -> bool:
    try:
        r = subprocess.run(
            ["timedatectl", "show", "-p", "NTP", "--value"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.stdout.strip() == "yes"


def sync_time(h: Host) -> bool:
    # sbin is often missing from a normal user's PATH
    path = os.environ.get("PATH", "") + ":/usr/sbin:/sbin"
    for name, *opts in COMMANDS:
        exe = shutil.which(name, path=path)
        if exe is None:
            continue
        try:
            run_privileged([exe, *opts, h.ip])
        except KrbsetupError as e:
            debugMsg("warning", str(e))
            continue
        debugMsg("success", f"time synced with {h.ip}")
        if ntp_enabled():
            debugMsg("warning", "NTP may revert the clock. To stop it: sudo timedatectl set-ntp false")
        return True

    debugMsg("warning", "time sync failed. Kerberos may fail with KRB_AP_ERR_SKEW")
    return False
