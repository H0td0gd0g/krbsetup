import contextlib
import io
import os
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from impacket.ldap import ldapasn1
from pyasn1.codec.ber import decoder, encoder

from krbsetup import cli, connections, hosts, timesync
from krbsetup.shellrc import END, START
from krbsetup.utils import KrbsetupError, build_host

ORIGINAL_HOSTS = "127.0.0.1\tlocalhost\n10.0.0.1 other.lan"
ORIGINAL_RC = "alias ll='ls -l'\n"


class FakeLdap:
    """Minimal LDAP server that answers one rootDSE search."""

    def __init__(self, attrs, reply=True):
        self.attrs, self.reply = attrs, reply
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        conn, _ = self.sock.accept()
        with conn:
            request, _ = decoder.decode(conn.recv(4096), asn1Spec=ldapasn1.LDAPMessage())
            if not self.reply:
                conn.recv(1)
                return
            entry = ldapasn1.SearchResultEntry()
            entry["objectName"] = ""
            for i, (key, value) in enumerate(self.attrs.items()):
                entry["attributes"][i]["type"] = key
                entry["attributes"][i]["vals"][0] = value
            done = ldapasn1.SearchResultDone()
            done["resultCode"] = ldapasn1.ResultCode("success")
            done["matchedDN"] = ""
            done["diagnosticMessage"] = ""
            for op in (entry, done):
                msg = ldapasn1.LDAPMessage()
                msg["messageID"] = request["messageID"]
                msg["protocolOp"].setComponentByType(op.getTagSet(), op)
                conn.sendall(encoder.encode(msg))

    def close(self):
        self.sock.close()
        self.thread.join(2)


