import argparse
import ipaddress
import re
import shlex
import subprocess
from dataclasses import dataclass
from typing import Literal

Status = Literal["success", "error", "warning", "log", "debug"]
mark = ""

# color section
green  = "\033[32m"
blue   = "\033[34m"
yellow = "\033[33m"
red    = "\033[31m"
reset  = "\033[0m"

DEBUG = False

LABEL = re.compile(r"[a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?")


class KrbsetupError(Exception):
    pass


def debugMsg(status: Status, msg : str) -> None:
    if status == "debug" and not DEBUG:
        return

    colors = {
        "success": green,
        "log": blue,
        "debug": "",
        "error": red,
        "warning": yellow
    }
    match status:
        case "debug":
            mark = "DEBUG"
        case "log":
            mark = "*"
        case "success":
            mark = "+"
        case "error":
            mark = "-"
        case "warning":
            mark = "!"
    print(f"{colors[status]}[{mark}]{reset} {msg}")


@dataclass
class Host:
    ip: str
    fqdn: str
    dn: str
    realm: str
    hostname: str


def validate_ip(ip: str) -> str:
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        raise KrbsetupError(f"invalid IP address: {ip!r}") from None


def validate_domain(name: str) -> str:
    name = name.lower().removesuffix(".")
    if len(name) > 253 or not all(LABEL.fullmatch(label) for label in name.split(".")):
        raise KrbsetupError(f"invalid domain name: {name!r}")
    return name


def build_host(ip: str, fqdn: str, domain: str | None = None) -> Host:
    fqdn = validate_domain(fqdn)
    hostname, _, suffix = fqdn.partition(".")
    if not suffix:
        raise KrbsetupError(f"FQDN must include a domain (e.g. dc01.corp.local): {fqdn!r}")
    dn = validate_domain(domain) if domain else suffix

    return Host(
        ip=validate_ip(ip),
        fqdn=fqdn,
        dn=dn,
        realm=dn.upper(),
        hostname=hostname,
    )


def prepareDataLocal(args: argparse.Namespace) -> Host:
    return build_host(args.ip, args.fqdn)


def run_privileged(cmd: list[str], input_text: str | None = None) -> None:
    full = ["sudo", *cmd]
    debugMsg("log", f"run: {shlex.join(full)}")
    try:
        subprocess.run(full, input=input_text, text=True, check=True, stdout=subprocess.DEVNULL)
    except FileNotFoundError:
        raise KrbsetupError("sudo not found") from None
    except subprocess.CalledProcessError as e:
        raise KrbsetupError(f"command failed (exit {e.returncode}): {shlex.join(full)}") from None
