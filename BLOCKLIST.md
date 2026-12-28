# Block list for firewalls

[繁體中文](BLOCKLIST-zh_TW.md)

jt-glogarch can offer a text list of addresses to block (Security Incidents → Block list, since v1.56.0, off by default). A firewall reads
the list at its own interval, and a rule you make on the firewall does the blocking. jt-glogarch does not sign in to the firewall and
stores no firewall account.

## What gets on the list

- **A person decides.** An address is put on the list from the Block list tab, from the "Block" button of an incident's AI analysis or of
  the source view, or by approving a proposal.
- **The AI analysis may propose** (a separate switch). Only an incident judged malicious with high confidence, only the external address the
  incident is about, and only as a proposal. An address that appears in the text the model wrote is not used. A proposal that nobody
  answers within 7 days is no longer offered; one that was turned down is not proposed again for 30 days.
- **Every entry ends**, after 1 hour to 90 days. The end is judged each time the list is read.
- **Refused:** private and reserved addresses, this site's own networks (including those jt-ipam names), registered assets, configured
  Graylog and OpenSearch servers, well-known public DNS servers, the firewalls that read the list, the address you are signed in from,
  everything under "Addresses that must not be blocked", and networks wider than /24 (IPv4) or /48 (IPv6). An address that becomes
  protected later is left out the next time the list is read.
- Before you confirm, the dialog shows what is known here about the address: incidents, AI verdicts, threat lists, and accounts that signed
  in successfully from it (an employee outside the office, or a stolen account).

## Setting it up

1. Security Incidents → Block list → Settings: switch it on. Enter the addresses that must not be blocked (branch offices, partners,
   monitoring services, public addresses employees use) and the firewalls that may read the list. Save.
2. "Make the address" shows the address of the list once. Whoever knows it can read the list, unless the allowed firewalls are named. It is
   stored only as a check value; if it is lost, make a new one.
3. On the firewall:

| Firewall | Where | Notes |
|---|---|---|
| FortiGate | Security Fabric > External Connectors > Create New > IP Address | Use the feed as the source of a deny policy placed above the others. [Threat feeds](https://docs.fortinet.com/document/fortigate/7.4.0/administration-guide/891236) |
| Palo Alto (PAN-OS) | Objects > External Dynamic Lists, type IP List | Use the list as the source of a deny rule. [External dynamic lists](https://docs.paloaltonetworks.com/pan-os/11-1/pan-os-admin/policy/use-an-external-dynamic-list-in-policy) |
| OPNsense, pfSense | Firewall > Aliases, type URL Table (IPs) | Use the alias as the source of a block rule on the WAN interface |
| Others | Any device that reads a list over HTTPS | One address or network per line, plain text |

4. Go back to the Block list tab: "Read by" shows which firewall read the list, when, and how many entries it was given.

Test it with an address of your own that you can do without, and check on the firewall that the entry arrives and that it leaves the list
after you take it off.

## What to know before relying on it

- **IPv4 and IPv6 are in one list.** Add `?v=4` or `?v=6` to the address for a firewall that wants them apart.
- **The list is not empty.** It always holds `192.0.2.1` and `2001:db8::1`, documentation addresses nobody uses, because PAN-OS keeps its
  old entries when a list comes back empty.
- **If the firewall cannot reach jt-glogarch, it keeps the list it read last**, so an entry can stay blocked after its end. The same happens
  while the firewall still has the old address after you made a new one. "Last read" on the page shows whether the firewall still comes.
- **Switching the block list off** gives firewalls a list with the two placeholder addresses only. Do this first, and remove the feed from
  the firewall after its next read.
- **Certificate.** jt-glogarch comes with a self-signed certificate. Firewalls that check certificates need one they trust: install your own
  under `web.ssl_certfile` / `web.ssl_keyfile`, or import this one on the firewall. PAN-OS stops enforcing a list whose server certificate
  it cannot verify when a certificate profile is set.
- **Port.** The firewall needs HTTPS access to this host (port 8990 unless changed).
- **Reverse proxy.** Behind one, every reader has the proxy's address, so naming firewalls has no effect there.
- At most 2,000 addresses are on the list at a time.

Who approved, turned down, released or changed what is in the system's operation log (`security_block_*`).

## If the wrong address was blocked

Take it off the list, then have the firewall read the list again (FortiGate: refresh the connector; PAN-OS: "Import Now"; OPNsense, pfSense:
update the alias), and end the existing sessions if the firewall keeps them. Add the address to those that must not be blocked.
