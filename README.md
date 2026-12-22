# krbsetup


**krbsetup** is a command-line tool that automates the setup of a Kerberos client environment.

When working with Active Directory environments, such as during penetration tests, CTFs, or lab validation, you often need to edit `/etc/hosts`, write `/etc/krb5.conf`, and export environment variables before Kerberos authentication will work. krbsetup takes care of these steps for you so that you can get started quickly and consistently.

⚠️ This project is currently under active development.


```
kali% krbsetup -h

    __          __                 __                  / \__
    |  |--.----.|  |--.-----.-----.|  |_.--.--.-----.  (    @\___
    |    <|   _||  _  |__ --|  -__||   _|  |  |  _  |  /         O
    |__|__|__|  |_____|_____|_____||____|_____|   __| /   (_____/
                                            |__|     /_____/   U

    Kerberos Environment Setup Tool
    Author : H0td0gd0g
    Version : 0.1.0
    =============================================
    
usage: krbsetup [-h] [--debug] {setup,cleanup} ...

Kerberos Environment Setup Tool

positional arguments:
  {setup,cleanup}
    setup          Set up enviroment
    cleanup        clean up settings

options:
  -h, --help       show this help message and exit
  --debug          Show debug messages
```

## Features

- Adds the target host entry to `/etc/hosts`
- Generates a `krb5.conf` for the target realm
- Writes the required environment variables to your shell configuration file (`~/.zshrc` by default)
- Syncs the system clock with the target to avoid Kerberos clock skew errors (`ntpdate`, falling back to `rdate`)
- Supports both `local` and `remote` setup modes
- Provides a `cleanup` command to remove the settings it has added

## Requirements

- Python 3.14 or later
- [pipx](https://pipx.pypa.io/)
- `sudo`
- `ntpdate` or `rdate` (for time sync)

## Installation

We recommend installing krbsetup with pipx or uv, which places the tool in an isolated environment and makes the `krbsetup` command available globally.

```bash
pipx install git+https://github.com/H0td0gd0g/krbsetup
```

To upgrade to the latest version:

```bash
pipx upgrade krbsetup
```

To uninstall:

```bash
pipx uninstall krbsetup
```

## Usage

### Local setup

Please specify the IP address and the fully qualified domain name (FQDN) of the target host.

```bash
krbsetup setup local -i <IP_ADDRESS> -d <FQDN>
```

Example:

```bash
krbsetup setup local -i 10.10.10.10 -d dc01.corp.local
```

In this example, krbsetup derives the following values from the FQDN:

```
└─$ krbsetup setup local -i 10.10.10.10 -d dc01.hotdog.local
[*] start setup local
[+] krb5.conf written: /home/kali/lab01/krbsetup/krb5.conf
[+] shellrc edited: /home/kali/.zshrc
[*] run: sudo tee -a /etc/hosts
[+] hosts edited: /etc/hosts
[*] run: sudo /usr/sbin/ntpdate -b 10.10.10.10
[+] time synced with 10.10.10.10
[*] To apply to the current shell: source /home/kali/.zshrc
```

### Remote setup

```bash
krbsetup setup remote -i <IP_ADDRESS>
```

Only the IP address of a domain controller is needed. The FQDN and realm are read from its LDAP rootDSE (port 389, no credentials required), and the remaining steps are the same as in local setup.

### Cleaning up

To remove the settings added by krbsetup, please run:

```bash
krbsetup cleanup
```

This removes the block in your shell configuration file, the generated `krb5.conf`, and the `/etc/hosts` lines marked with `# krbsetup`. Backups are saved with the `.krbsetup.bak` suffix. The system clock is not restored.

### Debug output

If you would like to see detailed messages, please add the `--debug` option.

```bash
krbsetup setup local --debug -i 10.10.10.100 -d dc01.corp.local
```

## Command Reference

```
krbsetup setup local
  -i, --ip     IP address of the target host (required)
  -d, --fqdn   Fully qualified domain name of the target host (required)
  --debug      Show debug messages

krbsetup setup remote
  -i, --ip     IP address of the target host (required)
  --debug      Show debug messages

krbsetup cleanup
  --debug      Show debug messages
```

You can also run `krbsetup -h` or `krbsetup <command> -h` at any time to display help.

## Configuration

Default paths can be adjusted in `src/krbsetup/config/config.toml`.

| Key        | Default      | Description                                   |
|------------|--------------|-----------------------------------------------|
| `shell_rc` | `~/.zshrc`   | Shell configuration file to write variables to |
| `krb5_dir` | `./krbsetup` | Directory where generated files are placed     |

## Notes

- Please run krbsetup as a normal user. Running it as root is intentionally blocked.
- Editing `/etc/hosts` and syncing the clock require root privileges. krbsetup runs only those commands through `sudo` and prints each one before running it, so generated files stay owned by your user.
- Please use this tool only against systems that you own or are explicitly authorized to test.

## Author

H0td0gd0g