class CliTest(unittest.TestCase):
    """Runs the real CLI with a fake sudo and temporary files."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.work = self.root / "my lab"
        self.work.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.hosts = self.root / "hosts"
        self.hosts.write_text(ORIGINAL_HOSTS)
        self.rc = self.root / ".zshrc"
        self.rc.write_text(ORIGINAL_RC)
        self.conf = self.work / "krbsetup" / "krb5.conf"
        self.log = self.root / "sudo.log"
        self.script("sudo", f'echo "$@" >> {self.log}\nexec "$@"')
        self.script("ntpdate", "exit 0")
        self.script("rdate", "exit 0")

        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.work)
        for p in (
            mock.patch.object(hosts, "HOSTS_PATH", self.hosts),
            mock.patch.object(timesync, "ntp_enabled", return_value=False),
            mock.patch.object(os, "getuid", return_value=1000),
            mock.patch.dict(os.environ, HOME=str(self.root), PATH=f"{self.bin}:/usr/bin:/bin"),
        ):
            p.start()
            self.addCleanup(p.stop)

    def script(self, name, body):
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def run_cli(self, *args):
        out = io.StringIO()
        code = 0
        with mock.patch("sys.argv", ["krbsetup", *args]), contextlib.redirect_stdout(out):
            try:
                cli.main()
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def local(self, ip="10.10.10.10", fqdn="dc01.corp.local"):
        return self.run_cli("setup", "local", "-i", ip, "-d", fqdn)

    def remote(self, attrs, reply=True):
        server = FakeLdap(attrs, reply)
        self.addCleanup(server.close)
        addr = [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("127.0.0.1", server.port))]
        with mock.patch("impacket.ldap.ldap.socket.getaddrinfo", return_value=addr):
            return self.run_cli("setup", "remote", "-i", "10.10.10.10")

    def assert_untouched(self):
        self.assertEqual(self.hosts.read_text(), ORIGINAL_HOSTS)
        self.assertEqual(self.rc.read_text(), ORIGINAL_RC)
        self.assertFalse(self.conf.exists())

    def test_local_then_cleanup(self):
        code, out = self.local()
        self.assertEqual(code, 0, out)
        self.assertIn("10.10.10.10\tdc01.corp.local corp.local dc01 # krbsetup\n", self.hosts.read_text())
        self.assertIn("default_realm = CORP.LOCAL", self.conf.read_text())
        self.assertIn(f"export KRB5_CONFIG='{self.conf}'\n", self.rc.read_text())
        self.assertIn("ntpdate -b 10.10.10.10", self.log.read_text())

        code, out = self.run_cli("cleanup")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.hosts.read_text(), ORIGINAL_HOSTS + "\n")
        self.assertEqual(self.rc.read_text(), ORIGINAL_RC)
        self.assertFalse(self.conf.parent.exists())
        self.assertTrue(Path(f"{self.hosts}.krbsetup.bak").exists())

    def test_setup_is_idempotent(self):
        self.local()
        before = self.hosts.read_text(), self.rc.read_text()
        self.assertEqual(self.local()[0], 0)
        self.assertEqual((self.hosts.read_text(), self.rc.read_text()), before)

    def test_changed_ip_replaces_entry(self):
        self.local()
        self.local(ip="10.10.10.99")
        self.assertNotIn("10.10.10.10\t", self.hosts.read_text())
        self.assertIn("10.10.10.99\tdc01.corp.local", self.hosts.read_text())

    def test_cleanup_without_setup(self):
        self.assertEqual(self.run_cli("cleanup")[0], 0)
        self.assert_untouched()
        self.assertFalse(self.log.exists())

    def test_cleanup_keeps_foreign_krb5conf(self):
        self.local()
        self.conf.write_text("[libdefaults]\n")
        self.assertEqual(self.run_cli("cleanup")[0], 0)
        self.assertTrue(self.conf.exists())

    def test_invalid_input(self):
        for ip, fqdn in (
            ("999.1.1.1", "dc01.corp.local"),
            ("10.0.0.1", "dc01"),
            ("10.0.0.1", "dc01.corp;id"),
            ("10.0.0.1", "dc01..local"),
        ):
            with self.subTest(ip=ip, fqdn=fqdn):
                self.assertEqual(self.local(ip, fqdn)[0], 1)
                self.assert_untouched()

    def test_sudo_failure(self):
        self.script("sudo", "exit 1")
        code, out = self.local()
        self.assertEqual(code, 1)
        self.assertIn("command failed", out)

    def test_time_sync_fallback_and_failure(self):
        self.script("ntpdate", "exit 1")
        code, out = self.local()
        self.assertEqual(code, 0)
        self.assertIn("rdate -n 10.10.10.10", self.log.read_text())
        self.assertIn("time synced", out)

        self.script("rdate", "exit 1")
        code, out = self.local()
        self.assertEqual(code, 0)
        self.assertIn("time sync failed", out)

    def test_broken_shellrc_block(self):
        self.rc.write_text(f"{START}\nexport A=1\n")
        for args in (("cleanup",), ("setup", "local", "-i", "10.0.0.1", "-d", "a.b.c")):
            code, out = self.run_cli(*args)
            self.assertEqual(code, 1)
            self.assertIn(END, out)
        self.assertEqual(self.rc.read_text(), f"{START}\nexport A=1\n")

    def test_root_is_blocked(self):
        with mock.patch.object(os, "getuid", return_value=0):
            self.assertEqual(self.local()[0], 1)
        self.assert_untouched()

    def test_remote(self):
        code, out = self.remote({
            "dnsHostName": "DC01.child.corp.local",
            "defaultNamingContext": "DC=child,DC=corp,DC=local",
        })
        self.assertEqual(code, 0, out)
        self.assertIn("dc01.child.corp.local child.corp.local dc01", self.hosts.read_text())
        self.assertIn("default_realm = CHILD.CORP.LOCAL", self.conf.read_text())

    def test_remote_rejects_malicious_name(self):
        code, _ = self.remote({
            "dnsHostName": "dc01.$(id).local",
            "defaultNamingContext": "DC=corp,DC=local",
        })
        self.assertEqual(code, 1)
        self.assert_untouched()

    def test_remote_not_a_dc(self):
        code, out = self.remote({"dnsHostName": "ldap.corp.local"})
        self.assertEqual(code, 1)
        self.assertIn("domain controller", out)
        self.assert_untouched()

    def test_remote_timeout(self):
        with mock.patch.object(connections, "TIMEOUT", 0.3):
            code, out = self.remote({}, reply=False)
        self.assertEqual(code, 1)
        self.assertIn("timed out", out)
        self.assert_untouched()

    def test_remote_refused(self):
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        addr = [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("127.0.0.1", port))]
        with mock.patch("impacket.ldap.ldap.socket.getaddrinfo", return_value=addr):
            self.assertEqual(self.run_cli("setup", "remote", "-i", "10.0.0.1")[0], 1)
        self.assert_untouched()


class HostTest(unittest.TestCase):
    def test_disjoint_domain(self):
        h = build_host("10.0.0.1", "dc01.dns.lan", "corp.local")
        self.assertEqual((h.dn, h.realm), ("corp.local", "CORP.LOCAL"))

    def test_bad_naming_context(self):
        with self.assertRaises(KrbsetupError):
            connections.naming_context_to_domain("CN=x,DC=corp")


if __name__ == "__main__":
    unittest.main()
