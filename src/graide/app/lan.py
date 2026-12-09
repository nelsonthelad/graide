"""Find a local Wi-Fi or Ethernet IPv4 address for phone pairing."""

import platform
import re
import subprocess
import sys
from ipaddress import IPv4Address


def network_output(*command: str) -> str:
    try:
        return subprocess.check_output(
            command, text=True, stderr=subprocess.DEVNULL, timeout=2
        )
    except (OSError, subprocess.SubprocessError):
        return ""


def find_lan_address() -> str | None:
    if sys.platform == "darwin":
        output = network_output("/sbin/ifconfig", "-a")
        interfaces = re.split(r"(?m)^(?=\S)", output)
        candidates = [
            address
            for interface in sorted(interfaces)
            if re.match(r"en\d+:", interface) and "\tstatus: active" in interface
            for address in re.findall(r"(?m)^\s+inet (\S+)", interface)
        ]
    elif sys.platform == "linux" and "microsoft" not in platform.release().lower():
        output = network_output(
            "ip", "-o", "-4", "addr", "show", "up", "scope", "global"
        )
        interfaces = re.findall(r"(?m)^\d+:\s+((?:wl|eth|en)\S*)\s+inet (\S+)/", output)
        interfaces.sort(key=lambda entry: not entry[0].startswith("wl"))
        candidates = [address for _, address in interfaces]
    else:
        return None

    for candidate in candidates:
        address = IPv4Address(candidate)
        if not (address.is_loopback or address.is_link_local or address.is_unspecified):
            return candidate
    return None
