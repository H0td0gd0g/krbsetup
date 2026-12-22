import socket

from impacket.ldap import ldap, ldapasn1
from pyasn1.error import PyAsn1Error

from krbsetup.utils import Host, KrbsetupError, build_host, debugMsg, validate_ip

TIMEOUT = 10


def fetch_rootdse(ip: str) -> dict[str, str]:
    conn = None
    default_timeout = socket.getdefaulttimeout()
    # LDAPConnection has no timeout option
    socket.setdefaulttimeout(TIMEOUT)
    try:
        conn = ldap.LDAPConnection(f"ldap://{ip}", dstIp=ip, signing=False)
        # rootDSE is readable without a bind
        entries = conn.search(
            searchBase="",
            scope=ldapasn1.Scope("baseObject"),
            attributes=["dnsHostName", "defaultNamingContext"],
        )
    except (OSError, ldap.LDAPSessionError, PyAsn1Error) as e:
        raise KrbsetupError(f"LDAP query to {ip}:389 failed: {e}") from e
    finally:
        socket.setdefaulttimeout(default_timeout)
        if conn is not None:
            conn.close()

    attrs = {}
    for entry in entries:
        if not isinstance(entry, ldapasn1.SearchResultEntry):
            continue
        for attr in entry["attributes"]:
            if len(attr["vals"]):
                attrs[str(attr["type"]).lower()] = str(attr["vals"][0])
    debugMsg("debug", f"rootDSE: {attrs}")
    return attrs


def naming_context_to_domain(context: str) -> str:
    parts = [rdn.strip().partition("=") for rdn in context.split(",")]
    if not all(key.lower() == "dc" and value for key, _, value in parts):
        raise KrbsetupError(f"unexpected naming context: {context!r}")
    return ".".join(value for _, _, value in parts)


def prepareDataRemote(ip: str) -> Host:
    ip = validate_ip(ip)
    attrs = fetch_rootdse(ip)
    try:
        fqdn, context = attrs["dnshostname"], attrs["defaultnamingcontext"]
    except KeyError as e:
        raise KrbsetupError(f"{ip} did not return {e}. Is it a domain controller?") from None
    host = build_host(ip, fqdn, naming_context_to_domain(context))
    debugMsg("success", f"found {host.fqdn} (realm: {host.realm})")
    return host
