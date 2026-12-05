from importlib.resources import files
from pathlib import Path
from string import Template
from dataclasses import asdict

from krbsetup.utils import Host, debugMsg

def prepareKrb5conf(host: Host) -> str:

    tmplName = "krb5conf.tmpl"

    tmpl = files("krbsetup").joinpath("config", tmplName).read_text(encoding="utf-8")
    value: dict = asdict(host)
    return Template(tmpl).substitute(value)


def setupKrb5conf(host: Host) -> str:

    out_dir = Path.cwd() / "krbsetup"
    out_dir.mkdir(parents=True, exist_ok=True)

    content = prepareKrb5conf(host)

    dst = out_dir.joinpath("krb5.conf")
    dst.write_text(content, encoding="utf-8")
    debugMsg("success",f"krb5.conf written: {dst}")
    return dst
    
    
    
    
    