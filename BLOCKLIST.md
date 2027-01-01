# Block list for firewalls

[繁體中文](BLOCKLIST-zh_TW.md)

jt-glogarch can offer a text list of addresses to block (Security Incidents → Block list, since v1.56.0, off by default). A firewall reads
the list at its own interval, and a rule you make on the firewall does the blocking. jt-glogarch does not sign in to the firewall and
stores no firewall account.

## What gets on the list

- **A person decides**, unless automatic blocking is switched on. An address is put on the list from the Block list tab, from the "Block" button of an incident's AI analysis or of
  the source view, or by approving a proposal.
- **The AI analysis may propose** (a separate switch). Only an incident judged malicious with high confidence, only the external address the
  incident is about, and only as a proposal. An address that appears in the text the model wrote is not used. A proposal that nobody
  answers within 7 days is no longer offered; one that was turned down is not proposed again for 30 days.
- **Automatic blocking** (since v1.67.0, a separate switch, off by default) puts an address on the list for a few hours without a person.
  See [below](#blocking-without-a-person).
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

## Blocking without a person

For an attack that is going on while nobody is watching (v1.67.0, off by default). Fixed rules decide, and all of this has to be true:

- The incident comes from a detection that names the attacking address: password guessing, password spraying, logins tried on many hosts,
  an IDS alert that was let through, a web scan, requests for AI services, or several of them from one address.
- The AI analysis judged it malicious with high confidence. Every part of the evidence could be read, the analysis names nothing the records
  do not show, and the records hold no text aimed at the AI.
- The incident is open and was last seen within 6 hours.
- It is one external address. Addresses that many users share (CDN, public DNS) and everything refused above are left out, and so is an
  address that a suppression covers.
- Nobody signed in successfully from it in the records Graylog was asked for, nor signed in to jt-glogarch from it in the last 90 days.
  An employee outside the office or a stolen account is for a person to judge.

The AI cannot choose the address and cannot switch any of these off.

| Setting | Default | |
|---|---|---|
| Block without a person | Off | Off, Observe only, On |
| For how many hours | 4 | 1 to 24 |
| At most per hour | 5 | 1 to 50 addresses |

**Start with "Observe only".** The page then lists what would have been blocked, and nothing is blocked. Switch it on when every address in
that list is one you would have blocked yourself.

- A block ends by itself. When the address attacks again and everything above still holds, it is blocked again without another analysis. After
  5 automatic blocks within 7 days a person is asked instead, as a proposal (when proposals are switched on).
- An address that a person took off the list, or turned down, is not blocked automatically for 30 days.
- A notification is sent for each new automatic block, not for a repeated one. The list marks these entries as "Automatic", and the operation
  log has them as `security_block_auto` (`security_block_observed` while observing).
- To stop it, choose "Off". Blocks already made stay until they end; take them off the list or switch the block list off to end them sooner.
- It needs an AI analysis. With "AI analysis after each run" off, it happens only after an analysis started by hand.
- **The address is only as reliable as the record it comes from.** Behind a proxy or CDN, a web server that takes the client address from
  `X-Forwarded-For` without checking who sent the header lets a visitor write any address there, and syslog over UDP can be sent under any
  name. Someone could use that to get a partner's address blocked. Accept the header only from your own proxies, and put the addresses your
  business depends on under "Addresses that must not be blocked".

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
