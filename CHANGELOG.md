# Changelog

All notable changes to jt-glogarch will be documented in this file.

## [1.71.2] - 2027-01-02

### Fixed
- **A database rebuilt from the archive files had no record counts.** `glogarch db-rebuild` took the number of records from the first lines of each archive, which are written before the records and say 0. Totals, reports and the coverage chart then showed 0 records, and restore drills found no archive to try. The command now counts the records and fills in the uncompressed size. For a database that was rebuilt earlier, run `glogarch db-rebuild` again: rows without a count get one.
- **Rebuilding read each archive into memory as a whole.** A large archive could use up the memory of the host. It is now read in small parts.
- **Archives copied back from another storage stayed marked as missing.** When an integrity check had marked an archive as missing or damaged, `glogarch db-rebuild` skipped it even after the file was back. It is now available again if the file matches the recorded checksum. Archives marked as tampered are not changed.
- **An archive without a checksum file was called damaged after a rebuild.** The checksum is now calculated in that case.
- **The integrity check listed files as having no record although they had one**: archives already marked as damaged, and those of the other servers when only one server was checked.

### Changed
- **Bulk imports start sooner.** Before the first record was sent, every archive was read through once only to know the total. The total now comes from the database.

## [1.71.1] - 2027-01-02

### Fixed
- **A finished archive could be deleted when the next one could not be started.** In OpenSearch-direct mode, each hour becomes one archive. When the disk was full, or the folder for the next hour could not be created, cleaning up after that error removed the archive of the hour before, although it was complete and recorded. It was then reported as missing by the next integrity check. Finished archives are no longer part of that clean-up.
- **A complete archive was thrown away when only its checksum file could not be written.** The checksum is kept in the database as well, so the archive now stays and the system log says that the file is missing.
- **An hour that could not be finished was not reported.** When the last step of writing an archive failed in OpenSearch-direct mode, only the system log said so and the job ended without an error. The job result now names it. The hour counts as not archived, and the next run reads it again, as before.

### Upgrade
- No settings or stored data change. If an integrity check lists archives as missing and OpenSearch still has the index, run an export for those days again: an hour listed as missing counts as not archived.

## [1.71.0] - 2027-01-02

### Added
- **Decoys: names that exist only to be touched.** An intruder, or a program an intruder runs, tries the accounts, paths and files it finds. Nobody else has a reason to use a name that leads nowhere, so a single record that names one is worth an incident. In the security settings, enter up to 20 names of each kind:
  - accounts (also found as `DOMAIN\name` and `name@domain`), addresses on which nothing runs, paths on your web sites, files on a server that records file access, and texts such as a made-up key written into a document.
  - The incident names the decoy, the source address and the reporting host, or the account that opened the file. An address that asked for a decoy path is the subject itself, so it joins the other attacks of that address and may be proposed for the block list.
  - Failed sign-ins with a decoy account from the Internet are rated medium: the name got around, and nobody is inside. Inside the network, and for any successful sign-in, the rating is high.
  - "Check the names" counts how often each name occurs in the records of the last 30 days, and says when the records that would show it do not arrive.
  - "Let the AI propose names" shows the LLM of your site the accounts, paths and files used most in the last day and asks for names in the same style. Names that occur in the records are left out. Nothing is saved and no account is created; you pick what goes into the lists.
  - The quick check includes decoys. Without any names, Graylog is asked nothing.
- **Regular connections to one outside address (off by default).** A program that waits for orders from outside connects to its server every minute or every ten minutes. Each connection looks ordinary; the regularity does not. The new detection reads the times of the connections to addresses that few hosts contact and reports a host whose connections follow a fixed interval.
  - Updates, monitoring and cloud clients connect regularly too, so only networks that are new to the site are reported. The first 7 days only learn.
  - The incident shows the interval, how regular it is and the destinations. It is rated low, medium for a host rated important in the asset list, and high when the destination is on a threat list.
  - It needs firewall records with source and destination address. Not seen: a program that connects less often than about every ten minutes, one that keeps a single connection open, and one whose waiting time is mostly random.
- **The ISO 27001 records say when archiving stopped**: the days of the period after the last archive and before the first one are listed, and the control for logging is then shown as "some records". Integrity checks started by hand or on the command line are in the table too, with a column for altered archives.

### Changed
- The last Graylog server cannot be removed while no local admin password is set. Nobody could have signed in after that, and the setup wizard would have opened to whoever asked for it first.

### Fixed
- **Archives made while an index was being merged could miss records or hold some twice.** Graylog optimises an index shortly after it rotates, and that can be the moment an export reads it. Records that share one millisecond then changed their order between two pages.
  - OpenSearch-direct mode now reads a fixed point in time of the index, which a merge does not change. Servers without this function (OpenSearch before 2.4) are read as before, and a changed order is noticed from repeated records.
  - Until now only a different number of records was noticed, as "incomplete scan" in the job result. Repeated records could make up for missing ones, and then nothing was reported.
  - If an index still comes up short, the hours concerned are found by comparing them with the index and read again in the same run. An hour that stays short is read again by the next run; before, it counted as archived.
  - Graylog API mode reads such a millisecond again too.
- An hour that is read again no longer empties the existing archive first. The old file stays until the new one is complete.
- **Scheduled export: one record with a date in the future stopped the following runs.** A device whose clock or year is wrong can write a record for the next year. When it was archived, scheduled exports through the Graylog API continued after that date and found nothing to export until then. The OpenSearch-direct mode was not affected. Archives dated in the future are now left out when the next start is chosen.
- **Blind spots: a source with a wrong year was not listed.** The check looked two days ahead only; it now looks ten years ahead.
- **Restore drill: a good archive could be reported as failed**, with "A search for a restored record does not find it". The drill searched for a part of a joined word such as `user_name` or `www.example.com`, which OpenSearch keeps as one word. Such a result says nothing about the archive; run the drill again after the upgrade.
- **The dashboard and the archive alerts counted the days up to such a date as missing**, and the estimate of how long the disk lasts was too high. These days are now left out, and the "Days archived" card says how many days lie in the future; pointing at it shows the latest date.
- **A scheduled integrity check that found altered archives ended as "completed".** It is now shown as failed, and its note gives the number. The notification was already sent before.
- **A page that could not read its data looked as if there were none.** When the server answered with an error, the archive, job, schedule, audit and report pages showed an empty list and the dashboard stayed on "Loading". They now say that reading failed, and why. A list that is already on the screen stays when a single refresh fails.
- **Settings that could not be read could be saved as "off".** When the page failed to load the notification, jt-ipam, MISP, web search, CVE or ID number settings, pressing Save stored an empty form. Save now refuses until the settings have been read.
- After a failed scheduled integrity check, the system log said that no notification was sent although one was.

### Upgrade
- The decoy lists are empty after the upgrade and the detection of regular connections is off. Nothing changes until you enter names or turn it on.
- Existing archives are not changed. If the job history shows "incomplete scan" for an index that OpenSearch still has, delete the archives of that index for the days concerned and run an OpenSearch-direct export for them again.
- If archives hold records dated in the future, the next scheduled export continues from the newest archive that is not. What was skipped and is still in Graylog is archived then, so that run can take longer.

## [1.70.0] - 2027-01-02

### Added
- **Reports can include the records for an ISO 27001 audit (off by default).** Tick "Include the records for an ISO 27001 audit" in a report and choose how many days it covers (7 to 366, 90 by default). The report then lists what jt-glogarch already has on record for 12 controls of ISO/IEC 27001:2022 Annex A. Its first page maps each control to a section and states whether there are records, only some, or none.
  - It covers the archived and missing dates, schedules and job results, integrity checks, off-site copies and restore drills, sign-ins and changes, the Graylog operation audit, how security monitoring ran, how incidents and cases were handled, threat intelligence sources, clock synchronisation, and retention and deletion.
  - It shows records and does not state conformity. The last section lists what this system cannot see and what has to be provided separately.
  - A feature that is off is reported as off, and a part that cannot be read is reported as unread instead of being left out.
  - It can share a report with dashboards and the archive summary, or be generated and e-mailed on its own. All figures come from the local database; no query is sent to Graylog or OpenSearch.

### Changed
- Chinese wording in the UI, reports and notifications now uses one term each for archiving and for the operation audit.
- **A session ends 8 hours after the sign-in.** Before, a page left open renewed it without end.
- When all Graylog servers are removed from the settings, the setup wizard asks for a sign-in first and leaves out the password step. Only a new installation opens it without one.
- Changes requested by a page of another site, or of another port or name of the same host, are refused.
- The database and its backups can no longer be read by other accounts of the host: the service removes that right when it starts, and the upgrade scripts close `/var/backups/jt-glogarch`, including the backups already there. The rights of the owner and the group stay.

### Fixed
- **The right to run the setup wizard ends when the emergency password is set.** It was kept in the browser only, so a browser that had opened the wizard could set that password again for as long as its cookie was valid.
- **The offline upgrade makes its backup also after an operating system upgrade**, when the installed version cannot be started. Before, it went on without one.
- A backup of the database that fails half way is removed instead of staying as an unusable file.
- **Reports: page numbers in the table of contents** could point to an earlier page when a table there contained the title of a later section, and two numbers could be printed on one line when one title was part of another ("Audit" and "Graylog audit").
- **Reports: date labels under a chart** overlapped when they contained the year.

### Upgrade
- Everybody signs in to the web page once more after the upgrade. Archiving and schedules are not affected.
- Existing reports do not change; the records are added only after the box is ticked.
- If another program reads the database or its backups directly with its own account, add that account to the group `jt-glogarch`, or copy the files for it.

## [1.69.0] - 2027-01-02

### Added
- **Two-step sign-in for the web page (off by default).** After the password, jt-glogarch asks for a six-digit code from an authenticator app on the phone (TOTP, any such app). jt-glogarch can read logs, AI answers and incidents and can change Graylog, so a stolen password should not be enough to get in. Each account turns it on for itself: click the name at the foot of the sidebar, scan the QR code and enter the code. It works for Graylog accounts, for accounts limited to AI chat and for `localadmin`.
  - Ten recovery codes are shown once. Each signs in once without the phone, also while the account has to wait.
  - A code works once. After five wrong codes the account has to wait, for 1 minute at first and up to an hour.
  - In the settings an administrator sees which accounts use it, can require it for every account, and can turn it off for an account whose phone is lost. On the server, `glogarch two-step --off ACCOUNT` does the same.
  - Turning it on or off, new recovery codes, wrong codes and pauses are in the audit log; wrong codes after a right password are warnings.
  - Turning it on ends the account's other sessions.
  - Nothing is sent anywhere: the codes and the QR code are made on the server itself.

### Changed
- The name at the foot of the sidebar is a link to the own two-step sign-in, also when the sidebar is narrow.
- The audit log has a sign-out only for a session that was signed in.

### Fixed
- **The service did not start when the Operation Audit port was taken.** If another program used UDP 8991, or `op_audit.listen_host` was not an address of the host, start-up ended there: no web page and no scheduled archiving. Now everything else starts, only Operation Audit waits. It tries again every minute, the Operation Audit page and `/api/health` say why nothing is received, and a notification is sent when it is still not possible after five tries.
- Operation Audit can be turned off while it is waiting for its port.

### Upgrade
- Two-step sign-in is off for every account after the upgrade, and nobody has to set anything up until an administrator requires it. Archiving and schedules are not affected. The database gets one new table.

## [1.68.0] - 2027-01-02

### Added
- **Closing the incidents that are over, with a reason each.** "Close what is over" on the Incidents tab lists the open incidents that have a reason to be closed, grouped by that reason, and how many stay and why. Nothing is closed before the button is pressed, and what was closed together can be opened again together.
  - The reasons: the records of the whole attack show no sign of success; a newer incident of the same subject is open, at least as severe, and includes every address, account and host of the older one; a login came from networks the account was already using; an unusual amount of messages is back to normal; a host that was silent sends again.
  - It never includes an incident that needs a look, that the AI found to have succeeded, that a person marked or opened again, or that belongs to an open investigation.
  - Results that are missing for older incidents can be looked up from the same dialog.
- **The same after each analysis (off by default).** With "Close incidents that are over" on in the security settings, incidents that have been quiet for 7 days (3 to 90) are closed without a person. One that a newer incident replaces does not wait for these days. They show as "Closed automatically" with the reason, have their own filter and column in the export, and the daily briefing says how many there were.
- The Security page keeps its tabs in one row: those that do not fit are behind "More". The same holds for Alerting, Graylog Ops, Off-site copies and Content packs.

### Changed
- **"Account logged in from a new source" is low when the network is known.** A phone or a home line changes its address every few days. When every new address lies in a network this account was already using from another address at least a week earlier, the incident is low instead of medium and names the network. A network that is new to the account stays medium.
- An ongoing incident of this kind keeps every new source, not only those of the last analysis.
- The result of an attack says when only part of its time could be read.
- On the Security page the block list now comes after the attackers, and the rule pages are at the end.

### Upgrade
- Nothing is closed by the upgrade: automatic closing is off until switched on. Open incidents, notifications, archiving and schedules stay as they are. The incident table gets one new column for the reason.

## [1.67.0] - 2027-01-01

### Added
- **Quick check between two analyses (off by default).** Every 2 to 30 minutes only the detections of an attack going on now are run over the last minutes: password guessing and spraying, a suspicious login after failures, IDS alerts that were let through, web scans, requests for AI services, and several of these from one address. The full analysis looks back over a longer time at longer intervals, so an attack could be over before it was reported.
  - The limits are the same as in a full analysis, and an attack is one incident whichever of the two saw it first.
  - It is skipped while a full analysis runs, before the first one, and while Graylog is under load. The "Next run" tile shows how many checks ran in 24 hours and what they found.
  - With "AI analysis after each run" on, the incidents it opens are analysed one at a time, with the same maximum per hour as one full run has.
- **Blocking without a person (off by default).** When the block list for firewalls is used, an attacking address can be put on it for 1 to 24 hours without waiting for an approval. Fixed rules decide: the AI analysis has to be certain and complete, the attack has to be recent, and the address must be a single external one that nobody signed in from and that no protection covers. The AI cannot choose the address.
  - "Observe only" lists what would have been blocked and blocks nothing. It is meant as the first step.
  - There is a limit per hour. An address a person takes off the list is left alone for 30 days, and after 5 automatic blocks within 7 days a person is asked.
  - See "Blocking without a person" in BLOCKLIST.md.

### Fixed
- The Attackers tab no longer lists "_", the web server's name for its default site, as a target.

### Upgrade
- Both are off until switched on; archiving, schedules, the block list and existing settings stay as they are. The database gets one new table for the quick checks.

## [1.66.0] - 2026-12-31

### Added
- **What came of an attack.** Every web scan, password guessing and IDS incident now says how far the attacker got, read from the site's own records: refused, no sign of success, needs a look, or cannot be told. It names what the result rests on, for example "the website refused the requests (4xx)" or "a login from this address succeeded", and lists the paths that got an answer, the accounts that signed in and the inside hosts that connected to the attacker. "No sign" is what the records show, not proof.
  - An incident that nothing had come of and then gets an answer or a login is notified again.
  - The AI analysis reads this result first and says on its own whether the attack succeeded.
- **Attackers tab.** Open incidents grouped by external address: what the attacker tried, against what, and how far it got, with those that need a look first. Results of older incidents can be looked up on request, and the incidents without a sign of success can be closed together after a confirmation. An incident stays open when its records or the AI say the attack succeeded.
- **Three detections against AI-driven attacks.**
  - One address attacks in several ways (on): a web scan, IDS alerts, password guessing or a suspicious login from the same external address within 24 hours become one incident. It needs no extra search.
  - Search for exposed AI services (off): requests for the paths of Ollama, OpenAI-compatible and MCP servers.
  - Log text written as an order to an AI (off): phrases such as "ignore previous instructions" in the records.
- **Protection of the AI against text in the logs.** Records that contain such phrases are marked for the model in AI chat and incident analysis, and a verdict of "benign" is changed to "unclear" when the records of the incident carry them. The wording can be changed by an attacker, so this is a warning sign and not a filter.

### Changed
- Cloudflare addresses cannot be put on the block list any more, because one address stands for many visitors. An entry made earlier is held back and shown as such.

### Fixed
- Stopping the service while a background job was reading the database could end the process with a segmentation fault instead of a normal stop. Stored data was not affected.

### Upgrade
- Archiving, schedules and settings stay as they are, and there is no database change. A security analysis asks Graylog a few more counts when it finds web scans, password guessing or IDS alerts.
- "One address attacks in several ways" is on after the upgrade; it can be switched off in the security settings.

## [1.65.0] - 2026-12-30

### Added
- **Off-site copies of the archives (off by default).** New page "Off-site Copies". Every archive is also copied to a NAS folder mounted on this host or to S3-compatible storage, so that losing the host does not lose the archives. A copy counts only after its SHA-256 matches on the other side.
  - New archives are looked for every 1 to 24 hours, with an optional speed limit. An interrupted run goes on where it stopped.
  - A network drive that is not mounted looks like an empty folder. A marker file on the storage tells the two apart, and without it nothing is written.
  - An archive that no longer matches its own SHA-256 is reported and not copied. jt-glogarch does not delete or replace copies. A notification is sent when copying keeps failing.
- **Restore drill (off by default).** On a schedule, one archive is restored into a temporary OpenSearch index and compared: file SHA-256, number of records, search by time, and 20 sampled records. The index belongs to no Graylog index set and is deleted afterwards. The history downloads as CSV. A drill can read the off-site copy instead of the original, and use another OpenSearch than the production one. It does not test the import into Graylog itself.
- **Personal data masking (off by default).** Taiwanese national ID and resident certificate numbers can be masked in notifications and in the records given to AI (AI chat, incident analysis, threat hunting, summaries, `/mcp`), for example `A1xxxxxx89`. URLs in web server and WAF records often carry them. Records in Graylog and the archives are not changed. PDF reports are not masked.

### Upgrade
- All three are off until switched on; archiving, schedules and existing settings stay as they are. The database gets two new tables, for the copies and the drill history.
- A NAS folder needs a line in the systemd unit, because the service may only write to its own folders. See `offsite` in CONFIG.md.

## [1.64.0] - 2026-12-30

### Added
- **An IDS alert that names the site's own public address now says which inside host may be behind it.** A sensor outside the address translation records only the public address. For such an alert the analysis reads, for the same period, which inside hosts contacted the same target (firewall records), which programs did (Sysmon through NXLog, Winlogbeat or Wazuh, or `process_name`), and the name the firewall has for the target. The result is shown in the incident list and the notification, and the AI analysis uses it. Only the file name of a program is shown, not its folder.
  - The alert's own port is tried first. When no record has it, records of the same target on other ports are shown and labelled as such. A firewall usually logs the start of a connection, so a long-running one may not appear.
  - These records share the target and the period. They do not prove that it was the same connection.

### Upgrade
- No setting changes. The lookup runs only when "Own public addresses" is set in the security settings, for up to five incidents of level medium or high per analysis, and adds up to 14 searches for each. Fields that Graylog does not have are not searched.

## [1.63.1] - 2026-12-30

### Fixed
- **A login that leaves both a failure and a success is no longer described as an old password.** A Linux host that belongs to a domain checks the account locally first and logs a failure, then accepts it from the domain. When the failures and successes of an account are equal in number and start and end together, the incident now says so. From an address inside the network its level is low. An address outside stays high.
- **Incidents opened before 1.63.0 kept the level "high" and were sent again every day**, although the text already said that no password was guessed. Their level is now corrected once, on the next run that finds no guess. The incident stays open and listed. A level that was judged by account and order is still never lowered, and an incident that turns into a guessed password is raised and sent again.

### Upgrade
- No setting changes. Open incidents of "Login failed, then succeeded, from the same address" may move to low or medium at the first analysis after the upgrade.

## [1.63.0] - 2026-12-29

### Changed
- **Failed logins followed by a success are now judged by account and order.** The detection only counted failures and successes of one address, so a person at work and a service with an old password on the same machine looked like a guessed password, always at level high. It now reads when each account first and last failed and succeeded. For an address inside the network: an account that first got in after five or more failures stays high; one that had logged in from there in the 3 days before is medium; an address where several accounts failed first is medium; when the accounts that failed are not the ones that logged in, it is medium; when the failing account had already logged in before its failures added up to five, it is low, or medium when it has more failures than successes. An address outside the network stays high. If every success came before the first failure, nothing is recorded.
- The detection is now called "Login failed, then succeeded, from the same address".
- **Login notifications say what they mean**: the count reads "12 failed logins", the accounts that failed and those that succeeded are listed, and a sentence explains the likely cause and what to check. The incident list, the correlation page and the AI analysis use the same facts. An address inside the network is labelled "Source", marked internal, instead of "Attacker".
- Incidents of the kinds "low" and "medium" are recorded but not sent at the default notification level (high). To receive them, lower the level in the security settings.

### Fixed
- Host, user and device names were read for only the 12 highest findings of a run, so a new incident could be sent without names. New incidents now come first, up to 20 are read, and names found earlier are kept when a later run has none.

### Upgrade
- Existing incidents, their status and their level stay as they are. No setting changes.

## [1.62.1] - 2026-12-29

### Fixed
- **Web scanner (through the WAF): the ATT&CK technique is now T1595.003 Wordlist Scanning** instead of T1595.002 Vulnerability Scanning. The detection counts how many different paths one client asked for, which is what T1595.003 describes; T1595.002 is about checking software and versions for a known weakness. The technique is worked out when an incident is shown, so earlier incidents show the corrected one too. Which incidents are recorded, their severity and the thresholds do not change.
- The AI analysis is told the difference, and names T1595.002 only when the requests or the WAF rule names show probing for a known weakness.

## [1.62.0] - 2026-12-29

### Added
- **Graylog Ops → Refused messages and Field check: pin several fields at once.** Tick the fields and confirm once per index set. The question lists every field with the type it will get. As before, a change applies at the next index rotation.
- **Pin as decimal number.** A field that arrives both as whole numbers and as decimals is offered this type instead of string, so number comparisons keep working.
- **The reason of other write failures.** The table shows what OpenSearch answered, up to three different reasons per row. Two of them now have a name of their own:
  - A field that got two types at the same moment. This happens right after an index rotation, when messages with a whole number and with a decimal create the same field together. It can be pinned from the same table.
  - A single value longer than 32,766 bytes.
  - Failures counted before the update keep no reason; the table says so.
- **Sender of a refused message**: when only two or three sources send a field at all, they are listed, with that explanation. Before, the page said the sender could not be told.

### Fixed
- Graylog Ops → Performance: when a measurement was already running as the page opened, "Measure now" stayed disabled until the next interval. It is available again shortly after the measurement ends.

## [1.61.0] - 2026-12-29

### Added
- **MISP as a threat-intelligence source** (System Settings → MISP, off by default). The addresses, networks, domains and file hashes of the published events are read once a day and used like the public lists: listed sources are marked and score higher, and the look back in the archives checks them too. The mark names the MISP event.
  - It needs a read-only API key; a key that can change data is refused. A MISP whose certificate this host does not trust can be accepted by its SHA-256 fingerprint.
  - By default it takes indicators of the last 90 days that MISP marks for detection. Events can be left out by a text in their title.
  - Nothing about this site is sent to MISP, and MISP event titles are not sent to an LLM outside the private network. If a download fails or shrinks sharply, the previous list stays.
- **Field mapping: requests the WAF calls ordinary**. Some WAF products log every request, ordinary ones included. The new query names those records; the default recognises the value `Normal` of Imperva.

### Changed
- **Web scan through the WAF counts what is worth judging.** One page of a modern web application loads dozens of scripts, styles and images, so a few visits to a site whose WAF logs every request looked like a scan.
  - Static files (scripts, styles, images, fonts, icons) no longer count, unless the WAF refused the request or the address carries parameters.
  - Requests the WAF itself calls ordinary no longer count towards the severity. A source with many ordinary requests and little else is recorded as low, which is not notified at the default threshold.
  - Requests the WAF refused count as before. The thresholds are unchanged. The incident and the notification say how many of the requests were ordinary.
- The AI analysis is told which requests were ordinary and that a page of a web application asks for many paths.

### Fixed
- On the settings pages, button labels no longer break into two lines beside a long message or on a phone.

## [1.60.0] - 2026-12-29

### Added
- **Rule upkeep** (Security Incidents → Rule upkeep). Every detection, Sigma rule and correlation rule with its incidents of the last 30 days, how many of them people called harmless, the last match and the time its query takes. Rules that deserve a look come first, with the reason: the query fails, most answers were harmless, 100 incidents or more, a slow query, observed for 14 days and ready for a decision, or no match so far. The numbers open the incidents, the names open the rule. It reads jt-glogarch's own records only.
- **Query time**: the coverage panel has a column for it, and the Sigma and correlation lists show it below the last result. It is measured from the first analysis after the update.
- **Threat hunt: three more looks**. DNS names that are asked for often and were not asked for in the 7 days before, accounts that changed settings or accounts for the first time in 7 days, and accounts that signed in to send mail for the first time in 7 days. DNS names use the field mapping.

### Changed
- A threat hunt makes up to 9 more searches than before.

## [1.59.0] - 2026-12-29

### Added
- **jt-ipam beside the asset list** (jt-ipam settings → Assets, off by default). The device and Wazuh agent lists are read once a day:
  - The asset list shows the device type and whether the Wazuh agent is active. *From jt-ipam* lists the devices the asset list does not name, with a criticality suggested from the device type; only what is ticked is added.
  - *Blind spots* names devices in use that send no logs, and important assets without a working Wazuh agent.
  - The page of one source or subject shows its device and agent.
- **Detection: Wazuh raised a high importance alert** (off by default). Wazuh alerts of level 12 or higher, per host; three different rules on one host are rated high. The query and the host field can be changed in the field mapping.
- **Known vulnerabilities from Wazuh** (Security settings, off by default). Follows Wazuh's vulnerability alerts in Graylog, found and solved, and keeps the open critical and high ones per host. The page of a host lists them.
- **Risk ranking**: a host with open critical vulnerabilities counts 1.3 times (high ones 1.15 times), and a host that jt-ipam marks as reachable from the internet counts 1.3 times. The ranking names both as reasons.

### Changed
- Where jt-ipam records are already added to incidents, hosts it marks as reachable from the internet rank higher after this update.
- *Blind spots* makes 12 searches instead of 11.

## [1.58.0] - 2026-12-29

### Added
- **Five more detections of unusual behaviour** (Security settings, all off by default):
  - *Service account logged in interactively*: a login at the console or over remote desktop with an account listed as a service account. The new field "Service accounts" takes one name per line, and `*` stands for any text.
  - *Account used administrator rights for the first time*: sudo, an administrator login on a firewall, Windows special privileges, or a member added to a Windows security group, by an account that did none of these in the last 90 days. The site is learned for 14 days first.
  - *Account opened far more files than usual*, *Far more DNS queries than usual*, *Far more data sent out than usual*: the number of different files, the number of queries, or the MB sent to external addresses is far above the usual amount at this time of day. Traffic between internal addresses is not counted.
- **Field mapping for the new detections**: use of administrator rights, file access, DNS queries, interactive logins and the number of bytes sent. The Windows, FortiGate and Sophos presets fill in the ones that differ.
- When a detection cannot work, the coverage panel says why: no service account is listed, the connection records have no number of bytes, or that field is stored as text and cannot be added up.
- ATT&CK: the tactics Collection and Exfiltration, and the techniques of the new detections.

### Changed
- Blind spots also looks for records of administrator rights, file access and DNS queries. A check makes 11 searches instead of 8.

## [1.57.1] - 2026-12-28

### Changed
- **Own public addresses: up to 10,000 entries** (Security settings; until now 100), for organizations with the addresses of many branch offices. The field takes one entry per line: a column copied from a spreadsheet or a comma-separated list can be pasted, and the number of entries is shown below it. Adjacent addresses are merged into networks when saved; no address is added by it.
- **Every comparison uses the whole list** (incidents, block list, web search, threat hunting), and its cost no longer grows with the number of entries. AI chat is told the first 50 entries, and each lookup result says which of its addresses are the site's own.
- Saving any setting is faster when the configuration file is long.

## [1.57.0] - 2026-12-28

### Added
- **Suppressions can be added before an incident exists** (Security Incidents → Suppressions (allowlist) → Add a suppression). Choose the detection, including the site's own Sigma and correlation rules or every detection, then enter the address, network or account, the reason and the expiry. Until now an entry could only be made from an incident, so a new scanner or monitoring host had to raise one first.
- The list is now called "Suppressions (allowlist)", so it is found under both names.

### Fixed
- **Errors when saving a suppression** are shown in the dialog. They were written on the page behind it.

## [1.56.1] - 2026-12-27

### Fixed
- **Security analysis after a restart:** the next run is now counted from the last one. Each restart, and each save of the security settings, started the interval again, so a site with a long interval that restarted often had long times without an analysis. A run that is overdue starts one minute after the service.
- **Hover labels of tabs and buttons** follow a change of language; they kept the language the page was opened in.

## [1.56.0] - 2026-12-27

### Added
- **Block list for firewalls** (Security Incidents → Block list, off by default). jt-glogarch offers a text list of addresses at a secret URL. A firewall reads it at its own interval, and a rule on the firewall does the blocking. jt-glogarch does not sign in to the firewall and stores no account for it. Setup for FortiGate, PAN-OS, OPNsense and pfSense: [BLOCKLIST.md](BLOCKLIST.md).
- **A person decides.** An address gets on the list from the page, from an incident's AI analysis or from the view of one source. With its own switch, the AI analysis can propose the outside address of an incident it calls malicious with high confidence; nothing is blocked until a person approves. Before approving, the dialog lists the incidents, AI verdicts, threat intelligence and accounts that signed in from that address.
- **Every entry ends**, after 1 hour to 90 days. Private and reserved addresses, the site's own networks and servers, registered assets, common public DNS servers, the firewalls that read the list and the addresses you protect are refused, and are checked again each time the list is read.
- The page shows which firewall read the list, when, and how many entries it got. Approving, refusing, removing and changing an entry are kept in the system's action log.

### Fixed
- **Drop-down lists inside dialogs** are no longer cut off at the edge of the dialog.
- **Security Incidents in English and Japanese:** the tabs and the filter row stay on one line at a window width of 1,440 px.

## [1.55.1] - 2026-12-27

### Fixed
- **AI verdicts: the table per model no longer reaches past its card.** Model names have no spaces, so a long one pushed the last columns out of the page. The name now wraps.
- **Security Incidents in windows narrower than about 1,300 px:** the tab row wraps, and wide tables (incidents, risk ranking) scroll inside their card instead of widening the page.
- **Summary report: the right edge of a wide dashboard is no longer cut off.** When a dashboard needed more width than it was captured at, the last column of a table and the ends of a bar chart were missing. It is now captured at the width it needs.

## [1.55.0] - 2026-12-27

### Added
- **AI threat hunt** (Security Incidents → AI verdicts), on request or every day (off by default): looks through the last 24 hours for what no detection reports. Fixed searches find accounts, login sources, programs, event actions and IDS signatures that the 7 days before did not have, and addresses that failed on several accounts. The LLM server then looks closer at them in at most 3 rounds and names up to 5 things a person should check, each with its reason, the next step and a link to the logs in Graylog.
- What the evidence does not contain (a subject, an address, a citation) is marked on the page. Every finding can be answered with "Worth following up" or "Harmless" and a reason; the next hunts read these answers.
- A hunt opens no incident, sends no notification of its own and changes nothing. The daily briefing names what it suggests to check. The model does not write search queries; it chooses from a fixed list.

## [1.54.0] - 2026-12-27

### Added
- **Correlation rules from a description** (Security Incidents → Correlation rules → Describe a rule). Say in your own words what the rule should find; the LLM server writes a draft with the fields and queries of the site, and can first look up the most frequent values of a field in the last 24 hours. Every field has to exist in Graylog and every query has to be accepted by it; what is wrong goes back to the model, and what stays wrong is shown. The draft opens in the editor in observe mode with the decisions the model made itself, and is tested over the last 24 hours. Nothing is saved or enabled before a person does it. A description that a rule cannot express, such as a time of day, gets the reason instead of a rule.
- The draft needs an LLM server and one of the AI functions switched on. Its tokens count towards the same limits as the other AI functions, and it can be stopped.

## [1.53.1] - 2026-12-27

### Fixed
- **The risk ranking no longer lists IDS signatures.** Incidents of the detection "IDS alert not blocked" are grouped by signature, and a signature is not an address, account or host that can be handled. On a site with an IDS they took the first places of the ranking, of the daily briefing and of the digest. The ranking now says how many such incidents are open and opens them in the incident list. The incidents themselves, their notifications and their AI analysis are unchanged.
- **Daily briefing: a recurring incident takes one line.** Under "Waiting for a decision" the same detection on the same subject is listed once with the number of incidents, so it no longer pushes other subjects out of the list. The total still counts every incident.

## [1.53.0] - 2026-12-27

### Added
- **Look back in the archives** (Security Incidents → Look back): finds out whether IP addresses, networks, domains, accounts or file hashes appear in the archived logs, also in logs that Graylog no longer holds. The result gives the number of messages, how many were allowed or blocked, the first and last time, the sources, the accounts and sample messages. It also says which archives were not searched. Graylog is not queried.
- **Check the archives against the threat lists**, on request or after every update of the lists (off by default). An internal host that contacted a listed address becomes an incident, once per new contact. Until now the lists were only compared with new logs, so an address that was listed later went unnoticed.
- **Archive index** (off by default): each archive is read once in the background, with low priority, and pauses while an export runs. The index is a separate file beside the database and can be deleted at any time. The archives and their format do not change.
- The daily security briefing says when the archives held contacts with listed addresses.

## [1.52.0] - 2026-12-27

### Added
- **Five detections that compare with what is usual** (Settings of the Security Incidents page, all off by default): an account logs in at a time it normally does not, an account logs in after 30 days without a login, an account logs in to a server it had not used, two logins of an account from places too far apart for the time between them, and a server rated critical or high that connects to an external network it had not used. Each learns first and says in the incident what was usual and what was different. They use counts and history only, no language model.
- **Blind spots** (Security Incidents → Blind spots): what the detections cannot see. The check lists log sources whose events are not parsed, sources whose detections are switched off, assets that send no logs, enabled Sigma and correlation rules that failed or had no match for 30 days, and sources whose clock is ahead. It reads the last 24 hours with eight small aggregations when a person starts it, and does not run by itself. A source with nothing to detect is shown as such and not as a fault.

## [1.51.0] - 2026-12-27

### Added
- **The AI looks further before its verdict** (Settings of the Security Incidents page, off by default). After the first evidence the model picks up to three checks per round from a fixed list: logins of an account or from a source, connections, activity before and after, earlier incidents, threat intelligence, assets. It can only use names and addresses that are already in the evidence. There are limits of rounds, searches, tokens and time, the progress is shown, and an analysis can be stopped. Every step is listed with its reason, its result and a link to Graylog.
- A harmless verdict now says of which kind: false alarm, expected activity, or a duplicate.
- **Right or wrong**: people can say whether an AI verdict was right, and what it should have been. The new **AI verdicts** tab shows how many were checked and were right, by verdict and by model, with time and tokens.
- The incident list can be filtered by AI verdict, and the export has the verdict and the feedback.
- **Notes about this site** (AI verdicts tab): what a machine is for, which scans are your own, when maintenance happens. The AI reads the notes that concern an analysis or a chat question. A note is background and not proof, and hides nothing. A note the AI proposes is not used until a person approves it, and gets an end date.

## [1.50.0] - 2026-12-27

### Added
- **A view of one source or subject** (Security Incidents → Assets & Risk, the overview, and a button on each incident). It shows the risk score now and over the last 30 days, the incidents the score is made of, where an account logged in from or which accounts logged in from an address, and a timeline of everything recorded about it: incidents, status changes, AI analyses, investigations, appearances in other incidents and findings of rules in observe mode.
- The risk ranking shows the trend and the change over 7 days.
- **Daily security briefing** (Settings of the Security Incidents page, off by default): the last 24 hours against the seven days before, what waits for a decision, the three sources or subjects with the highest risk and why, and hosts that stopped sending logs. It is built from jt-glogarch's own data and asks nothing of Graylog or the language model.

### Changed
- **The risk score now falls with time.** What an incident adds halves every 7 days after it was last seen, and a closed incident counts 0.3. Before, an incident of last week weighed as much as one of today. The ranking, the overview and the AI answers cover the last 30 days by default instead of 7. A source or subject is ranked as long as it has an incident that is not closed.

## [1.49.0] - 2026-12-27

### Added
- **Correlation rules** (Security Incidents → Correlation). A rule connects several kinds of events about the same account, address or host within one time window and opens one incident with every step in it: how many events, from when to when. Steps can be in order or in any order, and a step can need a number of events, a number of different values of a field, or no event at all. Rules are written in a form or as YAML, can be exported and imported, and come with examples.
- Earlier versions of a correlation rule are kept. Two versions can be compared, and an earlier one can be restored.
- **Observe mode.** What a rule in it finds is listed beside the rule. It opens no incident, sends no notification and is not given to the AI. New correlation rules start in it, and Sigma rules have it too.
- **Backtest.** A correlation or Sigma rule can be run over the last 7, 30 or 90 days to see how many incidents it would have opened, on which days and for whom. It runs one day at a time, waits while Graylog is under load, can be cancelled, and has a limit of queries and of time; the result says when it stopped early.
- After a gap in the analysis, correlation rules read the time since their last run again, up to 24 hours.

### Fixed
- On a phone, the icon buttons of a table row on the Security Incidents page overlapped, so a tap could reach the button beside it.

## [1.48.1] - 2026-12-24

### Fixed
- **Graylog Ops: the packet-capture agent used more and more memory on a busy Graylog host**, until its own limit (400 MB) ended the service. systemd started it again after 10 seconds, but the packets held in memory were gone, so the text of messages refused in that time could not be found. Graylog itself and archiving were not affected. The agent now reads every packet into one fixed buffer and counts what a packet really takes in memory.
- A search in the captured packets no longer copies whole TCP connections, which could also reach the limit.
- Fragments of UDP services that are not captured are kept for 30 seconds and up to 8 MB. Before, only their number was limited.

**After the update, install the agent again** on each Graylog host with the command from the Graylog Ops page. The page marks agents of an older version.

## [1.48.0] - 2026-12-23

### Added
- **Field mapping: ready values for common log formats.** *Fill in for a log format* fills the boxes for Windows (Winlogbeat, NXLog), Fortinet FortiGate, Sophos Firewall, Suricata and ModSecurity 2/3. Nothing is stored until the mapping is saved; *Find fields* shows whether the values fit your logs, because another extractor may give the fields other names.
- The IDS detection reads severities written as text (critical, high, medium), not only numbers. Such a field made the detection fail before.

### Changed
- **Sigma rules whose expression is too large for OpenSearch are converted instead of refused.** Gaps of a limited length inside the expression are searched without the limit, so the query finds everything the rule finds and possibly more. The rule list, the preview and the rule library say so. Under a NOT such an expression is still refused, because there it would hide events.

### Fixed
- IDS alerts without a severity value stopped the whole security analysis, so the other detections gave no result either. They are now counted, and the analysis continues.
- An address or account that a device writes as `-` is no longer reported as an address or account.

## [1.47.0] - 2026-12-23

### Security
- **Failed sign-ins are limited.** Five failures for one name from one address within 15 minutes pause that name from that address for 1 minute, then 2, then 5 at most; thirty failures from one address pause the address. The pause ends by itself, attempts during it do not extend it, and other addresses are not affected. The Graylog sign-in on the Alerting page is limited the same way.
- **The `localadmin` password is stored as a salted scrypt hash** instead of plain SHA-256. An existing password keeps working and is stored in the new form at the next successful sign-in. Versions before 1.47.0 cannot read the new form: after going back to one, set the `localadmin` password again.
- **The audit log no longer keeps the typed name of a failed sign-in unless it is a known account**, because a password is sometimes typed into the name field. Entries written by earlier versions are not changed.
- The system log cannot be given extra lines by text from outside: line breaks and control characters are written as escapes. Tracebacks no longer list the values of local variables.

### Added
- The system log now records sign-ins and failed sign-ins, changed settings, who deleted an archive, report downloads, refused MCP tokens, and the version at start. It contains no credentials.
- After each scheduled export, a time range that newly has no archive is written to the system log as a warning.
- Downloading a report is recorded in the audit log.

### Changed
- The system log contains no colour codes, so `journalctl` output and exported logs are plain text.

## [1.46.3] - 2026-12-23

### Fixed
- **Security incidents: Acknowledge, Close and Reopen had no effect since 1.38.4.** Two functions of the page had the same name, so the buttons called the wrong one and no request was sent.
- Report form: "Search wait", "Time range" and "Max widgets" are level again; the explanation is now under the whole row.
- Performance analysis: a stage of the flow no longer turns purple with dark text under the pointer. In the dark theme, primary and green buttons are easier to read under the pointer.
- Alerting and Graylog Ops: the tab row no longer shows a vertical scrollbar.
- Graylog Ops: the table of refused messages stays inside its card, and the explanations use the full width.
- Graylog Ops settings: each switch is on one row with its numbers, and both blocks share the same columns.
- Archives: the server, stream and date filters have the same height.
- Buttons that delete something, and links in the accent colour, are easier to read in both themes.
- Security incidents: the Acknowledge button is no longer cut off in English and Japanese, and the times take two lines so the columns fit.
- Task Log: job types are shown in the language of the page. Task Log and Scheduled Jobs fit a 1440-pixel screen.
- Operation Audit: the filter boxes look like the filters on the other pages.
- Drop-down lists keep a long choice on one line.
- Sigma rules: a query in the list ends at a whole line; the full query is shown when the pointer rests on it.
- On a phone: the Sigma page is no longer wider than the screen, toolbars wrap, the selected tab is scrolled into view, choosing an AI conversation shows it, and the dashboard cards no longer draw their chart over the text.
- Content packs: the install preview shows the error when the check gets no answer, instead of loading without end; on a phone the close button stays on the title's line.

### Changed
- Alerting, Health: the cards have an icon, the number is next to the title, only what needs attention is red or orange, and the buttons sit at the bottom of the card.
- Performance analysis: names of extractors and lookup tables are shown without quotation marks.
- Investigations, assets and long lists show how many entries there are.
- Japanese: several labels were reworded.

## [1.46.2] - 2026-12-23

### Fixed
- Performance analysis: "One node receives most of the messages" showed the number of cluster nodes as a number of lost messages. No messages were lost; it is now shown as the number of nodes.

## [1.46.1] - 2026-12-23

### Fixed
- **Performance analysis: the times of single extractors and lookup tables were missing on sites with many extractors.** All of them were read in one request, but Graylog gives each node about one second to answer a cluster-wide request and leaves a slower node out of the answer. They are now read in parts, and a node that is missing is asked again with half as many. The main figures are read the same way, so a busy node is less likely to be missing.
- Performance analysis: a lookup table that is slow per call but rarely called is no longer named as the reason for slow processing.
- Performance analysis PDF: number columns are aligned right.
- PDF reports: a value in a line chart with no value before or after it is drawn as a point; it was not visible before.

### Changed
- Performance analysis: single extractors and lookup tables have their own table with the time per call, the calls per second and the time they take per second, the largest first. The PDF and the material for the language model contain them too.

## [1.46.0] - 2026-12-23

### Added
- **Graylog Ops: Performance.** A new tab that shows which stage slows Graylog down, on what evidence, and what to do about it.
  - The way of a message is drawn as one flow with live figures: Input, Input Buffer, Disk Journal, Process Buffer, Output Buffer, OpenSearch. The bottleneck is marked. When several stages are full, the last full one is the slow one; those before it only wait for it. Click a stage for its details.
  - Each finding lists the figures it rests on and a recommendation. A full Process Buffer, for example, is told apart as too little CPU, too few processor threads, or one slow step such as a pipeline, an extractor or a DNS lookup.
  - CPU, memory, swap, disk, JVM heap and CPU time taken by the virtualization host are read from each Graylog node's own API address, and the OpenSearch nodes from the cluster. A node that cannot be reached is shown as "Not read".
  - Trend charts for 1 hour up to 7 days, a PDF report, and an explanation written by the language model in AI Chat (when one is set up).
  - **A notification when a bottleneck lasts** (10 minutes by default), and again when it is over.
  - It only reads. No Graylog or OpenSearch setting is changed.
- Performance is measured once a minute from this version on, and measurements are kept for 7 days. The interval, the time kept and the notification can be changed or switched off under Graylog Ops > Settings.

### Changed
- An error from the language model server is shown in the language of the page.

## [1.45.1] - 2026-12-22

### Changed
- **Graylog Ops now has five tabs, one task each.** Everything used to be on one page, with what needs attention, long explanations and settings mixed together.
  - **Overview** lists what needs attention now (messages not written, an index set close to its field limit, type conflicts that cause refusals, an agent that is not connected, ...), each with a button to the place that handles it. When there is nothing, it says so.
  - **Missing messages**, **Refused messages** and **Fields** have a tab each; the last two show how many items are waiting.
  - **Settings** holds the scheduled check, the capture agents and their options.
  - Longer explanations are folded into "Details". The list of refused messages starts with the newest 5.
  - The link in a notification opens the refused messages.
- When no stored message has the field, "Cannot tell" now gives that reason instead of "0 senders".

### Fixed
- **Graylog Ops, "Fields per index set": the limit shown was the wrong one.** The page called 2,048 the field limit of an index set. That number (`indices.query.bool.max_clause_count`) only decides whether a search without a field name is accepted. How many fields an index may hold is `index.mapping.total_fields.limit`, set per index.
  - The index limit is now read from OpenSearch for each index set and shown with its own state. The search without a field name has a column of its own.
  - Without an OpenSearch connection for the server the index limit is shown as "Not read", never as an assumed number.
- **Graylog Ops: the "Input" list and the input list of sending refused messages again did not open when clicked.** The click reached the page a second time through the label and closed the list at once.
- **Graylog Ops: a field that is already pinned as string was still offered "Pin as string".** It now shows "Pinned as string", which applies from the next index on.
- **Number columns are right-aligned** in Graylog Ops, Cases and the identity tables, header included.
- Bullets of a list stay inside their card, and the buttons beside a row of fields have the same height as the fields.
- Capture: an open list or the opened "What the agent cannot see" part is no longer closed by the page refreshing itself.

## [1.45.0] - 2026-12-22

### Added
- **AI chat: long chats can be compressed automatically (AI settings, off by default).** When the earlier part of a chat no longer fits what the model can take, only its questions used to be sent along and the model knew nothing of the answers. With the setting on, the model first writes a summary of that part and answers with it.
  - The messages stay as they are. A line in the chat shows where the compressed part ends, and opens to show the summary.
  - A line of the summary whose number or address is not in the chat is left out. Data from jt-ipam is not passed on to an LLM server that may not receive it.
  - The summary costs extra tokens (counted in the usage and the limits) and makes that one answer slower. If it fails, the question is answered as before.
- **AI chat: "More actions" under an answer.**
  - **Export a block list**: the outside addresses and domains an answer names, saved as a file: a FortiGate CLI script, a pfSense / OPNsense alias list, plain text or CSV. Your own networks and internal addresses are left out. Entries found in a threat intelligence list are ticked beforehand; shared services and entries marked as harmless are labelled. Only a file is made: nothing is sent to a firewall, and it holds no policy rule.
  - **Save as a Graylog search**: created with the signed-in person's own Graylog account, so colleagues can open it without jt-glogarch.
  - **Send to colleagues**: the conclusion as text through the notification channels that are turned on, with a preview and an optional note.
  - **Compare with an earlier period**: the same search for the same hours of the day before, the week before or four weeks before, with what rose, fell, is new or is gone. If Graylog no longer holds any message of the earlier period, the page says that no comparison is possible.
- **AI chat: shift handover.** Pick your own conversations of the last 8, 12, 24 or 72 hours; the model writes one handover from them (what was asked, conclusions, still open). It is saved as a new conversation you can ask about, send or export. A line with a number or address the conversations do not hold is left out.
- **A warning when someone else changed the same settings meanwhile.** A settings form is saved as a whole, so the second of two administrators used to put the first one's values back without noticing. A save from a form that is no longer current is now held back; the page says who saved in between and when, and asks whether to replace it. This covers AI, security, detection rule and threat list settings, Graylog Ops, notifications, Graylog servers, OpenSearch, import defaults, jt-ipam, web search and vulnerability lookup. Replacing is recorded in the operation log of jt-glogarch.
  - Schedules and single switches are not covered.
- **Sigma: more of the rule language.** `base64`, `base64offset`, `wide` / `utf16le` / `utf16be`, `windash`, `cidr` (IPv4 and IPv6, on ip and on text fields), `re|i`, `re|s` and keywords with `|all` are converted, and `|re` takes the common PCRE syntax (`\d`, `\w`, `\s`, lazy quantifiers, `(?i)`, anchors in one branch). Of the 1,376 rules in the SigmaHQ core package of December 2026, 1,357 convert; it was 1,268.
  - A rule that still cannot be converted faithfully is refused with its reason, now also in Traditional Chinese and Japanese.

### Fixed
- **Counts failed for periods that hold messages restored by Bulk import.** Such messages carry no input, and Graylog refuses a figure grouped by input as soon as one of them is in the period (HTTP 400, "hexString has 24 characters"). It affected exact counts and breakdowns in AI chat, the hints for a search without results, the field check, the identity list and the sender of messages OpenSearch refused. The figure is now asked for again in a way Graylog accepts; where messages without an input cannot be shown per input, the result says so.
- **AI chat: with a small model context (seen at 16,000 and 32,000 tokens), a follow-up question could be answered without any search.** The earlier turns took the room the search needed, and the model answered from older answers. The question now gets its room first. The newest question and answer always stay, shortened if they must be. If there is no room to search at all, the model is told to say so.
- **Sigma: some rules with a regular expression or a wildcard never matched, without any error.** The characters `"` `&` `<` `>` `#` `@` `~` mean something else in OpenSearch's regular expressions and are now escaped; `^a|b$` and lazy quantifiers were read differently. An expression too large for OpenSearch, which then finds nothing and reports no error, is refused.
  - Rules already added are converted again once after the upgrade. This turns no rule on or off; a rule that would be refused now keeps the query it had, and the service log names it. A corrected rule may start to match messages it missed before.

## [1.44.0] - 2026-12-22

### Added
- **Graylog Ops: the original text and the sender of messages OpenSearch refused.** Graylog Open keeps neither. An optional capture agent on each Graylog host holds the recent traffic of the input ports in memory; when Graylog reports a refused value, the agent looks for the message that carried it and hands over that message only. The page shows its sender, protocol, port and text.
  - **Installing it** takes one command, made on the page. The command works once, within 30 minutes, and checks the certificate of jt-glogarch. The agent is one Python file (Python 3.6 or later, no packages) and a systemd service with an account of its own that may read packets and nothing else. It opens no port, writes nothing to disk, and uses at most 400 MB of memory and half a CPU core. SSH, the Graylog API, OpenSearch and MongoDB ports are never captured. `uninstall.sh` removes everything it installed.
  - UDP and TCP, IPv4 and IPv6, fragmented packets, and GELF that is compressed or sent in chunks are read. A match says whether the message holds both the field and the value, or the value only. Refused values that no agent found are listed with the reason.
  - **Make refused messages searchable.** With one step on the page, an index set and a stream named `jt_failures` are created in Graylog, as the signed-in Graylog user. Refused messages can then be sent there again, by hand or automatically (off by default). A copy carries the original text and the fields `jt_failure_field`, `jt_failure_value` (stored as text), `jt_failure_type`, `jt_failure_ip`, `jt_failure_port` and `jt_failure_index`. The original field is not filled again, because that would cause the same type conflict. The page says "Searchable" once the copy has been found in Graylog.
  - A notification names the sender when a refused message is found. The text is kept for 14 days (adjustable), at most 1,000 messages or 10 MB per 24 hours. Only administrators see it, and every view, every stored batch and every automatic re-send is audited.
  - What it cannot read: inputs with TLS, and Beats. The page names those inputs.
- Without an agent, nothing changes on Graylog and the page works as before.

## [1.43.0] - 2026-12-22

### Added
- **Graylog Ops: "A log you sent does not show in Search".** Finding out why used to mean a temporary raw input or `nc` on the Graylog host. The page now has two tools for it.
  - **Watch a Graylog input.** Pick the input the device sends to, press Start and let the device send one log. The page reads the input's own counters and searches for the new log, then says where it stopped: the input is not running (with Graylog's own error, for example a port already in use), nothing arrived, the format could not be read, a pipeline rule dropped it, processing is paused or behind, OpenSearch refused it, or it was stored. A stored log whose time is hours ahead or behind is named as a time zone or a clock problem, since a search such as "last 5 minutes" does not show it. The sender's IP can be given for a busy input. A Syslog input whose "Allow overriding date?" is not ticked throws away a log whose time it cannot read; the page says so when that happens. Watching all inputs at once shows which one a device really reaches. It changes nothing in Graylog.
  - **See what the device really sends.** Opens a UDP and TCP port on the jt-glogarch host for up to 30 minutes and shows each packet with its sender, content, likely format (syslog, GELF, CEF, JSON, NetFlow, IPFIX, Beats, TLS and others), the Graylog input type that reads it, and what is wrong with it (no end of line over TCP, a time in another time zone, text that is not UTF-8, a GELF message without `short_message`). Ports from 1024 up. The last 50 packets are kept in memory only and cleared 30 minutes after the port closes. Opening and closing are audited.

## [1.42.1] - 2026-12-20

### Fixed
- **Graylog Ops and AI chat used a fixed 2,048 as the field limit.** A word without a field name is searched in every field of each index, and OpenSearch refuses the search once an index has more fields than `indices.query.bool.max_clause_count`. That limit belongs to the cluster: OpenSearch's default is 1,024, a Graylog Data Node sets 32,768, and 2,048 was one site's own setting. A site on the default saw "OK" for index sets of 1,024 to 2,048 fields whose bare-word searches were already refused, and AI chat did not scope bare words there until a search had failed.
  - The limit is now read from OpenSearch (`GET _cluster/settings?include_defaults=true`: transient, then persistent, then the node's own setting) when the server has an OpenSearch connection, or taken from OpenSearch's own refusal ("limit: N"). Without either, the page uses the default of what runs (1,024, or 32,768 for a Data Node) and says so.
  - The Field count card says where its limit came from. Field checks stored by 1.42.0 are judged again against the limit when the page is opened.
- **Operation Audit showed an id instead of the name of a stream or dashboard that was created and removed within a few minutes** (`stream:6b27dc4a...`, also in the sensitive-operation notification), and no name at all for its creation.
  - Graylog 7 sends a create as `{"entity": {...}}`, so the title is now read from there; a request body that was cut short still gives its title.
  - Names were looked up only in a list of Graylog's resources refreshed every 6 minutes. A Graylog id begins with the second it was made, so a resource missing from that list is now named after the create of the same kind made in that second (never when two creates could match). Entries already stored are named the same way when the service starts.
  - Dashboards, event definitions, notifications and lookup tables are read past the first 100.

## [1.42.0] - 2026-12-17

### Added
- **Graylog Ops page: who sent the messages Graylog could not store.** Graylog Open keeps only an error text for each write failure, with no input or source, so a sender that keeps sending a value of the wrong type cannot be found there. The new page reads the failures and works out the sender from the messages that did get in with the same field (one aggregation per field over the last days, by input and source):
  - **Certain** when a sender sent the very value that was rejected, **likely** when its values look like the rejected ones and not like the index's type (or it is the only sender of that field), otherwise **unknown**. The page also shows whose values gave the field its type.
  - Counts per field, index set and day for the last 7 days; other failures (too many fields, OpenSearch node unavailable) are counted too.
  - **Fields typed differently in different indices** are listed before they drop messages: the first value after each rotation decides a field's type.
  - **Fields per index set** against the 2,048 at which a search without a field name is refused.
  - **Pin as string**: one click (with a confirmation) sets Graylog's own custom field type to string on that index set. It applies at the next rotation; no index is rotated or deleted early. It is made with the signed-in user's Graylog account and audited.
  - A scheduled check (on by default, hourly) sends one request per server and reads failure details only when there are new ones; a new sender is notified once, and a daily summary of the previous day's failures can be sent. It can be turned off on the page; Check now works either way.

### Changed
- **mcp_graylog 1.15.0 embedded, and its error pattern analysis (`analyze_error_patterns`) is now on by default.** It now counts over the whole time range on the Graylog server instead of reading messages: the number of errors (syslog levels 0-3 or error/critical/fatal), which sources produce them, how many messages contain words such as failed or timeout, and the newest errors. Measured on Graylog 7.2.3 with 400,000 messages over 24 hours: 11 requests and under 2 seconds per call, every number equal to an exact count. Before, it read only the oldest 30,000 messages of a busy range, did not count syslog levels, and a narrow question could send thousands of requests. A site that saved its own list of mcp_graylog tools keeps that list.
- The tool table on the AI chat page of the project site no longer lists the statistics and log-level tools as opt-in (they have been on by default since 1.41.6).
- **Security incidents list: a detection or a source/target filters the list when clicked.** The detection goes into the detection filter, the source/target into the search box, so the condition is visible and can be cleared there.
- **Save buttons answer at once**: greyed out, not clickable again, a spinner and "Saving…" until the save has finished.
- Graylog Ops: the write failure rows are laid out more clearly (time on two lines, each sender on one line with its sample under it, the pin button at the right), and field counts show the limit ("1,971 / 2,048") with a percentage.

### Fixed
- **"Log source went silent" incidents linked to a Graylog search that could never find anything.** The link searched the time after the source went quiet; it now starts at the day before, where its last messages are, and runs to the latest analysis, so the search shows the messages and where they stop. The AI analysis of such an incident also looked at the quiet time and got no messages; it now reads the day before the source went quiet. The archive hint and the risk ranking links use the same time range.

## [1.41.8] - 2026-12-17

### Added
- **Samba file server auditing joins the content pack library (rev 4).** It parses the three kinds of Samba audit records (file operations from `vfs_full_audit`, logins, share-level refusals) into fields and ships a dashboard with seven tabs and eleven alerts. New in rev 4:
  - **Mass copying**: reading (`pread_send`, with the path) and copying inside the same server (`offload_read_send`, the way Windows Explorer and macOS Finder copy within one server; one record per file, Samba records no path). Alerts for mass reading, mass reading outside business hours and mass server-side copying count distinct files per account. These two operations have to be added to `full_audit:success`; the pack's guide says how and what volume to expect.
  - **Signs of ransomware encryption**: files renamed or written with a common ransomware extension, and "how to decrypt" notes. One alert fires on the first such file; others cover mass renaming and mass writing.
  - **Business hours** (08:00 to 18:00 Taipei time, Monday to Friday) are now worked out by the pack itself. In rev 3 the alert for mass deletion outside business hours read a field the pack never set, so it never fired.
  - Measured with Samba 4.22.11; every alert was triggered on a test Graylog 7.2.3, and the pack was installed next to all other library packs without either side changing the other's records.

## [1.41.7] - 2026-12-16

### Fixed
- **Two library content packs had dashboard queries that fail on a Graylog with many fields.** A word with no field is searched in every field, and OpenSearch refuses that once an index has more than 2,048 fields, so those widgets drew nothing. Proxmox VE rev 7: the corosync link widgets now search `pve_app:corosync`, and the fencing widget searches the message field. Windows Active Directory rev 4: the DNS record created / deleted widgets search the message field, and the machine-account exclusion is written as `SubjectUserName:/.*[$]/`; before, it excluded every event that had a SubjectUserName, so those widgets were always empty. Only these queries changed. The Windows AD queries were checked for syntax but not against live domain-controller data.
- **AI chat: a searched word that was found in no field is now searched in the message field**, never as a bare word, in its "Open in Graylog" link, its alert and the case evidence query.

### Changed
- The search help on the Alerting page uses a neutral example.

### Tests
- **Personal and customer data is checked in every published file, not only in content packs.** Before each release a test reads the whole published tree: no customer or site name, no e-mail address except documentation domains and the project's own, and in every JSON file the owner and creator fields may hold only the stock `admin` account or nothing. The owner-field rule also applies in the content pack check and when pushing, so an account name that no list knows is still caught. The same customer-name check runs before every push.

## [1.41.6] - 2026-12-16

### Changed
- **AI chat: two mcp_graylog statistics tools are offered by default**: log statistics (`get_log_statistics`) and log level analysis (`get_log_level_analysis`). Since mcp_graylog 1.12 they answer with aggregations and read no messages; measured on Graylog 7.2.3 over 400,000 messages in 24 hours, each call took under 2 seconds and its totals and levels matched an exact count. A site that has never saved the AI tool list gets them at once. A site that has saved the list keeps exactly what it ticked, and an administrator can tick them in Settings.
- **Error pattern analysis (`analyze_error_patterns`) stays opt-in**, with a clearer reason. It still reads messages: over 10,000 matches it analyses only the oldest 30,000, and for a narrow question it splits the range into 20-second windows, which can mean thousands of requests to Graylog. It also counts only text levels, not syslog levels 0-3.

### Fixed
- **One mcp_graylog tool call is stopped after 180 seconds.** All mcp_graylog calls take turns, so a call that kept paging through Graylog for minutes made every other user's mcp_graylog tools wait. The question gets an error that suggests a narrower time range or the aggregation tools.

### Tests
- The AI answer graphs (network behaviour and process trees) are tested at their edges: one node, a node with 149 children or 149 sources, a chain longer than the page's column limit, cycles, a self-loop, an edge naming a node that is not in the list, and counts of 0 and 10^15. Each graph must throw nothing, have no invalid coordinate or negative size, give every node one card with no two cards overlapping, and open with a view that has a size.

## [1.41.5] - 2026-12-16

### Fixed
- **Bar sparklines on the dashboard no longer push their newest bars out of the card** past about 100 bars. Each bar was at least one unit wide, so a long series ran past the drawing's right edge. The gap between bars now shrinks with the count, and no bar is wider than its share. The cards draw 24 and 20 bars today, so nothing showed yet.

### Tests
- Every chart the pages draw is now tested with the edges of real data: one point, all zero, very large values, identical times, the longest span a site can have (20,500 days), and the most points a chart takes. Each drawing must have no invalid coordinate, no negative size, one mark per data point and every mark inside it. Covered: dashboard sparklines, the archive timeline, System Logs operations per day, the security overview and the AI answer timelines. The test checklist gains a section and a design-review item for charts.

## [1.41.4] - 2026-12-16

### Added
- **Linux auditd content pack (rev 5) in the Jason Tools library**. It parses audit.log records forwarded by auditd's syslog plugin (audisp-syslog) through rsyslog, or read by rsyslog imfile: logins and authentication results with account and source address, sudo commands, su, account and group changes, audit rule hits, failed system calls, SELinux denials, audit configuration changes, auditd stopping and anomaly events. Hexadecimal values (account, sudo command, process title) are decoded, and RHEL's ENRICHED account names are kept. Four-tab dashboard; alerts for bursts of authentication failures, account or group changes, and audit configuration changes or auditd stopping. It connects to the default stream, creates no stream, and claims its records first so other packs leave them alone. Revision 5 differs from revision 4 only in the wording of titles.

### Fixed
- **The archive timeline stayed empty for archives spanning more than about 7.3 years** (2,667 days). Each day's bar had a fixed gap taken off its width; past that span every width was negative and the browser drew nothing. A thin bar now keeps its whole width.

## [1.41.3] - 2026-12-15

### Added
- **VMware vCenter content pack (rev 2) in the Jason Tools library**. Revision 1 only searched for phrases and alerted on every successful login. Revision 2 parses what a vCenter Server Appliance forwards over syslog: the vpxd event stream (including events split into several parts), the SSO audit log and vCenter's own services. Logins and logouts with source address and client, wrong user names or passwords, SSO logins, SSH sessions on ESXi hosts, VM power, reconfiguration, creation, removal, migration and console tickets, ESXi host connection and maintenance mode, alarms, permission and role changes, SSO account and group changes and VAMI authorization. Six-tab dashboard; alerts for repeated login failures, permission or role changes, lost ESXi host connections and SSO account or group changes. Formats follow the vSphere documentation and public vCenter syslog samples; the pack has not yet been checked against a live vCenter, and its guide says so.

## [1.41.2] - 2026-12-15

### Added
- **Five more content packs in the Jason Tools library**: Wazuh (rev 4), UniFi (rev 4), Nginx (rev 4), IIS (rev 4) and Hyper-V (rev 2). Each was rebuilt before publishing: parsing written against real logs or the product's standard format, a dashboard with several tabs, alerts, and a gate so a record is parsed by one pack only. They connect to the default stream and create no stream, so they work once installed.
  - **Wazuh**: the whole alert is flattened (rule level and groups, agent, MITRE ATT&CK, addresses, compliance, file integrity, vulnerabilities, Windows Defender) with a severity grade; 8-tab dashboard with 97 widgets; alerts for bursts of critical alerts and for brute force.
  - **UniFi**: device logs (clients joining, leaving and getting an address, association results, experience anomalies, DNS timeouts, SSH logins to the devices); revision 3 matched the word unifi, which the devices' own lines do not contain.
  - **Nginx**: access logs (combined, or a suggested format with site name, X-Forwarded-For, response time and upstream) and error logs as nginx sends them over syslog.
  - **IIS**: W3C lines in IIS's default field layout, from syslog, GELF or Beats; the record time is the line's own UTC time.
  - **Hyper-V**: failover cluster resource failures and roles that fail to come online, VM power and storage events, and errors and warnings per Hyper-V component.

### Changed
- **Library packs brought up to their newest revisions**: Linux 登入與 SSH rev 4 (rewritten: SSH including sshd-session, invalid users, connections closed before login, PAM, sudo, su, sessions; GIM field names; three alerts), Proxmox VE rev 6 (authentication failures of pvedaemon, pveproxy and Proxmox Backup Server; corosync and watchdog-mux), FortiADC rev 3, FortiWAN rev 3, QNAP NAS rev 3 and Windows Active Directory rev 3 (gates that keep each record to one pack).
- **Apache HTTP Server rev 2**: the dashboard's owner field carried the account name of the person who built it; it is now admin. Nothing else changed.

## [1.41.1] - 2026-12-14

### Fixed
- **Switching the language on the Security Incidents page now redraws it**: the status strip, the incident table, the suppression list and the open tab stayed in the previous language until the page was reloaded. The settings panel is left as it is, so unsaved edits are kept.
- **Three hidden elements no longer show**: the "schedule is off" note in the analysis settings appeared while the schedule was on, the archive search offered CSV/JSON downloads before any result, and the Hardware Sizing card showed an empty warning box when it had nothing to suggest. A stylesheet rule for each element set its own `display` after the shared hidden rule and won; each now has its own hidden rule, and a test checks every such class.

## [1.41.0] - 2026-12-14

### Added
- **Known-benign list: suppressions with a condition**: a suppression can now carry a condition, a Graylog query such as `source_ip:203.0.113.10 AND source_port:51820`. Only the events of the detection that match it are taken out: each run counts what is left of a finding without them, drops the finding when nothing (or less than the detection's minimum) is left, and otherwise keeps it with the remaining count and a Graylog link that shows only the remaining events. With a condition the entity may be `*`, so one entry covers a known flow whatever the IDS signature. The suppression dialog offers terms taken from the incident itself (its top source, destination and reporter values, in this site's field names) to click into the condition; the list shows each condition. A conditional suppression never closes the incident it was made from, and a failed count leaves the finding as it was. Detections that do not count events (log source went silent, new login source, unusual volume) take no condition.
- **The site's own public addresses** (Security settings): addresses or networks of the site's own internet lines and VPN endpoints. Incidents do not count them as external.
- **The AI is told what is known and accepted**: AI chat and scheduled questions get the site's own addresses and the suppressions in force (detection, entity, condition, reason) before the first query, with the rule to name matching activity as known and accepted instead of reporting it as a threat, while still reporting everything else from the same addresses. An AI incident analysis gets the entries that apply to that incident and how many events they already took out. A scheduled question's notification whose answer names only addresses on the list says so at the top and is still sent. AI chat only accounts do not get the list.
- **More threat-intelligence lists**: CINS Army (addresses its sensors saw attacking), blocklist.de (addresses reported for attacks in the last 48 hours) and Emerging Threats compromised hosts, IPsum level 4 (addresses listed by at least 4 of the 30+ public lists it combines) and C2IntelFeeds (possible Cobalt Strike servers of the last 30 days) can be selected on the threat-intelligence card; they are not selected by default. IPsum combines lists that carry their own terms, and the C2IntelFeeds repository states no licence: check that their use fits your site before selecting them. Spamhaus DROP is now downloaded in its JSON form for IPv4 and IPv6 (Spamhaus will retire the text file), so a site that uses DROP also matches its IPv6 networks.

### Fixed
- **An incident older than Graylog's retention says so**: its Graylog link opened an empty search, because Graylog had already deleted those events. The incident list now reads the oldest message Graylog still holds (from its index ranges, cached for 10 minutes) and marks such incidents "Past Graylog retention", with whether the jt-glogarch archive holds that time and a link to the archive list.
- **AI answers render nested lists and code inside list items**: a numbered list whose items held sub-lists, a fenced code block or a continuation line came out flat with the backticks shown as text. The renderer now keeps the nesting, starts a list at its own number, shows code blocks inside items and draws horizontal rules.
- **The figure check no longer lists dates and percentages**: a short date such as `12-07 02:00` left `12`, `07` and `02` behind, and `99.8%` left `99`, all listed as figures not found in the results. Dates, times and percentages are now read as what they are.

## [1.40.1] - 2026-12-13

### Added
- **Vulnerability lookup for AI chat** (System Settings → Vulnerability Lookup, off by default): a `cve_lookup` tool reads the official records of CVE ids from three public sources, also for CVEs newer than the model: NVD (description, CVSS score, CWE, affected products and versions, references), the CISA Known Exploited Vulnerabilities catalog (exploited in the wild, date added, required action, ransomware use) and the Microsoft Security Update Guide (severity, exploited, affected products with KB article and fixed build). Only the CVE id is sent, to fixed addresses. Each source can be turned off; an optional NVD API key raises NVD's limit from 5 to 50 requests per 30 seconds. A source that does not answer is named as not checked while the others still answer; NVD is asked once more after a timeout. The KEV catalog is downloaded at most every 6 hours, and a failed download keeps the last one. Under each answer the call list shows each CVE id with its score, a red note when it is exploited in the wild, and links to its NVD / MSRC / CISA pages; a saved investigation case keeps them. The system rules ask the model to look a CVE up before describing it, to describe it only from the records, and then to check the logs. Like web search, the tool is offered only in AI chat, and to AI chat only accounts only when allowed. Test looks up CVE-2021-44228 in each source and shows the time each took.

### Fixed
- **A short timeline in a summary PDF is no longer split across pages**: a page could end after any event, so a timeline of six events left its last one alone at the top of the next page. A timeline of up to 12 events now stays whole, and a longer one keeps at least three events together at each end.
- **The published test and release scripts give a source code scan nothing to report**: temporary files are created with private names (`tempfile.mkdtemp`, no `mktemp` or fixed `/tmp` paths), and what those scripts do on purpose on a throwaway test stack (test accounts, a GELF input listening inside the docker container, docker and CLI calls, the operator's own restart command, a self-signed staging certificate) is annotated with the reason. A test keeps `scripts/` clean.
- AI chat's figure check no longer lists a number that comes from what the query itself asked ("the last 30 days" from a `now-30d` range, a limit of 20) as not found in the results.
- An `api_key` setting with a prefix in its name (such as `nvd_api_key`) is now hidden in job notes and audit details like the other keys.

## [1.40.0] - 2026-12-11

### Added
- **Web search for AI chat through mcp_searxng** (System Settings → Web Search, off by default): AI chat gets a `web_search` tool that looks things up on the public web through a running [mcp_searxng](https://github.com/jasoncheng7115/jasontools-mcp/tree/main/mcp_searxng) server (a self-hosted SearXNG behind MCP streamable HTTP), for what neither the model nor the logs can tell: a CVE published after the model was trained, a vendor advisory, an attack technique. jt-glogarch calls the running server rather than embedding it, so its search cache and rate limits stay shared by every program that uses it. Settings: endpoint URL, timeout, results per search, searches per question (default 4), default language, blocked words, and whether AI chat only accounts may search. Test opens a session and checks that `web_search` is offered without searching.
- **Nothing internal leaves in a search**: AI chat sees log data, so a search text is checked before it is sent: one holding an address in the site's own space (private ranges, jt-ipam subnets), a host name or e-mail address under the internal domains of the security settings, or a blocked word is refused, and the model is told to search with general words. The tool is offered only in AI chat: not over the MCP endpoint, not in incident analysis, and to AI chat only accounts only when allowed.
- **What was searched is shown and kept**: under each answer the call list shows the search text and the pages returned (title, site, link opening in a new tab); an investigation case saved from the conversation keeps them. Snippets go to the model only. With web search on, the system rules ask the model to look up a CVE or vulnerability before describing it, to name the URL of each fact, to say so when nothing is found, and then to check the logs for signs of it. A search that returns no web page is marked as such (the search engines may be blocked), and one site holding most of the results is cut to two of them.
- **Source code scanning scope for third-party reviews**: SECURITY.md has a section (English and Traditional Chinese) listing what a source code scan (SAST) should cover and which paths to leave out, each with its reason: the vendored mcp_graylog, the Mermaid and Chart.js bundles (covered by the SBOM instead), the generated GitHub Pages and their generator, and the docker stack used by end-to-end tests. The same list is in `sonar-project.properties`, `.semgrepignore`, `.snyk`, `pyproject.toml` (`[tool.bandit]`) and `.gitattributes`, so those tools pick it up from the repository.

### Fixed
- **jt-ipam data no longer reaches an LLM it may not go to through the conversation**: switching a conversation to an LLM server outside the private network (with jt-ipam's "allow external LLM" off) removed the jt-ipam tools, but the earlier answers that had used jt-ipam still went to that server as conversation history, and a summary PDF made with it sent them too. Such answers are now replaced by a note in what goes to that server, for chat and for the summary (its diagrams too). Each answer now keeps where its data came from (`ai_messages.checks`, migrated), so a conversation read back later is treated the same.
- **A scheduled question whose LLM server was removed stops instead of using the default**: it ran on the default LLM server, which may be a different one, even one outside the private network. It now stops before querying anything and sends a notice, even when the schedule's own notification is off. A Graylog server name that is no longer configured is refused in AI chat (it used to read the default server) and stops an incident analysis (it used to analyse with the first server).
- **A scheduled answer that cannot be checked is not sent as a result**: an answer that was cut off, ended with an error, was written without querying Graylog, or whose queries all failed was reported as a success and mailed. It is now kept in the conversation, the run is marked failed with the reason, no PDF or result goes out, and a notice says why.
- **An AI "benign" verdict lowers an incident's risk score only when it can be trusted**: the 0.3 factor applied to every benign verdict, also one given with low confidence or from evidence whose Graylog queries failed. It now needs high confidence and complete evidence; otherwise the score stays and the risk page says the verdict was not applied. Verdicts stored before this version count as not trusted. A malicious verdict still raises the score.
- **AI chat says when an answer's figures are not in the query results**: every answer is checked against what Graylog returned for it. Figures written without any query, after every query failed, or numbers and addresses found in no result (the model's own sums or rounding land here too) are listed under the answer and kept with it. A count whose Graylog answer has no rows is an error instead of an exact 0, and a count at the input-grouping limit is marked as possibly incomplete.
- **Reading messages stream by stream says what it covered**: for an account that reads its shared streams one by one, a message in two streams was counted twice in the total (now counted once with an aggregation, or the per-stream sum is labelled as such), only the first 20 streams were read without saying so (now `partial` with the number of streams), and a summary whose quota ran out in the first stream still said it covered all messages (now only when every stream was read to its end).
- `scripts/check-version.sh` also works in a clone of the published repository (the READMEs are at its root there).
- **A connection in the network graph no longer runs behind a card**: a connection that skips a column (for example straight from a source to an address two columns further on) turned half way, inside the column between, and its line went behind a card there, so where it led could not be seen. It now turns in the gaps beside its two ends and crosses the columns between at a height no card covers. Connections into the same address arrive a few pixels apart and their step numbers sit one after the other; before, they met in one point and the last number drawn hid the others.
- **A jt-ipam tool's `query` argument is no longer treated as a Graylog query**: the Graylog query checks and rewrites (quoting, bare-word scoping, identity expansion) ran on any tool with a `query` argument, including jt-ipam's `global_search`. They now run only for the Graylog tools.

## [1.39.9] - 2026-12-09

### Added
- **Check an account in the AI chat only settings**: the administrator types a Graylog user name and the page reads it from Graylog: its roles, whether it is an AD/LDAP account, whether it may sign in here (full access, AI chat only, or refused and why), and the streams shared with it (or that it reads every stream). The role and user lists typed above count before they are saved, so the result shows what saving them would do. When something is missing the result says what to do: add the role or name, turn AI chat on, or share a stream with the account in Graylog (Viewer). The lookup uses the administrator's own Graylog sign-in on the page, else the server connection's account; an account that may not read other accounts is told to sign in to Graylog as an administrator. A "How to set up an account for AI chat only" section lists the steps.

### Changed
- **mcp_graylog 1.14.1** (upstream commit 17e1463): an account without the Admin role now searches the streams shared with it one by one instead of being refused, an account with no stream shared gets a plain message, and several streams are searched as `streams:(a OR b)` (`streams:a,b` matched nothing on Graylog 7.2, administrators included). Measured with a Reader account on Graylog 7.2.2: with two streams shared, the sample, search and distribution tools answer and the distributions equal the administrator's.

### Fixed
- **mcp_graylog tools given a stream and a match-all query no longer fail**: AI chat sent "everything" as an empty query, and with a stream named mcp_graylog turned it into `() AND streams:<id>`, which Graylog refuses (HTTP 500, also for administrators). "Everything" is now sent as `*`, which mcp_graylog turns into what each endpoint takes; mcp_graylog 1.14.1 also no longer builds that query from an empty one.

## [1.39.8] - 2026-12-08

### Fixed
- **A tool call written with its arguments at the top level is run**: a qwen model through Ollama sometimes replies with only `{"name": "find_fields", "query": "...", "range_from": "now-1h", "range_to": "now"}`, the arguments beside the name instead of under `arguments`, and the page showed that JSON as the answer (asking again usually worked). Such a reply is now run as the tool call when the name is a tool offered in that request and every other key is one of its parameters; any other JSON stays an answer. When no tool may be called in that step, the reply counts as no answer and the model is asked again in words.
- **The Graylog account used by AI chat can be switched**: once signed in on the AI chat page, the account name was shown with no way to change it; changing it meant signing out of jt-glogarch. A Switch account button next to the name now signs in to that Graylog with another account (the sign-in form also has Cancel); it replaces the account for this browser only. The Alerting page has the same button.
- **AI chat says what the Graylog account it reads as may read, and works for an account without the Admin role**: measured on Graylog 7.2.2 with a Reader account, counts and statistics cover only the streams shared with it (none shared: refused with "User doesn't have access to any streams"), and reading messages is refused unless it is filtered to one shared stream; indexer failures and lookup tables are refused, cluster health and inputs answer. Reading and summarising messages now go stream by stream for such an account (a message in two streams counted once), so those steps work instead of failing with "Not authorized". A refused step now says that the account lacks the permission and what to do (share the streams with it as Viewer, or sign in with an administrator account). The AI chat page shows the account's roles next to its name; for an account without the Admin role a note lists the streams shared with it and what it cannot do, and says so plainly when no stream is shared. Tools of the vendored mcp_graylog still search without a stream filter and are refused for such an account.
- **A refused sign-in shows the account's roles**: the login page lists the roles the Graylog account has and the roles that may sign in, and, with AI chat on, that an administrator can let it use AI chat only. The AI chat only accounts settings say such an account reads only the streams shared with it in Graylog.

## [1.39.7] - 2026-12-07

### Fixed
- **An AI chat reply that is only `{}` is no longer shown as the answer**: a local model (qwen3 through Ollama) sometimes replies with an empty JSON object after a tool call, and the page showed `{}` as the whole answer. A reply with nothing to read (an empty JSON value, brackets, quotes or punctuation, also in a code fence) now counts as an empty reply: the model is asked again, up to three times, to answer in words from the tool results; if it still writes nothing, the page says the model returned no answer instead of showing `{}`.
- **A tool call written as the whole reply is run**: some local models write `{"name": "...", "arguments": {...}}` as plain text (sometimes in a code fence) instead of a tool call, when the server's chat template does not recognise it. A reply that is exactly such an object is now run as the tool call. Any other text, or JSON with other keys, stays an answer.
- The note shown when the model first gave no answer and was asked again had no text.

### Added
- **Context window check for each LLM server**: the LLM card compares what the server really runs per request (llama.cpp and its slots, vLLM, LM Studio, Ollama loaded or not, the model's own maximum), the number set on the page, and what AI chat needs (its system rules and tool list, measured from the code, plus room for results and an answer), and says for each finding which side to change: this page, the LLM server (with that server's setting, e.g. `OLLAMA_CONTEXT_LENGTH`, `-c` and `--parallel`, `--max-model-len`) or the model. A number on the page above the server's window was the silent case: Ollama drops the start of a longer request (rules and tool list included) and llama.cpp or vLLM refuse it. After each answer the largest request is compared with the server's real window; an answer over it says so on the page, and the card lists it.

## [1.39.6] - 2026-12-06

### Fixed
- **AI chat statistics no longer fail on a message metric**: `aggregate` adds a hidden count per metric field to tell a missing field from a zero, and for `latest:message` that was a count of the message field. Graylog refuses to count a full-text field ("Text fields are not optimised for operations that require per-document field data"), so the whole step failed although `latest` itself works. Full-text fields (`message`, `full_message` and any field Graylog does not mark as groupable) are no longer counted that way, and a `count:` or `card:` on one is left out with a note saying what to use instead; the other metrics run. A full-text field the hourly type list does not know yet makes the tools read the types again at once and ask once more.
- **A word with a hyphen is searched as written**: in full text (`message`, or a bare word) an unquoted `pve-01` is split at the hyphen, so `message:pve-01` found any message containing `pve` or `01` (32 where the phrase found 1); a backslash before the hyphen changes nothing. The tools now put such a word in quotes before searching. Keyword fields such as `source` are left as they are, since `source:pve-01` and `source:"pve-01"` find the same records.
- **A leading wildcard on full text no longer fails the step**: `message:*ixgbe*` is refused by Graylog unless the site allows leading wildcards. Full text is matched word by word, so the tools now search `message:ixgbe*` instead (the same messages on the measured data). On a keyword field (`source:*web*`) a part inside the value can only be found with a regex on the whole value, so the tools search `source:/.*web.*/` instead, with every character the regex syntax reserves escaped (keyword values are matched whole and as stored in both forms: `application_name:zimbra*` and `/.*imbra.*/` found the same 80). A wildcard on a number or date field is still refused, now with the advice to use a range.
- **A timestamp range is written the way Graylog reads it**: in a query, `timestamp:[2026-12-03 02:20:00 TO 2026-12-03 04:00:00]` failed with HTTP 500, and the same range in quotes but without milliseconds, or with dates only, found nothing without saying so. The tools now write each end as `"YYYY-MM-DD HH:MM:SS.sss"` in quotes (a date alone covers its whole day; an ISO time with a `T` is converted too). Relative ends (`now-1h`) are unchanged.
- **Other steps that failed for a detail of how they were asked**:
  - `aggregate` with more than three groupings now groups by the first three and says which were left out (Graylog takes three).
  - Groupings whose rows together would pass 10,000 (30 users × 5 hosts × one-minute buckets over a day) are fitted instead of refused: the time step is made coarser first, then the largest per-field row count lowered, and the note says what was used.
  - A metric or sort in stray quotes (`"sum:network_bytes desc"`) is read without them.
  - A sort on a grouping field (`destination_port asc`) orders the rows by that field after the search; Graylog sorts by metrics only, and the step used to fail.
  - A condition written as a grouping (`destination_port:<1024`) goes into the query, and the step groups by the field.
  - A relative time with two units (`now-2h30m`) is read.
  - An argument a tool does not take (`range_from` on the incident list, a note of the model's own) is left out and named in the result. A misspelt one (`querry`) is still refused, with the right name.

- **A PDF table row stays with its second line**: in a summary PDF the query reference table (and any message list with a line under each record) could put a page break between a row and its query line, leaving that line alone at the top of the next page. The two now move together.
- Every such change is recorded with the step: the query list shows the query that ran with a note, and the Graylog link, case evidence and charts use it. The query guide given to the model says the same.

## [1.39.5] - 2026-12-05

### Fixed
- **Identity fields no longer take an application, resource or device name for a person**: a field was counted as naming people when its name held "display" or "display name" anywhere, so Entra ID sign-in records added `appDisplayName`, `resourceDisplayName`, `deviceDisplayName` and `displayMessage` to the identity fields, and AI chat widened a person's search with them. A display name now counts on its own (`displayName`) or with a person word (`UserDisplayName`, `TargetUserDisplayName`, `initiatedBy.user.displayName`). The directory drops the other fields at its next rebuild; a site that uses such a field for people can still add it by hand.

## [1.39.4] - 2026-12-05

### Changed
- **AI chat network graph follows the chain**: asked about one address, the graph used to stop at that address's own connections (one line, attacker -> host), so lateral movement never showed. It now follows the hosts the address got into, through connections that were neither blocked nor failed logins, then the new connections those hosts made after they were reached, up to six hops, with branches. A connection a host already made in the seven days before it was reached counts as its normal traffic and is not followed (backups, DNS, browsing). Each hop's ports are shown, and red lines now mean blocked or failed logins, so a password spray shows where it failed and where it got in. The page lays out up to eight columns.
- **The whole chain is on screen**: the graph now takes the full width of the chat instead of the answer text's width, a chain of six hops packs its columns closer, and a graph that still reads at half size or more opens whole, in a box as tall as the graph. Before, a box of fixed size showed only the first two or three columns and the rest needed the fit button. Addresses outside the company (by private ranges and jt-ipam networks) are drawn but not followed further.
- **Tables stay inside the PDF page**: a table in a summary PDF or report that is wider than its card is measured before printing and stepped down until it fits (smaller type, then a header breaks after `_` `(` `.` and a number or time at its space, then any word, then smaller type again). Before, only tables of seven columns or more got smaller type, so six columns with long field names and numbers that must not break ran off the right edge. Tables that fit are unchanged.
- **Long flowcharts fill the PDF pages**: a flowchart taller than a page is cut between its boxes into pieces of about one row (was up to 300 px), and a subgraph's frame no longer counts as one block that must stay whole. Before, a subgraph made one piece as tall as the whole group, which did not fit what was left of the page and moved on whole, so each page of a long flowchart ended with a large blank area. The last box at the bottom of a drawing is no longer cut through either.
- **Flowchart subgraph titles on one line**: a subgraph title wider than 200 px was wrapped by Mermaid into two lines with room for only one, so the second line was cut off in the summary PDF or lay over the first box in the chat. The title now stays on one line, centred, and the frame is as wide as the title needs.
- **PDF footer title no longer runs under the time**: the report title in the footer band now ends before the generation time in the middle and is cut with "…" when it is too long (a long English summary title overlapped the time). Titles that fit are unchanged.
- **Dashboard tables are no longer taken apart in the PDF**: a summary PDF lays a model-written dashboard out as its own blocks. A table in a wide card taller than 600 px was taken for a page wrapper, so its two-line cells became separate label-less pictures and the rest of the table came out again as loose text: the table appeared twice, the second time as cells without their row and column names. A table is now always one picture (a long one is cut between its rows); pictures that would overlap are merged into one; loose text level with a block (a label beside its value card) goes in the same picture, where it used to be dropped; and when a merge would grow taller than a picture can be, the dashboard is cut at its blank rows instead.
- **AI chat statistics check the field type first**: `aggregate` reads the field types of the Graylog it asks (read once an hour) and leaves out min, max, sum, avg, stddev and percentiles on a text field, which Graylog refuses with a 400 that failed the whole step. The other metrics still run and the model is told why the metric is missing and what to use instead (`card`, `latest`, or a grouping). A refusal the type list could not foresee (a field added since, or text in some indices and a number in others) drops that metric and asks once more. min and max of any date field now read as times; charts and Graylog dashboards built from the step show only what ran.
- **Wide message lists stay readable in the PDF**: a list of records with more than six columns (ten in a real summary) had every value broken into pieces of three letters, a time, an address and even `PUT` included. The long fields (a URL, a user agent, the message) now go on a full-width line under their record, as Graylog's "show message in new row", and the short ones stay columns. In every PDF table a short value (16 characters or fewer) is no longer split across lines, and a header breaks only between words (after `_`, `(`, `.` or at a camelCase join); only a table that still does not fit after every other step lets them break.
- **A summary no longer flags an address at the end of a sentence**: an address written last in an English sentence (`… 198.51.100.200.`) was not read as an address, and its first half `198.51` was listed under the executive summary as a number found neither in the conversation nor in the re-run data. A full stop not followed by a digit now ends the address.

## [1.39.3] - 2026-12-04

### Changed
- **UCS domain controller pack guide checked against a UCS 5.2 domain controller**: the DNS query log now uses a dedicated syslog channel with severity info (`channel querylog { syslog daemon; severity info; }; category queries { querylog; };`), as on the checked host, instead of `default_syslog`, which UCS defines with `severity dynamic` (it follows `dns/debug/level`). The LDAP log level, the bind template and the Admin Diary and Directory Logger packages are confirmed on that host and named in the guide.

## [1.39.2] - 2026-12-04

### Added
- **Two content packs in the Jason Tools library: BIND DNS and UCS domain controller.** BIND DNS parses named records (queries, upstream resolution failures, denied queries, zone transfers and dynamic updates, rate limiting, zone loads and transfers, rndc commands) with a five-tab dashboard and four alerts. UCS domain controller parses OpenLDAP (slapd), Kerberos, the UCS admin diary (who created, changed or removed users, groups and DNS records), directory change records and Univention service errors, with a four-tab dashboard and three alerts. Both claim records by program name only, so each record is still handled by one pack; both install on Graylog 7.1 and 7.2. Each download guide gives the BIND or UCS side settings (named logging and querylog, rsyslog forwarding in RFC 5424, the UCS slapd log level and bind template).

## [1.39.1] - 2026-12-04

### Fixed
- **AI chat: texts that name a value twice show it twice**: the alert dialog read "an event for each {g}" and the identity note "not {t}", because only the first of two places was filled.
- **AI chat: a Graylog alert grouped by a field is created**: Graylog refused it (HTTP 400, a key field must be defined as an event field), so every alert with a "group by" failed. The grouped field is now an event field filled from the message, and the alert is created.
- **Diagrams: an e-mail address or URL in a label is shown as written**: Mermaid turned it into a Markdown link and drew "Unsupported markdown: link" in its place (in the preview pane and the summary PDF). A zero-width space after `@`, `://` or `www.` keeps the text as it reads; a diagram that is also drawn the other way round keeps the fix.
- **AI chat: a reply with only follow-up questions is asked again**: a reply that held nothing but the suggested questions (or that a loop stop cut off before any text) was stored as "no answer" without the retries. It now counts as an empty reply and is asked again, at most 3 times like any empty reply.

## [1.39.0] - 2026-12-02

### Added
- **Identities across sources** (Security → Identities, used by AI chat): jt-glogarch now works out who is who on each Graylog from the site's own data: which fields name a person (picked by name across products: user, account, login, UPN, e-mail, actor/target user, display name, lookup …, with their role), the names seen in them, and the links the site's own pipeline rules make (a field set from a lookup of another, such as a UUID and its display name). Values in many shapes count as one name (jason, jason@corp, CORP\\jason, CORP+jason, a display name word) but not a longer word (jason2), another domain's namesake or a mail bounce address. In AI chat, a search on one name of a person is widened by jt-glogarch to all of that person's names, an exclusion too, and each step shows what was added; the people a question names are stated to the model before it starts. Rebuilt daily while AI chat is on (about 90 s on a 3,500-field site); fields can be left out or added and links set by hand. A switch in the AI settings turns the widening off.
- **Identities, more complete**: a name the directory does not know (rare, or older) is looked up in Graylog at once and cached for an hour; an AI chat only account gets names only from such lookups with its own connection, never from the site-wide directory. People: names confirmed as one person are searched together; display names that match a login seen here are suggested ("Jason Cheng" and jason) and applied only when confirmed; a pair can be marked not the same. Incidents whose entity is an account show the person and how many names they have here, also in notifications.
- **jt-ipam connection** (System Settings, off by default): reads hosts and networks from jt-ipam over its MCP endpoint with a read-only API key (a key that can change data is refused; only a fixed list of lookup tools is ever called). Three uses, each with its own switch: jt-ipam subnets count as internal networks, the company's own public ranges included (synced daily, a failed or shrunken sync keeps the last list); incident addresses get their jt-ipam record (host, device, owner, customer, switch port), shown on the incident, in notifications and in AI analysis, and an internal address jt-ipam does not know is marked as not registered; AI chat may call the jt-ipam lookups picked in the AI settings (not for AI chat only accounts, not over MCP). jt-ipam data goes to an LLM outside the private network only when allowed. The API key is masked and never follows a changed URL.
- **jt-ipam tools in AI chat**: a recommended set of nine lookups is the default (who an address is now and at the time, exposure, names and MACs, internet-facing services, anomalies); "Use the recommended set" restores it, and a note explains why ticking more costs tokens and accuracy.
- **jt-ipam and internal space**: internal DNS domains (Security settings) make host names under them, and single-label names, internal; jt-ipam incident details say whether the host is reachable from the internet and on which ports; only chosen jt-ipam customers or sections can count as internal.
- **AI chat only accounts**: in the AI settings, Graylog roles or user names can be listed as AI chat only. Such an account (no administrator role) signs in, sees only the AI chat page and can call only that page's own APIs; everything else answers 403. It asks with its own Graylog account, so it reads only what Graylog allows it. Exporting (summary PDF, Graylog dashboard, Markdown) and saving to a case are separate switches, off by default; it downloads only summary PDFs it made. Tools over this site's own records (security incidents, cases, assets, archive status) are not offered to it. Taking the role or name off the list signs it out at once.
- **User trail prompt ideas**: the prompt ideas on the AI chat page have a User trail group: one person's activity across systems in time order, only that person's own events (not hosts or domains whose names merely contain the name), a vertical timeline dashboard in HTML (one line per event, a colour per system, counts and findings beside it) and what happened around each VPN session.
- **Dashboard health cards**: last archive (and the last export run), compression ratio, jobs of the last 24 hours (failures in red, links to Job History) and the last integrity check with corrupted, missing or tampered archives.
- **Sigma logsource**: field-map lines `logsource:product:windows = <Graylog query>` (product, service, category) limit a rule to the logs its logsource names; without such a line a rule reads every log as before.
- **Operations per day on System Logs**: a 30-day bar chart above the Audit Log list, failed logins shown in red.

### Fixed
- **Trend lines on the dashboard health cards**: free disk per day (sampled from now on, so the line starts after a second day), export minutes per day, the compression ratio of each day's archives, jobs per hour of the last 24 hours (failures in red) and the last integrity checks (failed runs in red); each point shows its value under the pointer.
- **Security page tile under the pointer**: the open high-severity tile turned solid purple and its label disappeared; it now keeps its own background.
- **Signed out by a restart or an update: the login page says so**: a Graylog sign-in is kept in the service's memory only, so a service restart signs it out. The login page now tells the user the service restarted (or was updated, with the version now running) and asks them to sign in again, instead of showing a plain login form.
- **AI chat reminder always visible**: the line saying a model can be wrong and the numbers should be checked in Graylog now sits under the input box at all times, not only on an empty conversation.
- **Summary PDF layout**: a long timeline now continues right under its title and may break after any event; before, it moved whole to the next page and left the title alone on an empty page. A long list in a dashboard (a timeline's events, a log list) becomes pieces in one card that flows over the pages instead of one small card per row, and dashboards are drawn at 900 px instead of 1100 px, so their text is shrunk less. Sections now follow one another instead of each starting a new page (a four-line executive summary used to fill a page on its own); a section title stays with what follows it, a long table starts under what came before and runs on over the pages with its header repeated, and dashboard reports keep one page per section. A flowchart drawn left to right that would be too wide to read is drawn top to bottom, and a drawing taller than a page is cut into page-high pieces between its boxes instead of being shrunk to fit one page.
- **One name, one widening per OR list**: when a query already lists a person's fields with OR, the person's other names are added once for the whole list instead of once per clause; the step shows one note instead of the same note many times, and the query stays short.
- **No process tree for a lone process**: a single process whose parent the logs do not name is described in words instead of drawn as a "?" box and one arrow.
- **AI chat: an empty reply is asked again automatically**: when the model returns nothing (a reasoning model that used its turn thinking, a dropped stream), the question is asked again up to 3 times, the page showing "asking again (try n of 3)"; from the second try a qwen3 model is told to answer without thinking first. Only after that is the question marked as unanswered.
- **AI chat: a too-wide flowchart in the preview pane is drawn top to bottom**: a left-to-right flowchart wider than the narrow preview pane is drawn the other way round too and the narrower drawing kept, as the summary PDF already did.
- **Import dialog: no error while the target login is not filled in yet**: the capacity estimate answers "waiting for credentials" instead of an HTTP 400, which showed as a console error each time the dialog opened on a site with no stored target login.
- **Operation audit: what a user change did**: Graylog 7 changes a user by id and sends the whole user, so the record and the sensitive-operation notification showed only an id. They now name the account and what changed against its last known state, e.g. `jason · roles +Admin −Reader; email a → b`.
- **Operation audit: resource names were never used**: the cache of Graylog resource names (inputs, streams, dashboards, pipelines, users, …) was rebuilt but never put in place, so audit targets showed bare ids. Fixed.
- **Tidier e-mail notifications**: in a security or AI-analysis e-mail the "label: value" rows are now a two-column table, so the values line up; the link into jt-glogarch reads "Open incident #79 in jt-glogarch"; UTC times the AI wrote in its summary are shown in local time.
- **AI chat: scheduled questions**: a new button above a conversation saves its question to be asked again on a schedule (presets or a cron, at most hourly). Each run is a new conversation of the schedule's owner, answered as the Graylog server's own connection from Settings (nobody is signed in at that time); as chosen, a summary PDF goes to the report history and is e-mailed to the recipients, and a notification carries the start of the answer and a link to the conversation (`/ai-chat?c=<id>`, when the notification link address is set). The list shows the next and the last run with its result; a schedule can be run now, changed or deleted. Runs only while AI chat is on. Not offered to AI-chat-only accounts.
- **AI chat: a Graylog alert from a search**: a new button under an answer turns one of its searches (the same query "Open in Graylog" opens, with its streams) into a Graylog event definition: a message count over a time range, optionally counted separately per field, checked at a set interval, with Graylog notifications attached. It is created with the signed-in user's Graylog account, turned on or off as chosen, and the page links to it in Graylog; jt-glogarch never changes or deletes it. Not offered to AI-chat-only accounts.
- **AI chat: mark an answer as a false positive**: a new button under an answer lists the open security incidents of that Graylog server whose entity the answer names, and the other addresses it names. Tick what the answer showed to be a false positive, give the reason and the expiry, and each tick becomes a suppression (the ticked incidents can be closed at the same time). Not offered to AI-chat-only accounts.
- **No network graph without connections**: when no connection between two addresses is found, the AI is told that nothing is drawn, instead of being told to describe a graph the page does not show.
- **Simplified characters in zh-TW answers**: Simplified characters and mainland words a model slips into an answer or a summary report are turned into Taiwan Traditional Chinese; this also covers the text of a dashboard or diagram the model draws (html, svg, mermaid), including while it is being written in the preview pane; other code spans and code blocks (quoted logs and queries) are left as written.
- **Tidier rows and boxes**: the places a word was found under a Find fields step line up in three columns (query on one line with the whole of it under the pointer, count, Open in Graylog) and stack neatly in a narrow answer; the Identities boxes have the app's input style, and their buttons and Rebuild are as tall as the boxes and the server picker.
- **Sidebar foot**: one box with the signed-in account on the left and Logout as its right-hand button (icon only when the sidebar is collapsed or on a phone).
- **Page titles**: every page now starts with its icon and title only; the description line under the title on Operation Audit, Reports, Security Incidents, AI Chat, Content Packs, Alerting and System Settings is gone.
- **Settings cards**: Save and Test of Global OpenSearch and Restore Target Defaults now sit inside their cards.
- **Default export mode note**: shown inside the card with an icon, in the same style as the hardware sizing advice.
- **Small layout fixes**: Content Packs tables show their outer frame again; System Logs lines are brighter (every colour at least 7:1 on the dark background, slightly larger text), an info line that merely carries an `error=` field is no longer painted red, and the toolbar buttons match the height of the line-count list; the dashboard Notifications card shows each enabled channel with its logo and has equal space above and below.
- **Column sorting in paged tables**: clicking a heading in Alerting (event definitions), Security incidents and Operation Audit now sorts the whole list and then pages it. Before, only the 50 rows on screen were reordered, so page 1 did not show the first items of the list. Incidents and audit entries are sorted by the server, by a fixed set of columns.
- **Network behaviour and process trees drawn under an AI answer**: two new tools let the model ask jt-glogarch for a graph, which jt-glogarch draws on the page from Graylog's own data (the model does not draw it). Network behaviour: who connected to whom, with ports, counts, first and last seen and blocked connections, internal and external addresses coloured (jt-ipam networks and internal domains count as internal); it can centre on one address and number the connections by first seen, for an attack path. Process tree: which process started which on a Windows host, from Sysmon, Windows 4688, Winlogbeat or Wazuh (whichever has data), repeated runs folded, command lines matching known attacker patterns marked as a hint. The connection and process fields are picked from what the site really has. Wheel to zoom, drag to move, click a node for its details and its own Graylog search.
- **A name prefix no longer takes in other people**: when a search uses a person's name with a trailing wildcard (`user_name:jason*`), jt-glogarch reads which values it really matches over that step's time range and takes out, with AND NOT, the ones the identity rules call someone else (a longer name such as jason2, another mail domain, a bounce address, a pair marked not the same); the wildcard stays, so names not seen before still match. The step shows who was left out. Not done for a negated clause, a regex, a field the step lists all values of, or a prefix matching more than 50 values; it follows the identity widening switch.
- **AI chat writes Graylog queries right the first time**: the model is told, from its first call, the query forms measured on Graylog 7.2: number ranges (inclusive, exclusive, mixed, open-ended), date ranges (the tool's time range first; `timestamp` in UTC with a space, relative `now-1h`), `+` / `-`, fuzzy `~` (and why it is not for hosts or accounts), words near each other `"a b"~N`, the 32,768 clause limit, the full list of characters to escape, and Graylog's own investigation method. Find fields now says for each field how it is searched (text, keyword or number) from that Graylog's field types. A `timestamp` range written with a T, which finds nothing, is refused with the form that works.
- **AI chat asks Graylog before a wildcard or regex**: the field types of each Graylog are read once an hour, and a wildcard or regex on a number or date field (it finds nothing there, without an error) is refused with the exact value or range to use instead. A term starting with `*` or `?` is put to Graylog's own query validation, so a site that allows leading wildcards can use them. A regex starting with `^` or ending with `$` is refused: a Graylog regex always matches the whole value and those characters are searched literally, so it found nothing. The model is told to try the exact value, then a prefix wildcard, and a regex only when needed; an unknown name is looked up with a prefix wildcard first and a regex only when that finds nothing.
- **Open in Graylog for a widened search**: where a step found a word (Find fields) after an identity-widened search, the query of that place was cut at 300 characters, so its brackets did not match and Graylog refused to parse it. It is now kept whole; a query too long to keep whole gives no link and says so, and a case no longer collects messages from a cut query.
- **Security settings with the schedule off**: a note under the switch now says the analysis runs only on Run now and the other settings still apply to it. Only "every (minutes)" is locked, because Run now uses the rest; without the note the form looked half-disabled.

## [1.38.5] - 2026-12-01

### Added

- **Chart ideas under an AI answer**: besides the suggested next questions, the last answer offers three requests to draw what it found as charts, each a different kind picked for that data (a heatmap of hour against host or account, a scatter of count against distinct ports or hosts per source to single out scanners, links from sources to targets, percentiles over time, this period against the previous one, a line over time, stacked bars, countries as bars). One click asks it; the answer draws it in the preview pane. They come in the same reply as the next questions, so no extra request is made.
- **Prompt ideas on the AI chat page**: a light-bulb button left of Send opens common, useful questions by topic (security investigation, operations and outages, charts, reports and write-ups) and a few tips on asking. A click puts the question in the box to adjust the host, account or time range before sending it.

### Fixed

- **A table in an AI answer fell out of shape when a cell held a `|`**: a filter rule such as `||dns.google^` in a code span split the row into extra columns, so the header was narrower than the rows and values sat one column off. A `|` inside a code span or written as `\|` now stays in its cell, a short row is padded and extra cells stay in the last one; the chat page, the preview pane and the summary PDF split rows the same way. Text inside a code span (log content) is no longer read as bold or as a link.
- **Saving matching logs to a case showed every query as "Collecting…" for minutes**: the queries are read one after another, so most of them were only waiting. A waiting query now says so, and the one being read shows how many messages of how many it has read.
- **Chart suggestions used mainland Chinese terms, or English kind names in Japanese**: the model is given the chart kinds by name in the answer's language (散佈圖, 熱力圖, 堆疊長條圖… / 散布図, ヒートマップ…) and told the Taiwanese chart terms for its own text; suggestions in Traditional Chinese are checked for those terms, and are plain text without code marks.

## [1.38.4] - 2026-12-01

### Added

- **A table in an AI answer copies as Markdown too**: next to the existing copy button (tab-separated, pastes into a spreadsheet as cells) a second button copies the table as a Markdown table, for a ticket, a wiki page or a chat. The first row is the header, `|` and `\\` inside a cell are escaped, line breaks inside a cell become spaces, and number columns are right-aligned.
- **Dashboard warnings when archiving stops or falls behind**: a banner above the cards says when the archive disk has less free space than an export needs to start (every scheduled export is refused at its start until space is freed; completed archives are not affected), when Graylog is estimated to start deleting logs that were never archived (archives more than 36 hours behind; from the age of the index that holds the end of the newest archive and of the oldest index, in the index set with the shortest retention), or that it already has, and when nobody would receive these warnings (no notification channel enabled, or error notifications off).
- **A Graylog dashboard made from an AI answer is laid out in a tidy grid**: single numbers side by side in a short first row, other charts two per row with the same height (a half-width chart is paired with the next one), tables with four or more columns and time charts across the page, and no row that ends in an empty gap. Default chart titles name at most two metrics ("Count and 4 more by source_ip"); the table's own columns list the rest. A chart whose step found nothing (a count of 0, no rows) starts unticked and is labelled so; it can still be ticked.

### Fixed

- **A long AI question no longer gives a title cut in half a word**: the conversation title (also the default name of a Graylog dashboard made from it) is cut at the last space and ends with an ellipsis.
- **Project pages: the AI measurements name the GPU and LLM server they ran on** (NVIDIA GeForce RTX 4060 Ti 16 GB, llama.cpp), and say that a range longer than a tool's limit is read over its last hours within it.
- **Bold text in the Chinese CHANGELOG and README showed as literal asterisks on GitHub** where a bold phrase ended with Chinese punctuation followed directly by more text (or began right after a word with an opening quote mark). CommonMark does not read such markers as bold; the punctuation now sits outside the markers, and the published Markdown files are checked for it.
- **Security settings: Save gave no sign it worked, and switched-off settings could still be edited**: the result of Save appeared only at the top of the page, out of sight from the button at the bottom of the form, and saving takes a few seconds. The button now shows "Saving…" and then the result beside it (cleared by the next edit). A field that only matters while its switch is on is locked and greyed out while it is off: the interval with the schedule, the severity, count and verdict notifications with automatic AI analysis, the time with the weekly summary. The Graylog server and look-back window stay editable because Run now uses them. A custom dropdown whose select is disabled no longer opens.
- **AI chat steps failed with "field expansion for [*] matches too many fields"** when a query held a word without a field (`swap`, `"pc-108"`) and the range reached older indices. OpenSearch looks such a word up in every field and refuses an index with more than 2,048 fields; measured on a Graylog 7.2.2 site with 3,566 fields in all, a bare word ran over 24 hours and was refused over 7 days. The limit is now read once per Graylog (its field list, cached an hour) before the first query: on a Graylog over the limit every bare word or phrase is searched in `message` from the start (the same rewrite mcp_graylog applies after a refusal, so both kinds of tool send the same search), a refusal the field list did not predict is retried once that way and remembered, the step shows the query that really ran, and "Open in Graylog" opens it.
- **The model is told this Graylog's limits before its first call**: that bare words are searched in `message` here (name the field: `source:...`, `user_name:...`), and that the tools that read messages cover at most the configured hours (24 by default) while counts and aggregations cover up to 31 days. A 7-day question no longer starts with a refused message-reading step.
- **AI chat steps failed with "script_exception - runtime error" when the model grouped by `message`**: `message` and `full_message` are full text, which OpenSearch cannot group by. The field types of each Graylog are now read with its field list (`/api/views/fields`; every field Graylog cannot group lacks `enumerable`; when they cannot be read, `message` and `full_message` are assumed). A grouping by such a field is not sent: with other fields it is left out and the step says so; alone, the step returns the message patterns of the newest matching messages (the same reading as `summarize_messages`), with counts and first and last times, marked as not exact. `top_values` on such a field does the same. The model is told before its first call which fields cannot be grouped and what to use instead.
- **A tool asked for more hours than it may read failed instead of answering**: the tools that read messages (24 hours by default) and the counts and aggregations (31 days) refused a longer range, so a question about a week showed failed steps. Such a call now runs over the last hours it may cover before the end of the asked range, the result says so and points to `count_messages` / `aggregate` for the whole period, and the step and "Open in Graylog" show the range that really ran.
- **A long flowchart in the summary PDF left its title alone on a page**: one drawing taller than a page was pushed whole to the next page, leaving the title with an empty card, and ran over two more pages. A single drawing is now shrunk to fit one page with its title (a long page captured in several slices keeps its page breaks).
- **A step's search could repeat a condition** (`message:order AND message:order`) when the word a field search located was already the step's own query; the repeated condition is now left out.
- **The check after an empty result suggested a wrong query**: a word with a hyphen was tried unquoted in another case (`Pc-108`), which text fields split into `pc OR 108`, and reported 1,228,044 matches. Such words are now tried as quoted phrases; the check also follows the field limit above.

## [1.38.3] - 2026-11-29

### Changed

- **ATT&CK mapping checked against ATT&CK v20.1** (it had been checked against v16). v19 split Defense Evasion: TA0005 is now Stealth and TA0112 Defense Impairment is new; T1562 Impair Defenses was revoked by T1685 Disable or Modify Tools, so "Log source went silent" now maps to T1685 (Defense Impairment). Names in all three languages; the other techniques (T1110, T1078, T1021, T1595, T1190, T1071, T1498) are unchanged. Techniques are worked out when an incident is read, so older incidents show the new mapping too.
- **Chinese answers, summaries and incident analyses are told to write Taiwan usage only**; models sometimes used mainland China terms. The zh-TW prompt of AI chat, the summary PDF and the incident analysis now ends with one rule: Traditional characters only, Taiwan terms, no mainland China terms, full-width punctuation with a half-width slash, a list of common pairs (記錄 not 日誌, 磁碟 not 盤, 停止送出記錄 not 靜默 …), and log text, field names and queries quoted unchanged.
- **Project pages**: a shorter top bar on every page (AI chat reached from its section), the AI chat page's set-up, asking and taking-further sections laid out again, the FAQ names OpenAI (ChatGPT models) and Google Gemini through the OpenAI-compatible type, the architecture diagram says 8 notification channels and shows the case evidence folder, the boundaries read one line each, and the home page no longer promises old data back "in minutes" (restore time depends on volume).
- Wording: 背壓 (backpressure) is now 負載保護 in Chinese text (TCP's is 流量控制), and the terminology checks refuse it.

## [1.38.2] - 2026-11-28

### Fixed

- **A Graylog dashboard made from an AI answer opened its widgets at "5 minutes ago"** although the dialog asked for 1 day. Each widget and search type now carries the chosen range itself (measured on 7.2.2: widget, search type and query all read back `relative 86400`).
- **The AI said a source had "no blocked records" after `message:blocked` returned 0** while `action:Blocked` held 35,544 that day (log4). The prompt now says keyword values are case-sensitive, that a state such as blocked is usually a field value, and that 0 on `message:X` only means the text lacks X.
- **A long AI chat answer failed with "LLM response too large" and was lost** (an HTML dashboard after twelve minutes of writing). The 4 MB limit counted the bytes of the stream, and a streamed reply is mostly envelope: measured on a llama.cpp model server, 234 bytes per chunk carry about 2 characters, so the limit stopped a reply after about 37,000 characters of reasoning and answer. A streamed reply is now limited by the text it keeps (4 million characters); the bytes read only stop a server that keeps sending without end (256 MB). Plain replies keep the 4 MB limit.
- **AI chat said "thinking" for minutes while the question was waiting in line** (while another request held the model server's only slot). The 60-second waiting notice (1.35) never appeared: measured on a llama.cpp model server, a queued request receives an empty chunk at once (`role: assistant`, no text) and then a keep-alive line every 10 seconds, and any chunk counted as the model having started. Only a chunk carrying text, reasoning, a tool call, a finish or usage counts now.

- **Every Japanese PDF report was about 14 MB larger than the same report in Chinese** (16 MB vs 2.6 MB). The header and footer text is stamped with a CJK face, and PyMuPDF cannot cut Noto Sans CJK (CFF outlines; "format error: Index bounds") down to the glyphs used, so the whole 13.7 MB face went into each file. The stamping face is now an installed one PyMuPDF can cut that also has every character of the header, title and date (checked once per font file): a Japanese page's bands are now 65 KB. A Japanese report on a site whose header text is Chinese gets WenQuanYi, since IPA Gothic has no 內 or 哪 (the first try drew boxes there). Reports in other languages and the tiled watermark are unchanged.
- **A diagram the model wrote with a syntax error showed Mermaid's own error picture** (a bomb and "Syntax error in text"). Three layers now: (1) the model is told that a timeline uses the colon as its separator (a real diagram put times such as 23:12 inside events) and that flowchart labels with punctuation go in quotes; (2) a diagram is drawn as written, and only when that fails the usual mistakes are repaired in the browser (a colon between digits in a timeline, an unquoted flowchart label with punctuation, a quote inside a label written as \" instead of #quot;) and it is drawn again, with a note that it was repaired: that real timeline now draws; (3) when that fails too, the chat page asks the model once to fix the diagram (a visible question; only the newest answer, once per diagram, never for the answer to such a request), and the preview says in the reader's language that the diagram cannot be drawn, with the reason and the source. Each diagram is drawn on its own, so the ones beside a broken one still draw. The repairs apply in AI chat, the live preview, case evidence and the summary PDF.
- **Long flowchart labels were cut off at the box edge under display scaling** (seen at 133 %; Windows at 125 % or 150 % is the same). Mermaid 11 wraps a label only when it measures exactly its 200 px maximum; under browser or system scaling a long label measured 199.99 px, stayed on one line and ran past its box (12 to 29 labels per diagram in six real flowcharts). The preview now wraps at the maximum whatever the measurement, so the box grows to fit; this applies wherever a diagram is drawn (AI chat, live preview, case evidence, summary PDF).
- **"Open in Graylog" left out conditions the step searched with.** A link was built from the step's `query` alone, so `find_fields` with `word=oom` opened `*`, an mcp_graylog step filtered by `streams` opened every stream, and a query mcp_graylog had rewritten to `message:` (OpenSearch's 2048-field limit) opened the version that fails on such a Graylog. One function (`graylog_tools.call_search`) now builds the search a step really ran: query AND stream ids, as rewritten; for a word the tool looked for, the fields it was found in (field-scoped, each also with its own link) or the word itself. Streams go in Graylog's own `streams` URL parameter, so its stream picker shows them (measured 7.2.2), and the step names them; a stream given by name is resolved to its id before the call (as mcp_graylog does), so it links too (a record from before, by name only, gets no link and says why); event tools and `read_result` get none (their query is not a message search). The step shows, copies and exports (Markdown) that whole search, and a case saved from the conversation fetches the messages of the same search. A condition added to a query with OR is bracketed (`a OR b AND c` reads as `a OR (b AND c)`), which also fixes the ready queries of `find_fields` and the zero-result hints. A step that searched everything (`*`) opens an empty Graylog search: Graylog's search bar marks `*` and `*:*` as a query parsing error although the search runs (measured 7.2.2); incident links follow the same rule.
- A flowchart label holding a long token without spaces (`event_category:authentication`) still ran 1 px past its box under display scaling; it now breaks inside the token. All six of those flowcharts measure 0 labels past their box at 133 %.
- **Summary PDF, query reference: a message list read "0 rows"** beside a table of five messages on the same report (its lines are kept under `messages`, not `rows`).
- **A question that ended without an answer left no reason in the service log** (a question in Japanese showed "no answer" and the log was silent): the reason is now logged as `AI chat ended without an answer` (a stopped question is not).
- **Save as investigation stored the same query twice** when the model ran it twice a few seconds apart ("last 24 hours" twice: three queries, 10,000 messages of `*` among them, saved twice each). Runs of one query whose time ranges overlap become one item over both ranges.

### Changed

- **A query that found nothing says so in the list of queries.** A step whose count or row total is 0, or whose word was not found, has a dashed, quiet card and a "No data" tag, so nobody opens Graylog to find an empty page. Only what the step recorded decides it: an older step without that information looks as before.
- **Dashboards the AI writes look like jt-glogarch.** The prompt used to ask only for "a light/dark colour scheme", so each dashboard picked its own colours, thick coloured card borders and badges. It now gives the UI's own values for the page's theme: font, page and card colours, border, 10 px radius, shadow, text and label colours, the accent, the danger/warning/success colours as tinted pills, table head and row lines, chart series and grid colours; no gradients, no emoji.
- **mcp_graylog 1.13.0** taken in whole (commit ae1d745, sha256 df042e13…): exact source distribution and totals by one aggregation, `aggregate_logs`, zero-result hints, `discover_fields`, notification titles masked. Its two new tools are not offered by default (our `aggregate` and `find_fields` do the same); an administrator can tick them, and their links follow the rule above. The three opt-in statistics tools stay opt-in until measured again.
- **Pages: a page of its own for AI chat** (`ai.html`): what it does, how a question is answered (diagram), all tools with their names as the UI shows them (read from the UI's translations, so they cannot drift), setup, how to ask, reading an answer, dashboards / summary PDF / previews / cases, MCP, safety, models and a FAQ, with full-size screenshots taken from a real conversation in each language. Reached from the menu ("AI chat guide") and a button in the AI chat section of the home page and of How it works.

- **AI chat finds the fields before it filters**: a new tool `find_fields` lists the fields of the matching messages, the exact value counts of state-like fields (action, status, outcome...) and where a word appears (field, exact value and case, a ready query with its count); and a query that finds nothing is checked before the model reads it (`zero_result_hints`: unknown field with similar names, wrong case with the real value, a word that is a field value, the values a field really holds). Measured on log4: message/source analysed, every other string field a keyword matched whole and case included. The tool list on the page names it in all three languages and marks it as a jt-glogarch tool (it read as an mcp_graylog tool), and the three opt-in statistics tools now have names too.
- **/security look, second pass**: the status card is a header line plus three equal tiles; Settings, Coverage and ATT&CK open one at a time and drop down into place; analysis settings are grouped (schedule, notifications, incidents, AI analysis, weekly summary, detections) with no wrapped labels and a save bar that stays in view.
- **Sigma tabs say installed vs installable**, the installed rules can be filtered (search, log source, level, state incl. "fields missing in Graylog") and paged, a rule whose fields Graylog never saw names them, adding from the library stays on the library, its source menu shows installed/total, and the package in use is shown large with its download settings as cards.
- **Risk ranking links to the evidence**: the incident count and an Incidents button open that entity's incidents, "Open in Graylog" searches `field:"value"` over the span of its incidents.
- **Operation Audit**: both tabs share one layout (tabs, then the 24-hour cards, then a filter card); the dashboard's hardware sizing card lays its resources out as tiles; the AI chat bar uses filled tints; AI settings sections light up as a whole strip on hover; the Graylog dashboard dialog's chart rows line up; "Turn on AI chat" explains what it switches.
- AI chat: the button that folds the conversation list now has a border like the buttons beside it, in both themes and when the list is folded.
- AI chat: the waiting notice now reads "Waiting in line for the model server: it has not started on this question yet".
- AI chat: the model name in the bar above the conversation lost the tails of q, p and _ and the tops of f and l ("qwen3.8-flash" read "awen3.8-tlash"); it is shown whole now.
- Security Incidents: the status card at the top is a strip of labelled items (analysis state, Graylog, last run with its status badge, next run, open high-severity incidents of the last 24 hours as a large number) instead of one wrapped line with a "·" left dangling at its end. The number opens the incident list filtered to open, high, last 24 hours. A wrapped line never starts with a divider; on a phone the items form two columns.
- Security Incidents → Sigma rules: "Sigma rules" and "SigmaHQ rule library" are two tabs with their counts instead of two cards one under the other, so the page no longer needs a long scroll; the last tab used is remembered, arrow keys move between them, and adding rules from the library switches to the rules tab, where they wait to be enabled.
- Security Incidents → Sigma rules: the Enabled column is a switch that stays on one line (it wrapped as 已啟 / 用).
- Security Incidents → Investigations: "Save as investigation" in AI chat now keeps everything the conversation produced as separate evidence items that open on click (before, only the conversation was kept, as raw Markdown): the conversation rendered like the chat page, each HTML dashboard / Mermaid diagram / SVG in the same sandbox as the chat preview, the queries the AI ran with an "Open in Graylog" button, and the summary PDFs made for the conversation (copied, SHA-256 compared). The case keeps its own copy: deleting the conversation or the report does not take it away. The timeline now just says who saved which conversation with how many items; a case saved before shows its old note rendered instead of raw Markdown.
- The log messages that matched each query are saved with it: the same query and absolute time range, fetched again in the background through the signed-in user's own Graylog session, one `.json.gz` per query plus a manifest, each with its SHA-256. At most 10,000 messages per query and 50,000 messages or 50 MB per save; an item that hit a limit says so. A query with more matches keeps the oldest half AND the newest half (for example 100,000 matches), so the start and the end of what happened are both in the case, and says which span in between was left out. **Save every message** (per item) reads all of them in the background: at most 1,000,000 per save, 2 GB of evidence per case and never below 1 GB of free disk (refused up front with the reason, or stopped and kept as far as it got), with the API export's backpressure guard and pacing (Graylog 7 keeps each result 5 minutes: 100,000 messages held at once is about 1 GB of its heap), one per Graylog server, progress on the page, a pause notice, Cancel (audited `security_case_evidence_full_save` / `_full_cancelled`); a restart drops the half-written file. Each logs item also names the archives that hold its time range (an archive holds every message of its range, not only the matches) and whether they cover it without a gap. Files live in `case-evidence/` next to the database (folder 0700, files 0600, never on the archive path, kept out of git and preserved by `upgrade.sh`); log text is written to those files only, never to a log line, the audit or a job note. Downloads are audited (`security_case_evidence_downloaded`). The case's Markdown report lists the evidence.
- Upgrade: `upgrade.sh` now also keeps `jt-library/` (a site's own content packs) git-ignored before its git steps, as it did for config and the database.

## [1.38.1] - 2026-11-27

### Fixed

- **Dashboard blocks in the summary PDF showed at twice their size** (the shot is taken at 2x and was shown at its pixel width): a block is now as wide as it was on the page, scaled down to its card.
- **From-to rows too short to see on the whole span** (nine connections of a few seconds over three hours) were still drawn as dots: they are drawn as a timeline in time order with each duration, in the chat and the PDF.
- The date picker keeps working when the browser refuses storage (private mode).
- **Summary PDF cover:** the source line names the Graylog version ("log4 (Graylog 7.2.2)", as on the dashboard reports); the inference host is shown without its port.
- **Report covers have no BETA badge any more.**
- **The light theme previews a dashboard light:** one the model wrote for the dark theme is turned light once it has drawn (the summary PDF's conversion); the dark theme shows it as written.
- **Record lists go into the summary PDF:** a lookup that listed the records themselves (the answer's "one per line" table) is asked again with the same query, time range and fields and becomes a table, oldest first; before, only counts and breakdowns were in the PDF. Not offered in the Graylog-dashboard dialog (no aggregation widget for it). Covers mcp_graylog's `get_log_sample` / `search_logs_paginated` as well as `sample_messages`.
- **Pages:** the separate archive host is listed first as the common and recommended deployment; the same-VM layout is marked "not recommended". Text that was wider than its box in a diagram is squeezed into it, and `scripts/pages/check_diagrams.py` now also fails on that.
- **A pair of narrow cards fills the full width** (two inline-blocks at 48.8% left an empty strip on the right): a section's cards are one flex row.
- **The summary dialog's look defaults to the AI chat look** until the user picks another one; opening the dialog no longer counts as a choice (older versions stored whatever was showing, so a report picked by default stuck).

### Tests

- Behaviour tests instead of source checks for the 1.38 features: a dark dashboard taken apart in a real browser and turned light, the date picker clicked in a real browser, the loading row in a real browser, timelines (events / columns / bars / too-short bars), block layout through the report builder, the webhook against a real HTTP receiver that checks the HMAC, the operation-audit tiles through the API, Sigma select-all's left-out counts, a readable name for every AI tool in all three languages.
- `scripts/ai-summary-live-check.py`: a real summary PDF from a real conversation on the running host, against a copy of its database (release check from now on).

## [1.38.0] - 2026-11-27

### Added

- **Standard webhook notification channel.** Every notification can also be POSTed as JSON (`source`, `host`, `title`, `message`, `time`) to any URL. With a signing secret, each request carries `X-JT-Timestamp` and `X-JT-Signature: sha256=<HMAC-SHA256(secret, timestamp + "." + body)>`, so the receiver can check it came from jt-glogarch; TLS verification can be turned off per channel. The URL and secret are masked in the UI, kept when saved masked, and the URL passes the same SSRF check as the other channels. Goes through the one channel list, so "Send test" covers it.
- **Operation audit: four tiles on jt-glogarch's own operations** (actions, users, failed logins, important changes in the last 24 hours, each with an hourly trend), like the Graylog tab.
- **Date picker of our own** instead of the browser's: month view, time fields, Clear / Now / Done, light and dark themes. The real input keeps its value format, so every filter and dialog works as before.

### Changed

- **Look of the web UI, after jt-waf-mgr (light theme):** a light sidebar with a plain grey current-page row, the page on a blue-grey ground, white cards with a hairline border and soft shadow, pale table heads, outlined secondary buttons, rounded fields with a focus ring. The dark theme keeps its palette.
- **Tables show "Loading" with a spinner** until their rows arrive (an empty table looked like data had gone); a table nobody fills says "No data" after 30 seconds.
- **AI summary PDF:** a dashboard the model wrote is taken apart into its blocks (tile rows, charts, tables, the headings between them), one card each, narrow blocks two to a row, a block taller than a page shrunk to fit, so no block is cut at a page end; a dashboard written for the dark theme is turned light first. Findings are plain document cards ("1." before the title, no coloured edge or badge). The cover row "LLM server" is "推論主機" in Chinese.
- **Timelines are drawn by what the table holds:** from-to rows as bars (as before), named events with one time as a real timeline in time order, a number per time as columns. Before, one-time rows were dots that read as a scatter plot. Same in the chat and the PDF.
- **AI chat:** lookups show readable tool names; the tooltip gives the tool's own name and whether it is jt-glogarch's own (Graylog aggregation API, own data) or the embedded mcp_graylog (Graylog REST API).
- **SigmaHQ library:** "select all matching" says how many it left out and why (already added / cannot be converted), and a legend explains the struck-through red fields (Graylog has never seen the field, so the rule cannot match until it is parsed or mapped).
- **Security incidents:** the "external" and "TI" tags are one size and on one line.
- **Report history:** "Verify" is a button with an icon.
- **Slashes in Chinese and Japanese text are half-width** (`/`) across the UI, notifications and reports.
- **Pages:** "How it works" page with architecture and flow diagrams, layout after jt-waf-mgr's pages (generated by `scripts/pages/build.py`); diagrams without crossing lines or labels on lines; the two export step strips line up; supported systems "Ubuntu 24.04 or newer, Debian 12 or newer" (also in the READMEs).

## [1.37.0] - 2026-11-27

### Added (AI chat)

- **Create a Graylog dashboard from an answer.** An answer whose queries can be charts (counts, top values, breakdowns, trends) gets a button that lists those queries as charts: give the dashboard a title, pick a time range (last 8 hours, day, 7 days, 30 days or custom), choose which charts go in, their titles and chart type (line, area, bar, pie, table, number). jt-glogarch builds the Graylog views JSON itself from the queries the answer really ran (the model writes none of it) and creates the dashboard with your own Graylog session, so Graylog's permissions apply and the dashboard is yours until you share it. It only ever creates: nothing in Graylog is changed or deleted. Charts over time use Graylog's automatic interval for the range picked. Other parts of an HTML page the model drew are not carried over, and the dialog says so. Audited (`ai_graylog_dashboard_created`, or `_failed` with Graylog's reason). Measured on Graylog 7.2.2 and 6.3.15: the dashboard opens in Graylog with every widget drawn, and its number widget equals jt-glogarch's own count.
- **Summary report (PDF) of a conversation.** A button in the conversation's header makes a PDF with the existing report engine (same cover, table of contents, page numbers and Chart.js charts as the other reports, in English, Traditional Chinese or Japanese): the model writes the title, a summary, findings with the reasons, recommendations and limitations as one JSON object; the charts are the conversation's queries asked again from Graylog as you, placed under the finding they support, followed by an appendix of every query with its time range. Every number and address in the model's text is checked against the conversation and the data, and what is not found is listed on the first page ("check before use"). If the model cannot write the text, the report still has the charts and queries and says why. It runs as a report job (progress, cancel, Job History) and lands in the report history with its SHA-256.
- **Timeline from a table.** A table in an answer whose cells hold times (a start, and an end when there is one) gets a "Timeline" button that draws it under the table, from the table's own values: bars from start to end, points when there is no end, round time steps, both themes. The model is told to give events in time order as such a table.

- **The summary report, further work.** Pictures the conversation drew go in too: Mermaid diagrams (sequence, flow ...), HTML dashboards and SVG drawings are drawn exactly as the chat's preview draws them, in a headless browser that is offline with every request refused, and placed as images (a long dashboard is cut between its widgets); a table with start / end times becomes a timeline. The model names every chart by what it shows and marks the key facts, which are highlighted; times it copies in UTC / ISO form are turned into short local times by the code (`11/26 08:00–23:13`), not by the model. Sections have formal names (Key findings, Supporting charts, Recommended actions and limitations, Query reference), findings are numbered cards, counts sit two to a row, tables keep numbers and addresses whole with readable column names, a week with one busy day draws every day (empty time buckets read 0). "Look": the dialog borrows an existing report's cover logo, header logo, colours, author and watermark. The cover can name the LLM server and model (AI settings, on by default). The dialog says the window can be closed (the job keeps running) and where the PDF lands; the job says what it is doing now (asking Graylog again chart n of m, waiting for the LLM server, the model thinking or writing n characters, drawing, rendering), and the model's answer is streamed, so a long one no longer hits the request timeout.
- **AI settings:** five cards (General, LLM servers, Limits, MCP, mcp_graylog), each folding from its title (kept per browser), each with Save. **Chat page:** the open conversation is tinted so it no longer matches the group bands; chip text centred on its icon; the server picker is square-cornered; timeline tables are asked for in local time.
- **Report editor:** a close button in its title bar. Cover labels: "資料期間", full-width colons in Chinese and Japanese.

- **Saved as an investigation case.** A button in the conversation's header creates a case (title and severity asked) whose timeline holds the conversation: questions, answers and the queries with their time ranges, in plain text; a whole dashboard page is left out with a line saying so. `/security?case=N` opens it. Audited (`ai_conversation_to_case`).
- **The summary report's own look** in the AI settings (a sixth card): cover logo, logo height, header logo, cover top text, author, header text, brand colour and watermark (text, size, direction, server / IP / time), the report editor's own fields. The summary dialog uses it by default ("Set in AI settings"); another report's look or none can still be picked. The cover names the model and, on its own line, the server software and where it runs (`llama.cpp · host:port`, `Claude API`). Key facts are bold in the brand's dark tone (no coloured blocks), at most two or three per paragraph. A count left alone in its row takes the whole width. The report history shows the summary's title.
- **Every dialog has a close button in its title bar** (it used to sit in the corner under the sticky title, or was missing on four dialogs); added at load from the dialog's own close action, so new dialogs get one too.
- **Labels centred on their icons by the glyphs**: chip and switch labels use CSS `text-box` (trim to cap height and baseline) where the browser has it; the measured shift is now taken from the page's real layout (the canvas-only measure pushed text the wrong way with Noto Sans CJK).
- **Font:** the UI's font list includes Noto Sans CJK TC / JP (Source Han Sans, what Linux installs), so a Linux browser no longer falls back to WenQuanYi; the Pages screenshots were retaken with it.

- **Security incidents list:** filters by detection, time range (24 hours / 7 / 30 / 90 days) and text (source, target, detection or a Sigma rule's title); an Export menu with CSV, Excel (.xlsx), OpenDocument (.ods), JSON and Markdown, all following the filters (the spreadsheets are written by the standard library: log text is always a text cell, never a formula; audited with the format). Each row has a severity edge, the status is a coloured pill, the detection bold, and the action buttons are one block of a fixed width (icons in equal cells over Acknowledge / Close in equal halves). The export button and the filters share one height.
- **The AI summary PDF is named after its title** (`<title>_<time>.pdf`).
- **Six more Jason Tools packs ship in the library** (each approved for publication): FortiADC, FortiWAN, Proxmox VE, Microsoft DNS Server, NetFlow and PCAP 封包分析 (PCAP packet analysis), with their install / upgrade / uninstall guide notes; 13 in all.
- **Pages:** the project logo beside its name in the header; the languages are one menu; the installation section moved to the end of the page; the shipped packs are a titled card of name chips.

### Changed

- **Charts come from the queries an answer really ran.** Recorded tool calls now keep list arguments (`group_by`, `metrics`) as lists; older answers, which stored them as text, still make charts. One shared layer (`glogarch/ai/charts.py`) turns calls into charts for both the dashboard and the PDF, so the two agree.
- Report template: text sections and text cards; tables show times in the host's local time.

### Checked (Graylog changelog)

- Graylog 7.2.0 truncates certificate common names to 64 characters. Measured on 7.2.2: a 93-character client certificate principal (the longest jt-glogarch can make) is issued whole and logs in to the Data Node's OpenSearch under its full name, so nothing changes.

## [1.36.1] - 2026-11-27

### Changed

- **Security Incidents list reads cleanly.** Fixed column widths (the window column takes the rest), the search / AI / suppress / case buttons are icons of one size with the AI verdict as a coloured dot (its word in the tooltip), only Acknowledge and Close carry words, and first / last seen show the date over the time (the time zone in the tooltip).
- **Security overview.** The daily chart is drawn at the box's own width (one unit = one pixel), so it is a third of the height it was and its labels are the page's size; the legend sits in the title row. The four tiles are one height with the number in the middle line; open incidents by severity are equal counters; the ranking lists line up.
- **ATT&CK in Chinese and Japanese.** Tactic and technique names show this tool's translation with MITRE's official English name under it (MITRE publishes English only; the page says so), in the overview ranking, the coverage matrix and the technique chips. The matrix lists one detection per line with its state in a column of its own.
- **Settings, Coverage and ATT&CK panels** have their own Collapse button, and the bar button stays pressed while its panel is open.
- **Sigma: select all.** The SigmaHQ library list selects every addable rule on the page, then offers "select all N matching the filter"; adding goes in batches of 100 with progress, every rule still added disabled. The Sigma rules list selects all and enables or disables the selection, stopping at the per-run limit (`sigma_max_rules`) and saying how many were left off. Sigma levels sit under their badge in every row.
- **No English flash.** Text waiting for translation is no longer painted: it shows once the page is translated (right as the script loads, not after every other script), and on its own after 1.2 s if the script never runs.

## [1.36.0] - 2026-11-26

### Added (AI chat)

- **Statistics and summaries are computed by jt-glogarch, not by the model.** Two new tools: `aggregate` groups by up to 3 fields (or time buckets) and returns count, distinct values, min/max (first/last seen), sum, average, latest, percentiles per group, all computed by Graylog over up to 31 days, nothing sampled; `summarize_messages` reads up to 10,000 of the newest matching messages and returns their patterns (times, addresses, ids and numbers replaced, lines that differ in one word merged), each with a count, first/last time, top sources and one example. The model is told to let the tools count and never to pull messages to count them. With a local model on a test Graylog, one question about failed logins per account (count, distinct source IPs, first and last time) took one `aggregate` call and 37 s, and the patterns of 391 messages came back as one SSH template.
- **A result too big for the model is kept and paged, not cut.** Until now a tool result over 12,000 characters was cut there, and the model read half a JSON document without knowing what was missing. Now it gets the rows that fit, the total, and a summary of every column of the whole result (distinct values, the most common ones with counts, min/max of numbers); `read_result` reads more of it (a page, the rows where a field has a value, sorted, or counted by one column) without asking Graylog again. Kept results stay in memory for 30 minutes, for the same user, channel and Graylog server only, and are never written to disk.
- **Graylog's and OpenSearch's limits are respected.** Time buckets are made coarser when there would be more than 500, a breakdown over more than 10,000 rows is refused with what to change (OpenSearch stops at 65,535 buckets), paging past Graylog's 10,000-message window is refused, and a Graylog request that times out says to narrow the range or the query.
- **Budgets follow the connected model.** jt-glogarch asks the LLM server how much it can take (llama.cpp `/props`, vLLM and others `/v1/models`, LM Studio, Ollama, the Claude Models API; or set it per server) and sizes the answer length, how much of each tool result, how many earlier turns and which tools go into one request: a small model gets fewer tool definitions and smaller pages, and the chat stops calling tools and answers when the context is nearly full. The progress line shows the model and its context.
- **Long conversations.** The newest turns that fit a quarter of the context are sent again, each earlier answer with the queries behind it (so a follow-up can reuse or narrow them); older questions are listed in one line each.
- **Loops are stopped.** A model that repeats the same reasoning is stopped mid-stream (its slot is freed) and asked once to call the one tool it needs or answer; a second loop ends the answer with a message. An answer that starts repeating itself is cut at the repeat. The same tool called again with the same arguments is not run again, and after two such rounds the model is asked to answer.
- **Several LLM servers, including the Claude API.** Settings now hold a list of LLM servers, each with its own type, URL, model, key, timeout, context and token limits; one is the default (incident analysis uses it), and the chat picks the server per question (remembered per browser). The type "Claude API" uses Anthropic's official SDK (`anthropic`, now a dependency, imported only when such a server is used): streaming, adaptive thinking shown live, the server-side refusal fallback where available, Claude's own turns sent back unchanged. Like any server outside the private network it needs "Allow an external LLM", which is audited. An existing single-server configuration becomes the first server on its own, and a save writes the default OpenAI-compatible server back into the old fields, so an older version still finds it.
- **Token limits per user and per server.** Besides the site-wide daily and monthly limits (unchanged), each user and each LLM server can have its own; usage is recorded by user and server, and the conversation list shows the site's and your own use.
- **Preview pane for pages and diagrams the model writes.** Ask for a dashboard and the model writes one HTML page (it is told to use Chart.js, which the preview provides); a Mermaid diagram or an SVG works too. A "Preview" button above the block opens it beside the conversation, or across the whole chat area, in a new tab, or as a download. The page runs in a sandbox: an opaque origin with no cookies, no access to jt-glogarch or this page, and no network at all (checked in a real browser: cookies, fetch and the parent page are all refused). Mermaid 11.4.1 is bundled (MIT, listed in the SBOM).
- **Conversation list:** folds away to a narrow column, its groups (Today, Yesterday, ...) are bands that fold, and up to 5 conversations can be pinned at the top (a pinned conversation is not removed by the retention days).
- **A switch under the question box** chooses whether the model's thinking is shown while it works or folded by default.
- **Stopped questions say so.** A question stopped before it was answered shows "Stopped" under it, also after the conversation is opened again, and the model is told it was stopped so it does not answer it unasked.
- **Long code blocks fold.** A code block over 15 lines starts folded with "Expand (N lines)"; the reader's choice is kept while the conversation is open. A block being written stays a few lines tall and shows its newest lines.
- **The preview opens by itself and follows the answer.** When the model writes a page, the preview pane opens as soon as there is something to show and reloads behind the visible page every few seconds while it is written (a diagram or SVG once its block is complete); the stored page replaces it when the answer is done. Closing the pane keeps it closed for that answer. The pane's left edge can be dragged to share the width with the chat (kept per browser, double-click resets).
- **Markdown preview.** A ```markdown (or ```md) block gets Preview too: rendered escape-first in the same sandbox (headings, lists, tables, code, links to http(s) only, no images loaded), with a Mermaid diagram inside it drawn; Markdown and Mermaid previews follow the page's light or dark theme. The preview's header now matches the conversation's.
- **The finished page opens however the answer arrives**: from the stream, from the poll that follows an answer after the page was left, or from reading the conversation again after a proxy cut the stream (it only opened from the stream before).
- **While a page is written** the preview shows a translucent "Writing…" spinner over it; the width handle sits in the gap between the chat and the preview; small labels next to icons and switches are centred on the glyphs, measured for the platform's own font; the AI limits are three to a row.
- **Your own messages are dark bubbles with white text, and the suggested next questions are tinted** so they stand out.
- **Older conversations:** the list shows the newest 50 (pinned ones on top, not counted) and a "Show older conversations" button reads 50 more each time.
- **Dashboards follow the page's theme.** The model is told whether the user's screen is light or dark and to colour the page the same way.
- **Longer replies on models with a big context.** A reply may use a quarter of the context the LLM server reports (65,536 tokens on a 262k llama.cpp) instead of a fixed 8,192, so a whole HTML dashboard no longer needs continuations; an unknown context keeps 8,192.
- **How long each lookup takes.** While the AI queries Graylog, the progress line shows that lookup's own running time beside the answer's; each lookup that finishes stays listed with what it took and what it returned ("aggregate took 1.2 s · 5 rows"), and the query list under every answer shows each lookup's time.

### Added (Reports)

- **An on/off switch per report** in the list: off, its schedule does not run (Generate still works). The column that showed the same state under the wrong heading ("Default") is gone, and saving a report from a client that does not send the state keeps it instead of turning the report back on.

### Added (content packs)

- **Three more packs in the Jason Tools library:** SQL Server (rev 3), Windows 登入事件 (Windows logon events, rev 1) and Synology NAS (rev 3), each with its translated guide. SQL Server and Synology are the revisions with the claim gate, so they never parse a record another pack already took. Each of the three was approved for publication by name.

### Changed

- **A scheduled OpenSearch Direct run waits for an unreachable Data Node.** If the Data Node cannot be reached (restarting, a network blip), the run tries again after 1, 2 and 5 minutes before archiving through the Graylog API; a certificate that is refused still gets one new certificate at once, as before. The fallback notification says how many tries were made and how long it waited, and what to check for each case. Tested against a real Data Node stopped and started during the wait. Manual exports do not wait.
- **Login page:** the project logo sits above the name and the version number is gone (also in the setup wizard; the sidebar still shows it), its lines brighter and a little thicker so they read at small sizes; the note under the form is a reminder on its own row, and the language list and the theme button (which now also names the theme it switches to) are the same height and centred under it.
- **Hardware Sizing card is easier to read.** One row per resource (this host, recommended, Enough / Not enough), the archive disk with a bar of how many months it holds against the retention, and below that only what needs doing.
- **AI settings: the LLM server card lines up** (fixed columns, one-line labels, hints under the boxes), and the list of finished lookups under the progress line lines up in columns.
- **Reports are no longer marked beta.**
- **Collapsed sidebar: the icons are centred** (the hidden labels still took a gap and a border pushed them aside), and the "Graylog Open Archive" line sits right under the name.

## [1.35.0] - 2026-11-23

### Added

- **AI chat suggests what to ask next.** Under the latest answer, 2 or 3 follow-up questions (narrow it down, another time range, the accounts or hosts behind a number); one click asks it. They come in the same reply (no extra request, so no extra wait), are never shown as part of the answer, are kept with the conversation, and are left out when the answer was cut off. A model that does not write them simply shows none.
- **AI chat says when the model server has not started on the question.** When the model server sends nothing for 60 seconds (a server with one processing slot busy with another client's request, or still reading a long prompt), the progress line reads "The model server has not started answering yet (it may be busy with another request)" instead of "thinking", and returns to the step it was on as soon as the server starts. Only for streamed replies: a plain request gives nothing to measure.
- **AI chat: opening the list of queries brings it into view.** A click on "N queries" under an answer scrolls the thread so that line sits at the top and the list reads downward from there.

- **AI chat and /mcp can read Graylog alerts.** mcp_graylog is updated to 1.12.0 (taken whole, unmodified), whose five new read-only tools are offered by default: event definitions (list, one in full, with schedule and last run), triggered events over a time range, the messages behind one event, and event notifications. Notifications come back with only which settings are set: never recipients, URLs, tokens, passwords or headers, and e-mail addresses, URLs and IPs in their descriptions are masked (checked against a Graylog with 8 notifications and in the end-to-end test, which puts a token in a notification URL). Searching triggered events reads the events index, not messages, so it may cover 31 days instead of the 24-hour limit for tools that pull messages. 1.12.0 also answers log statistics and level analysis by aggregation, stops retrying endpoints Graylog does not offer, and no longer sets up logging or a log file when imported.
- **Field mapping for the built-in detections.** The detections were written for GIM field names (`event_category`, `source_ip`, `user_name`, ...), which is what the Jason Tools parsing packs write. A site whose logs keep these things under other names saw every detection as "no data". Security → Settings → Field mapping now says, per site, which Graylog query selects failed and successful logins, IDS alerts that were not blocked and web attacks, and which fields hold the peer address, the account, the host, the alert name and severity, the path and the site. An empty box keeps the default, so a site that sets nothing runs exactly the same searches as before. The detections, the AI analysis of an incident (its evidence), the coverage on the page and the machine-account exclusion all read the same mapping. Export and Import move a mapping to another site; saving it is audited.
- **Find fields.** For each group, the button looks at the last 7 days of matching events in Graylog: it samples events from up to 8 hosts, lists the fields that could hold each item (by name and by what the values look like) with examples and the exact number of events that have each one, and says how many events have none of them and which Graylog input they come from: those events need a parsing rule, which no mapping can replace. It only reads; nothing changes until you save. On a production Graylog it found the peer of 42% of the failed sshd logins in `sourceip` and the account in `user` (an older extractor), and showed that the other 58% came from one input with nothing extracted at all.

- **The export and schedule dialogs say when a small Graylog heap limits an API export.** Graylog keeps every API search result in its heap for 5 minutes, so on one Graylog the heap sets how fast an API export can read: measured at about 200 records/s per GB (3 GB: 622/s; 1.5 GB: 281/s, with full garbage collections and pauses). With Graylog API mode chosen and a heap under 4 GB, the dialog shows this Graylog's heap and the rough speed (1 GB: about 200/s, 17 million a day) and suggests OpenSearch Direct or more heap. The Hardware Sizing card shows the same line when the default server's exports use API mode. The heap is read from Graylog (`/api/system/jvm`, read-only) at most every 10 minutes; nothing is shown when it cannot be read.

### Changed

- **AI chat shows the model's thinking as it is written.** A reasoning model can think for minutes before the first word of its answer, and the page showed only a timer, so a long answer looked stuck. The thinking now streams into a quiet "Model thinking" box (with a character count) from the first second, folds away once the answer starts (click to open it again; your choice is kept), and a page that is left and opened again gets the thinking so far. It is shown live only, never stored. The line under an answer (time, model, duration, tokens, queries) is one size and colour, with thin rules between the parts; the query count is a link instead of a pill.
- **AI chat and /mcp can answer how archiving is doing.** The `archive_coverage` tool (totals per server) is now `archive_status`: per server the archive count, earliest and latest archived time, hours since the latest and the gaps no archive covers; corrupted, missing, tampered or failed archives; running jobs with an estimate of the time left; the last export, verify and cleanup jobs with their result notes and 7-day counts; every schedule with its last and next run; the archive disk's free space and months left at the current rate. It reads only jt-glogarch's own database and the disk; it never asks Graylog.
- **AI chat page, plainer.** The answer is text on the page instead of a framed box (a table in it fits its columns), your question is a quiet grey bubble instead of solid colour, the selected conversation is a grey row without the coloured bar, delete buttons show on hover, the message box holds its buttons in one frame, and the status bar is one row again (token use moved under the conversation list); Settings opens inside that bar, under its button, with a close button; the chat fills the window down to its bottom edge.
- **Login and setup: the theme button has the same frame as the language select next to it** (it was a bare icon in the light theme).
- **Security notifications say who saw it, where, and what the WAF did.** Each incident is now a heading (severity mark, severity, detection) and one labelled line per item: the attacker or account, the host that reported the events (the WAF, the sensor, the server where the logins failed), the site, the paths and HTTP responses most seen, the size, the status and ATT&CK. These come from a few top-value searches over the incident's own events, are stored with the incident and shown on the Security page too. Labels and headings are bold on Telegram, Zulip, e-mail, Discord, Slack and Teams; log values stay in code spans. The AI-verdict notification uses the same lines.
- **A web scan the WAF blocked is no longer an alarm.** A scan whose requests the WAF refused (what got through is below the detection's minimum) is recorded as low severity, so it is on the page but not notified at the default threshold, unless it reaches 1,000 events in the window (Settings, per detection); then it keeps its severity and the notification says it was blocked. A scan that partly got through keeps its severity and says how many were blocked and how many let through. "Blocked" is a field-mapping query; the default reads GIM `event_action:blocked` and ModSecurity's `waf_would_block:true AND engine:Enabled` (measured: exactly the 403s; detection-only mode marks would-block but lets the request through). A site with neither sees no change.
- **Zulip notifications read like the other channels.** The body was one code block (to keep the padded figures aligned), so a long line scrolled sideways and a security notification showed its backticks. Each figure is now a line of its own with the label in bold, an error is a list item, and log values in security notifications stay in code spans. Text from logs can no longer format, mention (`@**all**`), link or make emoji: Zulip has no backslash escapes, so those characters are sent as entities (checked with Zulip's own renderer).

- **AI chat writes Graylog queries by measured rules, and a wrong one is refused before it runs.** The model is told how Graylog Open really reads a query: AND / OR / NOT only in upper case, an operator inside `field:( )`, which fields match case and whole values (`source` is the whole host name in any case, never part of it), no leading wildcard, regex without flags, CIDR only on address fields of type ip, and what is Enterprise only (search parameters `$name$`, search filters, Data Lake search, Illuminate). Each rule was measured on Graylog Open 7.2.2 with 3.9 million real messages, and several differ from Graylog's own documentation for the REST search the tools use: `source:/.*mail.*/i` reads the `/i` as one more search word (599,559 instead of 582,711), lower-case `and` is searched as a word (151,622 instead of 0), `source:(mail mg1)` finds nothing, `a OR NOT b` means `a AND NOT b`, and `$host$` on Open finds nothing without an error. A tool now refuses those forms and says how to write them, so the model retries instead of reporting a wrong count.
- **Dark theme: secondary text is brighter.** Muted text (dates, hints, the model's thinking, the query line) was hard to read on a dark screen: its contrast on a card goes from 6.9:1 to 9.8:1, the dimmest text from 4.6:1 to 7.1:1.

### Fixed
- **AI chat blocks, lines and backgrounds are easier to tell apart.** Measured before: light-theme frames were 1.27:1 against white and the query items 1.08:1, and in the dark theme the items were darker than the card. The page now has its own frame, block, table-head and field colours per theme (frames ≥ 1.5:1, dark blocks lighter than the card); other pages are unchanged. Code blocks also get space below them.
- **AI settings are readable.** The panel is a tinted area with three framed sections (connection and limits, MCP server, mcp_graylog tools), section headings in bold, fields framed in the page's line colour; cards on the light theme lift off the page. The icon inside the "Answer this question" and sign-in buttons is no longer painted amber/purple by the notice around it.
- **A redeploy of the same version is seen without a hard refresh.** Static files are sent with `Cache-Control: no-cache` (revalidated with their ETag, a 304 when unchanged); a browser's heuristic cache kept the previous stylesheet.
- **The AI chat page no longer shows a scroll bar at the right.** The chat was sized to the window minus 24 px while the page kept 48 px of padding below it, so every window was 23 px too tall; it now subtracts what is really below it (the page's padding, 24 px here), and a window down to 700 px tall fits.

- **The Dashboard's Hardware Sizing card was never shown since 1.13.93.** The card starts hidden by a CSS class (the Content Security Policy cleanup in 1.13.93 replaced inline styles with classes), and the code that shows it only cleared an inline style, so the class kept it hidden. It now removes the class.

- **A scheduled API export now archives again what an earlier run failed to.** A scheduled run starts where the newest archive ends, so a chunk that failed in the middle of an earlier run was never tried again, although the note said "will retry next run". A Graylog full garbage collection made four requests in a row time out on 2026-11-22, and the hour 2026-11-21 03:00–04:00 UTC was never archived while every later run reported success. Each scheduled API run now first looks for holes between archives in the last 7 days (`export.gap_refill_hours`, 168; also never further back than the schedule's own days; 0 turns it off) and exports them in the same job, before the new range (Run now on the Schedules page does the same); the job note says how many gaps it refilled and how many records it found. Any completed archive counts as coverage, the same rule as the per-chunk skip, so nothing already archived is fetched again. A site with no holes runs exactly as before. A hole Graylog has no logs for (Graylog was down) is looked at again each night until it is older than 7 days; an archive deleted by hand within those 7 days is exported again too.
- **A failed chunk says why.** A timeout has no message of its own, so the note read "Chunk 9 failed: " and the log "Retrying error=". The class name is used when the message is empty ("Chunk 9 failed: ReadTimeout"), in the export note, the retry and search log lines, and the OpenSearch export's "Index … failed".

## [1.34.0] - 2026-11-21

### Added (AI chat)

- **See what the AI asked Graylog.** Under each answer, "Queries: N" opens the list of the lookups the model made: the tool, the exact query, the time range it really ran over (shown in your time, UTC on hover; for mcp_graylog's tools, which do not report it, worked out from the arguments and the tool's defaults), and the count or number of rows it got back, or the error. "Open in Graylog" runs the same search over the same range in Graylog; the copy button copies the query. The model writes its own queries and a small model sometimes leaves a condition out, so this is where to check that the answer is about what you asked. Only the query, range and count are kept with the answer, never the log lines that came back. Answers from before this version show the tool names as before.
- **The answer appears as it is written.** The text streams onto the page while the model writes it, instead of arriving all at once at the end, and the progress line shows how long the answer has been running (a reasoning model can think for a minute or more before it writes). Leave the page and come back, and the text written so far is shown and keeps growing. A server that does not accept streamed requests is asked the old way automatically.
- **Conversations: search, rename, download.** A search box above the list finds conversations by title or by anything said in them; the list is grouped into Today, Yesterday, Previous 7 days and Older. The open conversation has a header with its title and Graylog server, Rename, and Download as Markdown (questions, answers with model, time and tokens, and the queries of each answer as a table).
- **A question left without an answer can be answered.** When the service restarted during an answer, or the answer failed or was stopped, the conversation says so under the question with an "Answer it" button, which answers that question without asking it a second time.
- **Open incidents as starting points.** An empty conversation offers the two most severe open security incidents as one-click questions ("Explain security incident #N…") above the usual examples.

### Added (security notifications)

- **Security notifications link to the incident (optional).** Set "jt-glogarch address for links" in Notification Settings (or use the button that fills in the address you are using) and each security notification, AI verdict and weekly summary carries a link that opens that incident in jt-glogarch; on a phone, tap the notification's link and the incident opens. A link opened while signed out goes to the incident after the login. Empty by default: nothing changes until it is set. In e-mail only these links are clickable; a URL that came from a log line never becomes a link.

### Fixed

- **The notification language could not be changed in Notification Settings.** The form sent it, but the server never stored it, so English or Japanese chosen there stayed Traditional Chinese (only editing config.yaml worked). It is saved now.
- **Settings that the server silently dropped or overrode** (every settings form checked against its handler):
  - **AI settings: a stored API key followed a URL change to the new LLM server.** The rule "a stored key is never sent to a different server" only applied when the form left the key out, but the form always sends it (masked). Now a masked key after a URL change is dropped; enter the key again for the new server.
  - **Setup wizard: a custom archive path could not be saved** (the wizard sent a field name the server did not read, and the step answered "base_path is required").
  - **Graylog server: switching from API token to username/password did not take effect**; the old token stayed and was used first. The edit form now says which one you chose, and a password is required for it.
  - **Import: a username/password typed in the import dialog lost to the saved default token** (same cause), at every endpoint that talks to the import target, and saving the import defaults with a username and password now removes the old token. **The saved import credentials are now sent only to the saved target URL**: a dialog pointed at another Graylog uses only what is typed there, and changing the saved URL drops the old server's token and password (the rule the AI settings follow).
  - **Export (OpenSearch Direct): "Export recent N indices" was ignored by a manual export** (schedules already used it). It now applies when one index set is chosen and the number is lowered, and the list shows the chosen server's indices.
  - **Export: a manual export naming a server that no longer exists ran on the first server** (a page left open after the server was removed); it is refused with "Unknown Graylog server" now.
  - **Schedules: an export schedule could not be set back to "default server"**, and a refused save closed the dialog as if it had worked.
  - **Security settings: an empty number box (run every / time window) saved as 5 minutes**; an empty box now keeps the stored value.
  - **The "security incidents" notification switch** existed but was not on the Notification Settings page; it is now.
- **Signing in again in the same browser kept the previous user's Graylog identities.** A second sign-in replaced the first user's Graylog session only on the servers the second user could reach; on the others, Alerting and AI chat still acted as the first user. Every successful login now starts from an empty session with a new identity handle. A login whose Graylog identity came only from another server is also signed out by a service restart now.
- **Suppressions and the weekly summary**:
  - A summary schedule edited by hand to an invalid weekday (`0 8 * * 8`) also stopped the security analysis from being scheduled. Each part is now registered on its own, and a bad summary schedule falls back to Monday 08:00.
  - A summary schedule must name one minute and one hour, and must run within a year: `* 8 * * 1` would have sent 60 summaries.
  - The summary is no longer marked healthy when analysis is switched off, or when no run has succeeded in the last day.
  - An IPv6 network covering IPv4-mapped addresses (`::ffff:0:0/96`, `::/32`) could silence every IPv4 address; it is refused (give the IPv4 network), and a mapped address is matched as its IPv4 address.
  - Exact entities are compared in canonical form (IPv6 case, surrounding spaces), and an entity with a "/" that is not a network (a URL path) can be suppressed.
  - "Close the incident" on a new suppression only closes an incident the suppression covers.
- **MCP endpoint** (off by default):
  - Refused tokens are limited per address (each new token cost two Graylog calls, so rotating fake tokens could drive unlimited requests at Graylog), the per-token limit uses the whole token, and the tables stay bounded.
  - A batch holds at most 20 messages and every tool call in it counts against the limit; a request body is capped at 1 MB.
  - Number arguments of the tools are kept within each tool's own maximum (`top_n=1000000` reached a Graylog aggregation).
  - A malformed message gets its own JSON-RPC error instead of a 500 for the whole batch; an unknown `X-Graylog-Server` is refused instead of reading the default server.
- **Alerting** (Alerting writes to Graylog):
  - When Graylog stores a different enabled state than it was sent, the original state is put back once; only if that fails too is the change reported as failed.
  - A definition whose state is missing or unknown is skipped instead of being sent as "disabled".
  - Undo also covers changes reported as failed: a write can land and still time out. A definition whose notifications are no longer what that batch left is skipped, as before.
  - Applying a preview whose server was renamed or removed meanwhile is refused instead of going to the default server; a notification id is checked before it goes into a Graylog URL; duplicate ids are dropped.
- **Data Node certificates**:
  - Two Connects at once (a double click, two admins) could freeze the whole service; the second one is now told to try again.
  - Server names that reduce to the same certificate folder or principal (`台北` and `高雄`, `log 3` and `log_3`) are refused at Connect: one would have overwritten or revoked the other's certificate.
  - A Graylog that replaced its CA is now recovered by issuing a new certificate (as documented) instead of falling back to API mode on every run.
  - A server with a connected Data Node can no longer be deleted before Disconnect, which removes its key and its access in Graylog.
  - A scheduled run that starts while the Data Node is being disconnected uses the Graylog API instead of failing.
- **Threat intelligence**:
  - A feed line naming a huge or private network (`0.0.0.0/0`, `::/0`, `10.0.0.0/8`) is skipped: one such line would have marked every address as listed.
  - A download that suddenly shrinks a list to under a tenth keeps the previous list.
  - The download is read with its size limit as it arrives, and has an overall deadline.
  - Lists are matched through an index: about 2.4 ms per address before with 1,500 networks.
  - The refresh is scheduled from the last one, so a site that restarts (or saves settings) more often than the interval still refreshes.
- **Sigma rules and the SigmaHQ library, hardened**: YAML anchors and aliases are refused (a few nested aliases expand into gigabytes when a value is turned into text, also in a rule pasted by hand); a `version.txt` in the package is read 2,000 bytes at a time instead of decompressed whole; one odd rule (tags that are not a list, a condition nested thousands deep) is kept with a reason instead of stopping the whole update; a `|re` regex with unbalanced parentheses or brackets is refused instead of producing a broken query; the download has an overall deadline and redirects stay on port 443. Measured on release r2026-07-01: all 1,376 rules convert exactly as before.
- **The web UI on a phone.** Since 1.18.0 a phone got the menu labels as vertical text and every page 600–990 px wide, so pages had to be scrolled sideways. The sidebar is icons only again, wide tables scroll inside their own box, tab rows and tool bars fit, and every page fits a 390 px screen. Nothing changes above 768 px. `scripts/ui-phone-width-check.py` checks every page.
- **AI chat, further fixes to this release's changes:** the page no longer stays busy after deleting the conversation it is following or after one failed poll; a stream cut off by a proxy or the network goes back to following the answer instead of offering to ask again; Stop pressed in the first second stops the answer on the server too; an answer that cannot be stored ends with that error instead of leaving the conversation "answering" for good; an absurd time range written by the model no longer fails the whole answer; another user's conversation reads as not found even while it is answering; streamed tool calls from servers that leave out the index or repeat the name are put together correctly, and a server that refuses only the size of a request (not streaming) keeps streaming.

### Changed

- **The Reports page refreshes itself** every 5 seconds (while the tab is visible and the report editor is closed), so a report run by the schedule or another admin appears without a reload.
- **Number columns in answers' tables are right-aligned and never wrap** (a 24-hour count of 5,184,200 broke over two lines).
- **The AI chat status bar fits on one row in English and Japanese too** ("Private LLM", with the full meaning on hover).

## [1.33.1] - 2026-11-20

### Fixed

- **Signed in to jt-glogarch but asked to sign in to Graylog again.** jt-glogarch keeps the Graylog session it acts as in memory only, so a service restart (an upgrade) lost it while the browser stayed signed in, and the AI chat and Alerting pages asked for the Graylog password again. A login with a Graylog account is now signed out by a restart and the login page comes back, as one step. Signing in also signs in to every other configured Graylog server that accepts the same account, so switching server on those pages does not ask again. Everyone signs in once after this upgrade. A `localadmin` login is not a Graylog account and still signs in to Graylog on the page.

### Changed

- **AI settings: the model is picked from a list.** The list is read from the LLM server in the form (its OpenAI `/models`), when the form opens and when the URL changes, with a button to read it again. A stored key is only sent to the stored URL.
- **AI settings: the mcp_graylog tool checkboxes are in aligned columns.**
- **AI chat keeps answering when you leave the page.** Go to another page and come back: the conversation shows "Answering…" in the list, opening it shows the progress, and the answer appears when it is ready. Only Stop (or deleting the conversation) stops it; a service restart still ends it.
- **AI chat page.** The status bar is one row (what answers | which Graylog and account | token use). Every message shows when it was sent; under an answer, the model, time taken, tokens and tool count are small labels (the tool names on hover). Hovering a message shows Copy, plus Edit (puts the question back in the box) on a question and Answer again on an answer; code blocks and tables get their own copy button (a table copies tab-separated, so it pastes into a spreadsheet as cells). The send shortcut is drawn as keys (⌘ on a Mac).
- **zh-TW: "AI 對話" is now "智慧問答"** (four characters, like the other menu items).

### Fixed (AI chat)

- **Long answers were cut off.** Each reply was limited to 2,048 tokens, and a reasoning model spends part of that thinking, so a 34-row table ended mid-row. The limit is now 8,192; an answer that still stops at the limit is asked to continue (twice at most), and one that is still incomplete says so. (The context of the LLM server itself is set on that server; the one measured here holds 262,144 tokens.)

## [1.33.0] - 2026-11-20

### Added

- **SigmaHQ rule library (off by default).** On the Sigma tab, turn on automatic download and jt-glogarch checks the latest release of SigmaHQ's official rules once a day (github.com only) and downloads the chosen package (Core by default; Core+, Core++, Emerging threats or all rules) only when the release changed. Every rule is converted with this site's field map and compared with the fields your Graylog has actually seen, so the library says for each rule whether it converts (and why not) and which of its fields Graylog has never had: a rule that can never match is not mistaken for a quiet network. Filter by log source, level, text or ATT&CK tag, or show only rules that convert and whose fields exist; add rules one by one or several at once. Added rules start disabled, link back to their source, and by default follow later releases (converted again, keeping enabled / group by / threshold; a rule that no longer converts is disabled with the reason). A rule pasted by hand is never replaced. Measured on release r2026-07-01: Core has 1,376 rules, 1,268 convert, 1,045 use only fields the test site's Graylog has; download and conversion took 3.6 s. The rules are their authors' work under the Detection Rule License 1.1; the page credits SigmaHQ and each rule links to its source. The download URLs are fixed, redirects are followed only to GitHub's own hosts, and the package is read in memory with size limits.

### Changed

- **AI chat page layout.** The status bar is a row of compact labels (state, model, where the LLM is) with the Graylog server, sign-in and token use on the right; "sign in to Graylog first" and "AI chat is off" now appear right above the question box with the button that fixes them; the example questions are buttons that fill in the box; the conversation list and the chat fill the window height.
- **Sigma rule forms** no longer touch the rule table under them (same for the asset form).
- Sigma YAML is read with libyaml when available: 22 s → 2 s for the 1,376 rules of the Core package.

## [1.32.2] - 2026-11-20

### Changed

- **Security overview: the cards have proper titles.** The chart and the three lists under it (most frequent detections, ATT&CK techniques, highest risk) now have a title row with an icon and a line under it, and the list text and the chart axis labels are smaller, so long IDS signatures take fewer lines.

## [1.32.1] - 2026-11-20

### Changed

- **Security notifications are easier to read.** Telegram showed the whole security notification as one fixed-width code block: long Chinese sentences wrapped badly, the backticks around log values were shown literally, and the second line of each incident started with spaces. Security incident, AI verdict and weekly summary notifications are now formatted text: in Telegram a bold title, log values (an IDS signature, an address) in inline code, the time in italics; in e-mail plain paragraphs instead of a grey fixed-width box. Each incident is its own block (severity and detection / the entity with its marks / the numbers) with a blank line between incidents, and the AI verdict reads "AI verdict: suspicious (medium confidence)" with the summary on its own line. Export, import and other job notifications keep the fixed-width block their aligned statistics need. Log text is still escaped and kept to one line.

## [1.32.0] - 2026-11-20

### Added

- **Weekly security summary (off by default).** Under the security settings, turn on a summary sent through the notification channels on a schedule (cron, local time; Monday 08:00 by default): new incidents of the last 7 days by severity, what is open now, investigations, the most frequent detections, the riskiest entities, AI verdicts, suppressions that matched, how many ATT&CK techniques are watched, and how the analysis runs went. Its first concern is whether the analysis ran at all: a week without a successful run, or with more failed or skipped runs than good ones, is titled as a warning, and turned-off analysis is stated, because a calm summary from an analysis that did not run would be the most misleading message it could send. Built from jt-glogarch's own data; nothing is asked of Graylog. Preview shows exactly the text that would be sent, in the notification language; Send now is audited.

### Changed

- The detection list and the "last 24 hours" coverage used by the Security page, the ATT&CK view and the summary now live in one module (`glogarch/security/coverage.py`), so they cannot drift apart.

## [1.31.0] - 2026-11-20

### Added

- **Suppressions.** A new button on each incident marks a detection on an entity as known and accepted (an internal vulnerability scanner, a monitoring host, a service account) with a required reason and an expiry (1, 7, 30, 90 or 365 days, or never; 30 by default), for this detection or every detection, and can close the incident at the same time. Unlike a detection's exclusion query, a suppression does not change what Graylog counts: the detection still runs, a matching finding is dropped just before it would open or update an incident (so nothing is notified or AI-analysed), and every drop is counted on the suppression with the time of the last one, so a suppressed source that keeps going stays visible in the Suppressions list under the incident table. An address can be widened to a network (at most /16 for IPv4, /32 for IPv6: one entry must not silence half the internet). Adding the same entry again replaces its reason and expiry. An expired suppression stays listed for 90 days. Adding and removing are audited.

### Changed

- Unused import removed from the security routes.

## [1.30.0] - 2026-11-20

### Added

- **New detection: unusual message volume (off by default).** A host or an event category that sends far more than it usually does at this time of day becomes an incident. The usual is the median of the same hour (one hour either side) on each of the last 14 days, from an hourly history jt-glogarch keeps of every host and category (one aggregation each per run). An incident needs at least 500 messages an hour (editable), at least 5 times the usual, and to stand out from the usual spread (robust z-score of 4 from the median absolute deviation, floored so a flat history does not alert on noise); 20 times the usual or more is medium, otherwise low, never high: a volume change is a reason to look (a flood of errors, a misbehaving application, a log storm meant to bury an attack), not an attack in itself, so it maps to no ATT&CK technique. Nothing is reported for a host or category until it has 7 days of history, and an hour in which the analysis did not run is left out rather than counted as zero. The AI analysis is told what the numbers mean and breaks the extra messages down by category, application, host and action. Tested against a real Graylog 7.2.2.

## [1.29.0] - 2026-11-20

### Added

- **Security overview.** The Security Incidents page now opens on an Overview tab: open incidents by severity, active investigations, how many ATT&CK techniques are really watched, the last analysis, a chart of incidents opened per day over 14 days (by severity, local time, with a table view and the numbers on hover), the most frequent detections and techniques, and the highest-risk entities of the week. One read of jt-glogarch's own data; nothing extra is asked of Graylog.
- **Optional notification of AI verdicts.** Choose verdicts (malicious, suspicious) under the security settings: after the automatic AI analysis, incidents it judged that way are sent as one follow-up notification with the verdict, confidence and summary, marked as advice. Off by default (`security.ai_notify_verdicts: []`).
- **New detection: account logged in from a new source (off by default).** A successful login from a source address the account has not used in the last 30 days becomes an incident (medium when the source is external, else low; ATT&CK T1078, Valid Accounts: possibly stolen credentials). jt-glogarch keeps every (account, source) pair it sees, from one aggregation per run with two groupings, and raises nothing for an account whose history is younger than 7 days, so a new install or a new account does not flood. Machine accounts (`DC1$`) are left out by default. Tested against a real Graylog 7.2.2.
- **Incident CSV export** on the Incidents tab (follows the status and severity filters): detection, entity, times, status, ATT&CK techniques, AI verdict, cases and the Graylog query. A value that a spreadsheet would run as a formula (`=`, `+`, `-`, `@`) is written with a leading apostrophe, since entities come from logs. Audited.

### Fixed

- **The security settings are checked on the server.** An emptied number box arrived as 0 and was saved as is: a retention of 0 days would have deleted every incident at the next run, and 0 hours for reopen or renotify would open and notify an incident at every run. An empty box now keeps the stored value, and every number is clamped (retention 7–3650 days). Present since 1.20.0.
- A scheduled analysis and Run now could overlap and notify (and AI-analyse) the same new incident twice; they now share one lock and the scheduled run skips while Run now is going.
- Run now waited for the automatic AI analyses (minutes, with a slow model) before answering, holding the request open; the AI now runs after the answer.
- An AI analysis that failed on an unexpected connection error left no record; it now stores the error like any other failure. The "address not in the evidence" warning compared text instead of whole addresses (`10.0.0.1` passed when the evidence held `10.0.0.10`) and skipped `address:port`.
- mcp_graylog: a query term starting with a wildcard anywhere (`source:*abc`), not only at the start, is refused before it reaches Graylog.

### Changed

- The AI analysis of an incident may now use 4,096 output tokens (was 2,048) and asks once more with 8,192 when the answer is cut off at the limit: with a reasoning model a real analysis took 5,700 tokens and the server returned "structured output was incomplete (finish_reason=length)". Such a 502 is no longer retried as if the server were down.
- Whether an ATT&CK technique is "watched" now looks at the analyses of the last 24 hours, not only the last one: a single quiet hour (no web traffic at 3 a.m.) turned the web-scanner detection into "no data" on a test site.

## [1.28.0] - 2026-11-20

### Added

- **Threat-intelligence lists (off by default).** On the Assets & risk tab, turn on public lists of known-bad addresses: Spamhaus DROP (hijacked networks), the Tor exit relays and the abuse.ch Feodo Tracker (botnet command-and-control servers). They are downloaded about once a day (nothing about this site is sent), from a fixed list of https sources without following redirects, so the download cannot be pointed elsewhere; a list that fails to download keeps its previous copy. An incident whose source is listed is marked with the list, scores x2 in the risk ranking, and the AI analysis is told what the list means; being listed is a reason to look, not proof. Measured from a test host: 1,747, 1,299 and 5 entries. Each feed's own terms of use apply. Settings and manual downloads are audited.

## [1.27.0] - 2026-11-20

### Added

- **Sigma rules.** Paste a Sigma detection rule on the new Sigma tab of the Security Incidents page: it is converted to a Graylog query and shown before you save it, saved disabled, can be tested against the last 24 hours, and once enabled runs with every security analysis, counted per host (or another field) with a threshold. Matches become incidents titled with the rule, at the rule's level, with the ATT&CK techniques from its `attack.tNNNN` tags; notifications, the AI analysis, cases and the risk ranking use them like any other incident. The converter supports selections (maps, lists, keywords), `contains`, `startswith`, `endswith`, `all`, `re`, `exists`, `cased` and numeric comparisons, and conditions with and / or / not / parentheses / `1 of` / `all of` / `them`; anything else (aggregations, `near`, base64, cidr, windash, regex flags...) is refused with the reason rather than approximated, because a rule that silently matches nothing looks like a quiet network. Graylog refuses a leading wildcard, so `contains` and `endswith` become regular expressions on keyword fields; `message` is analyzed text, so values there are searched as phrases (GELF `short_message` is stored as `message`: measured on 7.2.2, a rule on `short_message` matched nothing before this mapping). Keyword matching is case-sensitive, unlike Sigma's default; the page says so. Every NOT is written as `(*:* AND NOT ...)` so it keeps its meaning inside an OR: Lucene reads `a OR NOT b` as `a AND NOT b` (measured on 7.2.2: 18 matches instead of 69). `|re` keeps Sigma's unanchored meaning (`.*(...).*`, `^`/`$` honoured), and PCRE-only syntax Lucene lacks (`\d`, `(?i)`, lookarounds) is refused; so are an empty value, a field name starting with `-`, and `startswith`/`endswith`/equality on the analyzed `message`. A per-site field map (Sigma field = Graylog field) converts every rule again when saved and disables a rule that no longer converts. At most 50 enabled rules (`security.sigma_max_rules`), one aggregation each per run. Rule changes are audited. Tested against a real Graylog 7.2.2: phrases, regex, wildcards and NOT all count exactly. No rules are shipped (the public Sigma rules are under their own licence).

## [1.26.0] - 2026-11-20

### Added

- **New detection: log source went silent (off by default).** A host that sent at least 50 messages in the 24 hours before the last 2 hours, and nothing since, becomes a medium incident: logging that stops is how an attacker hides (MITRE ATT&CK T1562, Impair Defenses) and how a broken forwarder looks. Two aggregations per run (messages per sending host in each window, 1000 hosts at most); when 1000 or more hosts are still sending, the run says silence cannot be judged instead of guessing. It aggregates a day of all messages, heavier than the other detections, which is why it is off until turned on under Settings on the Security Incidents page; the minimum message count and an exclusion are set there like for any detection. Tested against a real Graylog 7.2.2: a host whose last message is 3 hours old is reported, one still sending is not.

## [1.25.0] - 2026-11-20

### Added

- **Assets and risk ranking on the Security Incidents page.** List what matters at this site: addresses, networks, hosts and accounts, each with a criticality (low, medium, high, critical), owner and notes, added one at a time or imported as lines of `kind,value,name,criticality,owner`. An incident whose source or subject is an asset is marked with it (an exact address, host or account first, else the narrowest network containing the address), and the AI analysis is told about it. The **risk ranking** orders the entities behind the open incidents of the last 24 hours, 7 or 30 days: each incident adds its severity weight (low 1, medium 3, high 8), times 1.5 for an external source, times the asset's criticality (medium 1.5, high 2, critical 3) and times the AI verdict (malicious 1.5, benign 0.3); closed incidents do not count. Every score opens into the incidents and factors behind it. Asset changes are audited; the chat and MCP can read the ranking (`security_risk_ranking`).

### Fixed

- Three bits of layout in the Settings and Reports pages (the spacing of a connection-test result line and of a server test note, the width of the report logo-size field) were written as inline `style` attributes, which the app's own Content Security Policy blocks, so they never applied. They are classes now, and a new static check fails the build on an inline `style` attribute in HTML the scripts build.

## [1.24.0] - 2026-11-20

### Added

- **Investigations (cases) on the Security Incidents page.** Group incidents into a case with a title, severity, status (open, in progress, closed), assignee, description and conclusion. Each case keeps an append-only timeline of notes and of every change (who, when, old and new value) and can be downloaded as a Markdown handoff report with its incidents, their ATT&CK techniques and AI verdicts, the Graylog queries and the timeline. Start one from an incident's Case button (new case or an existing one), or with New case on the Investigations tab; an incident shows the cases it belongs to. Cases are never deleted, only closed, and incidents in a case are kept past the incident retention period because they are that investigation's evidence. Every change is audited (`security_case_created`, `security_case_updated`, `security_case_note`, `security_case_incidents`). The chat and MCP can read cases (`list_security_cases`, `get_security_case`).

## [1.23.0] - 2026-11-20

### Added

- **MITRE ATT&CK mapping of the security detections.** Each incident shows the ATT&CK techniques it is evidence of, linked to MITRE's pages: brute force T1110.001, password spraying T1110.003, failures on many hosts T1110 + T1021, a success after many failures T1110 + T1078, web scanners T1595.002; IDS alerts by keywords in their signature (scan T1595, exploit / web attack / CVE T1190, malware or C2 T1071, denial of service T1498; a signature that matches none gets no technique rather than a guess). An **ATT&CK** view on the Security Incidents page lists, per tactic, the techniques the detections cover and whether each is really watched at this site: the detection is on AND the last run found this site's logs carrying the field it needs, a technique seen only through IDS signature keywords is "IDS signatures only" (it is seen only if the IDS has a signature for it); otherwise "no data", "query error", "turned off" or "not run yet". On a test site the view showed at once that every login detection had no data, because failed SSH logins there carry no source address. The mapping is computed when an incident is read, so incidents recorded before this version get their techniques too. Notifications append the technique ids to each incident line, and the AI analysis and the chat's incident tool receive them.

## [1.22.0] - 2026-11-19

### Added

- **AI analysis of security incidents (off by default).** An AI button on each incident asks the model for a verdict (malicious, suspicious, benign or unclear), its confidence, the key findings, recommended actions and what would make it harmless. The evidence comes from fixed queries about that incident, not from queries the model writes: exact counts and top values in the incident's time window (at most its last 24 hours), successful logins by the same source or account, 8 example messages, and the entity's earlier incidents, about ten Graylog searches in all. With a local model, a model that picked its own queries dropped conditions from them in the chat; here it cannot. The evidence goes to the model in a data block it cannot close from within. Example messages are sent to the model but not stored; the counts, the answer and the model name are kept with the incident and deleted with it. The answer must be the requested JSON (json_schema, then json_object when the server refuses that, then plain text; asked again once), and an address the answer names that is not in the evidence is flagged on the page. Optionally (`security.ai_auto`), the incidents a run opens or escalates are analysed after the notification is sent, at most 3 per run, stopping at the first failure. Advice only: it changes nothing. "Ask in AI chat" opens the chat with a question about the incident. Same LLM server, timeout and token budget as the chat; every analysis is audited (`security_ai_analysis`).
- `sample_messages` tool for the chat and MCP: a few of the newest matching messages, chosen fields, long text cut (at most 20, within the time-range cap).

### Changed

- **mcp_graylog 1.10.2** (was 1.9.44). It loads on Python 3.10, so its tools now work on Ubuntu 22.04. It counts with one request, and its field distributions are aggregated by Graylog instead of sampled. Its new read-only tools are offered by default: `get_cluster_health`, `get_node_metrics`, `list_indexer_failures`, `list_system_notifications` and `find_silent_sources` (log sources that stopped sending; look-back capped at 31 days).
- **Three mcp_graylog tools are no longer offered unless an administrator ticks them**: `get_log_statistics`, `analyze_error_patterns` and `get_log_level_analysis`. Measured on Graylog 7.2.2 with 1.10.2, each pulled messages for 120 to 140 seconds per call and returned partial results on its timeout, which is two minutes of paging through a production Graylog for one question; `count_messages` and `top_values` answer the same questions with one aggregation. The settings page marks them as heavy.
- A query of only `*` or `*:*` is sent to mcp_graylog as an empty query ("everything"), and any other query starting with a wildcard is refused: Graylog 7.2 rejects a leading wildcard on the endpoint it pages with, and 1.10.2 then retried about 900 times in one call.
- The Security Incidents page says that the detections read counts only, and that AI analysis, when turned on, also reads a few example messages of an incident.

## [1.21.0] - 2026-11-19

### Added

- **AI Chat page and an MCP server (both off by default).** Ask about the logs and the security incidents in plain language: the model looks things up with read-only tools and answers with the query it used. The tools are exact counts and top values through Graylog's aggregation API, the security incidents, archive coverage, and the tools of [mcp_graylog](https://github.com/jasoncheng7115/jasontools-mcp/tree/main/mcp_graylog), which is vendored unmodified (version, commit and SHA-256 in `glogarch/vendor/mcp_graylog.json`; `run-tests.sh` fails the release when GitHub has a newer version, and `scripts/check-mcp-graylog.py --update` takes it in whole). The chat reads Graylog with the signed-in user's own Graylog session, so Graylog's permissions apply; every tool call is audited (`ai_tool_call`, with user and address). Tool results go back to the model inside a data block it cannot close from within, with instructions to treat them as untrusted. Any OpenAI-compatible LLM server works; one outside the private network is refused unless an administrator allows it (audited), because the log data the tools return is sent to it. Daily and monthly token limits, a time-range cap for tools that pull messages, at most 6 tool rounds per question. Conversations are private to their user and keep questions, answers and the names of the tools used. External AI clients (Claude Desktop, Open WebUI, opencode) reach the same tools at `/mcp` with their user's Graylog API token. Tested against Graylog 7.2.2 with a real local LLM (`scripts/e2e-ai-test.py`).
- mcp_graylog 1.9.44 does not compile before Python 3.12 (an f-string with a backslash in its expression, line 2499). On Ubuntu 22.04's Python 3.10 its tools are unavailable and the settings page says why; the built-in tools still work. This is an upstream mcp_graylog issue.
- The SBOM and THIRD-PARTY-LICENSES list the vendored mcp_graylog.

## [1.20.0] - 2026-11-19

### Added

- **Security Incidents page (off by default).** On a schedule, jt-glogarch counts security events in the selected Graylog and groups them into incidents: brute force from one source, password spraying (one source, many accounts), one source or one account failing logins on many hosts, a successful login after many failures, IDS alerts that were not blocked, and web scanners seen by the WAF. It reads counts only, through Graylog's aggregation API (6 or 7 searches per run, never the messages), and skips a run while Graylog's heap is at or above the export guard's hard limit. An incident keeps its first and last sighting, peak count and a NEW badge (not seen by that detection for 90 days; none during the first 24 hours), links to the matching Graylog search, and can be acknowledged, closed or reopened (audited). A high-severity incident is notified once when it opens or escalates, and again only after 24 hours if it continues; three failed runs in a row send one "Security analysis is not running" notification, so a broken connection does not look like a quiet network. A coverage table shows whether this site's events carry the field each detection needs: on a test site, 9,585 failed SSH logins a week had no source address extracted, and the page says so instead of showing zero incidents. Field names follow the GIM convention, each detection also tries the usual alternate (`client_ip` for a WAF), and thresholds and exclusions can be set per site; machine accounts (`DC1$`) are left out of the per-account detection by default. Thresholds were calibrated against a week of real data so that internet background noise (one IDS scan signature from 396 sources a day) does not open incidents. Tested against real Graylog 6.3.15 and 7.2.2 (`scripts/e2e-security-test.py`).

### Fixed

- E-mail notifications put the message into the HTML body without escaping, so text from a log (an account name, an IDS signature) could add markup, and the `<url>` placeholder for shortened links disappeared. The body is now escaped; Slack messages escape `&`, `<` and `>` as Slack requires.

## [1.19.1] - 2026-11-16

### Added

- **SBOM (CycloneDX 1.5) with every release.** `sbom.cdx.json` in the repository lists the versions the release was built and tested with, and `scripts/run-tests.sh` regenerates it from the installed packages and refuses to release when the installed version is not the one being released. Each offline bundle carries its own `sbom.cdx.json`, read from the wheels it ships (every wheel with SHA-256 and licence, the Chromium build and tarball hash, the CJK font); the bundle is not built without one. On an installed host, `glogarch sbom [-o FILE]` lists what that host runs: dependencies are version ranges that pip resolves at install time, so this is the one to give an auditor. All three list jt-glogarch, every Python package it runs on (the `dev` extra excluded), Chart.js, the Iconoir icons and the report world map inside the package, and the Chromium build that Playwright uses. Standard library only, no network.

### Changed

- THIRD-PARTY-LICENSES lists Chart.js (MIT) and Natural Earth (public domain), the source of the report world map.
- The "running as root" warning of the CLI goes to stderr, so `glogarch sbom > file` (and any other command's output) stays clean.

### Fixed

- Archives: once an archive was ticked, the *Import Selected* / *Delete Selected* row sat directly against the Filter / Refresh / Columns row with no space between them. It now has the same 12 px gap as the column settings below it.

## [1.19.0] - 2026-11-15

### Added

- **Graylog Data Node support (beta): OpenSearch Direct export and Bulk import through a client certificate.** A Data Node's OpenSearch accepts only client certificates, so until now a Data Node site could only use Graylog API export and GELF import. In Settings → Graylog servers → Edit, the new *Graylog Data Node (beta)* box lists the Data Nodes Graylog knows and, on *Connect Data Node*, asks Graylog to issue a certificate for jt-glogarch (`POST /api/ca/clientcert`, needs a Graylog Admin), tests it against OpenSearch and only then saves it. The certificate is mapped to the OpenSearch role `all_access`: the read-only `readall` role cannot list indices or aliases (measured on 7.2.2). The key, certificate and CA are stored in `certs/datanode/<server>/` next to `config.yaml` (0600, never shown by the UI or the API), and the server certificate is always checked against the cluster's own CA. Once connected, the export page no longer locks that server to Graylog API, schedules can use OpenSearch Direct, and Bulk import uses the certificate when the import target is that server. Tested end to end on Graylog 6.3.15, 7.0.15, 7.1.11 and 7.2.2 with their own Data Nodes (OpenSearch 2.15.0, 2.19.3, 2.19.5 and 3.7.0); on each, 3,000 of 3,000 seeded records archived by OpenSearch Direct and 3,000 of 3,000 back by Bulk import, which Graylog Search finds (`scripts/e2e-datanode-test.py`, with `scripts/datanode-stack/` to start a throwaway stack).
- **The certificate looks after itself.** It is renewed a third of its lifetime before expiry (default lifetime 90 days), before every OpenSearch Direct run and in a daily check at 04:45. When OpenSearch refuses it (for example its role mapping was removed) it is issued again. When it still cannot be used, a scheduled OpenSearch Direct run archives through the Graylog API instead and sends a notification, so archiving never stops; a manual run says why it cannot start. *Disconnect* removes it from the role mapping and deletes the files, and asks first when OpenSearch Direct schedules use it. The import capacity estimate reads the Data Node's disk and document size with the same certificate, and the OpenSearch *Test* button uses it too.

### Fixed

- **A Data Node was not detected on Graylog 7.2.** The dashboard asked `GET /api/datanodes`, which answers 404 on 7.2.2; it now reads `GET /api/system/cluster/datanodes` first. Before this, the export and import dialogs offered OpenSearch Direct and Bulk to a Data Node site and failed when used.

## [1.18.3] - 2026-11-06

### Changed

- **A downloaded content pack comes with an SOP for all three cases.** The ZIP now holds the pack's `.json` and one Markdown SOP in the page's language with three parts: a new install, an upgrade from an earlier version, and an uninstall. The upgrade part says why an earlier version has to come off first (Graylog cannot update an installed pack, and a pipeline or rule with the same title fails the whole install), what to write down before (an uninstall deletes local changes too), and a checklist of what this pack leaves behind if anything is still there: its pipelines, its rules by their shared prefix, its dashboards, streams and alerts, each by title. The uninstall part says to cancel when Graylog's removal list holds an Input that still receives logs. Packs in the library can add their own upgrade notes, such as the names earlier versions went by. It replaces the HTML guide; titles from the pack are escaped so they cannot become markup.

## [1.18.2] - 2026-11-03

### Added

- **The dashboard shows how many days the archive holds.** A new card, Days Archived, counts the calendar days (this host's time zone) that hold at least one archive, shows the first and latest of them, and says how many days in between have none; hovering that line lists the dates. It counts days rather than taking the span from the oldest to the newest archive: .36 had one archive on 01-01 and nothing again until 02-11, so the span said 307 days while the archive held 266. Deleted archives do not count. `GET /api/status` returns it as `archive_days`.
- **`SECURITY.md`:** how to report a vulnerability (GitHub "Report a vulnerability" or e-mail, not a public issue) and where advisories are published. The READMEs and the project site link to it.

### Security

- **Only Graylog accounts with an allowed role can sign in.** A Graylog account now needs a role listed in the new `web.allowed_graylog_roles` (default `Admin`) or the `*` permission; jt-glogarch reads its roles from Graylog at every sign-in, for password and API-token logins alike, and refuses the sign-in when it cannot read them. `localadmin` is unaffected. Upgrading signs everybody out once. An account without an allowed role sees "This Graylog account may not use jt-glogarch": sign in with a Graylog administrator or `localadmin`, or add the role (`["*"]` admits every account and is not recommended). A token login is now recorded under its owner's name instead of "token-user". Verified with real logins on Graylog 6.3.15 and 7.1.9.

### Fixed

- **A cleanup retention shortened in the Schedules page was put back to `retention.retention_days` by the next restart.** The upgrade safety net from 1.13.57 (never shorten what the previous version kept) was meant to run once but ran on every startup. On .36 the retention was set to 150 days and run; a deploy a minute later reset it to 1095. Nothing was deleted, since the reset only keeps more, but the setting was lost. A cleanup schedule saved from the Schedules page now carries a mark and the reconciliation leaves it alone. One saved by an older version still gets set back once, because it cannot be told apart from a value older than 1.13.56; save it again in the Schedules page and it stays.

## [1.18.1] - 2026-11-02

### Added

- **Four content packs ship in the Jason Tools library:** Windows Active Directory (rev 2), Linux 登入與 SSH (rev 2, SSH and sudo logins), Apache HTTP Server and QNAP NAS (rev 2), each with a translated guide. Each of the four was approved for publication by name; `tests/test_packs.py` fails on any other pack in `glogarch/jt_library/`. A site whose local library holds the same revision keeps showing its local copy.

### Changed

- **A dashboard preview shows a widget's query on click, in the app's own box.** It used to be the browser's tooltip on hover: slow to appear, impossible to copy and unlike anything else in the app. The box shows the widget's query, the tab's query and the fields it uses, the text can be selected, and Copy puts the query on the clipboard. Esc, a click elsewhere or scrolling closes it.
- **The tab picker in a dashboard preview is a segmented bar.** The global `button:hover` style painted a hovered tab dark accent under accent text, which could not be read; the picker now keeps its own colours in both themes.
- **Pie and donut previews put the legend under the chart**, as Graylog does, instead of to its right.

### Fixed

- **A pipeline on a pack's own stream ran on nothing on a fresh Graylog 7.** Measured on 7.1.9: its default Message Processors order runs the Pipeline Processor before the Stream Rule Processor, so a message reached the pack's stream unparsed. Linux 登入與 SSH rev 2 connects its pipeline to the default stream as well, with a first stage that repeats the stream rule so nothing else is touched; it now parses in either order. Its alert counted the text field `message`, which OpenSearch refused on every run; it counts messages instead.
- **The download guide gave advice that broke parsing.** It suggested moving default-stream pipelines to a narrower stream for less load, which on a fresh Graylog 7 stops them. It now says those pipelines run in any order, explains when "Remove matches from Default Stream" matters, and tells packs whose pipelines sit only on their own stream, or have none, how to set the Message Processors order. QNAP NAS and Windows Active Directory rev 2 say the same in their description.
- **Windows Active Directory pack rev 2:** the DNS object queries excluded `ubjectUserName:SYSTEM`, a typo, so SYSTEM was never excluded; two widget titles had a stray "理者"; an alert description promised e-mail the pack never sends; "日誌" became "記錄".

## [1.18.0] - 2026-11-01

### Added

- **A download comes with a usage guide.** Downloading a content pack gives a ZIP with the pack's `.json` and a guide in the language the page is showing (English, Traditional Chinese or Japanese). The guide is built from that pack: which streams to start, stream rules still holding another site's hostnames, how its pipelines are connected, which lookup tables it expects, and how to check that it works.
- **Content Packs page (`/packs`).** Two tabs:
  - **Connected Graylog** lists the content packs on the selected Graylog. View, edit,
    install, uninstall, download, upload and delete them there, or copy one to the library.
  - **Jason Tools** is a library of content packs. It ships empty; a site's own packs live in
    `jt-library/` next to the database, which is gitignored and in neither the wheel nor the
    offline bundle. The same actions apply, and an edit of a published pack is kept locally.
- **Preview before anything changes.** A file is shown before it is uploaded. A dashboard
  preview draws each tab's widgets at their stored size, with their chart type and the pack's
  own column names and metrics; no query runs, so the shapes and numbers are illustrations and
  the page says so. The install preview reads the target first and says what would go wrong: a rule
  or pipeline title already there (Graylog answers a bare HTTP 500 and rolls back, so the
  install is refused here with the reason), a version the target does not meet, lookup tables,
  rules or streams the pack refers to but nobody has, pipelines attached to the default
  stream, and streams that will start paused. What it could not read is listed as not
  checked, never as clean. Uninstall lists what it removes and what it keeps.
- **Edit without losing anything.** Change the details, rule and pipeline source (checked by
  Graylog's own parser), stream rules, event definition query and priority, any item as JSON
  or the whole pack as JSON, or drop items. A rename follows into the rule source and the
  pipelines that use it. A review shows the differences, and saving adds the next revision:
  the old revision stays and nothing installed changes. If someone saved a newer revision
  meanwhile, the save is refused rather than burying theirs.
- **Streams can be started from the install result.** Graylog creates a pack's streams paused
  whatever the pack says, which leaves the pack's dashboards empty. The result lists them and
  offers a button; it is not done automatically, because starting one begins processing.
- **Nothing leaves with an address or credential in it unless someone decides so.** A pack exports whatever its notifications hold, and Graylog says nothing about it. Every pack is scanned for e-mail addresses (anywhere, including inside a widget's query), passwords, tokens, API keys and webhooks, and endpoints in notifications, outputs and lookup adapters. A flagged pack carries a badge in the list and shows the values, masked, on opening it. A download, an upload to a Graylog or an install from the library stops and asks: remove them and continue, or keep them, which is recorded in the audit log. Internal addresses and links are shown but do not stop anything. Graylog's own default packs are not flagged, so a warning still means something.
- **Download for a chosen Graylog version: 6.3, 7.0 or 7.1, or as stored.** Rewriting the version a pack claims is not enough, because Graylog rejects any field it does not know with a bare HTTP 500 and rolls the install back. Each conversion was found by installing real packs on those versions: 7.0 loses three fields a 7.1 export carries, and 6.3 loses four more, such as widget descriptions and thresholds.
- All Graylog calls run as the logged-in user's own account, as on the Alerting page, and
  every write is in the audit log.

### Changed

- **The dashboard's OpenSearch connection is now a table like the Graylog servers above it**, with column headers.
- **The whole interface was restyled.** One scale for type, control heights, radii and elevation across every page, in both themes, on a calmer palette; a Traditional Chinese and Japanese font stack; lighter table headers; underlined tabs; a focus ring in place of the browser's outline. Buttons inside a table are tinted and turn solid under the pointer, so a list reads as data instead of a column of red and blue. Sparklines have their own band and no longer run through the number. A long job note is held to three lines until hovered.
- **No page uses the browser's own dropdown any more**, including the sign-in page. The app's dropdown now follows values set from code and refilled options, which was the reason many selects stayed native. One exception: the live batch size in the import progress view, rewritten by the status poll while it may be open.

## [1.17.2] - 2026-10-22

### Security

- **Requires `certifi >= 2026.10.19` (GHSA-6q48-6c7w-9gw2).** Eight eMudhra
  intermediate CA keys under *emSign ECC Root CA - G3* leaked, so anyone can sign a
  certificate that older certifi bundles accept. jt-glogarch's HTTP client (httpx)
  verifies against certifi, not the OS store, so updating the OS `ca-certificates`
  does not cover it — and the notifications to Telegram, Discord, Slack, Teams and
  Zulip go over it. `upgrade.sh` already installs missing or too-old dependencies,
  so an upgrade pulls the fixed certifi with no extra step (checked in a scratch
  venv holding 2026.6.17: it was replaced by 2026.10.19); the offline bundle takes
  its dependency list from the same metadata. A new test fails if the floor is
  dropped or if the installed bundle still trusts that root.

### Fixed

- **The over-full-millisecond notice now says how many records were not read.**
  An API export that hits Graylog's 10,000-per-query ceiling inside one millisecond
  counts that millisecond so the notice can say "49,130 in that millisecond: 10,000
  kept, 39,130 unread". The count asked for `from == to`, and Graylog's `to` is
  exclusive, so it was always 0 and the numbers never appeared — a real notice
  listed one timestamp and said nothing about the 39,130 records behind it. It now
  counts `[ms, ms + 1)`. A failed count is logged as a warning (it was debug-only).
  The unit test's fake Graylog was inclusive on `to`, which is how this passed; it
  now matches the real API.
- **The notice title no longer says "a few records".** It now says "some records":
  the size is in the body, and the one real case was 39,130.

### Verified

- Graylog 7.1.9, the same overflowing millisecond: `from == to` counts 0,
  `to = from + 1 ms` counts 49,130.

## [1.17.1] - 2026-10-19

### Added

- **Zulip notification channel.** Notify Settings has a Zulip card: server URL, bot
  email, bot API key, stream and topic (default `jt-glogarch`). Messages go to
  `POST /api/v1/messages` as the bot; the title is bold and the body sits in a code
  block so the stat columns stay aligned. Only the API key is masked; it is kept
  when the form is saved unchanged, and the server URL gets the same SSRF check as
  the other channels. A failed send shows Zulip's own reason, e.g.
  "HTTP 401: Invalid API key", in the test result and the log.

### Fixed

- **Ticking "Enabled" on a notification channel that was off now shows its
  fields.** A disabled channel's fields are hidden by a CSS attribute rule (it
  replaced an inline `display:none` for the CSP), and the toggle only changed the
  inline style, which cannot override that rule — so Discord, Slack, Teams,
  Nextcloud Talk or Email could not be filled in from the page once they had been
  saved as off. The new UI check for the Zulip card covers this.

### Changed

- **Real notifications and "Send test notification" use one channel list.** The
  test endpoint had its own copy of the list, so a new channel had to be added in
  two places and a missed copy would make the test skip a channel that real
  notifications use. Both now call `deliver_to_channels()`. The test message also
  gets the same blank line before the send time as a real one.

### Verified

- `tests/test_notify_zulip.py` (8, new) and `tests/test_notify_test_endpoint.py`;
  `ui-sim-test.py` step 1b checks the Zulip card in a real browser.

## [1.17.0] - 2026-10-18

### Added

- **Alerting: manage Graylog event definitions and notifications in bulk** (new
  page, sidebar "Alerting"). Built for the case "I added a Zulip notification —
  how do I put it on a few hundred existing definitions?".
  - **Find them**: quick filters (enabled with no notification, no notification,
    pointing at a deleted notification, enabled, disabled, never matched, no match in 90
    days, high priority), title-tag chips read from the naming people already use
    (`[CheckPoint] [Site-A] …`, `CubeCOS - …`), and a search box where spaces mean
    AND: `checkpoint -test notif:Zulip -notif:Email tag:F5 prio:3 state:disabled`,
    `"exact phrase"`, `notif:none`. Filters live in the URL.
  - **Select them**: per row, shift-click for a range, the page, or every
    matching definition. A selection survives a filter change, and the page says
    how many selected definitions are no longer shown.
  - **Change them**: add, remove or replace a notification. The server computes a
    preview (will change / already as requested / skipped, each with a reason) and
    Apply runs exactly that plan as a Task Log job. Every definition is re-read
    right before it is written, so a definition someone edited in Graylog after
    the preview is skipped, and other fields edited meanwhile are kept.
  - **Each definition keeps its enabled / disabled state.** Graylog's update API
    sets the state from its `schedule` parameter, which defaults to "enabled"
    (measured on Graylog 7.1.5: a PUT without it enabled a disabled definition), so
    every write passes the definition's current state and checks what Graylog
    stored.
  - **Undo**: every change is logged before it is sent; Change history can put the
    previous notifications back (definitions changed since then are skipped).
  - **Health check**: enabled definitions nobody is notified about, definitions
    that point to a deleted notification, notifications no definition uses,
    definitions that never or no longer match, disabled definitions — each with a
    button that filters the list to them.
  - **Notifications tab**: type, how many definitions use each (click to list them)
    and a Test button (Graylog's own test send).
  - **Click a definition** to see it, read live from Graylog: description, query,
    streams, schedule ("runs every 5 min, searching the last 5 min"), aggregation and
    condition as text (`count() > 10 AND avg(bytes) >= 5`), notifications with grace
    period, last matched / updated, the raw JSON, and a link to open it in Graylog.
  - While the definitions load (several seconds for hundreds), the toolbar, the
    table and every tab say so with a spinner and the elapsed seconds, and the
    action buttons stay disabled until the data is there.
  - **Every spinner in the app now visibly turns.** The shared spinner drew a
    text-muted ring with an accent quarter; at 14 px the two colours are nearly the
    same (contrast 1.3), so it turned but read as a still circle. It now uses a light
    track with an accent half-arc, like the search spinner already did.
- **Changes are made with the logged-in user's own Graylog account**, so Graylog's
  permissions apply and Graylog's records show the real person, not the service
  account. At login the password is exchanged for a Graylog session
  (`POST /api/system/sessions`) and dropped; only the session id is kept, in the
  service's memory (never in the cookie, the DB or on disk). Logout closes it.
  After a service restart, or for `localadmin`, the page asks to sign in to
  Graylog. A token login uses the token.

### Fixed
- **`run-tests.sh` now fails when the version check fails.** It wrote "Version
  Check: FAIL" into `TEST-RESULTS.md` while still printing ALL PASSED and exiting 0
  (the hit was a test docstring and the git-ignored `zap/` scan reports, which
  `check-version.sh` now skips). Pinned by a test that runs the real script.

### Verified

- `tests/test_alerting.py` (32): planning, state preservation, conflicts, partial
  failure, sign-in expiry, cancel, undo, the real HTTP client, the identity store,
  login, the API and the page's filter logic (node runs the real `alerting.js`).
- `scripts/e2e-alerting-test.py` against a real Graylog 7.1.5 (.83): 30
  definitions, 12 disabled — no state changed, every other field byte-identical,
  an edit between preview and apply was skipped, undo restored exactly, the system
  definition was never written, a Reader-role user changed nothing.
- `scripts/ui-alerting-test.py`, headless Chromium with real clicks against a
  jt-glogarch pointed at the test Graylog: filter → select → preview → apply →
  verified in Graylog → Job History → undo → health → zh-TW → sign in again after a
  service restart. No JS errors.

## [1.16.5] - 2026-10-15

### Fixed

- **OpenSearch Direct exports no longer warn about Graylog's own event index
  sets.** A schedule that selects only the log index sets (for example Default)
  put "⚠ 2 index set(s) not covered … NOT covered: Graylog Events, Graylog System
  Events — their logs are not archived" on every run, so a healthy nightly export
  looked like it was losing data. Those two sets are created by
  Graylog itself and hold event-definition results and Graylog's system
  notifications, not ingested logs. They now get a plain line instead: "Covered all
  N log index set(s); Graylog internal event index sets not included: …", and the
  Job History chip stays green and names them in its tooltip. An index set that
  holds logs and was not selected still gets the ⚠ warning as before. The prefixes
  are the same ones the "clear target index set" action already treats as internal
  (`gl-events`, `gl-system-events`). Job rows written by older versions keep their
  original note.

### Security

- **Password fields in the server-rendered pages set `autocomplete="off"`**: the
  login form (username and password) and the import dialog's target Graylog and
  OpenSearch credentials. A vulnerability scan flags "Web Server
  Allows Password Auto-Completion" (Low) on `/login`. Secret fields that the
  browser script renders (Settings, notifications, reports) already use
  `autocomplete="new-password"`, which scanners do not see and which also stops
  browsers from filling them in.

### Verified

- `tests/test_index_set_coverage.py` (5 new): internal sets are reported apart from
  skipped ones, a real log set left out still warns next to them, the prefix rule is
  the same one the clear guard uses, and node runs the real `coverageChip()`.
- `tests/test_srv_messages.py`: the old note and the new note both
  translate into zh-TW and ja.
- `tests/test_password_autocomplete.py` (2); on staging, every logged-in page's served
  HTML has no password input without `autocomplete="off"`, and a real browser login
  still works.

## [1.16.4] - 2026-10-08

### Fixed

- **Retry on a failed import did nothing.** In Job History, Retry → Confirm left
  the confirm box open and opened nothing: the import dialog exists only on the
  Archives page, and the confirm step threw on the missing element. It never
  worked from Job History since Retry was added in 1.13.35. Confirm now switches to the Archives page and opens the import
  dialog there with the job's archives, target (Graylog API URL, GELF
  host/port/protocol) and mode. Credentials still come from the saved import
  defaults, as before.
- **Retry no longer promises "no duplicates" when it cannot keep that promise,
  and no longer switches a GELF import to Bulk.** Only Bulk skips messages it
  already wrote (it uses the archived `gl2_message_id` as the document id). A
  GELF import never sends that id, so once a GELF job has indexed messages,
  neither mode can skip them. The confirm used to say Bulk would add "ONLY the
  previously-failed messages", while really writing every message again into a
  separate index set. The retry now keeps the job's mode:
  - nothing imported (for example the import check found no GELF input): same
    mode, and the confirm says it cannot create duplicates; fix the cause in the
    Note column first;
  - a Bulk job: Bulk again, only the missing documents are added;
  - a GELF job that already sent messages: GELF again, with a warning that those
    messages will be duplicated.
- The Retry tooltip says what the button does (open the import dialog with the
  same archives and target) instead of mentioning only indexer failures.

### Verified

- Headless Chromium against staging (`ui-sim-test.py` step 7c, real clicks on
  Retry and Confirm): the old code failed it with `Cannot set properties of null`
  and the confirm box stuck open. The new code opens the dialog on Archives with
  the job's archives, target and mode, and the three confirm texts match the
  three cases.
- `tests/test_retry_import_ui.py` (6) runs the real mode decision from `app.js`
  in node; 4 of them fail on 1.16.3.
- Checked the other pages: no other button opens a dialog that exists only on
  another page.

## [1.16.3] - 2026-10-05

### Fixed

- **After an OS release upgrade the first `upgrade.sh` ran without a database
  backup, and did not say why it was reinstalling everything.** Ubuntu 22.04 →
  24.04 moves `python3` from 3.10 to 3.12; everything pip installed for 3.10 —
  jt-glogarch and all its dependencies — is invisible to 3.12, so the service
  crash-loops with `No module named 'glogarch'` until `upgrade.sh` reinstalls it.
  1.16.2's `upgrade.sh` did repair it (reproduced in a container), but its backup
  step ran `python3 -m glogarch db-backup`, which cannot import on the new Python,
  and printed "skip: db-backup not available in current version". Now:
  - it says that `python3` changed from X to Y and that it will reinstall for Y;
  - when the installed package cannot run its own `db-backup`, the database is
    backed up with Python's `sqlite3` online-backup API (same file name, same
    directory) instead of being skipped;
  - the version probe runs from `/`, so a run started inside `/opt/jt-glogarch`
    no longer reads the source tree;
  - setuptools/wheel are installed first if the new Python lacks them;
  - after the reinstall it says the old `/usr/local/lib/python3.X/` is unused.
- **`upgrade-offline.sh` with a bundle built for another Python got as far as
  installing jt-glogarch without its dependencies** (pip's error went into a
  `| tail`), leaving a service that could not start. It now refuses before
  changing anything and says to build the bundle on the host's Python (e.g. in
  `docker run ubuntu:24.04` for 3.12).
- README FAQ (all three languages): what to do after an OS upgrade.

### Verified

- `scripts/os-upgrade-sim.sh` (new, docker): an ubuntu:24.04 install whose packages
  are moved to python3.10 — the state an OS upgrade leaves, with the service failing
  `No module named 'glogarch'` — then the real `upgrade.sh`: Python-change notice,
  database backed up and readable, reinstalled for 3.12, PDF engine renders, service
  healthy, 3/3 schedules registered, data intact. Against 1.16.2's `upgrade.sh` the
  same run fails on the missing backup and notice.
- The full test suite on Ubuntu 24.04's Python 3.12: 830 passed, 21 skipped (no node
  in the container), 2 failed only for lack of the `jt-glogarch` user — both pass
  once it exists. Every module compiles with `SyntaxWarning` as an error.

### Tests

- `tests/test_os_upgrade_paths.py` (7): the Python-change notice, a backup that does
  not need the installed package (and the exact heredoc really backs up a database),
  the version probe off the source tree, setuptools before the build, the offline
  Python check before any `pip install`, all deploy scripts valid bash.

## [1.16.2] - 2026-10-02

### Fixed

- **Server messages appeared in English in the Chinese and Japanese UI.** The import dialog
  showed "錯誤：Preflight aborted: Target health check failed: No GELF input found on
  target Graylog port 32202 …". The server writes job notes,
  refusals and errors in English — a job row is stored once and read by
  administrators in different languages — and the page printed them as they came.
  The UI now translates them: 193 sentences the backend writes (import preflight
  checks and results, export / OpenSearch-direct job notes, backpressure pause and
  stop details, verify / cleanup notes, "Interrupted by service restart", and the
  Web API's refusals and validation errors) are in `i18n.js` as `srv_*` keys with
  their zh-TW and ja text. `trSrv()` also translates notes built from several of
  them (". ", "; ", " | ") and nested messages, and leaves anything it does not
  recognise unchanged. API `error` / warnings are translated once in
  `fetchJSON()`; job notes and progress details where they are displayed (the row
  colouring still reads the English). Applied on the main UI and the setup wizard.
- **An upgrade could leave PDF reports broken: "Executable doesn't exist at
  …/chromium_headless_shell-1243/…".** The upgrade brought a newer Playwright (the
  `--ignore-installed` path installs the latest) that needs a newer Chromium build,
  but `report-deps.sh` saw `chromium-1228` and printed "already present — skip".
  It now asks the installed Playwright which build directories it needs
  (`playwright install --dry-run chromium`), installs them when any is missing
  (or extracts the offline bundle's), removes builds it no longer uses only once
  the needed one is present, and the render check names the missing build with the
  exact fix commands. Only PDF reports were affected. Hosts already hit: see the
  README FAQ — or the next upgrade fixes it, since it runs the new `report-deps.sh`.

### Tests

- `tests/test_srv_messages.py` (7): every `srv_*` English template still exists in
  the backend source (a reworded message fails the build instead of silently
  showing English), placeholders kept in every language, every template filled
  with sample values translates in both languages through the REAL `i18n.js`
  (`scripts/js-srv-msg-check.js`, node), real composite job notes translate, unknown
  text and English are left alone, and the UI routes server text through it.
- `ui-sim-test.py` step 7b: a job note in English shows in Chinese, in Japanese,
  and stays English, in a real browser.
- `tests/test_report_deps_browser_build.py` (4): the real `report-deps.sh` with a
  stand-in Playwright — an older build is not taken for the needed one, the needed
  build present is skipped, a failed download removes nothing, no presence check by
  directory name. Reproduced on log4 with the real Playwright: stale build ->
  installed, rendered a PDF; verify names the missing build and the fix.

## [1.16.1] - 2026-10-02

### Fixed

- **A backpressure stop ran the night down.** When the source stayed under load
  for `health_max_pause_min` (30 minutes), the guard's stop was caught as a CHUNK
  failure (API) or an INDEX failure (OpenSearch-direct), so the next chunk or index
  paused another 30 minutes; the run then failed and the scheduler retried a minute
  later into the same load. One night ran three attempts of 1.5–2.5 h each
  and sent four notifications. Now the stop ends the run once: whole hours already
  archived stay archived, the open hour is discarded and the next run continues
  from it, and the job row says how many records were archived before the stop. A
  scheduled run tries once more after `health_stop_retry_min` (60 minutes, new;
  0 = wait for the next scheduled run) instead of three quick retries, and the
  schedule sends one notification, not one per attempt. Other errors keep the
  quick retries.
- **A GELF import whose connection dropped could still say "Verified at target".**
  The check only compares Graylog's indexer failures, which says nothing about
  messages that never arrived; bytes in transit when a TCP connection resets are
  lost and TCP cannot say which. The sender now counts reconnects, and an import
  that reconnected reports that it is NOT verified, with what to check (the message
  count in Graylog, or a Bulk-mode re-import, which de-duplicates by message id).
- README said GELF over TCP never loses messages; only a connection that breaks
  mid-import can, and the import now says so.

### Performance

Each fast path returns exactly what the code it short-cuts returned
(`tests/test_fast_paths_equivalence.py`); measured on real archives (355,429 API
and 256,458 OpenSearch-direct messages):

| | before | after |
|---|---|---|
| GELF send, separate-process receiver | 3,600–5,100 msg/s | 10,100–17,200 msg/s |
| GELF send into a Graylog 7.1 (.83), 30,000 messages, all indexed | 2,891 msg/s | 4,595 msg/s |
| GELF timestamp parse | 18–19 µs | 7 µs |
| GELF message conversion | 57–60 µs | 38–39 µs |
| OpenSearch-direct timestamp parse | 40–48 µs | 4.6–5.1 µs |
| field-type tracking | 25–29 µs | 17.5 µs |
| archive write (JSON + gzip + types) | 154 µs | 129–140 µs |

- GELF: the socket is drained only while bytes are actually queued; `wait_for(drain())`
  on every message built a task each time. A closed connection is still detected
  before and after each write, so a dropped write is retried exactly as before.
- Timestamps: a regex for the two shapes archives contain, in front of the strptime
  loops; anything else still goes through strptime.
- API export: the Graylog CPU reading for the adaptive back-off is refreshed every
  15 s instead of before every page — it spent one of the rate limiter's 2
  requests/s, which halves the page rate on a Graylog that answers quickly.
- Not changed, on purpose: archive JSON spacing. A compact encoder would be faster
  but the record-search prefilter matches raw file bytes, and a list value such as
  `[1, 2]` would stop matching a search for `1, 2`.

### Upgrade

- No database change. `health_stop_retry_min` is optional (default 60).

### Tests

- `tests/test_fast_paths_equivalence.py` (12): fixed-shape parser vs strptime on edge
  cases and 4,000 fuzzed strings; GELF and OS-direct parsers vs the old functions;
  field types vs the isinstance chain; encoder bytes; GELF delivery, closed
  connection, a reset by a threaded receiver (noticed, counted, bounded loss); an
  import with and without a reconnect.
- `tests/test_backpressure_stop.py` (9): guard, API and OS-direct exporters,
  scheduler retry and notification policy.

## [1.16.0] - 2026-09-28

### Changed

- **The export's Graylog heap guard reads the garbage collector, not used/max.**
  Used/max counts garbage the next young collection frees: a healthy 3 GB Graylog
  swings between 75 % and 95 % with no export running, and a nightly 7.5M-record API
  export spent 53–57 % of its six hours paused on it. When Graylog exposes its GC
  metrics (all current versions; G1, Parallel and Serial are recognised) the guard
  now pauses on heap still `>=` `jvm_memory_hard_pct` right after a collection, on
  any full GC, or on GC time `>=` `health_gc_overhead_pct` (10 %) of wall time on two
  readings in a row. Without GC metrics it keeps the old two-tier used % check;
  `export.health_heap_signal: used` forces that.
- **API exports pace themselves to what the source Graylog can hold.** Graylog 7
  keeps every search's full result in memory for 5 minutes after it was last read
  (at most 1,000 searches), so the heap an API export holds follows its own speed
  — measured ≈ 10 KB per exported message. Above `health_pace_start_pct` (70 %) of
  heap after GC the export now waits between pages, rising to
  `health_pace_max_delay_sec` (5 s) at `jvm_memory_hard_pct`, and logs
  `export pacing adjusted`. OpenSearch-direct does not search Graylog and is not
  paced.

### Fixed

- **A heap pause could never end, so the export stopped after 30 minutes.** Graylog
  drops expired search results only while serving a later search; once an export
  paused nothing searched, and the heap stayed at 90–91 % after GC
  through whole 30-minute pauses (the collector ran dozens of cycles and found it
  all in use), then fell to 74 % within five minutes of four small searches. A
  heap-bound pause longer than `health_search_cache_flush_sec` (310 s) now sends a
  few 1-message searches each minute. Journal and buffer pauses never do.
- The README heap-guard descriptions still said "pause above 85 %, stop after 5
  minutes"; they now describe what the guard does. CONFIG-zh_TW gave the
  connection circuit breaker as 20 failures; the default is 10.

### Measured

- Same staging box, same source (Graylog 7.1.9, 3 GB heap), nightly API export:

  | | 9/23–9/25, used % guard | 9/27, this release |
  |---|---|---|
  | records / time | 7.0–7.6M in 5h51m–6h13m | 10.27M in 5h58m |
  | average rate | 327–360 messages/s | 478 messages/s |
  | paused | 233–263 times, 3.1–3.4 h | once, 75 s |
  | full GCs on the source Graylog | not sampled | 1 in 6 h (33 in 6.2 h on 9/26 without pacing) |
  | heap after GC | not sampled | median 74 %, max 86 % |

- Every Graylog 7 search also reads the field types of every index it covers,
  whatever the page size: ≈ 550 ms per request on a site with 119 indices and
  150,000 fields, ≈ 40 ms on a small one. That caps API mode near 890 messages/s at
  1,000 per page; bigger pages are faster but hold proportionally more Graylog heap
  (5,000 per page drove a 3 GB Graylog into repeated full GCs and OutOfMemoryError).

### Upgrade

- **Behaviour change for every site:** API exports may now run slower than full
  speed while the source Graylog's heap after GC is above 70 %, and will pause far
  less. To keep the old behaviour set `export.health_heap_signal: used`. New keys
  are optional; no database change.

### Known, not changed in this release

- A single millisecond holding more than 10,000 messages still cannot be paged
  through Graylog's API (archived up to 10,000, reported, re-run in OpenSearch
  Direct).
- The 30-minute backpressure stop, last-writer-wins settings forms, rescan vs a
  running export, and the Reports page not refreshing are unchanged from 1.15.1.

### Tests

- `tests/test_health_guard_gc.py` (28): a healthy sawtooth never pauses on GC
  metrics and did pause on used %; full GC, heap after GC, sustained GC time, a
  Graylog restart, missing metrics; pacing curve, OpenSearch-direct never paced,
  the API exporter paces every page; a heap-bound pause releases cached searches
  after 310 s at most once a minute and resumes, a journal pause never does;
  G1/Parallel metric parsing.
- Against a real Graylog (.83): an API export logs rising pacing delays as the
  heap after GC rises; a forced heap pause sends 8 release searches.

## [1.15.1] - 2026-09-15

### Fixed

- **Administrators saw different states for the same job — and cancelled work in
  progress.** One account saw a backup job "archiving" while another saw it
  stopped. The Task Log and the dashboard's Recent Jobs were
  rendered once, when the page was opened, so each administrator was looking at
  the moment THEY loaded it. A healthy job's counter stood still on screen and
  read as a hang, and a job that had already ended still offered Cancel. Both
  lists now refresh themselves every 5 seconds while the tab is visible (never
  underneath an open confirmation, and keeping the column you sorted by).
- **Cancel confirms against the job as it is now, not the row you clicked.** The
  confirmation first reads the job from the server and shows its live state —
  progress, records, start time, elapsed, and whether it is paused on purpose
  because the source is under load — and says plainly that cancelling stops it
  for every administrator. If the job has already ended, nothing is sent: the
  page says it was out of date and refreshes.
- **The server refuses to cancel a job that has ended.** `POST
  /api/jobs/{id}/cancel` used to set the cancel flags first and check afterwards,
  so a click from a stale page was still recorded as a cancellation. It now
  answers 409 with the job's real status before touching anything — also for a
  run that only ever existed in memory — and an unknown job id leaves no flag.
  The import dialog's Cancel handles that answer instead of sitting on
  "Cancelling…".

Other places with the same shape — an action that depends on state the
page shows, or a server that trusts the client — fixed in this release:

- **Editing a schedule switched it back on and forgot its server.** The edit
  form has no enabled switch, and the server defaulted `enabled` to true, so an
  administrator who changed the days of a schedule another administrator had
  disabled for maintenance re-enabled it. The server field the form offers was
  never stored at all: every export schedule created in the UI ran against the
  default server. Saving now merges onto the stored schedule — what the form does
  not send is kept — stores the server, and refuses an unknown one. Existing
  schedules are unchanged.
- **"Run now" on a cleanup schedule used config.yaml's retention, not the
  schedule's.** The nightly run honours the retention the schedule shows; Run now
  did not, so on a site where the schedule keeps longer than config.yaml says, a
  click could delete archives the schedule was keeping. Run now for cleanup and
  verify now goes through the scheduler's own handler: the schedule's retention,
  the same "already running" guard, the same job row.
- **"Run now" for cleanup/verify froze the whole web service.** They ran on the
  event loop every page, API call and the audit syslog listener share; a 3½-hour
  verify made jt-glogarch unresponsive for every administrator for that long.
  They now run in the background and the page follows them in Task Log.
- **"Run now" on an export schedule while that server's export was running**
  said "started", failed on the lock in the background, left no job row, and still
  moved the schedule's last run. It is now refused with 409 like
  `/api/export` already was; a run that fails before starting leaves a failed
  row, and last run only moves when the export really started.
- **Operation Audit's Enable/Disable flipped whatever the state was.** A second
  administrator's stale Disable button switched auditing back on. The page now
  sends the state it asks for; if that is already the state, nothing changes and
  the page says someone else changed it.
- **Destructive actions now check what is running:** deleting an archive another
  administrator is importing, and clearing the target index set an import is
  writing into, are refused (409); deleting a Graylog server that schedules or
  reports still use is refused and names them — an unknown server name falls back
  to the first server, which would archive a different Graylog under their names.
- **A scheduled export that paused for source load showed nothing.** The
  "Paused — source Graylog under load" label and the current index only appeared
  for exports started by hand; the scheduler passed no progress callback, so a
  throttled nightly run looked like a hang in Task Log and the sidebar. Scheduled
  exports now publish the same live progress (the callback never raises, so it
  cannot change how a run behaves).

### Known, not changed in this release

- Settings, notification, report and import-default forms are still
  last-writer-wins: an administrator saving a form opened earlier overwrites a
  change another administrator made meanwhile.
- Rescan can race a running export and reads each unregistered archive whole.
- The Reports page does not refresh itself.
- A backpressure pause longer than `export.health_max_pause_min` (30 minutes)
  stops the export. On a site whose Graylog heap stays above the soft limit,
  a long backlog stops again and again and rescans the same index each time.

### Upgrade

- No configuration or database change. Sites on 1.14.6 or earlier should
  upgrade: the stale view and the unconditional cancel both apply there.

### Tests

- `tests/test_job_cancel_stale_view.py`: an ended job (completed / failed /
  cancelled) is refused with 409 and keeps its status and no flag; a running job
  still cancels; an unknown id is 404 without a flag; both job lists poll, and
  Cancel reads the live job before confirming and explains a 409.
- `ui-sim-test.py` step 7 routes `/api/jobs` to simulated answers: the Task Log
  must change on its own when the job's state changes, and Cancel on a stale row
  must show "already ended" and send no cancel request. Step 8 edits a throwaway
  disabled schedule through the real dialog and requires it to stay disabled with
  its server.
- `tests/test_multi_admin_guards.py` (11): schedule edit keeps enabled/server,
  unknown server refused, cleared keep_indices really cleared; Run now export
  refused while running with no row and no last-run move; Run now cleanup returns
  at once on a long-lived loop, uses the schedule's retention and refuses a second
  run; stale audit toggle changes nothing; server in use cannot be deleted;
  archive being imported cannot be deleted; index set being imported into cannot
  be cleared; ended in-memory job cannot be cancelled; scheduled exports publish
  live progress.
- Verified for real on staging with three logged-in sessions and a real
  OpenSearch-direct export: a never-reloaded Task Log followed the job to
  running and to cancelled, the Cancel dialog showed live state, a stale tab's
  Cancel was explained and sent nothing, the server answered 409, only whole-hour
  archives were recorded, and the audit log holds exactly one cancellation.

## [1.15.0] - 2026-09-14

### Added

- **Japanese (日本語) Web UI.** Every page, the login page and the setup wizard
  are available in Japanese, selectable from the language switcher on all three
  (English and 繁體中文 unchanged). The page's `lang` attribute follows the
  choice, and schedule labels read as Japanese (`毎週土曜 03:00`, POSIX
  day-of-week as before).
- **Japanese notifications.** `notify.language: "ja"` (Notify page → Notification
  Language → 日本語) sends export/import/cleanup/verify/error/audit notifications
  and the test notification in Japanese on all six channels.
- **`README-ja.md`** — a Japanese guide written for operating the product, not
  just describing it: search inside archives first, a support matrix that
  spells out what a Graylog 7 Data Node cannot do (OpenSearch Direct export,
  Bulk import), install / air-gapped install / upgrade, what to do when an
  archive run fails, restore procedure and restore drills, and the exact limits
  of tamper evidence and operation audit (tamper-*evident*, not immutable
  storage; requests that bypass the nginx proxy are not audited).
- **Japanese product page** (`docs/index_ja.html`) with its own Japanese
  screenshots (`docs/screenshots/*_ja.png`), captured from the same instance
  and framing as the English and 繁體中文 sets.
- **Japanese PDF reports.** A report's language can be 日本語: cover, table of
  contents, table row counts, time-range captions, the "this report is
  incomplete" warning, wide-window notes, the archive summary, the delivery
  email and the default watermark (社外秘) are Japanese. Japanese reports are
  set in a Japanese font face (Noto Sans CJK JP, then IPA Gothic) — in the page
  body and in the header/footer bands and watermark — so shared kanji take their
  Japanese shapes. Widget titles and field names still come from Graylog as
  configured.

### Changed

- The language picker on the login page and the setup wizard said "EN / 中文",
  which does not say which Chinese. All three pages now list English /
  繁體中文 / 日本語, and a test keeps them identical.
- A bar chart capped at 15 bars said so in one bilingual string
  ("僅顯示前 15 名… / top 15 of N") whatever the report language, so English
  reports carried Chinese. The note now follows the report language.
- A NEW report's language defaults to the language the operator is using in the
  UI; existing reports keep the language they saved. The report form's title and
  header placeholders were hard-coded Chinese and are now translated.

### Fixed

- **The archive-summary report showed "0 archives"** beside the real record
  count, in every language. `get_archive_stats()` names the count `total`; the
  report read `total_archives`, which does not exist.
- **A table-of-contents entry could point at the wrong page.** The page number
  was the first page after the TOC whose text *contained* the section title,
  and the summary sentence ("…jobs and operation audit…") contains the
  Operation Audit title — so that entry, and its clickable link and PDF
  bookmark, pointed at the summary page. A page where the title is a line of its
  own now wins; a plain text match is only the fallback for a wrapped heading.

### Not yet in Japanese

- Two operation-audit alert body lines that were already English in every
  language (the syslog heartbeat detail and the "+N more" line).

### Upgrade

- Nothing to do and nothing changes by itself: no config or database change, no
  default changed. The UI language is still a per-browser choice and the
  notification language stays whatever was configured.

### Tests

- `tests/test_i18n_ja.py`: Japanese has exactly the English keys, keeps every
  `{placeholder}` and HTML tag, contains no Traditional-Chinese-only glyphs or
  half-width punctuation against Japanese text, every page's switcher offers
  every defined language, and the cron labels are checked by running the real
  `cronHuman()`. `tests/test_notify_ja.py` does the same for notification
  templates and renders a real import-complete notification in Japanese.
- The zh-TW i18n sweeps sliced `i18n.js` from `'zh-TW'` to end-of-file; with a
  block after it they would have applied Taiwan terminology and punctuation
  rules to Japanese. Each rule now reads only its own language block.
- `ui-smoke.py` switches to Japanese and requires kana on the login page and in
  the sidebar; `ui-sim-test.py` cycles zh-TW / ja / en on every page.

## [1.14.11] - 2026-09-13

### Fixed

- **An online upgrade could not get past a rewritten upstream history.** On
  2026-09-13 the published history was force-pushed to strip session URLs from
  old commit messages. Every existing install then held commits GitHub no
  longer has, so `deploy/upgrade.sh`'s `git pull --ff-only` failed with "Not
  possible to fast-forward" and the upgrade stopped — on every site, and
  permanently, because the fix itself ships through that same pull. The
  installed service kept running its old version throughout, so nothing broke
  and no scheduled run was missed, but no site could move forward. `upgrade.sh`
  now tells a rewritten upstream apart from a local-changes conflict: when the
  clone is both ahead of and behind `origin`, it says so and resets the install
  to the published history. Tracked local edits are still stashed first, and
  user data (config.yaml, the database, certs, reports) is gitignored before
  any of this, so nothing of the operator's is discarded. A pull failure that
  is NOT a divergence still stops the upgrade as loudly as before.
  `tests/test_upgrade_divergence.py` runs the recovery block extracted from the
  shipped script against a genuinely diverged pair of repositories.

## [1.14.10] - 2026-09-12

### Fixed

- **Creating a Graylog API token was recorded as "user.modify".** A new API
  token is a new credential, and the audit trail named it the same as editing a
  profile — the alert read `user.modify [local:admin]` with nothing to say a
  token had been issued. Cause: two lists answer two different questions, and
  the wrong one was naming the operation. The sensitive-pattern list is
  deliberately broad (it decides "is this worth an alert"), the whitelist is
  ordered most-specific-first (it decides "what happened"), and classification
  consulted the broad one first, so `POST /api/users/X/tokens/Y` matched
  `PUT|POST /api/users/` and stopped there. Operations are now named by the
  specific list. Token creation and deletion appear as `user.token_create` /
  `user.token_delete`, still flagged sensitive, and the target names the token
  — `local:admin / token 'backup-tool'`. A token deleted by its secret value
  instead of its id is shown as `local:admin / token` with nothing of the
  secret in it.
- **The same shadowing mislabelled seven other operations.** Deleting an index
  set was recorded as `indexset.modify`, deleting a stream rule as
  `stream.delete`, editing an extractor as `input.modify`, deleting an event
  definition as `alert.modify`, deleting a pipeline rule as `pipeline.modify`,
  and a permissions change as `user.modify`. All are now named for what they
  are.
- **Two sensitive operations were alerted but never stored.** Deleting a
  dashboard on the legacy `/api/dashboards/` path and editing a pipeline
  through the `pipelineprocessor` plugin path matched no whitelist entry, so
  they were dropped as noise and left no audit record. Both are now recorded.
  `tests/test_audit_operation_labels.py` keeps a sample request for every
  sensitive pattern and fails if one of them would not reach the database.

## [1.14.9] - 2026-09-10

### Added

- **A one-off time range when generating a report by hand.** "Generate" on the
  Reports page now asks for an optional From / To first. Left empty, the
  report's saved range applies as before; filled in, those bounds are used for
  THIS run only — they override each widget's own saved range and
  snap-to-midnight, because the operator asked for exactly these bounds — and
  nothing is written back to the report, so the next scheduled run is
  unchanged. The cover's period line describes the run, and the job note
  records the range (`one-off range 2026-09-01 00:00 → 2026-09-08 00:00`).
  `POST /api/reports/{name}/generate` takes `{time_from, time_to}` (both or
  neither; `YYYY-MM-DDTHH:MM`, naive values in the server's timezone; max 400
  days). The window derivation for both dashboard modes now lives in one
  function, `effective_window()`, so rebuild and screenshot cannot drift apart.

## [1.14.8] - 2026-09-10

### Fixed

- **The overflow notification's remedy did not work.** When an API-mode export
  hits Graylog's 10,000-per-query ceiling inside one millisecond, the
  notification says to re-run that window in OpenSearch Direct mode. Following
  it fetched nothing: the hour's API archive counted as full coverage, the
  OpenSearch query excluded the whole hour with `must_not`, the chunk was
  skipped as "already archived", and the run reported success. The only way to
  recover the records was to delete the whole hour's archive and re-export it.
  Overflow timestamps are now stamped on the archive row (`archives.overflow_ms`,
  added by the auto-migration, nullable) and `covered_ranges()` leaves a 1 ms
  hole at each — so an OpenSearch Direct run over the hour skips everything
  already archived and fetches the missing millisecond. A range alone is not
  enough there: the API archive already holds the FIRST 10,000 records of that
  millisecond, and a range cannot tell those from the unread rest (a real run
  re-archived two 10,500-record bursts in full — 20,000 duplicates). The OS
  exporter therefore reads the ids archived at each hole from the API archive
  file (`archives.file_path`, streamed) and excludes them by `gl2_message_id`,
  so the refill is exactly the unread records and nothing is archived twice.
  Both dedup rules (query filter and per-chunk skip) read the same coverage
  list, so they cannot disagree. Note the OS run's window selects INDICES, not
  documents: any other not-yet-archived data in that index is archived too —
  harmless, and the notification says so. e2e step [9] seeds 10,500 messages
  into one millisecond, exports via the API (overflow), re-runs OpenSearch
  Direct and requires exactly the missing 500 back in that hour.
- **The notification could not say how many records were unread** — 50 or
  50,000 looked the same. The exporter now counts the overflowing millisecond
  (one extra query, only on overflow) and the line reads
  "(N in that millisecond: 10,000 kept, N−10,000 unread)".

## [1.14.7] - 2026-09-07

### Fixed

- **Cancelling an OpenSearch-direct export could silently lose the hour in
  progress — permanently.** Inside the index scan, `if self._cancelled: break`
  left the loop and then fell through to "close the last writer", which
  recorded the half-scanned hour as a COMPLETED archive spanning the whole
  hour. `covered_ranges()` then excluded that hour from every later scan, so
  the unscanned tail was never fetched again; verify passed (the file's SHA256
  was consistent) and the pre-scan reconciliation never ran (early exit).
  Scheduled runs, which have no progress callback, ALWAYS took this path; Web
  UI cancels took it whenever the click landed during a page fetch, which is
  most of the time. Pre-existing for years; 1.14.6's new note ("the archives
  written before the cancel are kept; re-run to continue") described exactly the opposite of what happened to that hour.
  Every checkpoint now RAISES `ExportCancelled` instead of breaking: the
  partial writer is deleted on the way up, only whole hours stay recorded, and
  the next run resumes from the discarded hour. `test_export_cancel_paths.py`
  reproduces the loss shape (a hour split across two batches, cancel between
  them) and asserts the second run brings it back whole.
- **1.14.6's cancel fix was incomplete.** It set `result.cancelled` only in the
  per-index `except`, so every flag-only cancel — a scheduled run, or a Web UI
  cancel landing between callbacks — still ended COMPLETED at 100% with a
  success notification; and a cancel raised by a callback OUTSIDE the per-unit
  `try` (Phase A scanning/dedup, the pre-index call after a guard pause, the
  API skip branch) escaped to the outer handler and was filed as FAILED with an
  error notification. There is now ONE cancel model in both modes: a dedicated
  `ExportCancelled` exception (the Web UI callback raises it; `_check_cancel()`
  raises it at every checkpoint), one handler per run that files it as
  CANCELLED, and an outer belt-and-braces catch so a cancel can never be written
  as FAILED.
- **A cancel pressed during a backpressure pause was ignored for up to 30
  minutes.** "Paused — source under load" is exactly when an operator presses
  Cancel; `_pause_until_clear` never read the flag and `_emit` swallowed the
  callback's exception at DEBUG. The guard now takes a `cancel_check` and
  raises on the next tick; a cancel from the callback is re-raised.
- **Phase A ignored cancellation entirely.** On a big index set the dedup loop
  is hundreds of `_count` requests, each up to the 120 s read timeout on an
  overloaded cluster — the very situation in which the operator just cancelled.
  It could keep the per-server lock for 10+ hours after the cancel. Checkpoint
  per candidate.
- **A scheduled API export did not read the flag inside a chunk**, so after the
  cancel endpoint had already written CANCELLED it kept querying Graylog for
  the rest of a 1-2.5 h hour-chunk, answered 409 to new exports and made the
  next schedule log "stale lock — restart jt-glogarch" for a lock that was
  live. Checkpoint per batch.
- **The live export page rendered a cancelled run as "Completed!" at 100%** (or
  as "Completed with 0 records"); only the Job History badge said otherwise.
  `showResult` has a cancelled branch, the bar stays where the work stopped,
  the SSE stream treats `cancelled` as terminal without a pct, and the cancel
  endpoint no longer injects a synthetic "error at 100%" event.
- **A cancelled row contradicted itself** — `messages_total` was overwritten
  with the salvaged numerator ("783,433 of 783,433" beside a 7% bar) and the
  plan's 11.8M denominator was gone. The denominator is now kept on a cancel.
- **A cancelled run claimed "Covered all 27 index set(s)"** and painted the
  green coverage chip — the claim described the operator's selection, not what
  Phase B reached. No coverage claim on a cancel; the chip does not render.
- **A cancel raised by the post-record "done" callback dropped a recorded
  archive from the count** ("0 records beside 48 MB" in API mode). Shared
  `fire_progress_after_record`: a cancel there only sets the flag; the next
  checkpoint raises it with the count intact.
- **The note opened with "0 chunks"** beside 40 archive files — `chunks_exported`
  counts INDICES that finished. The note now leads with archive files written,
  which is the number that matches the disk.
- Logs: "Export completed" / "Scheduled export completed" are no longer written
  for a cancelled run.

### Changed

- The substring contract `"cancelled by user" in str(e)` is retired as the
  primary signal; `ExportCancelled` is the type. The dead
  `asyncio.CancelledError` arm (never catchable by `except Exception`) is gone.

## [1.14.6] - 2026-09-07

### Fixed

- **A cancelled export was reported as a successful one.** Cancel was pressed
  six minutes into an OpenSearch-direct run; the job row came back as
  **completed, 100%, "0 筆"** — next to a note reading "54.2 MB compressed" and
  "1 index(es) failed — data may be incomplete, will retry next run: Index
  graylog_5474 failed: Job cancelled by user". Nothing in that row let an
  operator tell whether data had been lost. It had not been. Three defects, all
  of them now fixed:
  - Cancellation reaches the exporter as a `RuntimeError("Job cancelled by
    user")` raised by the progress callback — through the SAME `except` that
    catches a real index failure — so it was recorded as one, and the run then
    continued to its normal end. Both export modes now tell the two apart
    (`_is_cancellation`) and stop.
  - The final job write was unconditionally `COMPLETED` at `progress_pct=100`.
    A cancelled run is now written as `CANCELLED`, and `progress_pct` is left
    alone so the bar stays where the work actually stopped.
  - `messages_total` only grows when an index FINISHES, so the records written
    by the interrupted index — real archives, already checksummed and recorded
    in the database — were dropped from the count. That is the whole of "0
    records, 54.2 MB compressed": two counters kept at different levels, one
    discarded by the exception and one not. The interrupted index's own output
    is now carried on the result and added, so the number reflects what is on
    disk. The same salvage applies to a genuine index failure, whose archives
    are equally valid.
  - The note now says what a cancel means, because the obvious reading ("I lost
    that work") is wrong: the archives written before the cancel are kept and
    de-duplication skips them on the next run.
  - No completion notification is sent for a cancelled run — telling someone
    their deliberate act "completed" is wrong, and an error would alarm them.
  - The Web UI had no icon or label for `cancelled`, so the badge fell through
    to rendering the raw English status string. It now has both, in both
    languages, in a muted colour — cancelled is deliberate, not a fault.

## [1.14.5] - 2026-09-06

### Fixed

- **The OpenSearch-direct scan no longer drops records on a multi-shard index —
  and it got faster doing it.** 1.14.4 could only DETECT the loss. The cursor
  sorted on `(timestamp, _doc)`, and `_doc` is a shard-local Lucene id: two
  documents on different shards can carry the same key, and the next
  `search_after` then excludes BOTH, including the one never returned. The scan
  now runs **one cursor per shard** (`preference=_shards:N|_primary`, which pins
  the copy — `_shards:N` alone may alternate between primary and replica, whose
  `_doc` order differs, reintroducing the same bug) and MERGES the streams back
  into global timestamp order. The merge is not cosmetic: the exporter closes and
  records a chunk archive the moment a timestamp crosses an hour boundary, so a
  scan that restarted at t0 per shard would reopen chunks it had already written.
  Single-shard indices keep the old single-cursor path exactly, and
  `JT_OS_SCAN_SINGLE_CURSOR=1` forces it back as an emergency escape hatch.

  Measured on a real 4-shard, 1,261,300-document production index — the old
  cursor lost records on two consecutive runs (38 and 145 documents), the new
  one returned every document in ascending order, and it did it in **61 s
  against the old scan's 82 s**. The speed-up is the point of the design: a
  fan-out `_search` asks all N shards for a full page and discards (N-1)/N of it
  at the coordinator, while each shard-pinned request keeps everything it
  collects. Getting there needed two measured corrections — refilling a shard
  only when its buffer ran dry threw away the parallelism a fan-out query has by
  construction (180 s at the same request count), and the 500-document page floor,
  written for one cursor, became a memory floor when applied to every shard
  (2 x 4 x 500 x 9 KB = 36 MB in flight against a 16 MB budget). Each shard now
  keeps a page in hand and a page in flight, with the byte budget divided by 2N,
  so peak memory matches the old single-page scan.

  *A gap already written into an archive is still not self-healing:* the chunk is
  recorded as covering its time range, so dedup suppresses it until that archive
  is deleted and the window re-exported.

### Added

- **Air-gapped FIRST INSTALL (`deploy/install-offline.sh`).** There was no such
  path: `upgrade-offline.sh` aborts when `/opt/jt-glogarch/glogarch` is absent
  and `install.sh` always reached for PyPI, so a new install on an isolated
  network had nothing to run — the offline bundle could only ever upgrade a
  host that had once been online. `install.sh` now takes `--offline
  <bundle-dir>` (pip pinned with `--no-index --find-links`, so it can never
  silently reach for the network and hang), and `install-offline.sh` stages the
  bundle's source tree into `/opt` and hands over to that same installer — one
  code path for online and offline, so they cannot drift apart. The bundle now
  ships the whole `deploy/` directory plus `setuptools`/`wheel`, and the build
  aborts rather than producing a bundle that quietly only upgrades. Each script
  refuses the other's job: an existing install is sent to `upgrade-offline.sh`
  (only that one backs up the database first), and a fresh host is sent to
  `install-offline.sh`. A Python minor-version mismatch against the bundle's
  compiled wheels is caught up front, before anything is written.

### Fixed

- **An offline install could report success while PDF rendering was broken.**
  Chromium's OS shared libraries (`libnss3`, `libatk1.0-0`, `libxkbcommon0`,
  `libgbm1`, `libasound2`, …) cannot be carried in a tarball, and offline mode
  deliberately skips `playwright install-deps` (it needs apt and a network) — so
  the browser installed, the upgrade printed "Complete", and the failure surfaced
  hours later in a scheduled report. `verify_report_engine()` now actually
  launches Chromium as the service user and renders a PDF; on failure it names
  the missing shared libraries via `ldd`, which is the one thing an air-gapped
  operator can act on. Wired into `install.sh`, `upgrade.sh`,
  `upgrade-offline.sh` and `install-report-engine.sh`, and reported in each
  final summary. Documentation said to verify this by hand — a check nobody
  runs is not a check.

- **`install.sh` could exit 127 at its last step after a perfectly successful
  install.** The systemd block was gated on `/etc/systemd/system` existing —
  which it does on hosts with no `systemctl` at all (containers, minimal
  images) — so the script died on the very last command and read as a failed
  install. It now requires `systemctl` itself and says plainly that the unit was
  not installed.
- **The render check could report "no Chromium installed" while it sat right
  there.** The `ldd` lookup hardcoded `chromium-*/chrome-linux/chrome`; current
  Playwright uses `chrome-linux64/` and a separate headless-shell build, so the
  missing-library list — the whole point of the check — was suppressed exactly
  when it was needed. It now finds the binaries, and the error excerpt shows the
  line that says what failed instead of Playwright's teardown chatter.

### Changed

- **The silent-`except` backlog is cleared: 125 sites -> 15.** The 2026-07 audit
  fixed the 28 dangerous ones and left 49 "degrades silently" tracked for a
  later batch; this is that batch. Every remaining site that could hide a real
  degradation now logs what it swallowed — `log.warning` where an operator would
  want to know (an audit record that was never written, an archive that was
  never sealed, a notification that never went out, a report schedule that
  outlived its report, a target stream left paused, an index that never came
  ready after mapping remediation), `log.debug` for genuine best-effort probes.
  The audit listener's 21 cache-refresh sites — the largest cluster, and the
  reason usernames could silently degrade to IP-only resolution — are all
  covered. What remains is benign by construction: `strptime` format-probing
  loops, `FileNotFoundError` on a file already gone, APScheduler's
  `JobLookupError` for a job that is not registered, and a `/proc` read for a
  process that exited mid-scan. A new sweep
  (`test_remaining_silent_excepts_are_narrow`) pins that: a broad `except:` /
  `except Exception:` that does nothing may not come back anywhere, and the
  ratchet budget drops 125 -> 15.

## [1.14.4] - 2026-09-05

### Fixed

- **An OpenSearch-direct scan could silently skip records — now it fails
  loudly.** `search_after` paginates on `(timestamp, _doc)`, but `_doc` is a
  **shard-local** Lucene id: two documents on different shards can carry the
  same sort key, and the next page excludes BOTH, including the one never
  returned. Nothing compared what was read against what the index held, and the
  chunks already written are recorded as covering their time range — so the gap
  was suppressed by dedup on every later run and could never be noticed.
  Production Graylog indices have **4 shards**; the e2e cluster has **1**, which
  is why no data-path test could catch it. Every scan now reconciles `fetched`
  against the pre-scan `_count` and raises `IncompleteIndexScan` naming the
  counts and the shard count. **This is detection, not a cure** — the cursor
  itself still needs a point-in-time or per-shard scan, and a gap inside an
  already-recorded chunk cannot be recovered without deleting that archive.
  Reading *more* than the count is drift, not loss, and is only logged; a
  cancel or backpressure stop closes the generator and is never reported as
  loss.
- **The upgrade claimed to add `op_audit.retention_days` and did not.** The
  `sed` appended after a `listen_port` line, which the minimal block the Web UI
  writes (`op_audit:` + `enabled:`) does not have — so it matched nothing,
  changed nothing, and the message above it announced success anyway. It now
  inserts after the `op_audit:` header, verifies the result, and says what
  actually happened. Verified against four real block shapes. No functional
  impact (the built-in default of 180 days applied regardless), but an upgrade
  that reports an edit it did not make is a defect in its own right.

### Changed

- **Record search is documented.** The feature shipped in 1.14.0 with nothing
  in either README, nothing on the docs site and no screenshots — it existed
  only in the changelog. Both READMEs now carry a section (what each of the two
  input boxes does, why the time range is mandatory, highlighting, CSV/JSON
  download, and an explicit statement of what it is *not*), the docs site has a
  feature card and a gallery entry, and there are screenshots in both languages.
- **The offline-upgrade documentation was wrong in three places.** It said the
  PDF-report engine is **not** in the bundle; the bundle has shipped the
  Playwright wheel, PyMuPDF, Pillow, a matching Chromium (~277 MB) and a CJK
  font for several releases, and `upgrade-offline.sh` installs all of them —
  measured 373 MB / 46 wheels for 1.14.3. It also omitted the one thing that
  actually blocks air-gapped hosts: Chromium's OS shared libraries cannot be
  carried in a tarball and `playwright install-deps` is deliberately skipped
  offline, so rendering fails at runtime while the upgrade reports success. And
  the Chinese text said the build host needed a matching Python *major* version
  when the wheels are `cp310` and require the *minor* version to match.
  Verified end to end by building from the published tarball and installing it
  on a host with PyPI blackholed.

## [1.14.3] - 2026-09-03

### Fixed

- **PRC vocabulary in the Traditional Chinese documentation.** `高亮` reached a
  release note, and keeping such terms out should not depend on someone
  noticing. The term is now 醒目提示 (語法上色 for code colouring), and the same sweep cleaned 腳本 →
  指令碼, 自適應 → 自動調節, 靜默 → 無聲, 日誌 → 記錄 and 刷新 → 重新整理
  from README / CONFIG / TESTING / DEFECTS-zh_TW.

### Changed

- **Taiwanese terminology is now a build gate**
  (`test_zh_docs_use_taiwanese_terminology`): 37 PRC terms fail the build if
  they appear in any published zh_TW document or in `i18n.js`. CHANGELOG
  is deliberately excluded — it is a dated record, and several entries quote
  the PRC term on purpose because they document the replacement
  (`日誌 → 記錄`); rewriting those would make them nonsense. `用戶端` (client)
  is whitelisted as a legitimate Taiwanese term.

## [1.14.2] - 2026-09-02

### Added

- **Download search results as CSV or JSON.** Exports every record matching
  the search across ALL pages, not the page on screen. The server re-scans in
  fixed-size pages and streams each one out, so peak memory is one page
  whether the export is 500 rows or a million; the generator is synchronous so
  Starlette runs it off the event loop and the rest of the UI stays live. The
  browser is handed the stream directly (`Content-Disposition`), which writes
  to disk without the tab ever holding the file. CSV carries time, source,
  level, record and archive file, with a UTF-8 BOM so Excel does not mangle
  Chinese; JSON Lines carries every field plus `_jt_source_archive` for
  provenance. Capped at 1,000,000 rows, and the cap is **marked in the file**
  when reached rather than silently truncating. Audited as `search_exported` —
  taking records out of the archive is egress.

- **Matched keywords and field values are highlighted in the results**, so the
  reason a record is in the list is visible without re-reading the line — in
  the Record column and in the expanded record, not in Source (one short value
  the reader already scans; marking it is noise). A field filter marks its
  key as well as its value, so `source=fw01` reads as the reason rather than a
  coincidence. Highlighting builds HTML out of a log line, so the string is
  split into matched and unmatched spans and each is escaped **before** the
  marks go in — a record containing `<img src=x onerror=...>` renders as text.

### Fixed

- **Expanding a search result showed the WRONG record.** Each hit occupies two
  rows (the summary and its hidden detail), but the hit index was taken from
  the row count, so hit *n* claimed index *2n*: clicking a row opened a later
  hit's detail and rendered a different record's fields into it. Hit 0 worked
  by coincidence (2×0 = 0), which is how it passed a two-row check. In a tool
  used for audit and forensics, being shown a record you did not click is the
  worst failure available; the UI test now expands the SECOND row and asserts
  the panel carries that row's own marker.
- **Static assets could stay stale after an upgrade.** `app.js` and the
  stylesheets were served with an ETag but no `Cache-Control`, so browsers
  applied heuristic caching and could keep the previous release's JavaScript
  running against the new backend without revalidating — a fixed bug reappears
  and the version in the sidebar says it should not. Every stylesheet and
  script URL now carries `?v={{ version }}`, so a release is a new URL.

- **Expanding a search result pulled the table inwards.** The expanded-record
  row spans the table with a `colspan`, which was hardcoded to 6 — but the
  column picker hides columns with `display:none`, and the default view shows
  four. The browser invented the two missing columns, and under
  `table-layout: fixed` those phantoms took an equal share of the leftover
  width, so the Record column collapsed to a third of its size and the table
  visibly shrank the moment a row was expanded. The colspan is now derived from
  the visible columns and recomputed when the picker changes, so rows already
  on screen follow too.
- **Search-result rows could disagree with their own header about which
  columns exist.** Hiding a column set `display:none` on each matching cell,
  which only reached the rows that existed at that moment — every row appended
  afterwards kept all six cells, landed in the wrong column slots and squeezed
  the record text into the action column's 96 px. It survived only because the
  publish path re-applied the preferences after each batch; any other caller
  reproduced the broken layout. Column visibility is now one class on the
  table, so a row is born with the right columns hidden.

### Changed

- **Expanding a record now shows every field immediately.** It used to stop at
  12 with a "… N more fields (click to show)" link; expanding is already the
  deliberate "show me everything" click, and a second click to reach the field
  you came for is the wrong trade. Wide-schema records (over 1,100 fields on
  one box) are handled by capping the box height and scrolling inside it
  instead of burying the rest of the results.
- **Notifications put a blank line before the send time.** It was glued to the
  last body line, so when that line was an indented bullet — a sub-second
  overflow timestamp, an error entry — the footer read as one more list item.
- **Cancel buttons that were missing their icon** now have one: record search,
  Job History cancel, and the confirmation dialog's Cancel.
- **Record-search wording is less chatty**: "How to search" → "Search syntax",
  "{n} hits — that is all of them in this range" → "{n} matches — all results
  in this range are shown".
- **Keywords vs Field filters is now explained where the reader is.** Two text
  boxes labelled only with a noun did not say which took what, and the syntax
  help made it worse: the examples were one ungrouped list, and the last one —
  `deny source=fw01`, "combine both" — was simply wrong. Typed into the
  Keywords box a field filter is matched as literal text and finds nothing.
  Each box's label now states what it does, the examples are grouped by the
  box they belong in, and the combined case says explicitly which value goes
  in which box.
- **The syntax help is laid out properly.** It was a `<table>`, so it inherited
  the global table styling — a card background, a border and shrink-to-fit
  width — and rendered as a narrow bordered box floating inside a full-width
  panel with dead space beside it, the second group heading picking up a zebra
  stripe its peer did not. It is a two-column grid now: examples sized to the
  widest one, descriptions aligned against them, spanning the panel.
- `scripts/ui-sim-test.py` now walks the record-search tab and asserts the
  rendered geometry — table and record-column width unchanged across an
  expand, colspan equal to the visible column count, header and body agreeing
  on the columns, and every field shown without a second click. The colspan
  and column-visibility defects are pure layout, invisible to any backend
  test.

## [1.14.1] - 2026-09-01

### Fixed

- **Audit coverage.** An inventory of all 96 routes found 18 of the 43
  state-changing ones with no audit record — including `POST /cleanup`, which
  deletes archive files: deleting ONE archive was audited, deleting hundreds by
  retention was not. Eight are now audited (cleanup, schedule delete, archive
  rescan, verify, OpenSearch host reorder, import pause/resume/rate, test
  notification), and `tests/test_audit_coverage.py` requires every future
  state-changing route to be audited or explicitly justified as read-only.
- **jt-glogarch's own operation log is now readable.** `audit_log` has been
  written since the first release — who deleted archives, changed settings, ran
  a search — with no interface at all: the endpoint existed and no page called
  it, so the only way to read it was to open the SQLite file. Operation Audit
  now has a second tab for it, filterable by user / action / time and paged.
- **Six CSS variables were used but never defined**, across a third stylesheet
  (`util.css`) that earlier sweeps never read. Three fell back to hardcoded
  LIGHT colours in both themes — the report-fingerprint dialog rendered as a
  pale panel with pale text on a dark page — and two had no fallback at all, so
  those declarations were silently discarded.
- **`data-i18n-label` was an invented attribute** that `applyI18n` never
  handled, so the archive list's column names were English in a Chinese UI from
  the day they were added.
- **A finished job now says what it did.** The Note column was written only
  when something exceptional happened, so a clean run left it EMPTY — on one
  box 28 of 38 completed imports (74%) and 17 of 156 completed exports had no
  note at all. The more normal the run, the less the row told you: a row
  reading "6,662,908" said nothing about what was imported or where it went.
  Both exporters and every import path now lead with a summary
  ("3 archive(s), 6,662,908 records via GELF"), keeping any existing note
  (skipped chunks, compliance warning, where-to-find hint) after it.
- **Search usage is shown as examples, not prose.** The quoting rule lived
  inside the keyword placeholder, where a 62-character sentence was cut off
  mid-word — the one thing a reader needed was the part they could not see.
  There is now a short table of examples (`error`, `firewall deny`,
  `"connection refused"`, `source=fw01`, and the two combined) plus an explicit
  list of what is NOT supported. The keyword placeholder is short again, and a
  sweep keeps it under 30 characters.
- **The per-page dropdown was 2px shorter than the inputs beside it.**
- **`formatEta` reported "0m" for anything under a minute** — a search
  estimated at 7 seconds was advertised as taking no time at all. Under 90
  seconds now reads in seconds. Also affects the running-job estimate.

### Added

- **Every Python file now carries an SPDX licence header**
  (`AGPL-3.0-or-later`). AGPL does not require per-file headers, but a single
  `.py` lifted out of the tree otherwise carries no licence at all — and this
  project is AGPL precisely because it cares where the code ends up. A sweep
  requires new files to have one, and checks the three places that state the
  licence (LICENSE, pyproject, source) still agree.
- **New static sweeps for the failure classes found this release**: CSS
  variables used but never defined (across ALL stylesheets, not just
  style.css), theme tokens defined for only one theme, `data-i18n-*`
  attributes nothing handles, and PRC terminology in UI strings.

## [1.14.0] - 2026-09-01

### Added

- **Search records inside the archives, from the Archives page.** Deliberately
  not a second Graylog: keywords (space-separated = AND) plus optional
  `field=value` filters, over the time range already selected above. No index
  exists, so the design is about not reading most of the corpus:
  - The DB prunes first — time range, server and stream usually eliminate
    >99% of archives before a file is opened. The time range is REQUIRED for
    that reason, not defaulted.
  - What survives gets a two-stage scan. Measured on a real 49.5 MB / 303,825
    message archive: a chunked byte prefilter costs 1.57 s and rejects an
    archive that cannot match, versus 8.54 s to parse one. Only archives that
    really contain the terms pay the parse.
  - The scan reads fixed-size chunks, not lines. The writer emits one JSON
    document with NO newlines, so a line-oriented read (what `zgrep` does)
    returns the whole archive as a single object — measured peak RSS +1,334 MB
    against +8 MB for chunked, on boxes that already OOM during imports.
  - `POST /api/search/plan` states the cost (archives, records, estimated
    time) BEFORE the search runs, because the difference between an hour and a
    month here is seconds versus tens of minutes.
  - Results page 500 at a time and **"Load more" RESUMES from a server-side
    cursor** — archives already scanned are never reopened. The UI says
    plainly whether more exist or that is all of them in the range.
  - Search yields to archiving: it pauses briefly per archive while an export
    or import holds a lock, and says so on screen.
  - **Results appear as they are found**, including from inside an archive
    still being parsed — measured on a 3,250-archive range, the first hits now
    show at 2 s instead of 13 s, and the count climbs every second after that.
    The archive total is counted before the worker starts, so the progress line
    never reads "0 / 0" with an empty bar, and a spinner runs while it works.
  - Every refusal carries a translatable code rather than an English sentence.
    A Chinese interface was answering "Enter a keyword or a field filter".
  - Expanding a hit shows the full record, syntax-highlighted, with the
    archive file it came from. Records carry 47 fields on one box and over
    1,100 on another, so the first 12 populated fields show by default.

## [1.13.93] - 2026-09-01

### Fixed

- **Long dashboard numbers were cut off, not shrunk.** `.stat-card` sets
  `overflow:hidden` for its sparkline, and `.card-value` had a fixed 1.8em, so
  a value wider than the 200px card was silently clipped — a count of
  1,060,702,960 records displayed as `1,060,702,96`. The value now steps down
  through size tiers and stays on one line; measured in a real browser, every
  magnitude up to 10^18 records fits.
- **Two elements meant to start hidden were visible until script hid them.**
  `index.html` used literal `style="display:none"`, which the app's OWN
  `style-src 'self'` CSP refuses (`style-src-attr`), so the browser blocked it
  and logged a console error on every dashboard load. They now use an
  `.is-hidden` class. JS toggling was never affected — CSSOM assignment
  (`el.style.display`) is not blocked, only the HTML attribute.
- **The release gate silently skipped its post-login checks.** `ui-smoke.py`
  only runs them when credentials are supplied, and said nothing when they were
  not — which is why the CSP error above went unseen. It now states
  `post-login checks NOT run`, and `run-tests.sh` surfaces that line.

### Added

- `tests/test_static_sweeps.py` rejects any inline `style="…"` attribute in a
  template: our own CSP makes them inert, so they look applied and are not.
- The UI smoke asserts dashboard stat values are never clipped, at magnitudes
  from thousands to 10^18. No Python test can measure rendered type.

## [1.13.92] - 2026-08-31

### Fixed

- **A manual export that never started no longer reports "started".** The
  per-server lock refuses a run by raising, but the job row is created INSIDE
  the exporter, AFTER that lock — so a refused run left no row at all, and the
  failure was recorded only in an in-memory list the Job History page does not
  read. `POST /api/export` had already answered 200. After a stuck scheduled
  export was cancelled, Run now said it had started, and nothing appeared
  anywhere. The route now answers **409** with the reason, and any
  failure that happens before the exporter writes its own row still leaves a
  failed row in Job History (secrets sanitized).
- **`verify_for_url()` read a field that does not exist**, so the setting it
  was written to honour never reached anything. `Settings.servers` is the
  field; the helper asked for `graylog_servers`, `getattr` returned `[]`, and
  every call quietly fell through to the default. The feature shipped in
  1.13.91 was inert. Its test built a hand-rolled stub that used the same
  invented name, so the two agreed with each other and disagreed with the
  model; the test now constructs a real `Settings` object.
- **The audit heartbeat alert can be diagnosed, and stops flapping.** Each
  server's probe failure was logged at DEBUG, which the service's INFO level
  drops, so "nginx unreachable on all Graylog servers" arrived with no cause —
  timeout, certificate and DNS all looked identical. Reasons are now logged at
  WARNING and carried in the alert body. A single failed probe no longer
  alerts: two consecutive failures (~10 min) are required, after the alert was
  seen firing, clearing and firing again within 11 minutes while both servers
  answered in 50 ms.

## [1.13.91] - 2026-08-27

### Security

- **A configured `verify_ssl` now reaches every HTTPS call.** Seven call sites
  hardcoded `verify=False`, so an operator who had deliberately turned
  certificate verification ON got it on most paths and silently NOT on those —
  several of which transmit Graylog or OpenSearch credentials (the audit
  listener's nginx probe, the journal monitor, two import-target routes, two
  OpenSearch preflight calls, and `streams-cleanup`). `audit/listener.py` had
  six sibling calls doing it correctly and one that did not. `PreflightChecker`
  was ignoring its own `self.verify_ssl`. Paths that take an ad-hoc target URL
  (no server config) now inherit the setting from a configured server with the
  same host:port, and otherwise keep the previous behaviour — turning
  verification on for a site that never asked is the direction that breaks a
  working system.
- **The audit syslog receiver's bind address is configurable** —
  `op_audit.listen_host`, defaulting to the previous `0.0.0.0`. A multi-homed
  box can now pin it to the one network its Graylog nodes reach it on. The IP
  allowlist still applies either way.

### Added

- **Bandit is now a release gate** (`scripts/bandit-scan.sh`, run by
  `run-tests.sh`). OWASP ZAP is a DYNAMIC scan of the running web surface and
  structurally cannot see `verify=False`, a hardcoded credential, or a
  concatenated SQL string; Bandit reads the source. HIGH and MEDIUM must be
  ZERO — fix, or annotate the line with `# nosec <IDs> - <reason>`, never
  disable a whole rule. LOW is ratcheted (budget 8, only ever down) EXCLUDING
  B110/B112, which stay owned by `tests/test_static_sweeps.py` and its own
  budget: two rules for one decision is how gates end up contradicting each
  other. The first run found the seven `verify=False` sites above; the eleven
  SQL-injection hits were all verified false positives (fixed literal fragments
  with bound parameters, or whitelisted column names) and are annotated with
  the reason each is safe.
- `tests/test_tls_verify.py` — an AST check that no call hardcodes
  `verify=False`, so the invariant holds in the ordinary test run even where
  bandit is not installed.

## [1.13.90] - 2026-08-27

### Fixed

- **A working multi-week export is no longer reported as stuck.** The escalation
  added in 1.13.87 counted consecutive lock-skips only, so a first full backlog
  — legitimately billions of records over weeks — would displace its daily run,
  hit the streak, and alert the operator that "no data is being archived by this
  schedule", inviting them to cancel the job or restart the service. Both would
  have destroyed days of real work, and the claim was simply false. The skip
  handler now looks at what the lock is protecting: no running export at all
  means the lock really is stale (alert, restart clears it); running and
  advancing is healthy (logged with its progress, never alerted); running but
  NOT advancing across several runs gets its own message that says exactly that,
  and warns that a throttled export is paused on purpose and resumes by itself.

### Added

- **Running jobs show how much longer they have.** A job sat at "4% · 58h26m"
  on an 11.58-billion-record backlog with no way to tell whether that meant
  another day or another two months — it was 53. Job History and the sidebar now
  show a remaining estimate derived from the rate the job has actually averaged
  (`~53d left`), deliberately coarse and suppressed until there is enough signal
  to be worth showing. "Looks stuck" is what gets a working job cancelled.

## [1.13.89] - 2026-08-25

### Fixed

- **The sub-second overflow notice now explains itself.** It led with a coined
  term ("sub-second overflow") and stated the mechanism without the meaning, so
  the reader could not tell what had been lost or what to do. It now says plainly
  that one millisecond held more than 10,000 messages, that 10,000 is the most
  Graylog's API returns per query, that everything else WAS archived and the run
  did not fail, and that only these windows need re-running in OpenSearch Direct.
- **The listed overflow timestamps now show local time as well as UTC.** Graylog
  returns UTC; the operator re-runs the window in a UI showing their own zone. On
  Asia/Taipei that is an 8-hour gap, so a bare `...Z` invited re-running the wrong
  eight hours — the one action the notice exists to prompt.
- **Notification stats line up in one column.** Labels of different lengths
  (`匯出區段` is 4 characters, `模式` is 2) left every value starting at a
  different column in the monospace body. Labels are now padded to a common
  DISPLAY width — CJK counts as two columns — for export, import, cleanup and
  verify, in both languages. A blank line separates the stats from any
  error/overflow explanation below them.
- **Chinese notifications use full-width colons.** Every zh body used a
  half-width `:` directly after CJK, against the project's own convention.
- **Telegram notifications containing a URL were silently never delivered.**
  The body is sent with `parse_mode=HTML`, and error text substitutes long URLs
  with a literal `<url>`, which Telegram rejects as an unsupported tag (HTTP
  400); the caller turned that into `success: False` and nothing surfaced it.
  The body is now HTML-escaped, and wrapped in `<pre>` so the aligned columns
  survive there too.

## [1.13.88] - 2026-08-24

### Fixed

- **A long report no longer sits at 0% for its whole run.** A 90-day report is
  split into a dozen or more 7-day queries that can take many minutes, and
  nothing updated the job row until the PDF was written — Job History showed
  0% the entire time, which reads as a hang or a failure. Each finished slice
  now updates the job (`3 / 13`, capped at 95% so the bar can't claim "done"
  before the PDF is rendered). A report covering several dashboards accumulates
  instead of restarting each one at 0 — the count only ever climbs
  (13/13 → 13/26 → 26/26), because a bar that goes backwards reads as a restart.
  The sidebar's running-job bar no longer forces every report to an
  indeterminate spinner; it shows the real slice count as soon as there is one.

## [1.13.87] - 2026-08-24

### Fixed

- **Cancelling a SCHEDULED export left it running and its lock held — nightly
  archiving then silently stopped for weeks.** Cancellation was implemented
  ONLY by the `progress_callback` raising, which the Web UI supplies but the
  scheduler does not. Cancelling a scheduled export therefore marked the job
  "cancelled" in the UI while the coroutine kept running and kept the
  per-server lock; every run afterwards logged an info-level "Previous export
  still holds lock, skipping this scheduled run", the Schedules page still
  showed a healthy cron-computed next run, and archiving stopped
  for ~4 weeks (recovered only by a service restart, which clears the
  in-memory lock). Both exporters now register themselves in a
  `job_id -> exporter` registry (mirroring the import side's
  `get_import_control`), `/jobs/{id}/cancel` signals the run directly, and the
  exporter's own `_cancelled` checkpoints unwind it so `finally` releases the
  lock.
- **A stale lock can no longer hide.** Three consecutive lock-skips for the
  same schedule now log at ERROR and send a notification naming the schedule
  and the remedy. One or two skips is a genuinely long export; a streak means
  nothing is being archived.

## [1.13.86] - 2026-08-24

### Fixed

- **A report caption could make the requested window vanish.** When a widget's
  data spans less than what was asked for, the caption showed only the DATA
  extent — a 90-day report whose logs covered 6 days read "Last 6d
  (2026-08-18 … 2026-08-24)", so the reader concluded only 6 days had been
  requested (or that only 6 days of logs exist, with no way to tell which).
  Both are now stated: "Last 6d (…) ⚠ requested Last 90d; data exists only for
  the range shown". A 10% tolerance keeps the note off when the data really
  does cover the request.

- **A long-running scheduled export showed a misleading "next run" instead of
  "running".** The Schedules page computed next-run from the cron expression
  ALONE, and the UI's running-detection read `/api/jobs` (newest 50) — so an
  export started weeks earlier had fallen off that list entirely. The row then
  showed a stale last-run plus a future next-run, reading as "the schedule is
  broken" while the export was in fact still working. `list_running_jobs()`
  now finds a running job of any age and the row shows "running (since …)".

### Changed

- **Every report table now states its total row count.** Previously a table
  said nothing at all unless it was truncated (and then only "first 40"), so
  the reader had to count rows by hand to know how many entries a table
  represented. Now: "12 rows" when complete, "showing first 40 of 128 rows"
  when truncated — a truncated table always says what it is a subset OF.

## [1.13.85] - 2026-08-18

### Fixed

- **Sub-second overflows were reported as "chunks failed, will retry next
  run" — so a healthy export looked like it kept failing.** After 1.13.83 kept
  the chunk (losing only the overflow of one over-full second), the overflow
  notices were still put in `result.errors`, which the notification described
  as failed chunks that would retry. A run that archived 9.1M records and hit
  three over-full seconds (02:02:30, 12:52:08, 12:52:09) e-mailed
  "⚠️ Export Completed with Errors — 3 chunk(s) failed, will retry", alarming
  the operator. Overflows are now a SEPARATE category (`result.truncations`):
  its own non-alarming title ("Export Complete — sub-second overflow, not a
  failure"), routed as a normal export-complete event (not an ERROR alert),
  and worded accurately — those chunks WERE archived and will NOT retry;
  re-run just those windows in OpenSearch Direct mode to capture the overflow.
  A real chunk failure still outranks an overflow and still reports as an error.

## [1.13.84] - 2026-08-15

### Changed

- **License changed from Apache-2.0 to AGPL-3.0-or-later.** The `LICENSE` file
  now carries the verbatim GNU Affero General Public License v3 text (fetched
  from gnu.org) plus the project copyright notice. All license references were
  updated in step: `pyproject.toml` (`license = "AGPL-3.0-or-later"`), both
  READMEs (badge, header, footer), and both documentation pages (en / zh-TW).
  Third-party dependency licenses in `THIRD-PARTY-LICENSES.md` are unchanged
  (they retain their own terms).

## [1.13.83] - 2026-08-15

### Fixed

- **API export lost a WHOLE chunk (a full hour by default) when a single
  timestamp held more than 10,000 messages — not just the overflow.** On a
  high-volume second (common with syslog sources that emit whole-second
  timestamps, e.g. `12:23:03.000`), Graylog's offset-paginated REST API cannot
  read past the first 10,000. The old code raised, the exporter caught it as
  "Chunk N failed" and DELETED the chunk's partial file — discarding every
  message before AND after that millisecond that had already been fetched.
  Now the export keeps everything it read, skips past that one millisecond,
  continues the chunk, and records the truncation precisely (timestamp + count
  kept) so the notification tells the operator exactly which sub-second window
  to re-fetch in OpenSearch Direct mode. Blast radius: a whole hour → the
  overflow of one millisecond. Verified against a live Graylog seeded with
  12,000 messages at one second plus 5 after: the 5 "after" messages are
  preserved and the overflow is reported, where the old behaviour lost all
  12,005.

## [1.13.82] - 2026-08-15

### Fixed

- **upgrade.sh / upgrade-offline.sh: the DB backup never ran.** The presence
  probe `python3 -m glogarch db-backup --help` was executed from root's cwd;
  `-m glogarch` loads config before argparse, so reading `./config.yaml`
  raised `PermissionError` and the probe exited non-zero — every upgrade then
  took the `skip: db-backup not available in current version` branch and
  backed up NOTHING, while printing a benign-looking skip line. The probe now
  runs inside `$INSTALL_DIR` (the actual backup call already did). Verified
  live: `/var/backups/jt-glogarch/` went from 0 files to a real 9.6 MB
  snapshot. Regression-pinned in `test_upgrade_script.py`.
- **API export: the "single-millisecond >10000 messages" error suggested a
  fix that cannot work.** It advised reducing `chunk_duration_minutes`, but
  the collision is within one millisecond — no chunk size helps. The message
  now names the only real remedy: switch the export to OpenSearch Direct mode
  (`search_after`, no `max_result_window` limit).

## [1.13.81] - 2026-08-05

### Fixed

- **The mapping field limit now follows the data — a 25,015-archive site
  aborted at the hardcoded 10,000.** The bulk template PUT itself was rejected
  with "Limit of total fields [10000] has been exceeded" and the whole
  2.4B-record import stopped. Three layers, all sized from the ACTUAL
  aggregated field count (`max(10000, fields x 1.2 + 500)`):
  1. the index template carries the computed limit (future rotated indices
     inherit it),
  2. if OpenSearch still rejects it (multi-fields, other templates), the
     limit is doubled ONCE and retried instead of aborting,
  3. the final limit is also pushed onto EXISTING `<pattern>_*` indices —
     templates only bind at index creation, so a retry into already-created
     indices would otherwise still fail.
  The GELF path's field-limit template gets the same sizing and the same
  existing-indices layer.

## [1.13.80] - 2026-08-05

### Fixed

- **Bulk-importing an API-mode archive failed on EVERY document.** Graylog's
  index template maps `timestamp` as date with format
  `uuuu-MM-dd HH:mm:ss.SSS` and rejects ISO-8601 — and API-mode archives store
  exactly what the REST API returns: ISO (`2026-08-04T13:00:00.000Z`). A live
  bulk import failed 380,961 of 380,961 with `mapper_parsing_exception`. The
  bulk writer now normalises `timestamp` to the native format (timezone-aware
  values converted to UTC; unparseable values left for reconciliation to
  report honestly). Verified live: the same archive re-imported
  380,961/380,961 with zero failures. The e2e suite gains step [4b] —
  bulk-importing an API-MODE archive — because only OS-export→bulk (native
  timestamps) was ever covered, which is how this combination shipped broken.
- **A new bulk target's deletion cap is now sized to the batch at creation.**
  The fixed default (30 indices, SizeBased 32 GiB rotation) meant a 3.5 TB
  restore (~111 indices) would have retention deleting freshly-imported data
  mid-import. Preflight now creates the set with `max(30, estimate + 20%)`;
  an EXISTING set's cap is the operator's setting and is never touched. The
  pre-import estimate uses the same 32 GiB maths (it previously assumed a
  20M-docs rotation the set is not actually created with).

## [1.13.79] - 2026-08-05

### Fixed

- **Capacity estimate for a not-yet-existing bulk target showed "~0 indices"
  plus a spurious red "MAY NOT FIT" verdict.** The fresh-set path omitted the
  `sufficient` field (undefined is falsy) and returned 0 estimated indices.
  It now estimates against the parameters the set WILL be created with
  (20M docs/index, deletion cap 30), and the misleading "cannot read the
  OpenSearch data-path disk" hint is no longer shown for a set that was never
  probed because it does not exist yet.

## [1.13.78] - 2026-08-01

### Fixed

- **Category charts silently dropped labels — fixed as a CLASS.** The
  thin-to-12-horizontal-ticks axis treatment exists for TIME buckets; applied
  to CATEGORY axes it let Chart.js skip whatever did not fit horizontally — a
  12-host alert ranking rendered with 3 labelled bars, a 13-country ranking
  with 7. Every chart type over category keys (bar, line, area, scatter,
  single- and multi-series, via a single shared `_cat_ticks()` helper) now
  labels EVERY entry, slanted to fit; time axes keep the thinned treatment.
  Related silent truncation in the same sweep: a categorical bar capped to 15
  bars now says "top 15 of N" instead of posing as the complete population.

- **The human-readable cron label used the wrong day-of-week numbering.**
  v1.13.75 labelled `... * 6` as Sunday, following APScheduler's raw
  `from_crontab` semantics — but the backend already runs every user cron
  through `posix_cron_to_apscheduler()`, so what the operator types is plain
  POSIX (0/7=Sun, 6=Sat). Verified against three real scheduled firings
  (all Saturdays). The label now uses POSIX numbering, and accepts `7` for
  Sunday.

## [1.13.77] - 2026-07-31

### Fixed

- **The pre-import capacity estimate now targets the index set the chosen mode
  actually lands in.** It always computed against the DEFAULT index set — for
  Bulk mode that is simply the wrong set (bulk writes into its target
  pattern's own set, e.g. `jt_restored`, which may not even exist yet).
  Switching modes now recomputes the estimate; a not-yet-existing bulk target
  reports "will be created on import (isolated, 30-index cap)".
- **The capacity risk is now stated per mode.** GELF: restored data MIXES into
  the live default set — if the batch exceeds the set's retention, rotation
  deletes the OLDEST LIVE indices; for large restores prefer Bulk or raise max
  indices first. Bulk: isolated in its own set and easy to delete afterwards,
  but it still consumes the same cluster disk.

## [1.13.76] - 2026-07-30

### Changed

- **Hardware Sizing card: import-mode guidance shows BOTH restore paths.** The
  single heap recommendation misled co-located sites because the two import
  modes stress different components. The card now states: GELF import loads
  Graylog (heap / journal / buffers — raise Graylog `-Xmx` first, OpenSearch
  matters less), while Bulk import writes straight to OpenSearch (heap plus an
  equal amount of page cache — Graylog heap barely matters). Shown whenever
  co-located JVMs are detected.

## [1.13.75] - 2026-07-29

### Changed

- **Schedules: the Cron column is now human-readable.** `0 3 * * *` renders
  as "daily 03:00", `0 4 1 * *` as "monthly day 1 04:00", `*/15 * * * *` as
  "every 15 min"; the raw expression stays underneath in small type and in the
  tooltip. Day-of-week names follow APScheduler semantics (0=Mon .. 6=Sun) —
  the same way the backend actually parses these expressions, which differs
  from POSIX cron. Unrecognised patterns fall back to the raw expression.

## [1.13.74] - 2026-07-29

### Fixed

- **A user-cancelled import no longer notifies as "Import Completed with
  Errors".** The operator pressed Cancel and received a mail listing
  "Import failed for archive NNNN: Job cancelled by user" as an ERROR — which
  reads as a failed/partial import. A cancel now sends its own
  "⏹️ Import Cancelled by User" notification; the cancel pseudo-error is
  dropped from the error list while any REAL errors that happened before the
  cancel are still shown.

- **Job History polling was a permanent CPU tax that grew with history.** The
  UI reads the newest 50 jobs every ~2 s; without an index that is a
  full-table sort — measured 140 ms/call at 50K job rows (7% of a core,
  forever, on the co-located VM), 2.9 ms with the new `idx_jobs_created`
  (auto-migration). Job rows also grew unboundedly — every scheduled run adds
  one; TERMINAL rows older than `retention.job_history_days` are pruned by the
  daily internal heartbeat — **opt-in (default 0 = keep forever)**, because a
  nonzero default would have an upgrade silently delete history the previous
  version was keeping. Running
  rows are never touched, whatever their age.

- **Export dedup cost grew linearly with total archives — measured 8x faster
  at 200K archives.** `covered_ranges()` was re-fetching the ~70K API-mode
  (stream_id IS NULL) rows inside every one of a run's 54 calls on a
  27-index-set site: ~45 s of DB scanning per scheduled run, growing with
  archive count. Now: canonical fixed-width timestamps merge lexicographically
  (only merged spans are parsed), the identical-for-every-index NULL spans are
  fetched once per run, per-index rows are a direct seek on a new
  `idx_archives_srv_stream_time` index (added by auto-migration). Measured:
  44 s -> 5.2 s per run at 200K archives; results verified byte-identical to
  the unoptimised path. Perf regression tests pin the run pattern.
- **`chunk_duration_minutes <= 0` in a hand-edited config could hang the
  export forever.** The chunk splitter's loop never advanced (infinite loop,
  unbounded list, CPU+RAM pegged); the OpenSearch path would have opened one
  archive file per message. Clamped to >=1 at both use sites — clamping, not
  config rejection, so an upgrade can never refuse to start over an old value.

- **Four XSS sites: API/job error strings rendered into innerHTML without
  `esc()`.** Error strings can embed remote-server response text. Same class
  as the shipped OpenSearch-test XSS; now also a permanent gate.
- **i18n.js zh-TW strings: 8 lines of half-width punctuation adjacent to CJK
  fixed, 1 PRC term (去重 → 重複資料刪除).** Both rules were documented but
  never machine-checked in i18n.js; now gated (punctuation + terminology
  sweeps in `test_static_sweeps.py`).

## [1.13.73] - 2026-07-29

### Fixed — systematic audit of shipped failure classes

Every class below produced a real released bug; each is now both fixed AND
held closed by a permanent gate (`tests/test_static_sweeps.py`).

- **28 DANGEROUS silent `except: pass` sites now log what they swallow.** A
  full audit classified all 153 such sites (28 dangerous / 49 silently
  degrading / 76 benign). The dangerous cluster was job/status DB writes
  swallowed whole — a failed status write left a job showing "running"
  forever; schema migrations that could silently break audit and
  report-history inserts; verify's HMAC tamper check erroring and the archive
  still reported by SHA256 alone; cancel claiming success while the bulk
  import kept running; report cron registration failing so a saved schedule
  never fired. A count ratchet (budget 125, down only) blocks new ones.
- **Backup prune reported files it failed to delete as deleted.** The count
  now reflects only what was actually removed, and failures are logged.
- **24 function-local imports shadowing module-level imports removed** — the
  exact pattern that made `datetime` local to a whole function and broke the
  wide-window report path.
- **i18n: the setup wizard showed the literal text `setup_saving` while
  saving**; `t('error')` rendered its raw key. Both defined in en + zh-TW.
- New permanent gates: pyflakes undefined-name sweep, local-import-shadowing
  sweep, i18n both-languages completeness, and data-act handler existence
  (a `data-act` pointing at a nonexistent function is a button that silently
  does nothing — the import-dialog Cancel failure mode).

## [1.13.72] - 2026-07-29

### Fixed

- **The clear-before-import preselection now follows the import mode.** The
  two modes land in DIFFERENT index sets: GELF goes through Graylog's pipeline
  into the default index set, while Bulk writes straight into its target
  pattern's set (default `jt_restored`). The dropdown used to preselect the
  default set unconditionally — a bulk operator following it would delete
  unrelated data while the bad mappings in the real destination survived.
  GELF now preselects the default set, Bulk preselects its target pattern's
  set, switching modes re-picks, and a first bulk import to a not-yet-existing
  pattern says "nothing to clear" instead.
- **Bulk mode never falls back to the default index set.** When the bulk
  target pattern does not exist yet, the dropdown now preselects nothing and
  "Clear now" stays disabled (with the "nothing to clear" hint) — previously
  it fell back to preselecting the default set, which is almost never the
  right thing to clear for a bulk import.
- **Settings → Import defaults now suggests the Graylog API URL from the GELF
  host too.** v1.13.67 added the rule to the import dialog only, so the
  settings form still showed a filled-in GELF host next to an empty (required)
  API URL. Same rule, same field precedence: the suggestion tracks the host
  while the URL field is empty or still carrying the suggestion, and never
  overwrites anything the operator typed.

## [1.13.71] - 2026-07-29

### Fixed

- **Wide-window coarsening and slicing silently never fired on real data.**
  Both were live-schema mismatches: Graylog's search definition writes
  intervals as `{"timeunit":"5m"}` and series as `{"type":"count"}`, while the
  code parsed only the widget-config shapes (`{"value":5,"unit":"minutes"}` /
  `{"function":"count()"}`). Every unit test stayed green, and the previous
  "sliced equals unsliced" verification passed because BOTH runs were
  unsliced. Both schemas are now understood and pinned by tests.

### Added

- **Standard live test `scripts/report-bigrange-test.py`** — creates a
  throwaway dashboard (fixed-5m timeline + avg widget), runs a 90-day rebuild
  and asserts: coarsening announced on the widget, the unsliceable aggregation
  labelled, sliced totals exactly equal to an unsliced control, and a real PDF
  renders. Mandatory for report-affecting changes (see TESTING.md).

## [1.13.70] - 2026-07-29

### Fixed

- **Cancel in the import dialog did nothing.** The handler's first line called
  `customConfirm(...)` — a function that does not exist anywhere in the
  codebase — so it died with a ReferenceError before ever reaching the API.
  Pause (a different handler) worked, and Cancel from Job History (a different
  code path) worked, which is why only this button was dead. Verified end to
  end: a real click now stops a running import within one batch
  (5,925 of 374,106 messages sent, then stopped).
- **A cancelled import is now recorded as `cancelled`.** It used to be written
  as `completed` at 100%, so Job History showed "completed — 5,925/374,106",
  which reads as massive data loss instead of "you pressed Cancel". Progress
  now also reflects how far it actually got.
- **The clear-target-indices dropdown rendered empty even after loading.** The
  custom dropdown skin is built at page load, when the select has no options;
  filling it later updates only the hidden native element. The skin is now
  repainted after load. Expanding the section also auto-connects and loads
  (with a visible "reading index sets…" state), instead of waiting for a
  separate button press.

### Added

- **Wide-window reports are now tractable — and honest** (`report/bigrange.py`).
  A widget saved with a fixed 5-minute interval asks Graylog for 25,920 buckets
  over 90 days, multiplied by every widget in the same search — the root cost
  behind the truncated 3-month report. Two mechanisms:
  - *Interval coarsening*: exploding fixed intervals are scaled to keep <=500
    buckets, and the widget's caption states "interval adjusted 5m -> 6h".
    `auto` intervals are untouched (Graylog already scales those).
  - *Time slicing*: windows over 21 days are split into 7-day queries and
    merged — ONLY for aggregations that merge exactly (count/sum/min/max,
    timelines, message lists). avg / cardinality / percentiles cannot be
    derived from slices and are never stitched: those widgets run as one
    whole-window query and say so on the widget. Verified against a live
    Graylog: a sliced 90-day run produced byte-identical per-source counts to
    a single-query run over the same data.

- **Release gate: JS undefined-identifier check** (`scripts/js-undefined-check.js`).
  `node --check` validates syntax only — `customConfirm(...)` was syntactically
  perfect and undefined everywhere, invisible to every existing gate. The new
  check strips comments/strings and flags calls to names defined nowhere in the
  bundle; reintroducing the bug fails the build.

## [1.13.69] - 2026-07-29

### Fixed

- **A 3-month report rendered ~2 days of data and still looked complete.**
  Graylog's dashboard search is polled to completion, but on expiry the report
  used whatever PARTIAL results had arrived, with only a log line; the chart
  axes then clamp to the data extent (a deliberate sparse-widget fix), so the
  shortened data filled the page with no visible sign of truncation. A cut-off
  search now inserts a prominent red **"This report is incomplete"** notice as
  the report's first section, naming the cause and the remedies. The template
  previously understood only `image`/`charts` sections, so the notice itself
  would have rendered as a blank page — that class is covered by tests now.

### Added

- **"Search wait (seconds)" report setting** (default 300, previously a
  hardcoded cap). A 3-month window makes the dashboard search far heavier than
  the interactive use it was designed for; raise this for wide windows.

## [1.13.68] - 2026-07-29

### Fixed

- **An OpenSearch export ran 40 hours pinned at "99%" showing
  `313,167,381 / 11,802,463`** — a numerator 26x its denominator. Nothing was
  stuck. `_export_index` reassigned its `total_docs` parameter — the STABLE
  job-wide denominator fixed once by the plan phase — to the *current index's*
  remaining count. Every later progress update then divided job-wide progress by
  one index's total, and `min(pct, 99)` capped the nonsense at 99%. Per-index
  counts now live in a separate `index_remaining`; the reported pair is always
  measured over the same population. (The 1.13.65 fix corrected the plan-phase
  denominator and missed this second, per-index overwrite.)
- **The "clear target indices" panel returned HTTP 500 on Load.** `_target_creds`
  used `reconcile_secret` without importing it, so every call raised `NameError`.
  The feature was completely broken in 1.13.66/67: every test called
  `GraylogIndexCleaner` directly and never went through the HTTP route. There are
  now route-level tests (`test_clear_index_set_route.py`) that fail without the
  import.
- **The index-set dropdown was empty until you pressed "Load".** It now loads as
  soon as the section is expanded — and, when the target URL/credentials are not
  filled in yet, says so instead of firing a request that can only fail.

### Changed

- **Terminology (zh-TW)**: `index set` is now consistently 索引集合 (previously a
  mix of 索引組 and 索引集).

## [1.13.67] - 2026-07-29

### Fixed

- **The Batch Delay box cut off its own value.** At 88 px the field now fits the
  4-digit maximum (2000) plus the number-spinner Chrome draws inside the box; at
  62 px, with the text hard against the right edge, the last digit sat under the
  spinner and `100` read as `10(`.
- **The target Graylog API URL is now derived from the GELF host.** It is a
  REQUIRED field, but the stored import defaults often carry only a GELF host —
  so the dialog opened with the host filled in and the API URL empty, even
  though the answer was already known. It now defaults to
  `http://<gelf-host>:9000` when no API URL is stored, exactly as typing the
  host by hand does, and still follows any later change to the host.

## [1.13.66] - 2026-07-28

### Added

- **Clear the target's indices before an import (one click, opt-in).** Re-importing
  into an index set that still holds old data means the old field mappings are
  still in force — which is how a bad mapping from an earlier archive keeps
  breaking a re-import even after the archive itself is fine. The import dialog
  now has a collapsed **"Clear target indices before import"** section that lists
  the target's index sets with **how many indices exist and how much space they
  occupy**, defaulting to the target's default index set. Clearing **rotates the
  write index first**, then deletes what the rotation left behind, so the target
  keeps a fresh, empty write index and can still ingest.

  Guards, because this deletes data:
  - Graylog's internal event index sets (`gl-events`, `gl-system-events`) are
    never listed and are refused outright even if requested by ID; an unknown or
    blank prefix fails closed.
  - The live write index is never deleted; if it cannot be identified the whole
    operation aborts **without deleting anything** rather than risk wedging the
    target.
  - The operator must type the index prefix exactly, then confirm.
  - The action is recorded in the Operation Audit (`graylog_index_set_cleared`)
    with the prefix, index count and bytes freed.

  Archived data in jt-glogarch is never touched — this only clears the import
  target.

## [1.13.65] - 2026-07-28

### Fixed

- **Export progress showed "0%" of the WHOLE corpus instead of the work left.**
  The plan phase counted every document in every index, so a mostly-archived site
  sat at `0% — 62,007 / 1,948,570,498` while it was working normally: the
  denominator was the entire corpus, but only WRITTEN messages advance the
  numerator, and already-archived time is skipped. The plan now counts each index
  **through the same already-archived filter the scan uses**, and an index with
  nothing left is skipped in the plan (logged), contributing nothing to the
  denominator. Verified: a re-run over fully-archived data now reports
  `messages_total = 0` and completes, instead of `0 of 20,401` at 0%.
- **One rule, one place.** The merged covered ranges and their OpenSearch filter
  are now built by a single helper, `_covered_and_filter()`, used by all three
  consumers — the plan (denominator), the scan query (what is fetched) and the
  per-chunk skip. These had drifted apart before, and every time they did the job
  fetched data it then discarded while reporting no progress.

## [1.13.64] - 2026-07-27

### Fixed

- **Operation Audit resource cache grew for the life of the process.**
  `_refresh_resource_cache()` mutated the live dict, so IDs of Graylog resources
  that had since been deleted were never removed. It now builds a fresh dict and
  swaps it in atomically — clearing first would have left a window where
  lookups returned blanks.
- **The audit listener dropped records silently when its batch was full.** The
  10,000-entry overflow guard returned without a word, so a syslog rate the DB
  could not keep up with quietly lost compliance records. It now warns (once per
  flush, so a burst cannot flood the log).
- **Notification channel names are escaped before innerHTML** (defence in depth).

### Added

- **`DEFECTS.md` / `DEFECTS-zh_TW.md` — a defect register.** Every defect found
  and fixed, with its root cause and, more importantly, **what now prevents it
  recurring** (the test or check that holds the fix in place). Grouped by class:
  data integrity, silent failure, scale, visibility, security, and the testing
  gaps that let them survive. It closes with the three rules these keep landing
  on: one decision = one rule; a failure must be able to become visible; cost
  must scale with the work, not the data.

### Notes

Two earlier audit claims were investigated and **deliberately not changed**:
- *Cleanup deletes the file before updating the DB row* — real, but self-healing:
  verify marks the row `MISSING`, `covered_ranges()` counts only `completed`, so
  the next export re-archives that range (e2e step [6] proves the chain).
- *An orphaned archive file should be auto-deleted by verify* — **rejected**.
  `glogarch db-rebuild` exists to rebuild the DB **from** those files; deleting
  them automatically would destroy what the disaster-recovery path is for.
  Detect and report, let a human decide.

## [1.13.63] - 2026-07-27

### Fixed

- **One Graylog server's export could starve another's completely.** The
  scheduler's overlap guard was keyed by JOB TYPE, not by schedule, so a site
  with one export schedule per server (`auto-export` 03:00 for server A,
  `auto-export-th` 03:40 for server B) had B skipped entirely whenever A was
  still running — and a large export runs for hours. The only trace was an
  info-level "skipping this run", so one server simply stopped being archived
  with nothing in Job History. The guard is now per-schedule; concurrent exports
  against the SAME server are still prevented by the per-server lock in
  `exporter.py`, which guards the actual resource.
- **Notification webhook URLs are now SSRF-checked.** `POST /api/notify/config`
  accepted Discord/Slack/Teams `webhook_url` and the Nextcloud Talk `server_url`
  with no validation, while every other URL the UI accepts (server test,
  OpenSearch test, import target, flush) goes through `ssrf_block_reason()`. A
  channel could be pointed at localhost or a cloud metadata endpoint and used to
  probe the internal network from the service's own network position.
- **The archive path is escaped before being written into innerHTML**
  (defence-in-depth; the value comes from config, not user input).

## [1.13.62] - 2026-07-27

### Fixed

- **Logs from one index set were treated as archived because a DIFFERENT index
  set had archives for the same hour — they were never archived at all.** The
  per-chunk dedup asked `is_time_range_covered(..., exclude_stream_id_prefix=
  <prefix>)`: "does ANY archive whose stream_id does not start with this prefix
  cover the chunk?" On a site with 27 index sets, a `graylog_147` archive
  therefore counted as coverage for `filesrv_33`, which is a completely different
  log stream. Two consequences, both silent:
  - **Data loss** — those logs were skipped every run and never archived.
  - **The "0%" stall** — the query-level filter (1.13.53) did NOT share that
    rule, so the scan still pulled the whole index: 13.9M
    documents fetched from one index and every chunk discarded, the job showing
    `0%` for eight hours while it was in fact working hard on nothing.

  The chunk loop now reuses the SAME merged ranges the query filter is built
  from, so the two agree by construction: only an archive holding the FULL data
  for its range counts (this very index, or an API export of all streams).
  Nothing is fetched merely to be discarded, and nothing is skipped that was not
  genuinely archived.

  **After upgrading, expect a large catch-up export**: data that was being
  wrongly skipped will now be archived for the first time. This is the missing
  data being recovered, not a duplicate — re-running is still a no-op (verified:
  a second run adds 0 records in ~1s).

## [1.13.61] - 2026-07-27

### Fixed

- **The System Logs page is usable for diagnosis again.** The UI polls
  `/api/jobs` every few seconds, so uvicorn HTTP access lines filled the window
  (measured: 57% of the last 100 lines) and pushed the actual application events
  out of view — twice this blocked diagnosing a stuck export from the UI.
  `/api/logs/realtime` now takes `app_only` (default ON), over-fetches from
  journalctl and drops access lines, so the requested number of APPLICATION lines
  is what comes back.
- **Export backpressure messages are no longer hardcoded Chinese.** The health
  guard emitted its pause/resume detail in Chinese regardless of UI language, so
  an English UI showed Chinese text on the running job. All guard messages are
  now English.

### Added

- **A throttled job now says so wherever it is shown.** Export pauses itself when
  the source Graylog is loaded (`backpressure_wait`) and import on target
  backpressure (`paused`); in both cases the record counter simply stops, so the
  sidebar and Job History looked identical to a hung job. Both now show an amber
  "⏸ Paused — source/target under load" label. Previously the sidebar showed the
  detail only while `messages_done` was 0, i.e. never once work had started.

## [1.13.60] - 2026-07-26

### Fixed

- **Intermittent silent data loss on the first bulk import to a new pattern.**
  Even after 1.13.57 waited for the index set to report ready, the write could
  still begin while Graylog was re-pointing (or recreating) the write index —
  OpenSearch accepted the documents, the `_bulk` response said "indexed", and
  they vanished with the replaced index. It reproduced roughly one run in three
  in e2e. Waiting is now deterministic: `_wait_for_stable_alias()` polls until
  the deflector alias resolves to the SAME concrete index on three consecutive
  checks, instead of sleeping a fixed amount and hoping. Verified with five
  consecutive first-imports from a completely clean slate — 36,300 documents
  landed every time.
- **Bulk no longer reports success when the destination is empty.** After a run
  it refreshes and counts the target pattern; if OpenSearch claimed documents
  were indexed but the destination holds 0, the run is reported as FAILED with an
  explicit "the data was NOT written; re-run the import" error instead of a green
  result. `BulkImportResult.docs_at_destination` carries the verified count.

## [1.13.59] - 2026-07-26

### Added

- **`scripts/upgrade-compat-test.sh` — upgrade safety is now proven, not assumed.**
  It builds REAL state with an OLD release's OWN code taken from git history (12
  archives with files on disk, three schedules, a config.yaml in the old format),
  hands that state to the CURRENT code, and asserts the three non-negotiable
  principles: no data lost (rows, counts and files intact through `_migrate()`,
  nothing deleted), the system still usable (old config loads, legacy
  `api_audit:` migrates to `op_audit`, later fields take defaults), and scheduled
  archiving unbroken (every pre-existing schedule survives AND is registered with
  APScheduler, and a cleanup schedule holding a shorter retention than the one in
  force is reconciled upward — proven by inspecting the value the cleanup run
  would actually use).

  Verified end to end from **1.7.9, 1.7.15, 1.9.2, 1.10.13, 1.11.0, 1.12.0,
  1.12.10, 1.13.0, 1.13.20 and 1.13.40** — all ALL PASS. Documented in
  TESTING.md as mandatory whenever a schema migration, config default, scheduler
  behaviour or any reinterpretation of stored state changes.

## [1.13.58] - 2026-07-26

### Added

- **`/api/health` now proves scheduled archiving actually survived an upgrade.**
  `scheduler: true` only meant the APScheduler loop was alive — it said nothing
  about whether the SCHEDULES were registered. An enabled schedule that failed to
  register never fires, while the Schedules page still shows a plausible "next
  run" computed from its cron expression, so the UI looks correct while archiving
  has quietly stopped (an export sat un-run for about six weeks exactly
  this way, and an unrecognised `job_type` is skipped with only a log warning).
  Health now compares enabled schedules against the jobs actually registered,
  reports `schedules_registered: "<registered>/<enabled>"`, and turns UNHEALTHY —
  naming the schedules — when any enabled one is missing.
- **`deploy/upgrade.sh` fails the upgrade if any enabled schedule is not
  registered**, and now prints the health `issues` list when the service is
  unhealthy. This enforces the third upgrade principle — an upgrade must never
  stop scheduled archiving — rather than trusting that it held.

## [1.13.57] - 2026-07-26

### Fixed

- **An upgrade must never delete data the previous version was keeping.**
  1.13.56 made cleanup schedules honour their own `retention_days` — correct, but
  on its own that turns the first cleanup after the upgrade into a deletion: a
  site whose Schedules page showed "200 Days" while `config.yaml` said 1095 was
  keeping 3 years, and would have lost every archive between 200 and 1095 days
  old at the next 04:00 run. Startup now reconciles this: a stored value SHORTER
  than the retention actually in force is rewritten to the in-force value, so
  behaviour is byte-for-byte what it was and the number on screen finally matches
  reality. A warning names both values and tells the operator to set it again in
  the UI if the shorter retention is genuinely wanted. A LONGER stored value is
  applied as-is — that only retains more.

### Changed

- **`retention.retention_days` stays at 1095 (3 years) — deliberately.** Lowering
  the default would silently shorten retention for every site that never set it
  explicitly, and the next cleanup would delete data those sites still expect.
  The trap is surfaced instead of changed: the Dashboard's Hardware Sizing card
  reports what the configured retention actually needs versus what the disk
  holds, and both READMEs now carry a FAQ entry explaining why cleanup can expire
  data years earlier than the policy suggests.

## [1.13.56] - 2026-07-26

### Fixed

- **A cleanup schedule ignored the retention it was saved with.**
  `POST /api/schedules` stores `{"retention_days": N}` in the schedule and the
  Schedules page displays it — for example "200 Days" — but the scheduler
  always applied `settings.retention.retention_days` from config.yaml instead
  (default **1095**, i.e. 3 years). The displayed value was decorative. Either
  direction is damaging and silent: a larger effective retention keeps archives
  the operator meant to expire and quietly fills the disk, while a smaller one
  deletes archives they meant to keep. The scheduled cleanup now reads the
  schedule's own `retention_days`, falls back to config.yaml when it has none,
  and logs which source it used.

- **An index that was ~95% archived could keep a hole in it FOREVER.** The plan
  phase skipped a whole index when `get_coverage_ratio(...) >= 0.95`. That lost
  data twice over: up to 5% of an index stayed unarchived permanently, and the
  ratio was computed over the TIME RANGE for the whole server, so sister indices
  covering the same hours inflated each other — with three indices spanning the
  same hours, one index's real gap read as ">=95% covered". The heuristic is also
  obsolete: since 1.13.53 the exporter excludes already-archived ranges in the
  OpenSearch query and skips an index only when the filtered count is exactly 0,
  which is precise and costs one `_count`. Removed. The new e2e step [5]
  punches a gap and demands it back.

## [1.13.55] - 2026-07-26

### Fixed

- **Switching between Graylog-API and OpenSearch archiving stored the same logs
  TWICE.** Cross-mode de-duplication never actually fired. Two defects stacked:
  an API-mode export of all streams records `stream_id = NULL`, and the rule was
  `stream_id NOT LIKE '<prefix>%'` — in SQL `NULL NOT LIKE 'x%'` evaluates to
  NULL, not true, so API archives were invisible to the check; and coverage
  required ONE archive to fully contain the chunk, which cross-mode boundaries
  never satisfy (API chunks start at the requested time, e.g. 10:43:58-11:43:58,
  while OpenSearch chunks are hour-aligned 11:00-12:00). Measured on a live
  cluster: one day archived via API (22,800 records) then via OpenSearch added
  14,200 more for the same logs.

  Coverage is now computed from the merged ranges of archives that actually hold
  the FULL data for their range — an API export of all streams (`stream_id IS
  NULL`) or this very OpenSearch index. Partial archives no longer suppress an
  export: a sister index of the same prefix holds only its slice of the hour, and
  a stream-FILTERED API archive holds only one stream, so treating either as
  coverage could skip an export and lose the rest. Re-measured: the same
  API-then-OpenSearch sequence now re-archives **nothing** inside the API window,
  and still archives the hours outside it.

## [1.13.54] - 2026-07-26

### Fixed

- **First bulk import to a new pattern could still lose documents to a race.**
  1.13.53 cycled a newly created index set so Graylog would provision it, but the
  write could start under a second later — while Graylog was still setting the
  index set up — so documents reported as indexed landed in an index Graylog then
  replaced. Preflight now waits for the index set to report ready (plus a short
  settle) before any write. Verified on a clean cluster: 13,500 documents land
  and stay.

### Added

- **The release test plan now covers the two failure modes behind the "0%"
  incident** (`scripts/e2e-archive-test.sh`, run every release):
  - **[5] Re-export dedup** — a re-run over already-archived time must add
    nothing AND take ~1s using query-level dedup (guards the regression where an
    export re-scanned hundreds of millions of documents and sat at 0% for hours);
    then a GAP is punched into the archive set and the next export must refill
    exactly that gap, proving the range filter never hides unarchived data.
  - **[6] Deleted archive file** — the dedup trusts the DATABASE, so an archive
    whose FILE was deleted must not be skipped forever. `verify` must flag it as
    missing, and because dedup only counts `completed` rows the next export
    re-archives exactly that range. The whole chain is now asserted end to end.

## [1.13.53] - 2026-07-26

### Fixed

- **OpenSearch export appearing stuck at "0%" for many hours.** Typical progress
  lines: `export 0% · 14h2m — querying filesrv_36
  (344,688,080 docs)...` and `0 / 983,871,258`. Cause: de-duplication ran only
  AFTER a document had been fetched and parsed, so re-running an export dragged
  the ENTIRE index across the network just to discover each hour was already
  archived and throw the documents away. Nothing was written, and because
  progress counts only WRITTEN messages the bar stayed at 0% while the job
  ground through hundreds of millions of documents.

  Already-archived time is now excluded **in the OpenSearch query**: the merged
  covered ranges are fetched from the database and applied as a `bool.must_not`
  range filter, and an index with nothing left to export is skipped outright
  (with a clear "already archived, skipped" note instead of a silent 0%).

  Notes on correctness, all verified against a live cluster:
  - **Gaps are preserved.** Ranges are merged from the actual archive records,
    so an unarchived hour in the middle is still exported — this is precisely
    why OpenSearch mode never used a simple resume point.
  - **Empty hours do not defeat it.** An hour with no data has no archive, so an
    "advance to the first uncovered hour" probe would stop at the first empty gap
    and re-scan everything after it; excluding ranges has no such flaw.
  - **The range value carries an explicit `format`.** Graylog maps `timestamp` as
    `uuuu-MM-dd HH:mm:ss.SSS` and rejects an ISO-8601 value with a
    `parse_exception`, which would error or silently filter nothing.
  - A `count` of 0 after filtering means every existing document is archived, so
    the scan is skipped rather than run empty.
  - Above 100 merged ranges the filter is skipped and the old per-chunk dedup
    path is used, with a warning that the scan will be slow.

  Verified end-to-end: a re-run that previously re-scanned the whole index now
  logs "Nothing left to export" and finishes in ~1s with the archive count
  unchanged (no loss, no duplication), while newly ingested data is still picked
  up (2,000 new records exported on the next run).

- **The FIRST OpenSearch Bulk import to a new target pattern always failed.**
  It aborted with `Graylog deflector alias '<prefix>_deflector' does not exist on
  OpenSearch`. Creating a Graylog index set only writes MongoDB metadata — the
  first OpenSearch index and its deflector alias are not provisioned until the
  deflector is **cycled**, which nothing did, so waiting could never help.
  Preflight now cycles a newly created index set, and bulk waits (up to 60s) for
  the alias instead of failing on the first probe. Verified on a clean cluster:
  a first-ever import to a brand-new pattern now provisions the index and writes
  all 6,400 documents.

  This had been invisible because `scripts/e2e-archive-test.sh` pre-created the
  index and alias itself — which both masked the bug and raced with Graylog's own
  provisioning, so documents reported as indexed were silently replaced. The e2e
  no longer pre-creates anything and exercises the real first-import path.

## [1.13.52] - 2026-07-26

### Added

- **Sizing advice now covers the archive DISK, not just RAM/cores** — disk is the
  archive host's real capacity driver. Using the measured growth rate and the
  configured `retention.retention_days`, the Hardware Sizing card reports how
  much archive storage that retention actually needs, how many months the current
  disk really holds, and flags `archive_disk_below_retention` when they disagree.
  This exposes a silent trap: `retention_days` defaults to **1095 (3 years)**, so
  a site archiving ~557 GB/month needs ~19.6 TB — on a 2.8 TB disk the cleanup
  job quietly deletes data at ~5 months, nowhere near the configured policy, with
  nothing in the UI previously saying so. No growth rate yet (fresh install) means
  no disk advice and no false warning.
- **`scripts/e2e-archive-test.sh` cleans up after itself**, calling the product's
  own `streams-cleanup` for the bulk step's Stream + Index Set. Every run used to
  leave one behind permanently — and until 1.13.51 that command could not delete
  them at all.

## [1.13.51] - 2026-07-26

### Fixed

- **`glogarch streams-cleanup` could not delete what it created.** It selected
  streams whose TITLE starts with `--prefix`, but bulk import names its stream
  `jt-glogarch Restored (<prefix>)`, which does not. So the command reported
  "Streams matching: 0", left the stream bound to the index set, and Graylog then
  refused to drop that index set — `Couldn't delete index set`, HTTP 404. The one
  job the command exists for failed silently, and repeated bulk imports/tests
  accumulated undeletable index sets. Streams are now matched by the **index set
  they write to** (title-prefix matching is kept as well), so the stream is
  removed first and the index set deletes cleanly. Verified end-to-end against a
  live Graylog: before the fix "Streams matching: 0" + HTTP 404; after it
  "Streams matching: 1" and both objects deleted.

## [1.13.50] - 2026-07-25

Closing test gaps in 1.13.49's own coverage.

### Fixed

- **The adaptive page-size guard no longer fails silently.** It was wrapped in a
  bare `except: pass`, so a bug inside it (exactly like the missing `json` import
  it shipped with for a moment) would disable the guard invisibly while every
  test still passed. It now logs a warning and continues.

### Added

- **Real tests for the OpenSearch page-size adaptation** (`tests/test_os_page_sizing.py`),
  driving the actual client scan loop through a mock transport rather than a
  simulation: 9 KB documents shrink 10,000 → ~1,837 per page, 60 KB documents
  clamp at the 500-doc floor, typical 1.2 KB messages keep the full 10,000-doc
  page (no throughput regression), every document is still delivered across a
  resize, and the guard must not emit its failure warning.

## [1.13.49] - 2026-07-25

Follow-up audit: **can jt-glogarch cause OpenSearch memory problems?** Yes — two
request-size issues, both fixed. Neither `batch_docs` nor `batch_size` bounded
BYTES, only document counts.

### Fixed

- **`_bulk` requests are now capped by SIZE (10 MB), not just document count.**
  Measured at the default `batch_docs=10000`: ~14 MB for typical 1.2 KB messages
  (fine), but **~52 MB for 5 KB documents and ~93 MB for 9 KB Windows Event Log
  records**. OpenSearch holds an entire bulk request in the coordinating node's
  heap before dispatch, and its default `http.max_content_length` is 100 MB — so
  wide documents were one step away from HTTP 413 (whole batch lost) and caused a
  large heap spike well before that. OpenSearch's own guidance is 5-15 MB per
  request. `_build_bulk_body()` now stops at `max_bulk_bytes` and the caller
  carries the remainder over (verified: no documents dropped by the split). A
  single document larger than the cap is still sent alone, so it can never spin.
  (A `DEFAULT_BATCH_BYTES_LIMIT = 50 MB` constant had existed here since the
  original implementation but was never wired to anything.)
- **OpenSearch export pages adapt to document width.** The scan requested
  `max(batch_size, 10000)` documents per `_search`, which is ~14 MB for typical
  messages but **~90 MB for 9 KB documents** — a fetch-phase heap spike on
  OpenSearch plus an equally large JSON parse on our side, on a box where the two
  often share RAM. The client now measures the real average document size from
  each page and right-sizes the next one toward ~16 MB (floor 500 docs). Typical
  deployments are unaffected — 1.2 KB messages still use the full 10,000-doc page.

## [1.13.48] - 2026-07-25

### Added

- **OpenSearch Bulk import now has backpressure protection.** Bulk was explicitly
  built with "no back-pressure / no auto-pause" because it bypasses Graylog — but
  on the common co-located VM it still drives the SAME OpenSearch and the same
  RAM, so an unthrottled bulk run is exactly what tips the box into swap/OOM. It
  now samples **OpenSearch JVM heap** (`_nodes/stats/jvm`) and **host memory** on
  a ~5000-doc cadence, and slows (≥80% heap) or pauses (≥90% heap, or low host
  memory) accordingly, shrinking its batch like the GELF path.
- **Bulk imports show live health + elapsed time in the progress dialog.**
  Previously the badge rendered Graylog signals that do not exist in bulk mode
  (`Journal: ?`). It is now mode-aware: **Target OpenSearch + heap %** for bulk,
  Graylog journal/heap/buffer for GELF; both modes additionally show **host free
  memory, elapsed time, and a note when the batch was auto-reduced**.
- **`scripts/e2e-archive-test.sh` gained step [4]: a real OpenSearch Bulk import**
  with verification that documents actually land in OpenSearch. Bulk writes
  straight to OpenSearch, so the existing GELF step never covered it — that gap
  is how the bulk whole-file-load OOM risk survived undetected.

## [1.13.47] - 2026-07-25

Findings from a systematic audit of the import/export memory, cancel and
throttle mechanisms.

### Fixed

- **Bulk import now STREAMS archives (was the single largest peak-memory source).**
  `BulkImporter` still did `json.load()` on the whole `.json.gz` — the GELF path
  was converted to a streaming reader long ago, but bulk was missed. One archive
  was fully materialized as Python objects; real archives reach **1.2 GB
  compressed / 14.3M messages**, which expands to many GB and OOM-kills the
  co-located VM. Bulk now uses the same `ArchiveIterator` as GELF, holding only
  one `batch_docs` batch at a time.
- **Bulk no longer reads the entire corpus twice per import.** The progress-bar
  pre-count decompressed and parsed every archive in full just to count messages;
  it now reads the count from the archive header (`message_count`), falling back
  to a bounded streaming count for very old archives.
- **A corrupt/truncated archive no longer aborts a bulk run** — streaming surfaces
  the error mid-iteration, which is now recorded per archive and skipped.
- **Archive list pages in SQL.** `GET /api/archives` materialized EVERY matching
  row (70K+ on a large install) just to slice out one page; `list_archives()` now
  takes `limit`/`offset` and the total comes from a new `count_archives()`.
- **Cancel responsiveness**: the post-import reconciliation wait is now
  interruptible (was a flat 5 s ignoring cancel), and a backpressure auto-pause
  now also breaks on a user pause/resume instead of ignoring it for up to 30 s.

### Notes

- Audited and found **safe** (no change needed): archive-iterator file handles on
  early cancel, archive status/lock/job cleanup in `finally` blocks, export-side
  cancel checks, and the `_job_progress`/`_cancel_flags` registries (both are
  pruned together and capped at 50 — an earlier report of unbounded growth was a
  false positive).

## [1.13.46] - 2026-07-25

### Added

- **Hardware sizing advisor — the system now tells you what spec to run.** New
  `glogarch/core/sizing.py` + `GET /api/sizing` + a **Hardware Sizing** card on
  the Dashboard. It measures THIS box rather than quoting a generic table: it
  reads `/proc/meminfo` (RAM, and **swap actually in use**), the CPU count, and
  scans `/proc` for the co-located Graylog / OpenSearch JVMs' `-Xmx`, then sizes
  against the archive corpus. Output: recommended RAM + cores + a heap setting
  for each JVM, plus specific findings — swap in use, RAM/cores below
  recommendation, both heaps over 60% of RAM (OpenSearch needs page cache ≈ its
  heap), Graylog heap under 4 GB. Calibrated so that a 24.5K-archive
  co-located install on 16 GB/16 cores, which only became healthy at 32 GB, gets
  exactly "32 GB / 16 cores".
- **Deployment sizing guidance in both READMEs** (Performance & Tuning), incl.
  the never-swap and "both heaps ≤ 50% of RAM" rules.

### Changed

- **Adaptive batch size under memory pressure.** Pausing stops all progress;
  the importer now HALVES its batch (floor 50) when the host memory guard says
  slow/pause and steps back toward the user's size on recovery — the import keeps
  moving at a smaller peak instead of stalling.
- **Large imports no longer hold every archive record resident.** A 24.5K-archive
  import kept that many `ArchiveRecord` objects alive for the whole run just to
  walk them in order; only the ids are kept now and each record is re-read by
  primary key (microseconds) immediately before it is imported. On the common
  co-located VM, every MB of our peak is a MB the JVMs don't get.

## [1.13.45] - 2026-07-25

### Fixed

- **Cancel now takes effect mid-batch.** `GelfSender.send_batch()` sent an entire
  batch (default 500 messages) with no cancel check, so a cancel could only land
  *between* batches — on a loaded/swapping box one batch takes tens of seconds and
  the Cancel button looked dead. `send_batch()` now accepts
  `cancel_check` and polls it every 25 messages plus before each inter-batch
  delay; the importer passes `fc.cancelled`. Cancel lands in well under a second.

### Changed

- **Archive listing no longer reads the `field_schema` blob (peak-memory cut).**
  `list_archives()` did `SELECT *`, so `fetchall()` materialized every archive's
  `field_schema` JSON (avg ~2.5 KB, max 41 KB/row) purely to discard it —
  `_row_to_archive()` never copied it into `ArchiveRecord` and no caller reads it
  (preflight queries the column itself). Measured on a real DB: peak for a 2,643-
  archive listing dropped **14.2 MB → 6.9 MB (−51%)**; at large scale that is
  ~68 MB off an import of 24.5K archives and ~192 MB off a 69K-archive export
  dedup scan. Peak RSS is what trips the OOM killer on the common co-located
  single-VM deployment. `include_schema=True` restores the old behaviour; the
  column list is derived from the live table so migration-added columns are safe.

## [1.13.44] - 2026-07-24

### Fixed

- **Import/export progress bar no longer freezes while the job keeps running.**
  The foreground progress used to update only from the live SSE stream; the 2s
  polling fallback was gated behind `sseOk`, which latches true on the first
  event and every heartbeat. So once the SSE stream stalled or dropped (common
  behind a proxy on a long import, or during a backpressure pause), the top bar
  froze at a stale count even though the job advanced server-side and the health
  line kept updating — making it look like the import "only runs in the
  background". The bar now always refreshes from the authoritative job record on
  the 2s poll, via a shared monotonic renderer (never freezes, never goes
  backward). To be clear: the job always runs server-side regardless of the
  dialog — "Close (keep running)" only hides the view, it was never a gate.

- **Live "Batch" dropdown in the import progress dialog is now themed.** It is a
  `no-custom` native `<select>` (updated programmatically by the status poll) so
  the custom-select skin skipped it and it rendered as a raw browser dropdown;
  it now matches the bordered/rounded themed controls with a custom caret.

### Changed

- Import health-badge label reads "本機 jt-glogarch" (host prefix first), aligning
  with the "目標 Graylog" label above it.

## [1.13.43] - 2026-07-24

### Added

- **Projected "remaining archive retention" on the dashboard + low-space alert.**
  The Disk Available card now shows an estimate like "≈ 5 more months of logs",
  computed from the archive's OWN data: compressed footprint per month of log
  (total compressed size ÷ the log-time span the archives cover) × free disk. No
  fixed compression/rate assumptions — it folds in this deployment's real ratio
  and volume, and re-derives as the data grows. Shows "estimate pending" until
  there is ≥1 day of history. A daily internal check sends a notification when
  the estimate drops below `retention.disk_alert_months` (default 1.0 month;
  0 disables). New `/api/status` fields `retention_estimate` + `disk_alert_months`.

## [1.13.42] - 2026-07-24

### Added

- **Prominent "paused/waiting" banner during an import.** When the importer is
  throttled to a stop by target backpressure (output buffer full / journal
  backlog / JVM heap) or low host RAM, a frozen progress bar used to look
  "stuck". The progress dialog now shows an amber banner naming the dominant
  signal — e.g. "Paused: waiting on the target Graylog output buffer (97%) to
  drain. Resumes automatically — you can Close (keep running)." A manual pause
  says so too. Reassures the operator that a stalled bar is *waiting*, not dead.

## [1.13.41] - 2026-07-24

### Fixed

- **Import progress no longer shows a false "SSE timeout" while paused.** When the
  target Graylog's output buffer fills (backpressure), the importer pauses and
  stops emitting progress events; the live progress stream used to declare a fake
  `SSE timeout` after 10 minutes of that and paint the *running* import red. The
  stream now sends periodic heartbeats during a pause and only ends with the job's
  REAL status (the final event, or the DB status once the job leaves memory) — a
  paused/slow import is never surfaced as a failure. The browser also keeps its
  polling fallback alive and won't finalize a still-running job.

### Changed

- **Pre-import capacity dialog: informational lines are muted, not orange.** The
  disk / measured-from / SOP lines used the warning color and read as an alert
  even when the verdict was "fits"; they are now a neutral muted color so only a
  real "insufficient" line stands out. Colons in the zh dialog get full-width
  spacing so they aren't cramped.

## [1.13.40] - 2026-07-24

### Fixed

- **The pre-import estimate and the actual import now agree.** The dialog showed
  the MEASURED index count (e.g. 74) but the running import re-computed capacity
  from raw JSON in preflight (e.g. 165) and aborted — "dialog said 74, import said
  165, raise retention to 165". The dialog's measured index count is now passed
  into the import, so `check_capacity` uses the SAME number the operator saw. No
  more inconsistent abort.
- **The capacity estimate read the WRONG OpenSearch disk.** It measured
  jt-glogarch's globally-configured OpenSearch (often a different/production
  cluster) instead of the import target's own OpenSearch — e.g. showing 1.97 TB
  when the target's data path was a 4 TB disk. It now prefers the **target's**
  OpenSearch (explicit `target_os_url` → auto-detected from the target Graylog
  host → global OS last), and the estimate now shows **which host + data path**
  it measured so a wrong-cluster read is obvious at a glance.

## [1.13.39] - 2026-07-24

### Fixed

- **The capacity check no longer BLOCKS the import — added "Import anyway".**
  Preflight aborts the import when retention "will delete data", but the estimate
  can over-count, which made a perfectly fine import impossible. The capacity
  warning now offers an **"Import anyway"** button (and there's an `ignore_capacity`
  flag end-to-end) that proceeds past the check with a clear confirmation.
- **Capacity estimate no longer inflated by non-log system indices.** When the
  target index set is empty, the bytes/document is measured from the cluster —
  but a plain cluster-wide average was skewed by small system/plugin indices
  (`top_queries`, `.kibana`, `gl-events` — few docs but large). It now sums only
  the real **log** indices (excludes dot-prefixed + known system indices), so the
  measured index size is realistic (on our test cluster: 160 B/doc instead of the
  skewed 407 → ~2.5× fewer indices).

## [1.13.38] - 2026-07-24

### Fixed

- **The capacity estimate over-counted indices for an empty restore target.** The
  index-count is meant to use the MEASURED OpenSearch bytes/document, but that was
  only read from the target index set's own indices — and a fresh restore target
  has none ("currently has 0 indices"), so it fell back to the raw (uncompressed)
  archive JSON size and inflated the index count (e.g. 3.4 TB JSON → 162 indices
  when the real indexed size is much smaller). It now falls back to measuring
  bytes/document from the **whole cluster's existing data**, so the estimate
  reflects real OpenSearch on-disk size even when the target set is empty. (Raw
  JSON is only used if the entire cluster has no data at all.)

## [1.13.37] - 2026-07-24

### Added

- **The pre-import capacity estimate now reads the real OpenSearch data-path disk
  and recommends the retention setting.** Previously it only compared against the
  index set's `max_number_of_indices`. Now it:
  - reads the actual **OpenSearch data-path disk** (total + free, via
    `_nodes/stats/fs`) so a "disk is fine but retention is set too low" situation
    is caught;
  - **measures real indexed bytes/document** from the target's existing indices,
    so the index-count estimate reflects the ACTUAL OpenSearch on-disk size, not
    the raw archive JSON size (they differ — it shows the measured "index ≈ N×
    raw JSON" ratio);
  - recommends the **max index retention that fits within 80% of the disk**
    (accounting for replicas), and warns if even 80% can't hold the import;
  - offers a **one-click "Set retention to N"** action (raises
    `max_number_of_indices`, never lowers/deletes) plus the manual SOP
    (Graylog → System → Indices → index set → Edit → Index Retention).

## [1.13.36] - 2026-07-24

### Added

- **Pre-import capacity estimate.** The import dialog now shows, before you start,
  whether the target index set's rotation + retention can hold this batch:
  "This import: N records / X GB → ~M index(es) · fits / MAY NOT FIT — raise
  max_number_of_indices first". Auto-computed from the selected archives.
- **Destination verification after import.** The completion now shows how many
  messages the TARGET actually indexed (sent minus indexer failures), e.g.
  "Completed (5,235,180 records) · indexed at target: 5,235,053" — so you can
  confirm what really landed, not just what was sent.
- **Record count shown next to the archive count.** "Import job started: … (50
  archives)" now also shows the record total (e.g. "50 archives · 5,235,180
  records") so the archive count isn't mistaken for the message count.

### Fixed

- **Guard against the "Select all = only this page" incomplete-import footgun.**
  When you batch-import a selection while MORE archives match the current filter,
  a dialog now forces an explicit choice — **Import ALL {total}** or **Import only
  these {selected}** — so importing just one page of a multi-page range (e.g. one
  day of a month) can never happen silently.

## [1.13.35] - 2026-07-24

### Added

- **Indexer failures are now fixed DURING the import, not only after it.**
  - **Bulk mode — true zero loss.** The `_bulk` response reports per-document
    errors, so when a batch hits a mapping conflict jt-glogarch pins the offending
    field(s) as string, cycles the index, and **re-sends just the failed
    documents** in the same run — nothing is lost.
  - **GELF mode — early stop-the-bleeding.** GELF is fire-and-forget (no
    per-message ack), so the import now polls the target's indexer-failure count
    on its existing back-pressure cadence; on the first rise it pins the field(s)
    as string and cycles the index, so the *rest* of the import indexes cleanly
    instead of every conflicting message failing until the end. (The few sent
    before detection are recovered via the retry below.)
- **One-click "Retry" on a failed import.** A finished import that hit indexer
  failures now shows a Retry button in Job History. It re-imports that job's
  archives, preferring **Bulk** (dedups by message id → only the previously-failed
  messages are added, no duplicates); on a Data Node (Bulk unavailable) it falls
  back to GELF with a clear duplicate warning. The job persists its archive list +
  target (never secrets) to enable this.

## [1.13.34] - 2026-07-24

### Fixed

- **The import dialog's "Batch Delay (ms)" slider was squeezed to a sliver.** A
  general `.form-group input { width: 100% }` rule out-specified `.rate-num`'s
  fixed width, so the number box stretched to full width and the range slider
  next to it collapsed to ~26px. The number box is now pinned to its intended
  width so the slider fills the row again.

## [1.13.33] - 2026-07-24

### Changed

- **The import progress badge now labels each metric with WHOSE it is.** It
  showed bare `Heap` / `Buffer` / `Mem` with no indication of the source. The
  metrics are now grouped under **"Target Graylog"** (its disk journal, JVM heap
  and output buffer — what the import throttles on) and **"jt-glogarch host"**
  (this machine's free system RAM), each with a hover tooltip explaining it. The
  memory metric is relabelled "Free RAM" for clarity.

## [1.13.32] - 2026-07-24

### Fixed

- **Reports and System Logs shared the same sidebar icon.** Both used the
  horizontal-lines `log` icon. Reports now has its own bar-chart icon (nav item,
  page header, and the Report Definitions section).

## [1.13.31] - 2026-07-23

### Changed

- **OpenSearch-direct export progress no longer regresses on multi-index-set
  runs.** The export now scans/plans EVERY index set up front (phase A) and sets
  one stable total, then exports (phase B). Previously the denominator grew as
  each index set was reached, so the % bar could jump backwards. It's now
  monotonic. (Trade-off: a brief "scanning" phase up front before the first
  archive is written.)
- **Cross-page "select all matching" now selects only COMPLETED archives.** It
  resolves the exact id set via `status=completed` so batch import/delete never
  act on corrupted / missing / in-progress rows, and the count shown reflects the
  true actionable number.

## [1.13.30] - 2026-07-23

### Fixed

- **CSP violation on the Archives / Import pages.** The import modal's "Close"
  button carried a static `style="display:none;…"` attribute, which the strict
  `style-src 'self'` Content-Security-Policy blocked (logged a console violation).
  Moved to a CSS rule; JS still toggles visibility via CSSOM (CSP-safe).
- **A malformed/truncated archive header crashed the reader's fallback instead of
  degrading.** `ArchiveIterator`'s metadata fallback constructed
  `ArchiveMetadata()`, but that model has required fields → it raised
  `ValidationError`. It now builds a graceful empty-placeholder metadata.
- **Indexer-failure auto-diagnosis hardened against false field matches.** The
  error-message parser could, in principle, pick a leading `[timestamp]`/`[logger]`
  bracket as the "field" and pin a junk mapping. It now validates the extracted
  token is a plausible field name (rejects timestamps, colons, spaces) and the
  reason parser also recognises CamelCase exceptions.

## [1.13.29] - 2026-07-23

### Fixed

- **Each OpenSearch server row now has its own "Test Connection" button.**
  The dashboard's OpenSearch card listed one row per Graylog server but only had
  a single shared test button (which tested the global config), inconsistent with
  the Graylog servers table where every row has its own button. Now each row
  carries a per-server test button that tests that server's resolved OpenSearch
  cluster (per-server config, or the global fallback). The existing per-host
  right-click test is unchanged.
- **Sorting a table by a URL (or other text) column did nothing.** The client-side
  table sort's numeric detection was too loose: a cell like
  `http://192.0.2.10:9000` was parsed as the number `192.0` for every row
  (parseFloat stops at the second dot), so the comparison was always 0 and the
  rows never reordered. Numeric sorting now applies only when the whole cell is a
  number (with optional thousands separators / size unit); URL, name and auth
  columns sort as text.

## [1.13.28] - 2026-07-23

### Changed

- **Indexer failures during import are now diagnosed and fixed automatically —
  no more "go check Graylog yourself".** Previously a compliance violation just
  reported a count and told the operator to open Graylog's Indexer Failures page.
  Now, when failures are detected, jt-glogarch reads the failure details, parses
  **which field(s) and error type** caused them, and **auto-pins those fields as
  string (keyword) + cycles the index** so a re-import indexes cleanly. The job
  message names the culprit, e.g. *"173 indexer failures on field(s): 'Keywords'
  (×173) [mapper_parsing_exception]. Auto-remediated: pinned 1 field(s) as string
  and cycled the index — re-import to recover the affected messages."*
- **Preventive: numeric values that overflow Java `long` are pinned as string up
  front.** A Windows Event Log `Keywords` 2^63 bitmask (the most common cause of
  restore indexer failures) is now detected at archive-write time and pinned as
  keyword by preflight BEFORE the GELF send, so the failure never happens. (Both
  changes are non-destructive — keyword mapping never alters already-indexed data.)

## [1.13.27] - 2026-07-23

### Added

- **Cross-page "select all matching" on the Archives page.** Previously "select
  all" only ticked the *current* page, so clicking it and Batch Import imported
  just that page (e.g. one day) — easy to mistake for "all pages". Now, after
  selecting a page, a discoverable link appears — **"Select all N archives
  matching this filter"** — that selects every archive matching the active
  filter (server / stream / time range) across all pages in one request, and a
  count confirmation is shown before importing. Set a time range (type or drag
  the timeline), then one click selects the whole range.

### Fixed

- **The hidden Shift+Select-All "all pages" mode ignored the active filter** and
  would have selected the *entire* archive store instead of the filtered subset.
  Cross-page selection is now always scoped to the current filter, and is
  discoverable (no Shift needed).

## [1.13.26] - 2026-07-23

### Fixed

- **The import batch size / rate chosen in the Web UI dialog was silently
  ignored — the import always ran at the config default (batch 500).** Setting
  e.g. "50 per batch / 100 ms" in the import dialog, the running import used 500.
  Root cause: `Importer.import_archives` unconditionally overwrote the
  flow-control object's `batch_size` and `rate_ms` with the config defaults, even
  though the Web UI had already set the user's values on it before passing it in.
  Now the config defaults are only applied when the caller (CLI / scheduled)
  provides no flow control; the Web UI dialog's batch size and rate are honoured.
  The live "Batch" selector during an import (which mirrors the actual running
  value) will now correctly show the chosen size instead of 500. (CLI / scheduled
  imports are unchanged — they still take the batch/rate from config.)

## [1.13.25] - 2026-07-23

### Fixed

- **OpenSearch-direct export progress showed a nonsensical "done of total" and a
  stuck 99% when exporting more than one index set.** The export loops over each
  index-set prefix and was resetting the job's denominator (`messages_total`) to
  only the *current* prefix's document count, while the processed count is
  cumulative across all prefixes. On a multi-index-set export this displayed e.g.
  `214,981,759 of 21,160,634 records` (processed far larger than the total) with
  the bar pinned at 99%. Now the denominator accumulates a **grand total across
  all prefixes**, so processed ≤ total holds for the whole run and the percentage
  is the true overall fraction. **Display-only bug — no data was lost or skipped;
  every index in every index set was always exported.** (Single-index-set exports
  and API-mode export were unaffected.)

## [1.13.24] - 2026-07-23

### Changed

- **The systemd memory cap is now SOFT-only (`MemoryHigh`), never a hard kill.**
  Previously the shipped unit / upgrade drop-in also set a hard `MemoryMax=4G`,
  which would let the kernel OOM-kill jt-glogarch's whole cgroup — and the PDF-report
  Chromium runs in that same cgroup, so a heavy report render could be killed.
  Now only `MemoryHigh=3G` is set: past it the kernel throttles jt-glogarch and
  reclaims its memory (protecting co-located OpenSearch/Graylog and the box) but
  never kills the process. `upgrade.sh` migrates an existing hard-cap drop-in to
  soft-only automatically. This is a backstop only — the real protection is the
  streaming archive reader (import memory stays flat regardless of archive size:
  measured ~47 MB for a 500k-message archive vs ~545 MB for the old full-load) plus
  the import memory guard, both already shipped.

## [1.13.23] - 2026-07-23

### Added

- **"Relieve target Graylog" — a one-click, non-destructive way to unstick a
  wedged target.** When a large import backs up the target Graylog (journal
  piling up, a ring buffer stuck near capacity, or a write index that won't
  accept writes), operators can now relieve it without touching any message
  data. It **cycles the write index** (rotates the deflector so a fresh index
  takes writes) and **rebuilds index ranges** (fixes "data present but Search
  finds nothing"), then shows a before/after snapshot of the journal and
  buffers so you can see it draining. It **never deletes messages, indices, or
  index sets** — a confirmation dialog states this. Available in two places: on
  the **import progress screen** (relieve the import's own target mid-run) and
  next to each server in **Settings** (routine maintenance). New endpoint
  `POST /api/graylog/flush`; a configured server and an ad-hoc import target are
  both supported (import-target secrets reconcile against stored defaults).
- **Release gate now includes a headless-browser UI smoke** (`scripts/ui-smoke.py`):
  a real headless Chromium loads the UI, asserts i18n is wired, switches to
  zh-TW, and HARD-FAILS on any uncaught page/console error. `node --check`
  catches only JavaScript *syntax* errors; this also catches runtime/render
  breakage.

## [1.13.22] - 2026-07-23

### Fixed

- **Critical: the whole UI fell back to English and Settings appeared blank
  (regression since 1.13.20).** A stray apostrophe in a single-quoted i18n string
  (`… the target's buffers …`) was a JavaScript **syntax error** that stopped
  `i18n.js` from parsing — so translations never applied (the page kept its English
  defaults) and JS-rendered pages like Settings failed to render. **No data was lost**
  — `config.yaml` is never touched by this; fixing the string restores the language
  and all settings.
- **New release gate: static JavaScript is now syntax-checked (`node --check`) and a
  broken `.js` HARD-FAILS the release.** The Python test suite never loaded the browser
  JS, so this shipped undetected; it can't happen again.

## [1.13.21] - 2026-07-23

### Fixed

- **Import no longer OOM-kills the box — the archive reader now truly streams.**
  `ArchiveIterator` claimed to stream but actually did `json.load()` on the whole
  archive: a 50 MB `.json.gz` expands to multiple GB of Python objects, so importing
  large archives grew jt-glogarch's memory to ~12 GB and the kernel OOM-killer took
  down jt-glogarch (**"Interrupted by service restart"** at a reproducible message
  count) and/or OpenSearch — especially on the common same-VM deployment. It now
  pulls one message at a time via `raw_decode` and holds only ~one batch (+ a 256 KiB
  window) in memory. **This is the root-cause fix for the import OOM crashes.**
- **Cancel now works on a paused/wedged import.** The journal auto-pause was an
  uninterruptible 30 s sleep, so Cancel did nothing while the import was backed off;
  it now polls the cancel flag every second. The GELF sender also gained connect
  (15 s) and drain (30 s) timeouts — a target whose TCP buffer is full (Graylog
  wedged) used to block the send forever, so the loop could never reach its cancel
  checkpoint. Cancel is now responsive in both cases.
- **Import progress memory leak.** The import progress event list grew unbounded
  (the export path already pruned) — a multi-million-record import ballooned service
  memory. Now capped to the last ~100 events.

### Added

- **Local box-memory guard on import.** jt-glogarch is usually deployed on the SAME
  VM as the target Graylog + OpenSearch, so a big import can exhaust shared RAM and
  trip the OOM killer (which shows as "Interrupted by service restart"). The import
  now reads `MemAvailable` and pauses when free memory is low (`import.mem_pause_mb`,
  default 700 MB; slow at `mem_slow_mb`, default 1400 MB). Free memory is shown live
  next to the journal/buffer/heap badges.
- **Batch delay is now a keyboard-editable number field** (dialog + live view), not
  only a slider — precise entry without dragging. The slider stays, synced both ways.
- **systemd memory cap (defense in depth).** Upgrade/install now add a drop-in
  (`MemoryHigh=3G`, `MemoryMax=4G`) so that even a hypothetical runaway is OOM-killed
  within jt-glogarch's OWN cgroup — it can never take down the co-located OpenSearch /
  Graylog or the whole VM. Adjust for large boxes / heavy report use.

## [1.13.20] - 2026-07-23

### Fixed

- **Import must never wedge the target Graylog.** The throttle now watches the
  **process/output ring buffers** — the earliest sign Graylog can't drain to
  OpenSearch (they fill at ~65K, long before the journal shows a big backlog).
  Buffer ≥ 70% → slow, ≥ 90% → pause. This stops an import from filling the journal
  and jamming Graylog in the first place.
- **Preflight now refuses to start an import into an already-jammed Graylog.** If the
  process/output buffer is ≥ 90% full (OpenSearch not keeping up) the import is
  blocked with a clear message (≥ 70% warns) — so you never start an import that
  would stall and make Graylog worse.
- **JVM-heap throttle no longer false-triggers on a healthy Graylog.** Graylog with
  G1GC idles at 80–95% heap by design, so the old 80/92% thresholds would have
  throttled *every* import. Heap is now a high near-OOM safety net (slow ≥ 95%,
  pause ≥ 98%); the ring buffers are the reliable signal.
- **Import progress memory leak.** The import progress event list grew unbounded (the
  export path already pruned); a multi-million-record import could balloon service
  memory. Now capped to the last ~100 events like export.

Live in the import view: the journal badge now also shows **Buffer%** and **Heap%**
so you can see exactly which signal is throttling.

## [1.13.19] - 2026-07-23

### Fixed

- **Import batch-size dropdown could not be changed (live view).** The new selects
  were being wrapped by the app's custom-dropdown component; interactive selects
  need `class="no-custom"` (as every other `data-act-change` select has). Both the
  dialog and live-view batch selectors are now native and adjustable.
- **Live "Batch Size" label wrapped onto two lines** in the tight control row — the
  live view now uses a short "Batch" / 「批次」 label with no-wrap, and the live
  selector reflects the ACTUAL running batch size instead of showing a stale value.

## [1.13.18] - 2026-07-23

### Fixed

- **Import now pauses when the target Graylog journal is STUCK, not just when it
  overflows.** Previously the throttle only reacted to the absolute backlog
  (slow ≥ 100K, pause ≥ 500K, stop ≥ 1M). Now:
  - **Stuck (not draining):** an elevated backlog that isn't shrinking versus the
    previous sample escalates from *slow* to *pause* — we stop piling on a journal
    Graylog can't commit to OpenSearch.
  - **Journal unreadable mid-import:** if the journal check worked before and then
    fails (target unreachable/erroring), the import pauses (fail-safe) and
    auto-resumes when it recovers — instead of blasting on blind. A target that
    never exposed the journal endpoint is exempt (no deadlock; import runs at the
    user rate with a one-time warning).
  - **Check cadence is message-based (~every 5000 msgs)** instead of a fixed 10
    batches, so a large batch size no longer leaves a big blind window.

## [1.13.17] - 2026-07-23

### Added

- **GELF import: selectable batch size (50 / 500 / 1000 / 2000) in BOTH the import
  dialog and the live in-progress view.** Importing at a small batch is slow; you can
  now pick a starting batch size and change it live mid-import (`/import/{id}/rate`
  already accepted it — the UI just didn't expose it). Default stays 500.
- **Import throttle now also watches the target Graylog's JVM heap**, not just the
  journal backlog. The journal monitor samples `/api/system/jvm` and backs off on the
  more-severe of the two signals (heap ≥ 80% → slow, ≥ 92% → pause), so a fast batch
  can't OOM the target. Heap % is shown live next to the journal badge.

## [1.13.16] - 2026-07-22

### Added

- **Index-set coverage badge on export jobs.** OpenSearch export jobs now show a
  colored chip in Job History and the export result dialog: green **"all index
  sets"** when a run covered everything, or amber **"N index set(s) not covered"**
  (with their names on hover) when a run was restricted. Backed by a new structured
  `result_json` job column (auto-migrated; nullable) so it's not parsed from free
  text — the plain-text note stays too.

## [1.13.15] - 2026-07-22

### Fixed

- **Dashboard now shows EACH server's OpenSearch cluster (multi-cluster).** With
  per-server `opensearch:` blocks, the dashboard's "OpenSearch" section only listed
  the global block's cluster — per-server clusters were invisible, making users think
  those servers ran in API mode. The backend already accepted `?server=`; the
  dashboard now calls it per server and renders one row each, tagged **per-server**
  or **global fallback**. (Archiving was always correct — this was display-only.)
- **`/opensearch/reorder` is now server-aware.** "Set as primary" reordered the
  *global* host list even when you clicked a per-server cluster's node; it now
  reorders the correct server's block.

### Changed

- The OpenSearch node badge is now **"Node 1"** (shown only for multi-node clusters)
  with a tooltip — it marks the first failover node *within a cluster*, which the old
  "Primary" label could be misread as a "primary cluster" in multi-cluster setups.
- **OpenSearch export jobs now record index-set coverage in the job note**
  (`Covered all N index set(s)`, or `⚠ … NOT covered: …`) — previously log-only.

### Added

- **`glogarch schedule add`** — create a schedule from the CLI (previously only
  `list`/`enable`/`disable`, forcing manual SQLite edits). Options: `--type`,
  `--cron`, `--mode`, `--server`, `--days`, `--index-set`, `--stream`,
  `--keep-indices`, `--disabled`. Restart the service to register it.

## [1.13.14] - 2026-07-19

### Fixed

- **Silent data loss: scheduled/Web OpenSearch export only archived the DEFAULT
  index set.** In a multi-index-set Graylog deployment, a scheduled `auto-export`
  (or a Web export) in OpenSearch mode with no explicit index set resolved to *only*
  the default index set (`graylog`). Every other index set was skipped **with no
  error or warning** — its logs were never archived and were permanently lost once
  Graylog retention deleted them. `OpenSearchExporter._resolve_prefixes` now covers
  **all** index sets by default, and logs a WARNING naming any index set a run does
  NOT cover, so a partial export is never silent.
- The global `export.index_sets` config was **ignored** by the scheduler and Web
  export paths (only the CLI honored it). All entry points now read it through one
  helper (`normalize_index_set_ids`).

### Changed — please read before upgrading

- **New default: an OpenSearch export with no index set specified now archives ALL
  index sets** (previously default-only). This is the safe behaviour for an archival
  tool and closes the data-loss gap above. After upgrading, existing schedules with
  a blank `index_set` will start covering every index set; already-archived data is
  de-duplicated, so nothing is re-exported and no migration is needed.
- The `index_set` field now accepts a **single id** (unchanged), a **list of ids**,
  or `"*"` (explicit all). Leave it blank to archive everything, or set
  `export.index_sets` / the schedule's `index_set` to restrict — restricted runs log
  which index sets they skip.

## [1.13.13] - 2026-07-13

### Fixed

- **PDF report — screenshot mode now captures every dashboard tab.** A Graylog
  dashboard with multiple tabs (states) was screenshotted as only its first/active
  tab; the other tabs never appeared in the report. Screenshot mode now switches to
  each tab and renders one page per tab (titled `Dashboard｜Tab`), matching the
  rebuild mode's per-tab behaviour. Tabs are selected by their `data-tab-id`
  (= Graylog state_id), and tabs that Graylog collapses into the overflow "More
  Dashboard Pages" dropdown are opened and captured too. When the report selects
  specific tabs, only those are captured; otherwise all tabs are.
- **PDF report cover — English metadata now column-aligns.** On the cover, the
  `Generated: / Issued by: / Source: / Generated by:` values were ragged in English
  because the labels differ in width (they happened to align in Chinese only because
  every label is four characters). The label now sits in a fixed-width column so the
  values line up in any language.

## [1.13.12] - 2026-07-12

### Fixed

- **Full-width punctuation in Traditional-Chinese docs & UI strings.** Half-width
  commas / semicolons / colons that sat next to Chinese characters (in the zh-TW
  CHANGELOG, README, CONFIG, TESTING, AUDIT docs, the docs site, and i18n.js UI
  strings) are now full-width per the project convention. Digit-grouping commas
  (e.g. `1,234`) and punctuation inside code spans/blocks are left as-is.

## [1.13.11] - 2026-07-12

### Changed

- **Screenshot-mode reports reuse the server's own web login.** Screenshot mode
  drives a real browser through Graylog's Web UI login form (username + password)
  — an API token can't authenticate a browser session, which is why it needs web
  credentials. The report now falls back to the **server connection's**
  username/password when the report's web fields are blank, so you only fill them
  in when that connection was set up with an **API token** (no reusable password).
  A note in the dialog explains this.

## [1.13.10] - 2026-07-12

### Fixed

- **Screenshot mode: dashboard slices no longer cut through a widget.** The
  page-break snap relied on pixel brightness, but a data table's internal white
  rows look identical to a real inter-card gutter, so a cut could land mid-widget
  (continued on the next page). Now `capture_dashboard_png` reads the actual
  widget-row boundaries from the rendered grid (`.react-grid-item` positions) and
  `slice_tall_png` cuts on those — a widget that would overflow the page moves
  WHOLE to the next page. (Pixel-gutter heuristic kept as a fallback.)

## [1.13.9] - 2026-07-11

### Fixed

- **Screenshot mode: no more near-empty page before a dashboard capture.** The
  first screenshot slice (`slice_tall_png` first_ratio) was measured too tall
  (~643pt) — the section title + slice + margins tipped just over one A4 page, so
  the slice broke to the next page and left the title alone on a near-empty page.
  Reduced first_ratio 1.28 → 1.15 so the title and first slice share the page.

## [1.13.8] - 2026-07-11

### Changed

- **"Verify report integrity" dialog restyled.** The SHA-256 label now sits on
  its own line above the hash, the hash renders in a bordered box with the copy
  button pinned to the right, and the hint / command / note are evenly spaced —
  instead of the label, wrapping hash, and orphaned copy button crowding one row.

## [1.13.7] - 2026-07-11

### Fixed

- **Table column headers now have vertical dividers between them** (like
  Graylog). 1.13.6 added the horizontal header/body line by mistake; this adds
  the actually-requested vertical separators between adjacent column headers.

## [1.13.6] - 2026-07-11

### Fixed

- **World map: the remaining northern band is gone.** Beyond the two thin strips
  removed in 1.13.5, the bundled map path had a full-width horizontal run *woven
  into Russia's outline* that filled as a band across the top. The cleaner now
  drops such interior horizontal runs and **splits the sub-path at the gap** (pen
  lifts, no reconnection line) — so the band disappears while Russia and every
  other landmass stay intact.
- **Table column-header separator is now clearly visible** (darker 2px grey; the
  previous line was too faint to read).
- **Sidebar live-progress: a separator line between concurrent jobs.** With an
  export and a report running at once the two entries were stacked flush together
  and hard to tell apart; consecutive jobs now have a divider.

## [1.13.5] - 2026-07-11

### Fixed (report fidelity + UI)

- **World map: stray horizontal lines removed.** The bundled world SVG is one
  concatenated path containing two full-width, ~1px-thin *filled* strips
  (digitization artifacts at ~71°N and ~16°S) that rendered as lines across the
  whole map. They're now stripped by geometry at load time; country borders kept.
- **Wide message-list widgets are no longer dropped from the report.** A message
  list with more fields than `message_max_cols` (UI default 8) used to be omitted
  entirely; it now renders truncated to the first N columns with a "N more
  column(s)" note, so the block always appears like on the dashboard.
- **Pie/doughnut on-slice % labels pick black or white per slice** by luminance
  (threshold 150), matching Graylog, instead of always white.
- **Table column headers get a clear separator line** under the header row (was a
  near-invisible light border), matching Graylog.
- **Sidebar live progress shows every running job.** With an export and a report
  running at once, both now appear (previously only the most recent). A report has
  no incremental progress, so it shows an indeterminate "running" bar instead of a
  stuck 0%.

## [1.13.4] - 2026-07-11

### Fixed

- **Report time-series charts rendered with an empty left half (real root
  cause).** The bug was a grid-alignment error, not the effective-range ratio the
  1.13.2 clamp targeted: when a widget's first data bucket rounds a little BEFORE
  `eff_from` (bucket boundaries vs the query's odd-second start — the *common*
  case, even at ratio 1.0), the alignment index went negative and the fill grid
  started one bucket *after* the first data bucket. The fill loop then matched
  nothing and dumped every real bucket at the end, so a 24h chart became a 48h
  axis with all data shoved to the right. Fixed by clamping the alignment index to
  ≥0 so the grid never starts past the first data bucket. Verified end-to-end: the
  firewall "事件趨勢" chart now fills the full 24h like Graylog.

### Added

- **Clickable table of contents.** Each TOC entry (title → its page number) is now
  a GOTO link that jumps to the section, and the PDF gets outline bookmarks for
  the viewer's sidebar navigation.

### Changed

- **Cover "產製來源" Graylog version uses half-width parens with a leading space**
  in both languages, e.g. `log4 (Graylog 7.1.2)`.

## [1.13.3] - 2026-07-11

### Fixed

- **PDF report renderer could crash on memory-constrained hosts.** The 1.13.1
  legend fix set `.chart-wrap` to `height:auto; min-height` — but with Chart.js
  `maintainAspectRatio:false` that makes the canvas and its container grow each
  other in a loop until the headless Chromium renderer OOM-crashes
  (`Page.set_content: Page crashed`). Reverted to **definite** heights; the
  many-series legend still gets a taller definite tier (`.legend-heavy`, 110mm),
  so legends render in full without the sizing loop. Verified end-to-end against
  a live dashboard.

## [1.13.2] - 2026-07-11

### Fixed

- **Time bar no longer renders half-empty (issue #3).** When a widget's
  `effective_timerange` is far wider than its actual data (confirmed on live
  dashboards: normal widgets show eff≈data, but a sparse widget hit 19× its data
  span), the report filled the whole window with empty buckets while Graylog
  auto-ranges its axis to the data extent. The time-bucket fill now clamps to the
  data extent (+ one bucket margin) when the effective range exceeds 3× the data
  span; normal widgets (ratio ~1) are unaffected and interior empty buckets still
  render.

## [1.13.1] - 2026-07-11

### Fixed (PDF report fidelity — widget-by-widget audit)

- **Legend no longer clipped.** Chart cards use `min-height` (not a fixed height)
  and a taller `.legend-heavy` tier for charts with >15 series, so a stacked
  chart's full legend renders instead of the last rows being cut off.
- **Heatmap fills the page.** Row/column caps raised from 15/20 to 26/30
  (page-fit) so the grid isn't left half-empty when there's room and data.
- **Heatmap colour scales.** Added the missing Graylog/Plotly scales (Cividis,
  Greys, Reds, YlGnBu, Earth, Picnic, Rainbow, Blackbody) so a widget's chosen
  `color_scale` renders faithfully instead of silently falling back to Viridis;
  an unrecognised scale is now logged. Empty heatmap columns honour the widget's
  "Skip Empty Values" (or render as "(Empty Value)").
- **Bar mode mirrored on single-series non-time bars** (reads the widget's
  `barmode` like multi-series bars already did).
- **Scatter keeps Graylog's row order** (no longer numerically re-sorted).
- **Empty pivot values labelled "(Empty Value)"** in pie/bar/line and table
  column headers, matching Graylog.
- **Tables:** column-pivot cap raised 12 → 30; a "showing first N" note when rows
  are truncated; message-list columns now get numeric/date-aware alignment and a
  localized truncation note; date-typed metrics render even when the date-field
  set is empty; message timestamps fall back to epoch parsing.
- **Time-axis day-boundary labels** render on two lines (time over date) like
  Graylog, via a Chart.js multi-line tick callback.
- **Geo map:** distinct bubble sizes when all counts are zero; skipped
  coordinates are logged.
- Diagnostic logging added for the "time bar left-half-empty" case (a legit
  wide-range widget can be 5× its data span, so no blind axis clamp was shipped —
  a precise fix follows from live data).

## [1.13.0] - 2026-07-11

### Changed

- **Setup wizard reordered — the local admin account is now the LAST step.**
  New order: (1) Graylog server, (2) OpenSearch (optional), (3) archive path,
  (4) backup admin account, (5) done. The admin step is reframed as a *backup*
  login (you normally sign in with your Graylog account; `localadmin` works even
  when Graylog is unreachable). Because the password is no longer first, steps
  1-3 write config under a pre-auth **setup session** (`setup_mode`, granted by
  `GET /setup` on a still-unconfigured box and honoured by the auth middleware
  only for the wizard's config endpoints); the admin-password step authenticates
  the session and closes it. Mid-wizard reloads, session loss (falls back to
  Graylog login), and existing-install upgrades (never see the wizard) all
  handled.

### Added

- **New report: single Graylog server is pre-selected.** When adding a report
  and only one Graylog server is configured, it is chosen by default and its
  dashboards load immediately (no more starting on a blank "-").

## [1.12.10] - 2026-07-11

### Fixed

- **`localadmin` could not log in while Graylog was reachable.** The setup
  wizard makes the local admin password a mandatory first step, but login
  treated `localadmin` as an emergency-only account that was accepted *only*
  when every configured Graylog server was unreachable — so once a Graylog was
  configured and up, the wizard password was silently rejected. The local admin
  is now a first-class login: it is checked **before** Graylog and works
  regardless of Graylog reachability, and the reserved `localadmin` username is
  never forwarded to Graylog (a wrong password fails directly instead of being
  proxied).

## [1.12.9] - 2026-07-11

### Fixed

- **Sidebar live-progress indicator never appeared during a running
  export/import.** The element ships with the `hidden` class
  (`display:none !important`), but `checkRunningJobs()` only set an inline
  `display:block`, which cannot override an `!important` rule — so the indicator
  above the language switcher stayed invisible. It now toggles the `hidden`
  class directly.

## [1.12.8] - 2026-07-10

### Fixed

- **`install-report-engine.sh` works on Ubuntu 24.04 / Debian 12+.** It failed
  with `error: externally-managed-environment` (PEP 668); it now auto-adds
  `--break-system-packages` when the marker is present and retries with
  `--ignore-installed` if a dependency is distro-managed. It also installs the
  **full report engine** (Playwright **+ PyMuPDF + Pillow**), not just Playwright,
  so post-processing (TOC/watermark) and image slicing work.

## [1.12.7] - 2026-07-10

### Changed / Added

- **Setup wizard: the OpenSearch host example follows the Graylog host** entered
  in the previous step (same host/FQDN, port 9200) instead of a fixed placeholder.
- **Dashboard: the OpenSearch "Not configured" note explains it's optional** —
  archiving falls back to Graylog API mode when OpenSearch isn't set (shown as a
  muted note, not an alarm).
- **Reports: the "render engine not installed" warning has a "How to install"
  button** that opens a modal with the exact install command
  (`install-report-engine.sh`).

## [1.12.6] - 2026-07-09

### Fixed

- **Buttons use SVG icons, not emoji/text symbols.** The audit pagination
  buttons (`←`/`→`) and the copy-confirmation checkmark (`✓`) were literal Unicode
  characters; they now use the same SVG icon set as the rest of the app (added a
  `check` icon).

## [1.12.5] - 2026-07-09

### Setup wizard

- **Auth-method dropdown text is no longer clipped.** The native `<select>` was
  cutting off the tops of CJK glyphs (`API 權杖`); it now has an explicit height
  and line-height.
- **Buttons show icons** (Test / Back / Next) like the rest of the app.
- **No pre-created config.yaml.** A fresh install no longer writes a bootstrap
  config; with no config file the app loads defaults, launches the setup wizard,
  and writes `/opt/jt-glogarch/config.yaml` when you save. Missing config keys
  fall back to defaults.

### Changed

- **zh-TW terminology: 日誌 → 記錄** across the UI, sample report, and docs.

## [1.12.4] - 2026-07-09

### Fixed

- **Setup wizard no longer deadlocks after setting the password but abandoning
  the wizard.** If you set the admin password but closed the wizard before adding
  a server, reopening it returned to step 1 (still unconfigured) but rejected the
  password with `Admin password already set` (403) — an inescapable loop. While
  still unconfigured the password may now be re-submitted; the hard 403 gate still
  closes the moment a server is configured.

### Fixed (PDF Reports)

- **Empty-value chart series no longer shows a blank legend entry.** A column-pivot
  series whose value is empty rendered as a colour swatch with no text; it is now
  labelled `(Empty Value)` like Graylog (still dropped when the pivot's "Skip Empty
  Values" is on).
- **Data-table columns stay aligned when a row-pivot value is null.** A null
  trailing row-pivot value (e.g. an empty `source`) is dropped from Graylog's row
  key, which shifted every metric value one column to the left (the count landed in
  the `source` column). The row key is now padded to the number of row-pivot
  columns, so values line up with their headers.

## [1.12.3] - 2026-07-08

### Fixed

- **Service no longer crashes on a config with an empty/commented-out top-level
  key.** A `servers:` (or any top-level key) left empty in YAML parses to `null`,
  which the newer pydantic rejects for a typed field (`Input should be a valid
  list`). `load_settings` now drops `null` top-level keys so the model applies its
  default (e.g. `servers` → `[]`). This also unblocks the first-run setup wizard on
  a freshly-copied example config.
- **Recovery after an OS/Python major upgrade (e.g. Ubuntu 22.04 → 24.04).** When
  the system Python changes (3.10 → 3.12), previously-installed packages live under
  the old version and the service fails with `ModuleNotFoundError: No module named
  'glogarch'`. `install.sh` / `upgrade.sh` now retry the dependency install with
  `--ignore-installed` when pip aborts on a distro-managed package (`Cannot
  uninstall <pkg>, RECORD file not found …installed by debian`), so re-running the
  installer cleanly reinstalls under the new Python.
- **Setup wizard secret fields now have a show/hide toggle.** The API token /
  password fields in the first-run wizard were plain masked inputs with no way to
  reveal them — you couldn't confirm a pasted token was complete. They now have the
  same eye toggle as the main settings page.
- **Example config uses placeholder IPs** (no real host addresses), and its
  `servers:` entry is a valid list.

## [1.12.2] - 2026-07-08

### Fixed

- **Report email field labels align** — the zh-TW report-delivery email labels
  (報表 / 產製時間 / 檔案) are now all four characters wide (報表名稱 / 產製時間 /
  檔案名稱) so they line up cleanly.

## [1.12.1] - 2026-07-07

### Fixed

- **Tampered archives are labelled distinctly in notifications.** A `TAMPERED`
  (keyed HMAC mismatch) result was reported as generic "Corrupted" in the
  verify-failed alert — underselling a security event. It now has its own line
  (`🚨 TAMPERED (HMAC mismatch): N`), listed first, separate from `Corrupted` and
  `Missing`.
- **Tests can no longer send real notifications.** An autouse test fixture mutes
  the high-level `notify_*` senders, so a test run (e.g. the integrity/verify
  tests) can never fire an actual Telegram/Discord/etc. alert.

## [1.12.0] - 2026-07-07

### Added — optional archive tamper-evidence (HMAC), opt-in

A new **optional** integrity layer (default OFF) that detects deliberate
tampering, not just corruption. Plain SHA256 only catches change relative to the
stored value — anyone who can edit both the archive file AND the DB checksum can
forge a consistent pair. This adds a **keyed HMAC-SHA256**: without the secret
key an attacker cannot produce a valid MAC for altered content, so editing the
file + DB no longer passes verification.

- **Key handling** (pluggable): env `JT_HMAC_KEY` (base64/hex) takes precedence,
  else `integrity.hmac_key_file` (default `/opt/jt-glogarch/.hmac_key`, mode
  0600). For protection even against a root/service attacker, don't store the key
  file — supply it via env only at seal/verify time and keep the ledger off-box.
- **Independent ledger**: each sealed archive's `(path, sha256, hmac, size,
  sealed_at)` is recorded in an `integrity_ledger` table; `glogarch
  integrity-manifest` exports it for off-box safekeeping so a privileged attacker
  who rewrites both the files and the DB can still be caught against the copy.
- **Verify detects tampering**: `glogarch verify` (and scheduled verify) reports
  a distinct **`TAMPERED`** status (keyed HMAC mismatch) separate from
  `CORRUPTED` (SHA256), with a red badge in the UI and a notification.
- **New CLI**: `integrity-init` (generate the key), `integrity-seal` (seal
  existing archives — attests from now on, can't prove the past),
  `integrity-manifest` (export the ledger).
- Fully **no-op when disabled** — existing behaviour (SHA256 only) is unchanged.

## [1.11.1] - 2026-07-07

### Changed

- **Data Node locks the mode instead of just warning.** When the selected export
  server is a Graylog Data Node (which doesn't expose OpenSearch), the export mode
  is now forced to Graylog API and the **OpenSearch Direct option is disabled**
  (not merely flagged with a warning). Likewise the import dialog **disables Bulk
  and forces GELF** in a Data Node environment. This removes the footgun of
  picking a mode that can't work on Data Node. Standalone-OpenSearch servers are
  unaffected (both modes stay available).

## [1.11.0] - 2026-07-07

### Import (restore) dialog

- **Close / background / done buttons.** The import dialog now has a header ✕, a
  "Close (keep running)" button while an import is in progress (the import keeps
  running in the background; reopen from the sidebar running-job indicator), and
  an explicit Close button once it finishes.
- **Cancel is responsive.** Cancelling now takes effect during pre-flight too
  (credential/health/mapping/cycle/wait steps), not only during the message send
  loop — previously a cancel during pre-flight looked like it did nothing. The
  job is recorded as *cancelled* (not failed), and the button gives immediate
  "cancelling…" feedback.
- **Pre-set restore target in Settings.** A new "Restore Target Defaults" block
  in 系統設定 stores the GELF host/port/protocol + Graylog API URL + token (or
  username/password). When set, opening the import dialog auto-fills these
  fields so you don't retype the target every time; secrets stay server-side
  (masked in the UI, substituted at import time).

### PDF Reports (beta) — adversarial widget-fidelity pass

A per-widget-type audit against Graylog drove a broad set of rendering fixes:

- **Time charts are chronological and continuous.** Time-bucketed bar/line/area
  widgets are sorted by time and zero-filled across the widget's full effective
  range, so empty buckets show (data clustered at one end) exactly like Graylog
  — instead of the sparse buckets being reordered/compressed.
- **Empty widgets render empty.** An empty aggregation/table no longer emits a
  phantom value (e.g. a stray "443") from a roll-up/total row; a non-count
  single-number metric with no data shows "(no data)" rather than "0".
- **Pie/doughnut:** percentage labels on slices (shown only where they fit),
  top-N + "(Others)" so percentages match Graylog, left-aligned legend.
- **Line vs area:** honour the widget's interpolation (linear/spline/step) and
  fill; multi-series area now stacks like Graylog.
- **Bars:** single-series bars keep Graylog's configured order (no value re-sort);
  multi-series bars honour the horizontal toggle (time bars stay vertical).
- **Data tables:** column-pivot columns keep Graylog's order (grouped by pivot
  value, series order), not alphabetical.
- **Message list:** the message column isn't duplicated when shown as a preview row.
- **Heatmap:** reverse scale, empty-cell default fill, and z-min/z-max colour
  normalisation are honoured.
- **Single-number:** date-typed metrics render as datetimes; trend deltas format
  in the widget's unit.
- **Scatter** widgets render as points instead of falling back to a line/bar.
- **Per-widget snap-to-midnight.** "Use each widget's own time range" and "snap
  to 00:00" now work together: each widget keeps its own duration but its window
  ends at today 00:00 (only whole-day durations snap; e.g. a "last 2 hours"
  widget is left as-is).

## [1.10.13] - 2026-07-06

### Deployment — works behind a corporate TLS proxy / broken CA store

- **`install.sh` and `upgrade.sh` now handle TLS-interception proxies and a
  missing system CA store** instead of dying on a raw `git`/`pip` error. Real
  field case: `git pull` failed with `server certificate verification failed.
  CAfile: none` on a host where `curl` worked — the system `ca-certificates`
  bundle was missing.
  - On a certificate-verification failure the upgrade now stops with a clear,
    actionable message offering three fixes: repair `ca-certificates`
    (recommended), trust the corporate proxy's root CA (secure), or re-run with
    an explicit flag.
  - New opt-in flags on **both** scripts (also `JT_CA_BUNDLE` / `JT_INSECURE`
    env): `--ca-bundle <file>` verifies against a custom CA (e.g. the proxy root
    CA) — the secure choice — and `--insecure` skips TLS verification for that
    run (the equivalent of `curl -k`, with a loud warning). Both are applied
    consistently to `git`, `pip`, `curl` and Playwright/Node.
- **Upgrades can no longer hang.** `git` is forced non-interactive
  (`GIT_TERMINAL_PROMPT=0`) and `git pull` is wrapped in a timeout, so a proxy
  that demands credentials or black-holes the connection produces a fast, clear
  failure instead of a stuck terminal.
- A TLS/CA failure is now distinguished from a local-changes conflict, so the
  auto-stash retry path is only taken when it can actually help.

## [1.10.12] - 2026-07-06

### Fixed

- **`install.sh` no longer silently aborts on non-interactive installs.** The
  "Install systemd service?" prompt used `read` under `set -e`; when stdin is not
  a terminal (`curl | bash`, `ssh 'bash …'`, redirected input) `read` hits EOF and
  returns non-zero, which aborted the whole script right there — silently skipping
  systemd unit install and enable. The prompt now runs only when stdin is a TTY and
  defaults to installing the service otherwise.

### Changed

- **`install.sh` used as an upgrade now restarts a running service.** install.sh
  detects at startup whether `jt-glogarch` is already active; if so, after
  reinstalling it restarts the unit and verifies it came back up, so the newly
  installed code actually takes effect (a package reinstall alone does not restart
  the running process). Fresh installs are unchanged — they still print the
  `systemctl enable --now jt-glogarch` hint.

## [1.10.11] - 2026-07-05

### PDF Reports (beta) — rebuild fidelity

- **Area/line charts render correctly.** A widget with `visualization: area`/`line`
  is now drawn as a line/area chart dispatched on the visualization — not the
  time-vs-value heuristic. A numeric values pivot (e.g. a `duration_us`
  distribution) reads left-to-right by its key instead of being turned into 15
  value-ranked bars.
- **All stacked/grouped series are kept.** Column-pivot series were capped at 6,
  silently dropping data from a stacked chart (and its legend). Raised to 30 so
  the chart matches Graylog (palette cycles like Graylog).
- **"Skip Empty Values" is honoured** on both row and column pivots — blank
  buckets are dropped, matching the widget setting.
- **Cover logo height is configurable** per report (`logo_height_px`, default 72),
  with a field in the report editor.

## [1.10.10] - 2026-07-05

### Fixed

- **Job/report notes are language-neutral (English).** The Task Log / report-history
  note for email delivery no longer shows hardcoded Chinese ("Email 已寄送") in the
  English UI — stored operational text is now English ("Email sent" / "Email failed: …").
- **Report TOC numbers align.** Table-of-contents item numbers are right-aligned in a
  fixed-width column, so a two-digit number (10., 11., …) no longer shifts its title
  out of line with the single-digit rows.

### Changed

- **Cover logo enlarged** from 46px to 72px height (aspect preserved).

### Security

- Passed an **OWASP ZAP baseline scan** of the web UI with **0 High / 0 Medium /
  0 Low** findings (62 passive rules pass; remaining alerts are Informational
  detection tags). Larger releases now require a clean ZAP scan — see `TESTING.md`.

## [1.10.9] - 2026-07-05

### PDF Reports (beta)

- **Message preview joins its log entry as one visual row.** With "Show message in
  new row" enabled, the message line now sits directly under its fields with no
  separator between them (the row divider falls after the message), so each entry
  reads as one row instead of looking like two.
- **Polished report emails.** The email that delivers a report PDF now has a
  formatted HTML body (title, generated time, file name/size) matching the
  notification emails, instead of a single plain-text line.

### Changed

- **Default export mode `api` everywhere.** `config.yaml.example` now ships
  `export_mode: api` to match the installer and the code default (Graylog API is
  the universally-compatible, permission-respecting mode; the backpressure guard
  protects it).
- **Settings → Default Export Mode** shows a highlighted note that a schedule with
  its own export mode ignores this default (it only applies to schedules with no
  mode set and to manual exports).

### Fixed

- **Per-widget / per-tab time ranges are respected (report fidelity).** When a
  report uses "each widget's own time range", it no longer forces every widget to
  a single window — a widget saved as "last 5 days" now renders 5 days even if
  another on the same dashboard is "last 1 day". "Use dashboard time" and a
  report-wide range (incl. snap-to-midnight) are now mutually exclusive: with
  per-widget time on, no global override is applied (in both rebuild and
  screenshot modes).
- **No redundant sidebar tooltip when expanded.** The left nav's instant hover
  tooltip now only appears when the sidebar is collapsed to icons; when expanded
  (labels visible) it is suppressed.

## [1.10.8] - 2026-07-05

### Fixed

- **Custom dropdowns didn't fire their change handlers.** The styled custom-select
  widget dispatched a non-bubbling `change` event, so document-level delegated
  handlers never ran — e.g. switching a schedule's export mode from OpenSearch to
  Graylog API left the OpenSearch index panel (and hint text) showing. The widget
  now dispatches a bubbling event, so every `data-act-change` select behaves like
  a native one (this also removes the need for the `no-custom` workaround).

### Changed

- **Heap advice now recommends setting `-Xms` = `-Xmx`.** The connection-test hint
  advises setting both the initial and max heap to the same value (JVM best
  practice: pre-commit the whole heap, avoid dynamic-growth GC pauses).

## [1.10.7] - 2026-07-05

### Export safety

- **Adaptive backpressure guard (API *and* OpenSearch-direct export).** A heavy export loads the same OpenSearch cluster Graylog indexes into; on busy or HDD-backed storage this starves ingestion and can wedge Graylog until it's restarted. The export now samples Graylog's own health on a **fixed ~15 s cadence** (per batch, decoupled from chunk size) — JVM heap %, disk journal (uncommitted entries), and the input/process/output ring buffers — and **pauses whenever any of them keeps climbing, resuming only once they drain**. JVM heap is **two-tier**: a soft tier (75 %, sustained) backs off well before the ceiling without tripping on a GC-sawtooth peak, and a hard tier (90 %) pauses immediately on an acute spike. It is **fail-safe**: if Graylog can't be read (the very moment it's in trouble) the export pauses instead of hammering it. Every pause is logged and the running job shows exactly which signal is overloaded. A connection-failure circuit breaker aborts a run that keeps failing. All thresholds are configurable under `export:` in `config.yaml`.
  - *Fixes the prior guard's blind spots:* it only watched JVM heap at a near-ceiling 85 %, checked every 5 chunks (minutes apart), and — worst — returned "0 %" (healthy) when Graylog was unreachable, so it kept exporting into a frozen server.
- **Graylog heap advice on connection test.** Testing a Graylog server now reports its current JVM heap (`-Xmx`) and a recommended minimum, so under-provisioned heaps are caught before they cause an export to stall.
- **Email delivery failures are no longer silent.** A report whose PDF generated fine but whose email was rejected (e.g. an invalid *From* address) now records the SMTP error in the report history and the job note, instead of showing a green "completed".

### PDF Reports (beta)

- **String metric columns are left-aligned.** A metric like `latest(interface_name)` (value `WAN`) or a date column is no longer forced right-aligned; only genuinely numeric columns right-align, per Graylog.
- **Snap-to-midnight only applies to whole-day ranges.** For a sub-day dashboard range (e.g. last 2 hours) ending at 00:00 is meaningless, so the option is ignored; the hint text now says so.

### Fixed

- **Schedule dialog export-mode race.** Switching the export mode from OpenSearch to Graylog API no longer leaves the OpenSearch index panel showing — a slower in-flight load for the other mode can't overwrite the panel after you switch.

## [1.10.6] - 2026-07-05

### Fixed

- **Masked secret could be saved literally, breaking logins (important).** `_mask()` reveals the first/last 3 characters of a secret with asterisks in between, and the save path treats any value containing `***` as "unchanged, keep the stored secret". But a 7- or 8-character secret masked to only 1–2 asterisks (e.g. an 8-char admin password → `abc**xyz`), slipping past that check — so re-saving a report/server/notification settings could overwrite the real secret with the mask, producing "Invalid credentials" afterwards. Masks now always embed at least three asterisks, so every masked secret is reliably recognised and preserved on save. Any secret saved while the bug was present must be re-entered once.
- **Report password field is now blank-on-edit.** Editing a report no longer echoes the (masked) stored password back into the field. It shows an empty field with a "leave blank to keep, type to change" hint — so the save rule is unambiguous and it is impossible to accidentally re-save a masked/partial value over the real password.

### PDF Reports (beta)

- **Date-typed metrics render as datetimes.** `min(timestamp)` / `max(timestamp)` (and any metric on a `date`-typed field) now show a formatted local datetime like Graylog (e.g. `2026-07-05 05:50:32.000`) instead of a raw epoch number.
- **Message tables honour "Show message in new row" (message preview).** When a message-list widget has message preview enabled, the full message is now rendered on a second line under each row — matching the on-screen widget.
- **Message-table timestamps show local time** in `YYYY-MM-DD HH:MM:SS.mmm` format instead of a raw ISO `…Z` string.
- **Bar/line charts honour the widget's axis type** (`linear` / `logarithmic`) and bar mode (`group` / `stack` / `relative` / `overlay`).
- **Screenshot mode now captures the WHOLE dashboard.** Graylog lazy-renders each widget's chart only while it is on screen, so a tall dashboard previously captured every off-screen widget as blank. The capture now grows the browser viewport tall enough to hold the entire grid at once, so every widget renders before the shot.
- **Screenshot mode now honours the report's time range and snap-to-midnight.** The capture best-effort overrides the live dashboard's global time range to the report's window (previously screenshot mode always used the dashboard's own range). Falls back to the dashboard's range if the override can't be applied. (Note: widgets with their OWN explicit per-widget time range are kept by Graylog and are not affected by a global override.)
- **Widget-aware page breaks for screenshot mode.** The tall dashboard capture is now split into pages at the GAPS between widget rows (detected from the image), so a widget is never cut in half across a page boundary. The section title now also shares its page with the first slice instead of sitting alone.

## [1.10.5] - 2026-07-05

### PDF Reports (beta)

- **Grouped row-pivots.** A multi-level row pivot (e.g. source_ip → hostname → device) now blanks repeated parent values and separates groups, so sub-rows visibly belong to their parent — matching Graylog instead of repeating the IP on every row.
- **Heatmap column headers rendered vertically** (long category names no longer overlap in narrow columns); long labels are truncated.
- **Watermark** text is now balanced across its (max two) lines and font-auto-fit, so the whole watermark — including the base word and full date — fits and shows completely on every page.
- **Cover** adds a "Generated by: jt-glogarch vX.Y.Z" line.

### Web UI

- The Graylog-server "test connection" result now shows inline **under that server's row** (not below the whole table), at the same size as the OpenSearch panel.

## [1.10.4] - 2026-07-05

### Fixed — **critical: online upgrade could lose config/certs**

- **`upgrade.sh` git-stash data loss.** When `git pull` needed to stash (any
  local/untracked divergence), `git stash push -u` swept up the **untracked
  `config.yaml`, `certs/`, `.session_secret`, and the DB** on installs without a
  `.gitignore` (i.e. every install before 1.10.3) and did not restore them —
  leaving the service on HTTP with default config. `upgrade.sh` now writes the
  protective ignore rules **before** any git operation, so stash/clean can never
  touch user data. **Recovery for an already-affected box:** the data is intact
  in `git stash` — `cd /opt/jt-glogarch && git stash pop` (stop the service and
  move the current DB aside first) restores it.
- **Recommended upgrade command changed** to `curl -fsSL …/deploy/upgrade.sh |
  sudo bash`, which runs the newest (fixed) script directly. This makes a big
  jump such as 1.7.9 → latest a single, data-safe run — and installs the PDF
  runtime deps in that one run. See the README "Upgrade" section.

## [1.10.3] - 2026-07-05

### Fixed — upgrade tooling

- **Offline bundle Chromium revision mismatch.** The bundle installed Chromium using the build host's (possibly older) Playwright, while shipping a newer Playwright *wheel* — so the target installed playwright-X, looked for `chromium-<rev-for-X>`, and couldn't find the bundled browser (PDF rendering failed offline). The bundle now installs Chromium via the exact bundled wheel in an isolated venv, so the revision always matches.
- **Repository `.gitignore` added.** `config.yaml`, `*.db`(+`-wal`/`-shm`), `.session_secret`, `certs/`, `.playwright/`, and report/backup output are now ignored, so an upgrade's `git` operations can never touch user data.

### Note

- Upgrading **online** from a pre-1.10.0 version to 1.10.x installs the new code on the first `upgrade.sh` run and the PDF-report runtime deps (Chromium + CJK font) on a **second** run (the first run is still executing the old script that predates the dependency step). The **offline** upgrade installs everything in a single run. Verified end-to-end on a clean box for both paths (PDF render smoke test passes as the service user).

## [1.10.2] - 2026-07-05

### PDF Reports (beta) — major fidelity + feature pass

- **Faithful widget rendering.** Heatmaps render as colour-graded grids honouring the widget's `color_scale` (Portland/Viridis/…) with a legend and no in-cell numbers by default (matching Graylog; optional toggle). Tables stay tables, maps stay maps. Column-pivot tables now include the rollup total column and sort the pivot columns. Metric values map to columns by series key, so a null metric no longer shifts the next column's value. Bar mode (group/stack/overlay) mirrored; overlay drawn with outlined layers for legibility.
- **Units.** Byte metrics render as GB/MB/B on chart axes and single values, matching each series' Graylog unit setting.
- **Colours match Graylog** (Plotly default colourway).
- **Single-value trend badges** (delta + %, coloured by `trend_preference`).
- **Best-fit table columns** (no more forced equal widths); wide message tables guarded by a configurable max-columns setting + row-limit note.
- **Empty-data widgets** show "(no data)" instead of a broken empty chart.
- **World map** redesigned (clean palette, brand bubbles).
- **Header/footer** brand bands drawn full-bleed (no viewer-dependent gap), only from page 2; cover has clean white margins with a centred brand block. **Table of contents shows page numbers.** Time-range captions now in local time.
- **Screenshot mode**: full long-capture of just the dashboard grid (auto-scroll to load every widget, sliced across pages); clear, specific failure reasons.
- **Snap-to-midnight** time option for scheduled reports; cron presets default to 05:00.
- **Flattened watermark** (non-selectable/non-deletable), configurable text/size/direction, auto-appends server/IP/time/dashboard/recipients across at most two lines, font auto-fit so every page shows all of it.
- **SHA-256 fingerprint** for each report (DB + `.sha256` sidecar + Web UI verify), report name editable, job history shows 100% + widget count, two header-logo variants (dark/light) with drag-and-drop upload.
- **Auto report-cleanup schedule** (720-day default, editable days + cron), bootstrapped on install and upgrade.

### Deployment

- Install / upgrade / offline scripts now install the PDF Reports runtime deps (Chromium into a shared path + a CJK font + PyMuPDF + Pillow).

### Web UI

- Inline "test connection" for Graylog servers (dashboard + settings); server table delete/set-default/test buttons tidied.
- Upgrade command blocks readable in light theme; upgrade steps numbered.
- Heavier dashboards: search poll window raised (partial results kept) so large boards return complete data.

## [1.9.3] - 2026-07-04

### Improved — PDF Reports (beta)

- **Readable time-axis labels.** Rebuilt time-series charts showed raw ISO bucket keys (`2026-07-03T09:45:00.000+08:00`) crammed at 45°. Now formatted to `MM-DD HH:MM` and thinned to ~12 horizontal ticks.
- **Bar-chart mode fidelity.** A rebuilt bar widget now mirrors the source Graylog visualization's `barmode` — stacked / grouped / overlay / relative — instead of always grouping.
- **`max_widgets = 0` (or blank) now means "all widgets"** (it previously rendered none).
- **Per-dashboard tab selection.** Multi-tab dashboards (e.g. 13-tab OPNsense) can now target a single tab; the report picker shows a tab dropdown, and `GET /api/reports/dashboard-tabs` lists them. Default is still all tabs.
- **Cover logo.** New optional cover-logo upload in the report editor (client-side data-URI, ≤300 KB) rendered on the cover page.
- **Cron picker.** The report schedule field now has a friendly frequency dropdown (hourly / daily / weekly / monthly / custom) in addition to the raw cron text.
- **UI polish.** Report action buttons aligned; the Reports nav item is now `統計報表` (four chars, consistent with the other nav items); "Rebuild → branded charts" (was "our charts").

### Improved — project site

- The zh-TW landing hero rotates five taglines (4s each, cross-faded, respects `prefers-reduced-motion`).

## [1.9.2] - 2026-07-04

### Added — offline / air-gapped upgrade

- **`scripts/build-offline-bundle.sh`** builds a self-contained upgrade bundle (`dist/jt-glogarch-<ver>-offline.tar.gz`) on any internet-connected machine: the jt-glogarch wheel + **every runtime dependency wheel** (full transitive closure, including the compiled uvloop/httptools/watchfiles) + the **source tree** + the offline installer.
- **`deploy/upgrade-offline.sh`** upgrades a host that has **no internet**. It installs from the bundled wheels only (`pip --no-index`), so pip never touches the network. Backs up the DB, refreshes the `/opt/jt-glogarch` source tree, force-reinstalls the package into dist-packages, restarts, and verifies `/api/health`.
- Both upgrade methods (online git-pull and offline bundle) are now documented in **README** (EN + zh_TW) and in a new **Settings → System Upgrade** section in the Web UI.

### Fixed

- **Offline upgrade now refreshes the `/opt/jt-glogarch` source tree, not just dist-packages.** A pip wheel install only updates dist-packages (which the systemd service uses); the `/opt` source is what `python -m glogarch` loads when the CLI is run from `/opt` (Python imports the CWD first). Leaving it stale meant a post-upgrade CLI run from `/opt` silently executed the *old* code. The offline installer now syncs the source in place, mirroring what the online git-pull does.
- **`upgrade.sh` / `upgrade-offline.sh` DB backup** now runs from the install dir so `db-backup` finds `config.yaml` (and thus the DB), and the "continue without a fresh backup?" prompt no longer hangs when run non-interactively (scripted SOP) — it falls back to a loud warning + continue.

### Verified

- Full **offline SOP dry-run** on a Graylog-7.1.2 VM: 1.7.9 → 1.9.2 with `pip --no-index` (zero network), healthy.
- Reproduced 1.7.9's `500 Result window is too large` (scheduled backup completing green with **0 messages archived**), then confirmed 1.9.2 exports the **same** dataset with no 500 and archives written.

## [1.9.1] - 2026-07-04

### Fixed — export data-integrity sweep (Graylog API + OpenSearch Direct)

A full audit of both export paths for installs upgrading from 1.7.9. Every finding below could, under load, silently lose or duplicate messages while still reporting a green "Completed" job.

- **Graylog API — same-millisecond boundary data loss (HIGH).** When a time window filled the 10,000-result ceiling, the next window advanced by `last_timestamp + 1ms`, silently dropping every message that shared that exact millisecond beyond the ceiling. The window now advances to the *exact* last timestamp and de-duplicates the boundary millisecond by `gl2_message_id`, so no message is lost or duplicated. This required sending the search window at **millisecond precision** (it was truncated to whole seconds, which also caused duplicate re-fetching of the boundary second).
- **Graylog API — early window termination (HIGH).** Pagination stopped on the mutable per-request `total_results`, which can shrink mid-export if an index rotates/retention-deletes, dropping the window's tail. It now ends on a short page (the reliable end-of-data signal).
- **Graylog API — silent truncation on odd timestamps (MEDIUM).** An unparseable/stale boundary timestamp used to `break` and silently truncate the chunk. It now raises (surfaced + retried) and the timestamp parser handles any ISO-8601 shape (nanoseconds, explicit offsets).
- **OpenSearch Direct — no failover on transient 5xx (HIGH).** A `429/500/502/503` that exhausted retries on one node used to abort the whole index; a single overloaded node (circuit breaker / GC pause) silently dropped an entire index even when a healthy node was available. It now fails over to the next host and only raises when *all* hosts are exhausted.
- **OpenSearch Direct — `search_after` early stop (MEDIUM).** Pagination stopped at a pre-counted `total`, which can under-count due to concurrent merge/refresh drift and skip the tail. It now paginates until the cursor is exhausted.
- **Both modes — partial failures no longer hide behind a green "Completed".** Per-index/per-chunk failures are now reported in the job note (`⚠ N failed — will retry next run`). A systematic mid-run failure (cluster goes RED after some success) now aborts fast instead of grinding for hours. Disk-exhaustion during OpenSearch export is now a fatal abort, not a per-index error retried on every remaining index.
- **Rate limiter** no longer holds its lock across the wait, which had serialized all requests and defeated the burst allowance.

### Fixed — upgrade / migration (1.7.9 → 1.9.1)

- **Stuck `IMPORTING` archives are recovered at startup.** An import killed mid-flight (e.g. the service restart during an upgrade) left the archive row `IMPORTING`, which the per-archive lock made permanently un-importable. Startup now flips stale `IMPORTING` rows back to `COMPLETED`, honoring the documented crash-recovery guarantee.
- **`upgrade.sh` hardened.** A failing database backup is no longer silently swallowed (it prompts before continuing without a fresh backup); a `git pull` blocked by local hotfixes auto-stashes and retries instead of aborting the upgrade half-done.

### Notes

- DB schema and 1.7.9 `config.yaml` already auto-migrate with no manual steps (verified): new columns/tables are added on connect, `api_audit→op_audit` is remapped, no new config key is required, and an existing `servers:` correctly skips the first-run wizard.
- Known limitation (unchanged): mixing API-mode (stream-filtered) and OpenSearch-mode (whole-index) exports on the *same* server can let time-range dedup skip whole-index data. Use one export mode per server.

## [1.9.0] - 2026-07-03

### Added — PDF Reports (beta)

- **New "Reports" page** — generate branded, professional PDF reports, a la Graylog Enterprise reporting, but open. Reports have a gradient **cover page** (title, subtitle, logo, author, period), **table of contents**, **executive summary with KPI cards**, running **header/footer with page numbers**, and CJK-capable fonts (Traditional Chinese renders correctly).
- **Graylog dashboards in one of two selectable modes per report:**
  - **Rebuild** (default) — queries the dashboard's widgets via the Graylog Views API (executes the search + polls the async job across all tabs) and **redraws them as our own branded Chart.js charts** (bar / doughnut / line / grouped, single-value cards, tables) from live data. No Graylog web login needed — the API token suffices.
  - **Screenshot** — a headless Chromium logs into the Graylog web UI (with the report's configured Graylog web credentials) and captures the native dashboard image — "looks exactly like Graylog".
- Plus an always-available **archive & audit summary** (branded charts from jt-glogarch's own archive / job / audit statistics) with an executive KPI summary.
- **Scheduling + email delivery**: reports can run on a cron schedule (APScheduler) and be emailed as PDF attachments via the configured SMTP settings. Generate-now and download-history are available in the UI.
- **Rendering** mirrors Graylog Enterprise's approach (a headless-Chromium single print pass) via Playwright. Requires the optional `report` extra (`pip install 'jt-glogarch[report]'`), `playwright install chromium`, and CJK fonts on the host; the UI shows a clear notice and degrades gracefully when the render engine is absent.
- New DB tables `reports` / `report_history` (auto-created), `/api/reports*` endpoints, and `test_reports.py` coverage.

### Security

- Reports developed against the **OWASP Top 10:2025**: report download is path-contained to the reports directory and forced to `attachment` (A01 Broken Access Control); dashboard capture only ever targets a **configured** Graylog server, never an arbitrary URL (A01/SSRF); Chart.js is vendored + pinned, no runtime CDN (A03 Software Supply Chain); web password is masked in transit and reconciled on save (A04); generation failures are caught, sanitized, and recorded rather than surfaced as stack traces (A10 Mishandling of Exceptional Conditions); a per-report concurrency guard prevents duplicate heavy renders (A06). Verified with an OWASP ZAP baseline scan — 0 High / 0 Medium / 0 Low.
- **Penetration test hardening** (authenticated + unauthenticated probing of the running app): disabled the FastAPI interactive docs and OpenAPI schema (`/docs`, `/redoc`, `/openapi.json`), which sat outside the `/api/` auth middleware and let anonymous clients enumerate every endpoint (A01/A02); added an **SSRF guard** on the connection-test endpoints (`/api/opensearch/test`, `/api/config/servers/test`) that blocks link-local / cloud-metadata targets like `169.254.169.254` while still allowing loopback and RFC1918 internal hosts (A01); malformed JSON bodies now return 400 instead of 500, and a malformed `time_from`/`time_to` on export returns 400 instead of silently starting a broken job (A10). SQL filters confirmed parameterized (no injection); 500 responses confirmed to leak no stack traces. New `test_security.py`.

### Fixed

- **API-mode export no longer 500s on high-volume time chunks ("Result window is too large").** The deep-pagination loop bounded offset by a fixed `MAX_SAFE_OFFSET = 9500` but still requested `limit = batch_size` on top, so a fetch could ask for `from + size = 9500 + 1000 = 10500`, exceeding OpenSearch's default `index.max_result_window` of 10000 → Graylog returned 500. On a busy source (e.g. a firewall) *every* time chunk exceeds this, so every chunk failed and the export produced 0 records after hours of retrying. The loop now guarantees `offset + batch ≤ 10000` for any batch size, and advances the time window using the **last message actually fetched** (previously it re-fetched at offset 9499, which could also skip the tail of a window). Verified end-to-end against a 661,427-message window — paginates cleanly with zero 500s.
- **API-mode export errors now surface Graylog's actual reason** instead of an opaque `500 Internal Server Error`. The Graylog/OpenSearch error body (e.g. *"Failed to obtain results: Result window is too large, [from + size] must be less than or equal to: [10000] … use scroll or search_after"*) is now included in the job error and notification — previously `raise_for_status()` discarded it. Added a **fail-fast circuit breaker**: if 10 chunks fail in a row with nothing exported, the export aborts immediately (with the real error) instead of grinding through thousands of chunks for hours on a systematic failure. New `test_graylog_error_detail.py`.

## [1.8.0] - 2026-07-02

### Added — Configure Graylog & OpenSearch from the Web UI + first-run setup wizard

- **Connection settings are now editable in the Web UI** (previously `config.yaml` only, requiring a restart). A new **Settings** page manages Graylog servers (add / edit / delete, per-server OpenSearch, default server, test-connection), the global OpenSearch cluster, the default export mode, and an optional emergency local admin password. Changes apply live — no `systemctl restart` needed for connection settings.
- **First-run setup wizard.** A fresh install ships with an empty `servers:` list; the Web UI detects the unconfigured state and redirects to `/setup`, a 5-step wizard: (1) set an admin password, (2) add a Graylog server (with test), (3) OpenSearch (optional — skip for API-mode), (4) archive path, (5) done. `install.sh` now writes a minimal bootstrap `config.yaml` instead of a dummy example, so the wizard drives first-time configuration.
- **Bootstrap auth.** Because login authenticates against Graylog, a fresh install (no server yet) had no way in. The wizard's step 1 sets a local admin password (username `localadmin`) and opens an authenticated session; the setup endpoints are the only pre-auth write path and are hard-gated — they return 403 the moment a server exists.

### Changed — Upgrade path (existing installs)

- **Zero-migration and fully backward compatible.** Existing installs already have `servers:` configured, so the wizard never triggers — they simply gain the new Settings page. `upgrade.sh` never overwrites `servers:` / `opensearch:`. Editing a server does a partial update that preserves fields the UI doesn't surface (e.g. a server carrying both username/password and a token) and unrelated top-level config keys.
- Secrets are masked (`***`) in every GET and reconciled on save — saving without changing a secret keeps the stored value (fixes a latent bug where the notification config could overwrite real secrets with their masked form on restart).

### Security

- **Passes an OWASP ZAP baseline scan with zero High/Medium/Low findings.** Added a strict `Content-Security-Policy` **without `unsafe-inline`** — the entire Web UI was refactored to carry no inline scripts, inline event handlers, or inline `style` attributes (all via external JS event-delegation, CSS classes, and CSSOM for dynamic values). Also added `Permissions-Policy`, `Cross-Origin-Opener-Policy`/`Embedder-Policy`/`Resource-Policy`, `Cache-Control: no-store` (non-static), an anti-CSRF token on the login form, `SameSite=Strict` session cookie (+ existing `Secure`/`HttpOnly`), and stripped the `Server` banner.
- New `scripts/zap-scan.sh` runs the ZAP baseline DAST scan against a live instance and fails on any Medium/High alert (`.zap/rules.tsv` documents justified exceptions).
- All Web UI config writes now go through a single **atomic, locked** config writer (`glogarch/core/config_writer.py`): temp-file + `os.replace()` and a process-wide lock, eliminating the previous non-atomic read-modify-write that could lose concurrent updates or truncate `config.yaml` on a crash.

### Tests

- +15 tests: `test_config_writer.py` (atomic write, key preservation, secret reconcile) and `test_settings_api.py` (setup gate, server CRUD, secret masking, and the OLD→NEW **upgrade** path). See `TESTING.md` for the feature↔test map.

### Fixed

- **Export progress bar could read 0% while records were clearly being exported.** API-mode progress is time-/chunk-based (reliable), but one stray message-based percentage remained in the skip path: on a *resume* of a mostly-already-archived range, `messages_done` counts only newly-exported messages while the denominator was the full-range pre-count — so the live bar collapsed to ~0% even though most chunks were done. All export progress views are now consistently chunk-based. (Display-only; no effect on the exported data.)
- **Login now works with any configured Graylog server.** Previously only the *default* server's account could sign in. Login now tries each configured server (default first) and the first that accepts the credentials wins — important for multi-cluster setups where user directories differ per server. Falls back to the local admin only when no server is reachable.
- **Dashboard/Settings server list stalled ~10-14s.** The Data Node detection (`GET /api/datanodes`) went through the retrying client, so a 404 on Graylog without data nodes tripped the retry decorator's 2+4+8s backoff (~14s). It is now a direct single-shot call (5s timeout, no retry) skipped entirely for unreachable servers, and `/api/servers` probes all servers concurrently — the endpoint now returns in ~30ms (measured 14.05s → 0.01s for the probe).
- Settings page: added an icon and explanatory text to "Default Export Mode", and a description to "Global OpenSearch".

## [1.7.17] - 2026-07-02

### Fixed — Schedules page took 20-40s to load with no loading indicator

- Opening the **Schedules** page (`/schedules`) blocked for 20-40 seconds before any content appeared, and showed a blank table (no "loading" state) while it waited.
- Root cause: the page awaited `GET /api/servers` **before** rendering the schedule table. `/api/servers` runs a live per-server connectivity check (`GET /api/system`) plus a Data Node probe (`GET /api/datanodes`), both routed through the retry decorator (3 attempts, 2s/4s/8s backoff) with a 10s connect timeout. On Graylog 6 `/api/datanodes` returns 404 and burns the full ~14s of retry backoff; an unreachable node adds the connect timeouts on top — 20-40s total. The schedule table itself is a fast DB-only read, but it never ran until that probe finished (`.finally()`).
- Fix (frontend): render the schedule table immediately with a loading spinner via `loadTable()`, and fetch `/api/servers` in parallel without blocking. The server name is only a display fallback (schedules store their own `c.server`) and fills in on the next poll once the probe resolves.
- Fix (backend): `/api/servers` now probes all servers concurrently (`asyncio.gather`) instead of serially, so N slow/unreachable servers no longer add up.

## [1.7.16] - 2026-06-17

### Added — Per-server OpenSearch cluster (archive multiple sources)

- jt-glogarch could already archive **multiple Graylog servers** (list them all under `servers:`, then create one export schedule per server — each export job targets one server, chosen in the Web UI export/schedule dialog or via `glogarch export --server <name>`). This was never documented, so users assumed only one source was possible. The README, CONFIG reference (EN + zh_TW), and `deploy/config.yaml.example` now show a multi-source config example.
- **OpenSearch Direct mode was limited to a single cluster.** The top-level `opensearch:` block is one cluster, and its `hosts` list is the failover *nodes* of that one cluster — there was no way to point different Graylog servers at different OpenSearch clusters. OpenSearch-mode export of a *second* site's cluster was impossible.
- Fix: `GraylogServerConfig` gains an optional `opensearch:` block. When set, OpenSearch-mode export for that server uses its own cluster; when omitted, it falls back to the global top-level `opensearch:` block. Resolution is centralised in the new `Settings.get_opensearch(server_name)` helper, used by every export path:
  - Scheduled export (`scheduler.py`), manual export + schedule run-now (`web/routes/api.py`), and CLI `glogarch export` (`cli/main.py`).
  - The OpenSearch settings/test endpoints (`/api/opensearch/status|indices|test`) and `glogarch test-opensearch` accept an optional `server` argument to operate on a specific server's resolved cluster.
- **Fully backward compatible.** Existing single-cluster configs are unchanged — a server with no `opensearch:` block transparently uses the global block. The `hosts` list still means "failover nodes of one cluster"; to archive *separate* clusters, give each its own `servers[]` entry with a per-server `opensearch:` block.
- Docs: new "Archiving Multiple Sources" section in both READMEs, expanded `servers` / `opensearch` sections in CONFIG.md + CONFIG-zh_TW.md (with a "one cluster vs multiple clusters" table), commented per-server example in `deploy/config.yaml.example`, and a richer `glogarch config` generated template.

## [1.7.15] - 2026-05-28

### Fixed — Sensitive-operation notification omits the source IP

- A sensitive-operation alert arrived as `[jt-glogarch] ⚠️ 偵測到 1 個敏感行為` with body `admin — auth.login [admin] → 200` and no IP information. For a login alert the whole point is to know *where* the login came from — without the IP the operator can't tell whether it's themselves on the office network or someone on the wild internet.
- Two bugs in `glogarch/audit/listener.py::_notify_sensitive`:
  1. The line format only printed `user — op [target] → status`, dropping `remote_addr` even though it's already on every audit entry.
  2. The dedup key was `(username, operation, target_name, status_code)`. The same user appearing from two different IPs in the same flush window got merged into a single line with `×2`, *hiding the security-relevant signal* that two distinct IPs were involved.
- Fix: include `remote_addr` in the dedup key, and render the user as `user@ip` (falls back to bare `user` when the IP is empty, which can happen for cookie-session entries that haven't been resolved yet). Same-user/same-IP repeats still collapse into `×N`; same-user/different-IP now correctly shows on separate lines.
- New notification body example: `admin@10.0.0.5 — auth.login [admin] → 200` (was: `admin — auth.login [admin] → 200`).
- Body-formatting logic extracted to `AuditSyslogListener._format_sensitive_body` (pure static helper). New `tests/test_sensitive_notify_body.py` covers the six cases that matter — IP shown, IP missing, two-IP no-merge, same-IP merge with count, no target, and >5 groups truncation.

## [1.7.14] - 2026-05-14

### Fixed — `deploy/install.sh` failed on a clean Ubuntu 24.04 install with `externally-managed-environment`

- On a fresh install on Ubuntu 24.04.4 LTS (Python 3.12), `sudo bash deploy/install.sh` aborted at "Installing jt-glogarch and dependencies..." with `error: externally-managed-environment` / "This environment is externally managed", suggesting `apt install python3-xyz`, a venv, or `pipx`. The installer never reached the systemd / directories / SSL-cert steps, so the system was left half-configured.
- Root cause: Ubuntu 24.04 (and Debian 12+) ship `/usr/lib/python3.12/EXTERNALLY-MANAGED` per PEP 668. With that marker present, `pip install <pkg>` against the system Python refuses by default and requires `--break-system-packages` to override. `deploy/install.sh`, `deploy/upgrade.sh`, and `deploy/uninstall.sh` were written before PEP 668 was widely enforced and never passed the flag. Ubuntu 22.04 (Python 3.10/3.11) does not ship the marker, so the same scripts worked there — the breakage only shows on 24.04.
- jt-glogarch is a dedicated single-purpose service install: it runs as its own system user, the systemd unit invokes `/usr/local/bin/glogarch`, and there is no expectation that the host runs other Python applications side-by-side. Writing into the system Python is the intended deployment model, so `--break-system-packages` is the correct flag here. (Migrating to a venv would change the systemd unit path, every reference in docs, the upgrade flow, and is not in scope.)
- Fix: detect the EXTERNALLY-MANAGED marker at the top of each deploy script and add `--break-system-packages` to every `pip install` / `pip uninstall` call when present. On older distros without the marker, behavior is unchanged. Detection is portable:
  ```bash
  EM_FILE=$(python3 -c 'import sysconfig; print(sysconfig.get_paths()["stdlib"] + "/EXTERNALLY-MANAGED")' 2>/dev/null || true)
  PIP_FLAGS=""
  if [ -n "$EM_FILE" ] && [ -f "$EM_FILE" ]; then
      PIP_FLAGS="--break-system-packages"
      echo "Detected PEP 668 (EXTERNALLY-MANAGED) — using --break-system-packages"
  fi
  ```
  Applied to `deploy/install.sh` (setuptools/wheel upgrade + both jt-glogarch installs), `deploy/upgrade.sh` (the `pip install --force-reinstall`), and `deploy/uninstall.sh` (the `pip uninstall`).
- Workaround for an install that cannot wait for v1.7.14 to land in its checkout: re-run pip manually with the flag explicitly, e.g. `sudo pip install --break-system-packages --no-build-isolation --no-cache-dir --force-reinstall --no-deps /opt/jt-glogarch` (then the second pip with deps), then re-run `sudo bash deploy/install.sh` — the user / dirs / SSL / systemd steps that the script aborted before are idempotent and complete cleanly on the second pass.

## [1.7.13] - 2026-05-12

### Fixed — Random "cannot start a transaction within a transaction" failure aborts one index in long OpenSearch exports

- An overnight scheduled OpenSearch export reported `匯出區段: 9 / 略過區段: 0 / 錯誤: 1` after 12h15m, with the error `Index graylog_1254 failed: cannot start a transaction within a transaction`. That string is a literal SQLite error message, not from OpenSearch, and it means the index was silently skipped — no archive file produced, no DB record for the time window — even though the export itself was reported as "completed (with errors)". The other nine chunks finished fine, so the symptom appears intermittent.
- Root cause: `glogarch/core/database.py` uses a single shared `sqlite3.Connection` and serialises writes with `self._lock`. Four code paths were writing through the connection directly with `db.conn.execute(UPDATE ...); db.conn.commit()` without holding `_lock`:
  1. `glogarch/audit/listener.py::_refresh_ip_user_cache` — runs every ~5 min from the asyncio event loop while exports run for hours, doing per-IP `UPDATE api_audit` + `commit` on the shared connection.
  2. `glogarch/web/routes/api.py` (4 sites) — `UPDATE schedules SET last_run_at` issued by the "run now" schedule endpoint and by the export run finally-block in a worker thread.
  3. `glogarch/web/app.py::_cleanup_stale_jobs` — startup-time cleanup (low risk, but inconsistent with the rest).
  During a 12h export, the worker thread calls `db.update_job()` every batch (≈20,000 times). The audit listener fires ~144 times in parallel. When the worker had just committed (the C-level `in_transaction` flag flipped to False, lock released) and the audit listener entered `execute(UPDATE)` in the same instant, both threads read `in_transaction=False` and both auto-issued `BEGIN`. Whichever lost the race got SQLite's `cannot start a transaction within a transaction` raised inside `record_archive` / `update_job`, which the exporter's per-index `try/except` caught at `glogarch/opensearch/exporter.py:269` — aborting the whole index for that run.
- Fix: every write now goes through a locked helper.
  - New `ArchiveDB.update_schedule_last_run(name, when=None)` — replaces the 4× unlocked `UPDATE schedules` sites in `web/routes/api.py`.
  - New `ArchiveDB.backfill_audit_usernames(ip_user_pairs, default_user)` — replaces the per-IP backfill loop and final commit in `audit/listener.py::_refresh_ip_user_cache`.
  - New `ArchiveDB.cleanup_stale_running_jobs()` — replaces the inline implementation in `web/app.py::_cleanup_stale_jobs`.
  - Added `tests/test_concurrent_db_writes.py` with four regression tests that hammer the new helpers from multiple threads alongside `update_job()` for 1–2s of dense contention each. The previous unlocked pattern fails these reliably; the locked pattern is clean.
- Operational note: the failed `graylog_1254` segment will be picked up automatically by the next scheduled OpenSearch export, because dedup (`find_archive` + `get_coverage_ratio`) returns "not archived" for that time window — no archive file or DB row was created during the failed attempt. The retry only succeeds if the index still exists in OpenSearch when the schedule fires (i.e. before Graylog rotation deletes it).

## [1.7.12] - 2026-05-04

### Fixed — Import-complete notification always reported `Duration: 0s`

- Telegram/Discord/Slack/Teams/Nextcloud Talk/Email "import complete" messages always showed `Duration: 0s` / `耗時: 0s`, regardless of the actual run length. A real-world batch test on 192.168.1.20 imported five archives of 502 / 26,221 / 31,769 / 131,944 / 373,258 records taking 12 / 14 / 18 / 32 / 102 seconds respectively — every notification still said `0s`.
- Root cause: `notify_import_complete(...)` accepts `duration_seconds: float = 0`, but neither call site in `glogarch/import_/importer.py` (Bulk-mode path and GELF-mode path) ever measured or passed it. The `Importer.run()` method had no start-time bookkeeping. The export side already does this correctly (`ExportResult.duration_seconds` is set right before `notify_export_complete(...)`); the import side never received the same treatment.
- Fix: record `_start_time = time.time()` at the top of `Importer.run()`, add `duration_seconds: float` to `ImportResult`, compute `result.duration_seconds = time.time() - _start_time` immediately before each `notify_import_complete(...)` call, and pass it through. Mirrors the existing exporter pattern. No template / message format change — the existing `{duration}` placeholder was already correct, just always receiving `0`.

### Fixed — `Notification send failed` warning logged on every successful send

- `journalctl -u jt-glogarch` was filling with `Notification send failed   error="_make_filtering_bound_logger.<locals>.make_method.<locals>.meth() got multiple values for argument 'event'"` after every notification. Confusing in monitoring, even though the messages themselves were arriving fine.
- Root cause: `glogarch/notify/sender.py::send_notification` logs `log.info("Notification sent", channel=..., event=event.value)`. structlog's bound logger reserves the first positional/`event` kwarg for the message, so passing both `"Notification sent"` and `event=` triggers the duplicate-kw error. The exception bubbled up to the importer, which logged it as `Notification send failed` despite the actual delivery having succeeded.
- Fix: rename the structured-log key from `event=` to `notify_event=`. Notifications were never broken — only the post-delivery info-log line — but the spurious warning is now gone.

## [1.7.11] - 2026-05-03

### Fixed — Operation Audit page stat cards looked "wrong" without explaining the time window

- The four stat cards on `/op-audit` (`Operations`, `Users`, `Login Fail`, `Sensitive`) are computed by `/api/audit/stats?hours=24`, i.e. last-24-hour counts. The list below them is paginated all-time history. When older sensitive entries appeared in the list (each showing a `!` marker) but the `Sensitive` card showed `0`, users reasonably assumed the page was buggy — the time-window difference was only documented in the cards' hover tooltips, which most users never see.
- Fix: added a small subtitle line "Statistics for the last 24 hours" / "最近 24 小時統計" directly above the card grid, plus tightened the sensitive card tooltip to also say "in the last 24 hours" so all four tooltips are consistent. No code/data change — purely a labelling clarification.

## [1.7.10] - 2026-05-03

### Fixed — Job History "Records" column was misleading for verify and cleanup

- The Job History column header read "Records" / "記錄數", but for verify the cell shows the count of *archive files* scanned and for cleanup the count of *files deleted*. A reader could easily mistake "verify completed: 3,454" as "only 3,454 messages verified" when in fact 3,454 archive files containing millions of messages had been verified.
- Fix: column header renamed to neutral "Processed" / "處理量", and each cell now appends an explicit unit per `job_type` — `records / 筆` for export and import, `archives / 份` for verify, `files / 個檔` for cleanup. Three call sites of `formatRecords()` updated to pass `j.job_type`.
- Also factored out a separate `unit_records` i18n key for the four other places (archive timeline tooltip, export-complete inline status, op-audit total count) that had been reusing `th_messages` purely to render the word "records" — those now no longer change meaning when the table header gets renamed in the future.

## [1.7.9] - 2026-05-02

### Fixed — Schedules with day-of-week fired one day off (critical correctness)

- Auto-verify, configured to run "every first Saturday of the month at 03:00" via the UI preset (cron `0 3 1-7 * 6`), did NOT fire on Saturday 2026-05-02. Instead the next-fire was 2026-05-03 Sunday.
- Root cause: APScheduler's `CronTrigger.from_crontab` numbers the day-of-week field as `0=Mon, 6=Sun`, while POSIX cron — which everything in this project's UI presets, README, and documentation assume — uses `0=Sun, 6=Sat`. The off-by-one meant `* * * * 6` executed on Sunday rather than Saturday, and `* * * * 0` executed on Monday rather than Sunday. The two affected built-in UI presets:
  - `0 0 * * 0` labelled "Weekly (Sunday 00:00)" actually fired Mondays.
  - `0 3 1-7 * 6` labelled "Monthly (1st Saturday 03:00)" actually fired the first Sunday.
- Fix: added `posix_cron_to_apscheduler()` in `glogarch/scheduler/scheduler.py` that translates the dow field before handing it to APScheduler. Single numbers, ranges, lists, wildcards, step expressions, and named days are all handled; ranges that wrap after conversion (e.g. POSIX Fri-Mon `5-1` → APS `4-6,0`) are split at the week edge. Both `apply_schedule()` (runtime registration) and `_schedule_to_dict()` (UI's "next run" column computed from cron) route through the same helper, so what the user sees and what fires now agree. Existing schedules in the DB are stored as POSIX and interpreted correctly on next service start. 17 new unit tests in `tests/test_posix_cron.py`.
- **Impact on existing schedules**: any schedule that had a numeric dow field will now fire on the day a POSIX user would expect. Schedules without dow numbers (`0 3 * * *`, `0 0 * * *`, etc.) are unaffected. Sites that were unknowingly relying on the off-by-one should not see any harm — the actual fire day shifts to match what the cron string literally says.

## [1.7.8] - 2026-04-30

### Fixed — Schedule page mirrored running progress to every export schedule

- When one export schedule was running, every other export-type row on the schedules page showed the same progress bar / percentage / message count. For example: an `api-export` schedule (mode=API, manually triggered) and an `auto-export` schedule (mode=OpenSearch, cron-fired) — running either one decorated both rows with identical progress.
- Root cause: `loadSchedules()` in `web/static/js/app.js` did `(jobsData.items || []).find(j => j.status === 'running' && j.job_type === 'export' ...)` to locate "the" running export job, then attached its progress bar to **every** row whose `job_type === 'export'`. There was no way to tell which schedule had triggered the job because the `source` column was only `"manual:api"` / `"scheduled:opensearch"` etc. — no schedule name.
- Fix: extended the `source` field format to a third segment carrying the schedule name. New format: `"{manual|scheduled}:{api|opensearch}:{schedule_name}"`.
  - `scheduler.py::_run_export_once` and `web/routes/api.py::run_schedule_now` now write the third segment.
  - `/api/export` (manual export from the /export page, not bound to any schedule) keeps the two-segment form so it does NOT decorate any schedule row.
- Frontend: `loadSchedules()` now builds `runningBySchedule[name]` from the third segment and only attaches progress to the row whose `name` matches. The two existing `srcType`/`srcMode` consumers (jobs page badges, dashboard recent-jobs badges) ignore unknown extra segments, so they keep working unchanged.
- "Run Now" button visibility is unchanged in spirit: still hidden on every row while any export is running (server-level export lock would reject a concurrent run anyway).

### Fixed — Manual "Run Now" of verify / cleanup did not appear in Job History

- Triggering an `auto-verify` or `auto-cleanup` run via the "立即執行" button only wrote an `audit_log` entry and updated `schedules.last_run_at` — it never touched the `jobs` table. As a result the run was invisible from Job History, Dashboard recent jobs, and the `/api/jobs` API.
- Fix: `web/routes/api.py::run_schedule_now` now creates a `RUNNING` `JobRecord` before invoking `Cleaner`/`Verifier`, transitions it to `COMPLETED` (with a summary in the notes column) or `FAILED` (with a sanitized error) when the call returns. Source format follows the v1.7.8 convention: `manual:cleanup:<name>` / `manual:verify:<name>`. Scheduled cron firings of verify/cleanup also got their source upgraded to `scheduled:verify:<name>` / `scheduled:cleanup:<name>` for consistency with export.

## [1.7.7] - 2026-04-30

### Fixed — Language switch did not fully refresh dynamic content

- The `langchange` listener in `web/static/js/app.js` only re-rendered the `/logs` and `/op-audit` pages. Every other page (`/`, `/archives`, `/jobs`, `/schedules`, `/notify-settings`) had JS-rendered innerHTML (status badges, table cells, modal labels, channel results) that stayed in the previous language until the user manually refreshed the browser.
- Fix: extended the listener to re-fire each page's loader on language change, preserving pagination state (e.g. `archivePage`, `_auditPage`).
- Also i18n'd four hardcoded English fragments: OpenSearch test result (`Connected!` / `Failed:` / `Error:` / `Unknown error` / `Status:` / `Nodes:`), notify channel test outcome (`OK` / `Failed`), GELF Port label, schedule type select options (`Export` / `Cleanup` / `Verify`), and the OK button on info-only confirm dialogs. New i18n keys: `btn_ok`, `test_connected`, `test_failed`, `test_error`, `unknown_error`, `result_ok`, `result_failed`, `os_status`, `os_nodes`, `import_gelf_port`, `sched_type_export/cleanup/verify`.

## [1.7.6] - 2026-04-29

### Fixed — Scheduled verify and cleanup did not appear in Job History

- `_run_verify` and `_run_cleanup` in `glogarch/scheduler/scheduler.py` never wrote a row to the `jobs` table. Only export was tracked, so auto-verify and auto-cleanup updated the schedule's `last_run_at` but left nothing in `/jobs` (作業歷程).
- `_run_export`'s rare failure-path also tried to call `db.create_job(job_id, "export", source="scheduled")` — that signature has not existed since `create_job()` was changed to accept a `JobRecord`. The call was wrapped in `try/except`, so it silently swallowed every error and never recorded the failed export.
- Fix: added `_create_run_job()` / `_finish_run_job()` helpers on `ArchiveScheduler` and routed all three scheduled handlers through them. Each scheduled run now creates a `RUNNING` job at start, then transitions to `COMPLETED` (with summary in the notes column) or `FAILED` (with sanitized error) at the end. Verify with corrupted/missing files is recorded as `FAILED` so it stands out in the UI.

## [1.7.5] - 2026-04-29

### Fixed — Email notification: non-secret fields rendered as masked password inputs

- On the Notification Settings page, **SMTP host**, **SMTP user**, and **From address** were rendered with `_secret()` (`<input type="password">`), so the values were dotted-out and got an unhelpful eye-toggle button. Only the SMTP password should be masked.
- Fix: `web/static/js/app.js` — switched the three fields to plain `<input type="text">` (still XSS-safe via `esc()`); SMTP password remains masked.

## [1.7.4] - 2026-04-27

### Fixed — Schedule changes via Web UI required service restart (critical)

- **Newly-created `auto-verify` (or any custom schedule) never fired**, and edits to existing schedules' cron expressions were ignored, until the service was restarted. `POST /api/schedules`, `POST /api/schedules/{name}/toggle`, and `DELETE /api/schedules/{name}` only wrote to the SQLite `schedules` table — they never told the running APScheduler about the change.
- The "Next run" column in the Web UI is computed live from the cron expression every time the page loads (`api.py::_schedule_to_dict`), so the UI looked correct even though APScheduler had no job registered. This masked the bug.
- `ArchiveScheduler.setup()` only ran once at startup (called from `start()` in the FastAPI lifespan), so the only way to register a new DB schedule with APScheduler was to restart `jt-glogarch.service`.
- Fix: added `ArchiveScheduler.apply_schedule(sched)` and `remove_schedule(name)`. The three schedule API endpoints now call them after the DB write, so changes take effect immediately. `setup()` was also simplified to delegate to `apply_schedule()` for every DB record (DRY) and to bootstrap missing `auto-export` / `auto-cleanup` records from `config.yaml` only on first run.

### Fixed — Custom-named schedules updated wrong `last_run_at` row

- `_run_export`, `_run_cleanup`, `_run_verify` had the schedule name hardcoded (`"auto-export"` / `"auto-cleanup"` / `"auto-verify"`), so a user-named schedule (e.g. `daily-stream-A`) would either skip the timestamp write or stomp the wrong row. `_run_export_once` also loaded its config from the hardcoded `"auto-export"` row, so a custom export schedule silently inherited `auto-export`'s mode/days/streams instead of its own.
- Fix: each handler now takes a `schedule_name` argument; `apply_schedule()` passes the schedule's actual name via APScheduler `args=[sched.name]` so the right row is read for config and updated for `last_run_at`.

## [1.7.3] - 2026-04-19

### Fixed — Export lock leak on early failure (critical)

- **Scheduled exports could get permanently stuck** after a transient failure. If `create_job()` or any operation between `_export_lock[key] = True` and the `try:` block raised an exception (e.g. "database is locked" from SQLite contention), the lock was set but never released. All subsequent retry attempts — and the next day's scheduled run — failed with "Export already running".
- Observed pattern in logs: attempt 1 fails with "database is locked", attempts 2-3 and subsequent scheduled runs fail with "Export already running for 'X'".
- Affected both `glogarch.export.exporter` (API mode) and `glogarch.opensearch.exporter` (OpenSearch mode).
- Fix: moved job creation inside the `try:` block so the existing `finally: _export_lock.pop(...)` always runs, regardless of where the exception originates.

### Improved — Audit server_name fallback to syslog hostname

- When nginx `server {}` block has no `server_name` directive, `$server_name` is empty and all audit records show blank server. jt-glogarch now falls back to the hostname parsed from the syslog envelope (e.g. `log3` from `<190>Apr 19 00:07:15 log3 graylog_audit: {...}`).
- No action required if nginx already has `server_name`; fallback only applies when the JSON field is empty.

## [1.7.2] - 2026-04-17

### Improved — JVM memory guard: pause & resume instead of stop

- API export now **pauses** when Graylog JVM heap exceeds the threshold (default 85%), checks every 30 seconds, and **resumes automatically** when GC recovers. Only stops after 5 minutes of sustained high heap. Previously, export stopped immediately on first threshold breach.
- Progress display shows "JVM heap 87%, paused (waiting for GC)..." during wait.

### Improved — Heartbeat: active probe instead of passive timeout

- Heartbeat no longer alerts simply because no syslog was received for 10 minutes (false positive when nobody is using Graylog). Now sends an active probe through nginx (HTTPS :443) every 5 minutes. Only alerts when the HTTP probe succeeds but no corresponding syslog arrives — indicating nginx forwarding was disabled.
- nginx URL auto-derived from `servers[].url` (same host, HTTPS port 443).

### Improved — Export job UX: accurate totals and skip info

- OpenSearch export now uses `_count` API for accurate document counts instead of `_cat/indices` (which includes deleted/merged docs and overstates the total).
- Completed export jobs show skip info in the notes column: "Skipped 75 indices (already archived)" or "Skipped 4200/4320 chunks (already archived)".
- Interrupted jobs show context: "Interrupted by service restart (502,202 / 1,397,360 processed, partial files cleaned up)".
- Progress detail visible in schedule page (separate line) and sidebar widget.

### Fixed — Schedule "Run Now" export not updating last_run_at

### Fixed — Upgrade script: git safe.directory

- `upgrade.sh` now runs `git config --global --add safe.directory` before `git pull` to prevent "dubious ownership" error when `/opt/jt-glogarch` is owned by `jt-glogarch` user.

## [1.7.1] - 2026-04-16

### Improved — Export progress UX

- **Scanning/dedup phase shows detail text** — OpenSearch export now shows "Scanning 45/88 indices...", "skipped 75/88 indices (archived)", and "querying graylog_515 (4,651,029 docs)..." instead of a blank 0% progress bar. API export shows "skipped 43/4320 (archived)" during dedup skip phase.
- **Polling fallback shows detail** — when SSE is unavailable, the polling-based progress display shows `current_detail` instead of "0/?" during phases with no records yet.

### Improved — Sensitive operation notification dedup

- **Duplicate entries merged** — identical operations in the same batch (same user, operation, target, status) are now merged with a "×N" suffix instead of sending N separate notification lines. Example: 12 identical logout-401 entries become one line with "×12".

### Fixed — Schedule "Run Now" for export not updating last_run_at

- "Run Now" on export schedules now updates the "Last Run" timestamp on completion. Previously only cleanup and verify schedules updated this field.

### Fixed — Scheduled export retry on transient errors

- Scheduled export now retries up to 3 times (30s delay) on transient errors like "database is locked". On final failure, a failed job record is created so it appears in Job History (previously silent failure — only visible in system logs).

### Fixed — Audit cleanup skipped when no archives exist

- `Cleaner.cleanup()` had an early return that prevented audit record cleanup when no archive files matched retention. Refactored so audit cleanup always runs.

### Fixed — Audit retention independent from archive retention

- `op_audit.retention_days` (default 180) now controls audit record cleanup separately from archive retention (default 1095). `upgrade.sh` auto-adds the field for existing installs.

### Fixed — alert.enable / alert.disable classification

- Event definition schedule/unschedule now classified as `alert.enable` / `alert.disable` instead of generic `alert.modify`, so users can distinguish enable vs disable in audit records and notifications.

## [1.7.0] - 2026-04-15

### Added — Operation Audit (Graylog compliance auditing)

Track who did what on Graylog — for compliance auditing. Records full
request body (see exactly what was changed), stored independently
from Graylog (admin cannot delete audit records).

**Architecture:**
- nginx on each Graylog server sends access logs via UDP syslog
- jt-glogarch receives on port 8991, parses, classifies, stores in SQLite
- IP allowlist auto-built from Graylog Cluster API (zero config)
- Whitelist-based filtering: only records meaningful operations (60+ operation types)
- Background polling, static assets, metrics automatically filtered out

**Username resolution:**
- Basic Auth → extract username from Authorization header
- Token auth → resolved via per-user Graylog token API
- Session auth → session ID resolved via Graylog Sessions API
- Cookie session (`$cookie_authentication`) → session ID from nginx log, resolved via API
- Login POST body → extract username → cache by client IP
- Single-user environments → auto-attributed
- Periodic backfill of records without username

**Resource name resolution:**
- Input/Stream/Index Set/Dashboard/Pipeline/Lookup Table IDs → human-readable names
- Cached from Graylog API, refreshed every 6 minutes

**Heartbeat monitoring:**
- Detects silent audit failure (Graylog up but no syslog received)
- Alerts via notification after 10 minutes of silence

**Web UI — "Operation Audit" page:**
- Dashboard-style stat cards with sparkline trends (24h)
- Filterable table (time range, user, method, status, sensitive only)
- Detail modal with JSON syntax-highlighted request body + copy button
- nginx setup instructions with syntax-highlighted config snippet
- Enabled by default; upgrade.sh auto-adds config for existing installs

**Notifications:**
- `on_sensitive_operation` — alert when sensitive operations detected
- `on_audit_alert` — alert when audit pipeline fails (no syslog received)
- Both independently configurable in notification settings

**Security:**
- Session cookie `https_only=True`
- Security headers: X-Frame-Options, X-Content-Type-Options, HSTS, Referrer-Policy
- Notification config secrets masked in API responses
- Login error parameter whitelist validation
- UDP listener DoS protection (batch queue limit, packet size limit)
- SSH command injection prevention (`shlex.quote`)

**Config:**
```yaml
op_audit:
  enabled: true          # enabled by default
  listen_port: 8991
  max_body_size: 65536
  alert_sensitive: true
  retention_days: 180
```

**Documentation:**
- `AUDIT-OPERATIONS.md` / `AUDIT-OPERATIONS-zh_TW.md` — full list of 60+ tracked operations
- `CONFIG.md` updated with `op_audit` section
- `README.md` — nginx setup guide with port 9000 firewall instructions

**Tests:** 17 new tests (parser, username decoding, session auth, sensitive classification, DB operations, notify events).

### Fixed — Operation Audit refinements

- **Removed redundant `search.execute` records** — Graylog search creates two API calls: create/update (contains query) + execute (only `global_override`). Only `search.create`/`search.update` is now recorded. The subsequent `/execute` call is filtered out to avoid duplicate entries.
- **Token auth username resolution** — `GET /api/users` doesn't return actual token values. Added fallback to query per-user `GET /api/users/{username}/tokens` endpoint which returns the real token values. Also added async resolution (`_resolve_token_via_api`) for cache misses.
- **Cookie-based session resolution** — browser sessions use cookies, not Authorization header. Added `$cookie_authentication` to the nginx log format to capture the Graylog session cookie. The listener extracts the session ID from the cookie and resolves it via the Graylog Sessions API. Falls back to IP cache when cookie is not available.
- **External users excluded from detection** — `_get_human_users()` incorrectly filtered LDAP/SSO users (`external=true`), causing single-user default attribution to the wrong account. External users are now included.
- **Search target column showed raw URI** — `search.execute` target_name was empty, causing the UI to fall back to showing the full API URI path. Fixed by removing the redundant execute pattern (query is already captured in `search.create`/`search.update`).
- **Audit table missing server column** — added "Server" column before "User" in the Operation Audit table.
- **Auth service operations not tracked** — added `_KEEP_PATTERNS` for `/api/system/authentication/services/backends` (create/modify/delete/activate/deactivate). Also marked as sensitive operations.
- **Content pack name not resolved** — added content pack caching in `_refresh_resource_cache` from Graylog API. Added UUID-with-dashes URI matching in `_resolve_target_name`.
- **Dashboard name not resolved via /api/dashboards** — unified `_resolve_target_name` to match both `/api/views/` and `/api/dashboards/` paths using the same view cache.
- **Lookup adapter/cache names not resolved** — `_refresh_resource_cache` only cached lookup tables. Added caching for data adapters (`/api/system/lookup/adapters`) and caches (`/api/system/lookup/caches`).
- **Audit retention independent from archive retention** — `op_audit.retention_days` (default 180) now controls audit record cleanup separately from archive retention (default 1095 days). Previously, audit cleanup used the archive retention setting and early-returned when no archives existed.
- **Audit cleanup skipped when no archives to clean** — `Cleaner.cleanup()` had an early return that prevented audit record cleanup when no archive files matched the retention criteria. Refactored so audit cleanup always runs.
- **upgrade.sh auto-adds `retention_days`** — existing installs with `op_audit` config but missing `retention_days` get it added automatically during upgrade.

### Fixed — zh_TW terminology

- 損壞 → 損毀 (Taiwan usage)
- 過濾 → 篩選/篩除
- 對象 → 項目
- README cleanup retention example: 60 天 → 1095 天

## [1.6.2] - 2026-04-15

### Added — Multi-server schedule support

Export schedules can now target a specific Graylog server. Schedule
form has a new "Graylog Server" dropdown. Schedule table shows the
server name badge in the "Server / Mode" column.

### Added — Terminal-style system log viewer

System Logs "Real-time Log" section now has a dark terminal background
with color-coded lines by log level (ERROR=red, WARN=orange,
info=green, INFO=white, DEBUG=gray, systemd=blue).

### Fixed — System log showed "no data" on some hosts

`jt-glogarch` user lacked `systemd-journal` group membership, so
`journalctl` returned empty. Fixed in `install.sh` and `upgrade.sh`.

### Fixed — OpenSearch mode hint missing Data Node warning

The export mode hint text now always mentions that Data Node
environments do not support OpenSearch direct access.

### Fixed — Modal closes on drag outside

All modals now only close via Save/Cancel buttons, not backdrop click
or mousedown-drag-outside.

### Fixed — Missing pause/close icons

Added `pause` and `close` SVG icons to the ICONS map. Schedule table
enable/disable buttons now show play/pause icons. Cancel buttons show
close icon.

### Fixed — Cleanup/verify run-now didn't update last_run_at

Manually triggered cleanup and verify schedules now update the
`last_run_at` field in the database.

### Fixed — TEST-RESULTS.md had ANSI color codes

`run-tests.sh` now strips all ANSI escape sequences with
`NO_COLOR=1 TERM=dumb` + sed filter.

## [1.6.1] - 2026-04-14

### Added — Multi-server schedule support

Export schedules can now target a specific Graylog server instead of
always using the default. The schedule form has a new "Graylog Server"
dropdown that lists all configured servers. The schedule table shows
the server name as a badge next to the export mode.

This enables archiving multiple Graylog clusters from a single
jt-glogarch instance — create one schedule per server.

### Fixed — Modal closes on drag outside

All modals (import, schedule edit, confirm) no longer close when the
user mousedowns inside the modal and drags outside. Modals can only be
closed via Save/Cancel buttons.

### Fixed — Missing icons on enable/disable buttons

Schedule table enable/disable buttons now show play/pause icons.

## [1.6.0] - 2026-04-14

### Fixed — Correctness and security fixes

- **Security: XSS in OpenSearch test** — `testOpenSearch()` inserted OS
  cluster_name/version/status into innerHTML without `esc()`. Fixed.
- **Bug: Email channel missing from notify status** — `GET /api/notify/status`
  did not include the email channel. Dashboard showed "no channels"
  when only email was enabled.
- **Consistency: `batch_docs` default mismatch** — CLI help said 5000
  but code used 10000. Fixed help text + JS fallback + CLAUDE.md.
- **i18n: Hardcoded Chinese in statusBadge** — `corrupted` and `missing`
  labels were hardcoded in Chinese. Now uses `t('status_corrupted')` /
  `t('status_missing')`.
- **Memory: `_cancel_flags` never pruned** — Added cleanup alongside
  `_job_progress` pruning (keep last 50) in both export and import paths.

### Added — 11 regression tests (`test_recent_fixes.py`)

Covers: notification timezone, Data Node detection, retention default,
batch_docs consistency, Discord args, schedule display, i18n keys.

## [1.5.9] - 2026-04-14

### Fixed — Schedule table showed "days" for OpenSearch mode without index count

When an OpenSearch-mode export schedule had no `keep_indices` set (e.g.
auto-export), the settings column showed "180 天" which was misleading.
Now shows "180 天 (all indices)" to clarify that it exports all indices
within the time range, not a specific count.

## [1.5.8] - 2026-04-14

### Changed — Default retention from 180 days to 3 years (1095 days)

180 days was too short for most compliance scenarios. Changed default
`retention_days` from 180 to 1095 (3 years) in config, CLI example,
JS fallbacks, CONFIG docs, and config.yaml.example.

## [1.5.7] - 2026-04-14

### Fixed — Notification timestamp showed UTC instead of local timezone

Notifications (Telegram, Discord, etc.) displayed timestamps in UTC
(`2026-04-13 19:23:35 UTC`). Changed to use the system's local timezone
(`2026-04-14 03:23:35 CST`). Applies to both scheduled job notifications
and test notifications.

### Changed — Data Node warning text toned down

Import/export dialog Data Node warning changed from "do not use Data
Node" to a neutral factual statement: "Data Node does not support
OpenSearch direct access. Use API/GELF mode instead."

## [1.5.6] - 2026-04-14

### Added — Graylog 7 Data Node compatibility documentation

Tested jt-glogarch against Graylog 7.0.6 with Data Node 7.0.6
(managed OpenSearch 2.19.3). Key findings:

- **OpenSearch Direct export: NOT supported** in Data Node environments.
  Data Node uses Graylog-managed TLS certificate authentication — no
  credentials are exposed, external tools cannot access OS port 9200.
- **OpenSearch Bulk import: NOT supported** for the same reason.
- **Graylog API export: works normally** (uses Graylog REST API).
- **GELF import: works normally** (sends to Graylog GELF input).
- Graylog API proxy (`/api/system/indexer/*`) only supports limited
  read-only endpoints (health, indices info) — no `_search` or `_bulk`
  passthrough.
- Both READMEs updated with Data Node compatibility row in the export
  mode comparison table + user-facing warning note.
- `GET /api/servers` now includes `has_datanode` flag for UI to detect
  and warn users.

## [1.5.5] - 2026-04-13

### Fixed — Test notification broken for Discord/Slack/Teams/Email

The `/notify/test` endpoint called `_send_discord(client, cfg, full_msg)`
with 3 arguments, but the function signature requires 5:
`(client, cfg, title, message, ts)`. Same mismatch for Slack, Teams,
and Email. The call crashed silently, and the frontend showed
"No channels enabled" instead of the actual error.

- Fixed all 4 function calls to pass correct arguments
- Added `test_notify_test_endpoint.py` (7 tests) verifying every
  send function's parameter count and every call site's argument list

## [1.5.4] - 2026-04-13

### Fixed — Graylog API 401 causes infinite "Loading..." in dropdowns

`/api/index-sets` and `/api/streams` did not catch `HTTPStatusError`.
When Graylog returned 401 (bad token), the frontend dropdown stayed on
"Loading..." forever instead of showing an error.

- Backend now catches 401 → returns `{"error": "...authentication failed...", "items": []}` with HTTP 401
- Backend catches connection errors → returns `{"error": "Cannot reach Graylog: ...", "items": []}` with HTTP 502
- Frontend reads `data.error` and displays the message in the dropdown instead of spinning

### Added — One-command upgrade script (`deploy/upgrade.sh`)

```bash
cd /opt/jt-glogarch && sudo bash deploy/upgrade.sh
```

Automates: DB backup → git pull → pip install → restart → verify health.
Displays before/after version. Exits non-zero if health check fails.
README upgrade sections updated to reference the script.

### Fixed — install.sh systemd default was No

`[y/N]` → `[Y/n]`. Pressing Enter now installs the systemd service
(was skipping it, breaking the "5-minute install" promise).

### Fixed — `git clone /opt/` needs sudo

README install instructions now include `sudo git clone`.

### Fixed — Author email and URL

- Email: `jason@jasontools.com` → `jason@jason.tools`
- Jason Tools URL: `https://jasontools.com` → `https://github.com/jasoncheng7115`

### Added — Tests for API error handling + upgrade process

- `test_api_error_handling.py` (4 tests): 401/502/unreachable for index-sets and streams
- `test_upgrade_script.py` (7 tests): script exists, 5 steps, root check, systemd default, README refs

## [1.5.3] - 2026-04-13

### Fixed — Install from git fails: pyproject.toml not found

`git clone` + `pip install /opt/jt-glogarch` failed because the GitHub
repo had `pyproject.toml` and `glogarch/` inside a `src/` subdirectory.
`pip` requires them at the repository root.

- Moved `github/src/glogarch/` → `github/glogarch/`
- Moved `github/src/pyproject.toml` → `github/pyproject.toml`
- Removed `github/src/` directory entirely
- Updated `check-version.sh` and `CLAUDE.md` references
- Added `test_repo_structure.py` (7 tests) to prevent regression

### Added — Upgrade instructions in README

Both READMEs now include a step-by-step upgrade procedure:
`db-backup` → `git pull` → `pip install --force-reinstall` →
`systemctl restart` → verify `/api/health`.

### Added — Upgrade simulation tests (`test_upgrade.py`)

4 tests verifying: old DB auto-migration, old config backward
compatibility, existing archives survive upgrade, DB backup validity.

## [1.5.2] - 2026-04-12

### Added — Emergency local admin login

When Graylog is offline, the Web UI was completely inaccessible because
authentication is delegated to the Graylog REST API. This is a critical
gap for disaster recovery scenarios.

- **`web.localadmin_password_hash`** config option — stores a SHA256
  hash of the emergency password. When Graylog API is unreachable AND
  this hash is configured, the login page accepts the local password
  as fallback. Username must be `localadmin`.
- **Login page feedback** — three distinct error states:
  - Graylog rejects credentials → "Login failed"
  - Graylog offline + hash configured → orange warning with
    instructions to use `localadmin` account
  - Graylog offline + no hash → red error with config hint
- **`glogarch hash-password`** CLI command — interactive prompt to
  generate the SHA256 hash for `config.yaml`.
- **Backward compatible** — the field defaults to empty string
  (disabled). Existing installations without it configured behave
  exactly as before.
- Login logic: Graylog API is always tried first. Local fallback only
  activates when Graylog is unreachable (connection error/timeout),
  NOT when Graylog rejects the credentials (wrong password).

## [1.5.1] - 2026-04-12

### Fixed — Archive directory ownership auto-repair

Running `glogarch export` as root (without `sudo -u jt-glogarch`)
created archive subdirectories owned by root. Subsequent scheduled
exports by the `jt-glogarch` service user then failed with
`PermissionError: Cannot create archive file`.

- **`ArchiveStorage._fix_dir_ownership()`** — when `mkdir` fails with
  PermissionError and the process is running as root, automatically
  chown non-`jt-glogarch`-owned directories under `base_path` to
  `jt-glogarch`. Scoped to archive directories only — never touches
  system directories above `base_path`.
- **CLI root warning** — running any `glogarch` command as root now
  prints a warning recommending `sudo -u jt-glogarch`.

## [1.5.0] - 2026-04-11

### Fixed — OpenSearch `_id` fielddata circuit breaker (critical)

Scheduled OpenSearch exports were failing on large indices (650K+ docs)
with `circuit_breaking_exception: [fielddata] Data too large, data for
[_id] would be [1.6gb], which is larger than the limit of [1.5gb]`.
Three indices (graylog_489, 490, 492) failed consistently every night.

Root cause: `search_after` pagination used `{"_id": "asc"}` as
tiebreaker sort. Sorting by `_id` forces OpenSearch to load the entire
field into heap-resident fielddata — 680K doc IDs consumed 1.6 GB,
exceeding the default circuit breaker limit.

Fix: replaced `_id` tiebreaker with `_doc` (index insertion order).
Zero-cost, no fielddata needed. Verified: graylog_495 (680K docs)
now exports in 3m53s with zero errors.

### Fixed — OpenSearch transient error retry

`OpenSearchClient._request()` previously only retried on connection
errors (ConnectError / ConnectTimeout). HTTP 500, 502, 503, and 429
responses raised immediately without retry or host failover.

Now: transient HTTP errors trigger exponential backoff retry (up to
3 attempts with 1s/2s/4s waits) before falling back to the next host.
Non-transient errors (4xx) still raise immediately.

### Changed — Notification format overhaul

- Removed emoji from body lines — one status emoji on the title line
  only (✅ success, ⚠️ partial errors, ❌ failure)
- Each stat on its own line with clean `label: value` format
- Long URLs in error messages auto-shortened to `<url>` to prevent
  line-breaking in chat clients
- Import notifications now include duration
- Title examples: `✅ 匯出成功`, `⚠️ 匯出完成（有錯誤）`, `❌ 驗證失敗`

### Fixed — Preflight `collect_field_schema` failed on compressed schemas

`json.loads()` was called directly on the raw `field_schema` column, but
`ArchiveDB.record_archive()` compresses large schemas as `zlib:…`. This
caused preflight to silently fall back to `{}` for large archives, making
mixed-type field conflict detection ineffective. Now uses
`ArchiveDB.decompress_schema()` and logs a warning on parse failure
instead of silently swallowing. Backfill path also uses
`_maybe_compress_schema()` for consistency.

### Fixed — `_dt_to_str()` / `_str_to_dt()` timezone handling

`replace(tzinfo=None)` stripped timezone info without first converting to
UTC. A `+08:00` datetime would be stored as if it were UTC, shifting the
absolute time by 8 hours. Now calls `astimezone(timezone.utc)` before
stripping. All internal code uses `datetime.utcnow()` (naive UTC) so
existing DB data is unaffected.

### Fixed — Cross-conflict detection missed auto-created numeric mappings

`get_current_custom_mapping()` only read Graylog's custom field mappings
API. Numeric mappings auto-created by OpenSearch on first document were
invisible, so preflight could miss cross-conflicts (target=long,
archive=string). Now queries the actual OpenSearch mapping of the active
write index via `GET /<deflector>/_mapping` as primary source, with
custom mappings as fallback.

### Added — 55 unit tests (pytest)

First public test suite. Covers: secret sanitization (10), DB datetime
round-trip (5), field_schema compression (6), DB rebuild/backup (5),
cleanup race guard (3), bulk import mechanics (7), concurrent import
lock (5), notification format (7), OpenSearch `_doc` sort (1),
`/api/health` structure (2), preflight conflict computation (4).

### Fixed — Document / implementation consistency

- **FastAPI `version` was hardcoded `"1.3.1"`** in `web/app.py` instead of
  reading `glogarch.__version__`. Now uses the single source of truth.
- **Export metadata `glogarch_version` was hardcoded `"1.3.1"`** in both
  `export/exporter.py` and `opensearch/exporter.py`. Fixed to read
  `__version__` so archive files always carry the correct version.
- **Config search path `/etc/glogarch/`** did not match the install script's
  `CONFIG_DIR="/etc/jt-glogarch"`. Renamed to `/etc/jt-glogarch/` (and
  home dir fallback to `~/.jt-glogarch/`).

## [1.4.4] - 2026-04-10

### Changed — Job History "Error" column → "Note"

- Column header renamed from "Error" / "錯誤" to "Note" / "備註" in
  both en and zh-TW i18n, since the column now carries informational
  notices (e.g. "where to find imported data") alongside actual errors.
- Color logic: red (`--danger`) only for failed jobs or messages
  containing "Compliance violation" / "Interrupted". All other notes
  display in muted grey (`--text-muted`). Applied in both the Jobs
  page and the Dashboard recent-jobs table.

### Fixed — Architecture diagram alignment

ASCII art diagram in both `README.md` and `README-zh_TW.md` had
inconsistent right-border alignment (the outer `|` column drifted
between rows). Redrawn at a fixed 70-char width with Python-verified
alignment.

## [1.4.3] - 2026-04-10

### Fixed — Live progress controls leaked into bulk mode

The import-modal "live controls" bar (Pause + Speed slider) was being
shown for both GELF and bulk imports, even though bulk mode honors
neither: a 50-archive bulk import in preflight phase showed the slider
at "100ms".

- Wrapped Pause + Speed slider in `#import-gelf-controls` and hid them
  in bulk mode (`doImportSingle` → `gelfControls.style.display='none'
  when mode==='bulk'`)
- Added a real `#import-cancel-btn` (always visible) so bulk imports
  can be cancelled mid-flight from the modal

### Fixed — `/jobs/{id}/cancel` did not stop bulk imports

The cancel endpoint set `_cancel_flags[job_id]` but the bulk loop's
cancel checkpoint reads `ImportFlowControl.cancelled` (set via
`get_import_control(job_id).cancel()`). Two unrelated cancel
mechanisms — pressing Cancel did nothing for bulk. Now the endpoint
also calls `get_import_control(job_id).cancel()` so cancel actually
stops the bulk loop between batches.

### Added — i18n for cancel-import confirmation

`confirm_cancel_import` strings in en + zh-TW (used by the new
`cancelActiveImport()` modal flow).

## [1.4.2] - 2026-04-10

Two latent architectural bugs in bulk import mode of the v1.4.0
hardening release on a Graylog 7 target, plus several UX issues. All
fixed in this release.

### Fixed — Bulk mode imports were invisible to Graylog Search

Symptom: bulk import reported "completed, 159,286 messages" and the
data was confirmed in OpenSearch (`jt_restored_2026_04_09` index, 166 MB),
but searching the `jt-glogarch Restored (jt_restored)` stream in Graylog
returned 0 results. 320,000 messages had accumulated as
orphan indices invisible to the UI.

Root cause: `BulkImporter._index_name_for_doc()` derived the target
index name from each doc's `timestamp` field
(`jt_restored_YYYY_MM_DD`). Graylog tracks an index set's membership in
MongoDB by sequential index name (`jt_restored_0`, `jt_restored_1`,
...), NOT by `<prefix>_*` wildcard. Indices created outside that
tracking are invisible to Graylog Search even when their name matches
the prefix. Stream → index_set → MongoDB list query never returned the
date-based indices.

Fix: bulk writes now ALWAYS go through the Graylog-managed deflector
alias (`<prefix>_deflector`). OpenSearch routes the bulk request to
whichever underlying index Graylog has marked `is_write_index=true`,
so:
- Graylog Search picks up our docs immediately (they live in the
  Graylog-tracked write index)
- Graylog's own SizeBased / TimeBased rotation strategy still applies
- No more orphan indices

`_ensure_index()` learned to detect the deflector alias suffix and
verify it via HEAD instead of trying to PUT it (which would fail with
`invalid_index_name_exception`). The per-doc index name walk that
earlier versions did to pre-create date-based indices is gone.

### Fixed — Bulk import "where to find" notice was silently swallowed

Symptom: bulk import succeeds, the Graylog stream is created correctly,
but the import-completed modal in the Web UI shows only "已完成! (N
記錄數)" with no hint about where in Graylog to look for the data. The
backend was writing the notice to `jobs.error_message` correctly (verified
via direct DB query) but the frontend never displayed it.

Root cause (`web/routes/api.py::get_job`): when a job is triggered from
the Web UI, `_job_progress[job_id]` accumulates SSE events. The
`/api/jobs/{id}` endpoint always preferred this in-memory cache over
the DB. The in-memory representation hardcoded `error_message =
last.get("error")` — which is None on success — and never read the
real `error_message` column from the DB. So the where_msg notice was
written but never returned.

Fix: when the in-memory progress shows the job is done (`phase=done`
or `pct>=100`), read the canonical row from the DB instead. This
returns the correct `error_message`, the correct `job_type`, and the
correct status. The in-memory cache is still used for in-progress
polling.

### Fixed — `/api/jobs/{id}` returned wrong `job_type` for imports

Side effect of the same `_job_progress` shortcut: it hardcoded
`"job_type": "export"` regardless of the actual job. Imports triggered
from the Web UI were mislabelled as exports in API responses (the
listing endpoint and Job History UI used a different code path so this
was usually invisible). Now the type is read from the DB row.

### Added — Verify schedule "Run Now" button

The Schedules page already supported run-now for export and cleanup
schedules. Verify schedules were missing the button purely because of
a single condition in the JS render. The backend
`POST /api/schedules/{name}/run` already supported all three job types.
One-line fix in `app.js` re-enables the button for verify schedules.

### Changed — Bulk batch_docs default 5000 → 10000

Validated on `.83` Graylog 7 target during v1.4.1 testing — 10k docs
per `_bulk` request runs cleanly without 429 backpressure. Doubles
throughput on most targets. Adjusted in 4 places: `BulkImporter.
DEFAULT_BATCH_DOCS`, `web/routes/api.py` body default, `index.html`
modal `value`, `cli/main.py --batch-docs` default.

### Documentation — Bulk mode rate slider has no effect

The "Batch Delay (ms)" slider in the import modal applies ONLY to
GELF mode. `BulkImporter.import_archives()` has no inter-batch sleep
in its hot loop — only retry backoff on OpenSearch 429. The slider is
already inside `#gelf-mode-fields` and is hidden when bulk mode is
selected, so users no longer see it as an option in bulk mode. The
real performance dial for bulk mode is `batch_docs`.

## [1.4.1] - 2026-04-10

Internal point release rolled into 1.4.2 — see above for details.
The deflector-alias bulk write fix landed here originally.

## [1.4.0] - 2026-04-09

Hardening release: a 20-item risk list of v1.3.1
across disaster recovery, secret leakage, retention, race conditions,
reserved field handling, concurrency control, and operational concerns.
This release addresses every item.

### Added — Disaster recovery

- **`glogarch db-backup`** — online SQLite snapshot via the `.backup` API
  (safe while jt-glogarch is writing). Auto-prunes old snapshots
  (`--keep`, default 14). Recommended cron entry:
  `0 4 * * * /usr/bin/python3 -m glogarch db-backup`.
- **`glogarch db-rebuild`** — rebuild the SQLite metadata DB by scanning
  the archive directory. Reads each `.json.gz` metadata block + `.sha256`
  sidecar and re-inserts the row. Existing rows are preserved (no
  duplicates). Use after disaster recovery if the DB is lost or corrupted.

### Added — Operational endpoints

- **`GET /api/health`** — liveness/readiness probe for Prometheus blackbox,
  Kubernetes, Uptime Kuma, etc. Returns 200 (`healthy`) when DB is
  reachable, archive disk is writable + above the configured min-free,
  and the scheduler is running. Returns 503 with an `issues[]` array
  otherwise.

### Added — Maintenance helpers

- **`glogarch streams-cleanup`** — list/delete restored Streams + Index
  Sets created by jt-glogarch (auto-created during bulk-mode imports).
  Both the Graylog Stream and the underlying Index Set are removed
  (Graylog also drops the OpenSearch indices). Use after testing or when
  retiring an archive set.

### Added — Bulk import improvements

- **Cancel checkpoints** — `BulkImporter` now checks the cancel flag
  between batches. Pressing Cancel in the Web UI mid-import now stops
  the bulk write cleanly instead of running to completion.
- **Reserved-field stripping** — bulk body builder now drops `_id`,
  `_index`, `_source`, `_type`, `_routing`, `_parent`, `_version`,
  `_op_type` from each doc. Defends against the rare archive that
  contains a field whose name collides with an OpenSearch metadata
  field.

### Changed — `jt_restored_*` retention

- Previously: `NoopRetentionStrategy` with `max_number_of_indices = 2³¹-1`
  → indices accumulated forever after repeated bulk imports.
- Now: `DeletionRetentionStrategy` with `max_number_of_indices = 30`.
  Adjustable via the new `max_indices` parameter on
  `find_or_create_index_set()`. Protects the cluster from runaway disk
  use.

### Security

- **Secret sanitization for `jobs.error_message`** — new
  `glogarch/utils/sanitize.py` strips passwords / API tokens from any
  string before it lands in `jobs.error_message`, `audit_log.detail`,
  or any error path that goes through `update_job` / `create_job` /
  `audit`. Patterns covered: `Authorization: Basic|Bearer …`,
  `http(s)://user:pass@host`, `password=…`, `token=…`, `api_key=…`,
  and JSON-style `"password": "…"`. Output is also length-capped
  (default 2000 chars).
- **TLS verification** is now plumbed through `PreflightChecker`
  (`verify_ssl` constructor argument, default False). Hardcoded
  `verify=False` removed from the preflight HTTP client.
- **Token-expiry detection** — when an export or import fails with a
  Graylog 401, the error message now reads
  *"Graylog API authentication failed (401). Check that the API token is
  still valid: …"* and triggers the configured notification channel.

### Fixed — Race conditions and concurrency

- **Cleanup vs export race** — cleanup now skips any file modified within
  the last 10 minutes (`RECENT_FILE_GRACE_SECONDS`). Prevents the
  retention sweep from deleting an archive that is still being written
  by an in-flight export.
- **Concurrent import lock** — per-archive lock at the importer level.
  The same archive cannot be imported by two jobs at once (two browser
  tabs, schedule + manual click, CLI + Web UI). Conflicts fail fast with
  a clear message; the lock is released in the importer's `finally`
  block.
- **Notification failures are no longer swallowed** — `notify_*` exceptions
  are now logged as warnings and surfaced in the job's `errors[]` list,
  instead of being silently dropped by `try / except: pass`.

### Performance

- **`glogarch verify --workers N`** — parallel SHA256 hashing across N
  worker threads. Disk I/O bound, so threads work fine. Sequential
  behaviour preserved when `--workers 1` (the default).
- **`field_schema` column auto-compression** — when the per-archive field
  schema JSON exceeds 4 KiB it is now stored as `zlib:` + base64. Decoded
  transparently on read via `ArchiveDB.decompress_schema()`. Keeps the
  metadata DB compact for archives with many distinct fields.

### Documentation

- **DST and APScheduler**: APScheduler honours the system TZ; cron
  expressions like `0 3 * * *` may run twice or be skipped on DST
  transition days. Users who need wall-clock guarantees should use UTC
  cron expressions.
- **`gl2_processing_timestamp` / `gl2_remote_ip` after bulk**: bulk imports
  bypass Graylog's processing chain, so these fields reflect the
  *original* processing time at the source cluster. They are NOT
  rewritten on import. This is by design — bulk mode is intended to
  preserve the source-cluster journey.
- **Single-tenant**: jt-glogarch is single-tenant. There is no per-user
  data scoping in the metadata DB or the Web UI.
- **Web UI overwrites manual edits**: saving any setting from the Web UI
  rewrites `config.yaml` from the in-memory `Settings` object. Manual
  edits made between page load and save will be lost. For
  bulk/automated config changes, edit `config.yaml` directly and
  restart the service.
- **IndexSet name collision**: `find_or_create_index_set` looks up by
  `index_prefix`, not title. If two callers race to create the same
  prefix, the second one reuses the first's index set (the API enforces
  prefix uniqueness server-side).

## [1.3.1] - 2026-04-10

### Fixed — Bulk-mode imports were not visible in Graylog UI

In v1.3.0 bulk mode, imported documents were
written to OpenSearch correctly but **not searchable from the Graylog UI**.
Root cause: Graylog Search filters by `streams` → index sets, and our docs
had `streams` field containing UUIDs from the SOURCE cluster which don't
exist on the target. Without a target stream bound to the bulk index set,
Graylog had no entry point to query the `jt_restored_*` indices.

- **`PreflightChecker.find_or_create_stream()`** — new method that creates
  a Graylog stream bound to the bulk index set via `POST /api/streams`
  (and resumes it). Bulk preflight now creates this stream right after
  the index set.
- **Graylog 6 + 7 dual-API support** — the stream creation API schema
  differs between Graylog versions:
  - Graylog 7: `CreateEntityRequest_CreateStreamRequest`
    → `{"entity": {<config>}, "share_request": null}`
  - Graylog 6: `UnwrappedCreateEntityRequest_CreateStreamRequest`
    → `{<config>, "share_request": null}` (flat with sibling)

  Try wrapped form first; on 4xx fall back to flat form. Both versions
  verified end-to-end.
- **`BulkImporter.target_stream_id`** — new attribute set by importer from
  the preflight result. Each doc's `streams` field is rewritten to
  `[target_stream_id]` before bulk write, replacing the source-cluster
  UUIDs. Now Graylog Search routes correctly to the new stream → new
  index set → `jt_restored_*` indices.
- **Post-completion notice** — bulk import success now records a "where to
  find your data" message in `jobs.error_message`. CLI prints it as a
  cyan ⓘ note. Web UI Job History shows it as a tooltip; the active import
  modal shows it in an info box on completion.
- **`ImportResult.notices`** — new field for non-error informational
  messages.
- **SSE `done` event was missing `error_message`** — `watchJob` in app.js
  now fetches the full job record on the SSE done event so post-completion
  notices surface in the UI.

### Fixed — Modal display issues

- **Modal too tall** — base `.modal-card` now has `max-height: 90vh` +
  `overflow-y: auto` so a tall import dialog scrolls within the viewport
  instead of overflowing past the top/bottom of the screen.
- **Mode selector card text wrapping char-by-char** — the radio cards
  were too narrow for the original labels. Reduced label text
  (`GELF (Graylog Pipeline)` → `GELF`,
  `OpenSearch Bulk (~5-10x)` → `OpenSearch Bulk`),
  added `min-width: 0` + `overflow-wrap: break-word` to inner divs,
  bumped modal width 420 → 460px.
- **Form re-shown after import completes** — `watchJob` onComplete callback
  was setting `import-modal-form` display back to `block`, leaving the
  form fields visible alongside the completed progress bar. Now the form
  stays hidden after completion; user dismisses the modal via the
  click-outside handler or a future Done button.

### Fixed — Static files not refreshed by `pip install` alone

When editing `web/static/js/*.js` or `web/static/css/*.css`, FastAPI's
StaticFiles mount serves from the **installed package** at
`/usr/local/lib/python3.10/dist-packages/glogarch/web/static/`, not from
`/opt/jt-glogarch/glogarch/web/static/`. Rsyncing static files into `/opt`
alone is not enough — must always run `pip install --force-reinstall`
afterwards. Documented in CLAUDE.md.

### Changed — Taiwan terminology cleanup

- `推薦` → `建議` (i18n bulk_dedup_id, README-zh_TW)
- `殘留檔案` → `殘留檔案` (README-zh_TW)
- Removed all "v1.1+ archives" / "v1.0 archives" version-history language
  from user-facing docs and code comments since v1.3.0 is the first
  public release.
- Removed obsolete SSH journal monitoring references from README — only
  Graylog API journal monitoring remains.

### Added — README language switcher

Both `README.md` and `README-zh_TW.md` now have a language toggle line
at the top: `**Language**: **English** | [繁體中文](README-zh_TW.md)`
(and the mirror in zh-TW). GitHub renders the relative link to switch
between the two READMEs.

### Added — `gl2_message_id` preserved during export

Exporters preserve `gl2_message_id` (used as bulk-import dedup key);
other `gl2_*` fields are still stripped. GELF import path is unaffected
since Graylog regenerates all `gl2_*` on receive.

## [1.3.0] - 2026-04-09

### Added — OpenSearch Bulk Import Mode

New high-throughput import mode that bypasses Graylog entirely and writes
directly to OpenSearch via the `_bulk` API. Verified end-to-end via CLI.

- **`glogarch/import_/bulk.py`** — `BulkImporter` class
  - Reads archives, builds NDJSON bulk requests, parses per-doc results
  - Daily index naming: `<pattern>_YYYY_MM_DD` based on each doc's timestamp
  - Pre-creates target indices (Graylog clusters typically have
    `action.auto_create_index = false`)
  - Three dedup strategies: `id` (use `gl2_message_id` as `_id`, overwrites
    on re-import), `none`, `fail`
  - Exponential backoff on OpenSearch 429 (rate-limited) responses
  - Marker field `_jt_glogarch_imported_at` injected for traceability
- **Preflight extensions** for bulk mode:
  - `auto_detect_opensearch_url()` — derives OpenSearch URL from Graylog
    API URL (port 9000 → 9200) and probes connectivity
  - `find_or_create_index_set()` — auto-creates a Graylog index set for
    the bulk target prefix so restored data is searchable from the
    Graylog UI immediately
  - `apply_bulk_template()` — writes an OpenSearch index template for the
    bulk target pattern with `total_fields.limit: 10000` and all
    string-typed fields pinned as `keyword`
  - `PreflightChecker.run(mode='bulk', ...)` branch: skips Graylog
    deflector cycle (irrelevant) and instead writes the bulk template +
    creates the Graylog index set
- **`Importer`** accepts `mode='bulk'` + `bulk_importer` parameter and
  branches before the GELF send loop
- **Web UI modal** rebuilt with mode selector:
  - Two radio cards: `GELF (Graylog Pipeline)` (default) and
    `OpenSearch Bulk (~5-10x)`
  - Bulk mode shows an orange warning explaining what's skipped
  - Bulk-mode-only fields: target index pattern, dedup strategy,
    batch size, OpenSearch auto-detect checkbox + manual URL/credentials
  - Switching modes hides/shows field groups; values persist across
    switches; Graylog API credentials are shared between modes
  - 23 new i18n strings (en + zh-TW)
  - New CSS: `.mode-selector`, `.mode-option`, `.bulk-warning`
- **CLI `import` command** new options:
  - `--mode [gelf|bulk]`
  - `--target-os-url`, `--target-os-username`, `--target-os-password`
  - `--target-index-pattern` (default `jt_restored`)
  - `--dedup-strategy [id|none|fail]`
  - `--batch-docs` (default 5000)
- **Trade-offs documented** — bulk mode skips ALL Graylog processing
  (Pipelines, Extractors, Stream routing, Alerts). Use only for
  "restore archived data as-is" scenarios.

### Added — gl2_message_id preserved during export

To enable deterministic dedup in bulk import, both exporters preserve
the `gl2_message_id` field. Other `gl2_*` fields (`gl2_source_input`,
`gl2_processing_timestamp`, etc.) are still stripped because they reference
source-cluster nodes/inputs that don't exist in the target.

- **`opensearch/client.py`** — `iter_index_docs` keeps `gl2_message_id`
- **`graylog/search.py`** — `_extract_messages` keeps `gl2_message_id`
- GELF import path is unaffected — Graylog regenerates all `gl2_*` fields
  on receive, including a fresh `gl2_message_id`.

### Added — IMPORTING-state crash recovery

`ArchiveDB.connect()` now resets any archive stuck in `importing` state
back to `completed` on startup, with a warning log. Cause: when an import
process is killed (`-9`, OOM, crash) the importer's `finally` block doesn't
run, leaving the archive permanently flagged as `importing` and invisible
in the Web UI archive list. Now recovered automatically on next service
start or DB connect.

### Added — UI polish (continuing v1.2.0 work)

- **GELF Host → Graylog API URL auto-fill** — typing an IP into GELF Host
  auto-suggests `http://<ip>:9000` for the API URL field, but only if the
  user hasn't manually edited the API URL. Same `data-user-edited` flag
  pattern as the GELF port auto-switch.
- **Reopen running import modal from sidebar** — if the user accidentally
  clicks outside an in-progress import modal to dismiss it, clicking the
  sidebar running-job indicator reopens the modal in progress mode (form
  hidden, progress bar + controls visible). The watcher (SSE + polling)
  keeps running in the background while the modal is closed.
  - `closeImportModal()` early-returns if `_activeImportJobId` is set,
    preserving all state instead of resetting it
  - New `reopenActiveImportModal()` function
  - Sidebar `checkRunningJobs()` adds `cursor: pointer` + `onclick` handler
- **Import modal i18n complete** — `Pause`/`Resume` button, `Speed:` label,
  `sending`/`paused` phase text, `Journal: X (slow)` badge, and the
  `(N archives)` count in the "import started" message all now translate.
- **`completed_with_failures` job badge** — orange shield-checkmark icon
  in the Job History table when a `completed` job has an `error_message`
  containing "Compliance violation". Hover shows the full violation
  message. Pure frontend logic (no DB schema change).

### Fixed — v1.3.0 CLI bugs

- **`def list(...)` shadowing Python builtin** in `cli/main.py` — the
  `list` CLI command was defined as `def list(...)`, which placed a click
  Command object at the module-level name `list`, shadowing the builtin.
  Inside `import_cmd`, the line `ids = list(archive_id) if archive_id else None`
  was actually invoking the click Command, producing a confusing
  `TypeError: object of type 'int' has no len()` from click's argument
  parser. Renamed to `def list_cmd(...)` with `@cli.command("list")`.
- **Bulk path failed with `index_not_found_exception`** — Graylog clusters
  typically set OpenSearch `action.auto_create_index = false`, so the
  `_bulk` API can't auto-create the daily target indices. `BulkImporter`
  now scans archive timestamps in the pre-flight pass to enumerate every
  needed daily index name and PUTs them all (idempotent: 400 with
  `resource_already_exists_exception` is treated as success).
- **`pip install` no-op when version unchanged** — if the package version
  in `pyproject.toml` doesn't change between code edits, `pip install`
  silently treats it as already-installed and skips. Always use
  `--force-reinstall --no-deps` after editing source.

## [1.2.0] - 2026-04-09

### Added — Compliance Pipeline (Zero-Loss Import)

This release introduces a complete compliance pipeline for log restoration. Goal:
**zero message loss + zero indexer failures** when importing archived logs back
into a target Graylog. Verified end-to-end with 8.28M-message imports across 67
hourly archives spanning 2 days.

- **Field schema recording during export** — `archives.field_schema` column (JSON)
  now stores `{field_name: [observed types]}` for every archive. Both the
  OpenSearch and API exporters accumulate this in `StreamingArchiveWriter` while
  writing each message (cost: ~10 µs/msg, negligible). Used by import preflight.
- **`glogarch/import_/preflight.py`** — new module that runs **before** any GELF
  send and guarantees the target Graylog index will accept every message:
  1. Verifies target Graylog API credentials
  2. **Cluster health check** — refuses to import if OpenSearch cluster is RED
  3. **GELF input check** — verifies a GELF input exists on the configured port,
     is in `RUNNING` state, and warns about `override_source`, `decompress_size_limit`,
     `max_message_size` settings that might silently corrupt or drop messages
  4. **Existing journal pressure check** — warns if target's journal already has
     >100K uncommitted entries
  5. **Capacity check** — reads rotation/retention strategy of the target index
     set; estimates how many indices the import will create; **aborts** if the
     deletion-based retention policy would erase data we just wrote
  6. **Field schema collection** — pulls `field_schema` JSON from DB for each
     selected archive (milliseconds). For pre-1.2.0 archives without schema,
     falls back to scanning the .json.gz file inline and backfills the DB
  7. **Conflict detection** — pins a field as `keyword` (string) on the target
     only if (a) the archive observed both numeric and string values for it
     (intra-archive conflict, guaranteed mapping clash) OR (b) target's current
     mapping is numeric while archive has strings. Avoids over-pinning the
     1000-field limit
  8. **OpenSearch field limit override** — automatically PUTs an OpenSearch
     index template named `jt-glogarch-field-limit` with
     `index.mapping.total_fields.limit: 10000`, eliminating the
     "Limit of total fields [1000] has been exceeded" error that breaks index
     rotation when many custom mappings are set
  9. **Custom field mappings + cycle** — applies the conflict-pinned mappings
     via Graylog `PUT /api/system/indices/mappings` (one PUT per field with
     `rotate: false`), then issues a single deflector cycle so the new mappings
     take effect on the new active write index
  10. **Wait for new index** — polls until the new active write index is ready
- **Post-import reconciliation** — after the GELF send completes, jt-glogarch
  queries Graylog's indexer-failures total and compares against the pre-import
  baseline. Any non-zero delta is recorded in `jobs.error_message` and the job
  is marked completed with a compliance violation note
- **Mandatory target Graylog API credentials** — the import dialog now requires
  `target_api_url` + (`target_api_token` OR `target_api_username` + `target_api_password`).
  Both frontend and `POST /api/import` reject missing credentials. The same
  credentials power preflight, journal monitoring, and reconciliation
- **Notification field masking** — All credential fields (Bot Token, Chat ID, webhook URLs, SMTP password, Nextcloud token/user/pass, etc.) are now masked by default with an eye-icon toggle button to reveal/hide
- **Sidebar logo link** — Clicking the `jt-glogarch` title in the sidebar opens the project repository in a new tab
- **Archive timeline visualization** on Archive List page
  - Daily distribution bar chart with bar height proportional to record count
  - Drag to select time range with hour-level precision (auto-fills filter and applies)
  - Hover with vertical cursor line, full-column hover area, dashed cursor follows mouse
  - Hover tooltip shows date, archive count, record count, file size
  - Clear selection button (always reserves space to prevent layout shift)
  - Bordered chart with accent-colored bars and red markers for gap days
- **Table flash animation** when filter applied or data reloaded
- **Import flow control system**
  - Pause/resume during import via Web UI
  - Real-time speed adjustment (batch delay slider)
  - **Three monitoring modes** to prevent target Graylog buffer/journal overflow:
    - None (manual control)
    - Graylog API monitoring (`/api/system/journal`)
    - SSH monitoring (remote `du` on journal directory)
  - Dynamic rate control based on `uncommitted_journal_entries`:
    - >100K → triple delay
    - >500K → auto-pause 30s
    - >1M → stop import + admin notification
- **OpenSearch keep_indices mode**
  - Schedule by "keep N most recent indices" instead of days
  - Allows N > current index count (anticipating future growth)
  - UI shows `60 份 Index` instead of `180 天`
- **Dashboard 5th stat card**: original (uncompressed) size with sparkline
- **Sparkline tooltips**: hover bars show date and value
- **Tabular numerals** in timeline tooltip for consistent width as digits change

### Changed — Compliance Pipeline Side Effects
- **Import dialog refactored**: removed Journal-monitoring dropdown (`None`/`API`/`SSH`) and the entire SSH-monitoring code path. Target Graylog API credentials are now always required (one set powers preflight, journal monitoring, and reconciliation).
- **Default GELF protocol = TCP / port = 32202** (was UDP / 12201). UDP is still selectable but README explicitly warns about silent packet loss under load.
- **TCP backpressure + journal monitoring** are always-on. The importer auto-pauses when target Graylog's `uncommitted_journal_entries` exceeds 500K and resumes after 30 s, preventing buffer overflow.
- **`POST /api/import`, `POST /api/export`, `POST /api/schedules/{name}/run`** now run their work in a worker thread (`asyncio.run(...)` inside `loop.run_in_executor`) so the main FastAPI event loop is no longer blocked by gzip/JSON/GELF CPU work. Web UI stays responsive during multi-million-message imports/exports.
- **`ArchiveScheduler._run_export`** is registered with APScheduler via a sync wrapper (`_run_export_in_thread`) for the same reason.
- Compressed size card label changed to "Compressed" (vs new "Original Size")
- Records count display: `9,458,948 of 9,458,948` (bold + dimmed total)
- Sidebar toggle button vertically aligned with logo
- Dark theme number colors brightened for readability
- Notification settings: unchecked channels auto-collapse their config fields
- Notification test endpoint bypasses event-type check (always sends if channel enabled)
- "操作" → "動作" (Taiwan terminology, throughout UI)

### Fixed — Compliance Pipeline Bugs
- **OpenSearch exporter cross-index data loss** — `is_time_range_covered()` was blocking sister indices in the same OpenSearch run from writing data for hours that span an index rotation boundary. Symptom: visibly low message counts on certain hours. Fixed by adding `exclude_stream_id_prefix` so cross-mode dedup only applies across mode boundaries, not within an OpenSearch run. **This was causing ~17% data loss on affected hours**.
- **Web UI import dialog state leak** — `_batchImportIds` was being cleared immediately after the POST returned (success or fail), so retry attempts after a failed first import silently did nothing. Fixed by deferring cleanup until `closeImportModal()`.
- **Web UI import dialog progress residue** — failed import progress bar/text persisted into the next attempt visually. Fixed by resetting bar width and text content at the start of `watchJob()`.
- **Web UI import dialog wrong host on retry** — related to the above; new code now correctly reads form values for each retry.
- **OpenSearch field limit exceeded** — when applying many custom field mappings, Graylog's auto-generated index template exceeded OpenSearch's default 1000-field-per-index limit, causing `Limit of total fields [1000] has been exceeded` and breaking index rotation. Preflight now installs an override template `jt-glogarch-field-limit` with `total_fields.limit: 10000`.
- **Stale custom field mappings on target** — when preflight aborts mid-flow, the partially-applied custom mappings stay in Graylog's MongoDB and clobber subsequent index rotations. Documented cleanup procedure in README.
- FastAPI route order: `/archives/timeline` must be before `/archives/{archive_id}` (422 error)
- pip install cache: `build/` directory caused stale installs (now force-reinstalled)
- Schedule edit modal: `keep_indices` value not restored after coverage widget loads
- Single click on timeline no longer clears existing selection (now moves the highlight to a 1-hour box at the click position)
- Archive timeline bar height now uses message count (not file count)
- Notification test was blocked by `_should_send` event-type check
- OpenSearch resume point removed (relied on per-chunk dedup to avoid gaps)
- Schedule edit: pause auto-refresh polling while modal is open
- Mode selector reset bug during edit (caused by `initCustomSelects` race)
- Import dialog: GELF Port input and Protocol select now have matching height (38px) and vertical alignment
- Import dialog: Graylog API URL / API Token / Username / Password / SSH Host / SSH Port / SSH User / Journal Path labels and placeholders now respect the i18n language setting
- Journal monitoring dropdown: option labels (`None (manual control)` / `Graylog API` / `SSH`) were always English — added a `data-i18n-opt` handler in `i18n.js` so they translate
- Notification password fields are now `type="password"` by default with autocomplete disabled, preventing accidental exposure on shared screens
- All version display locations unified to v1.2.0 (login page, sidebar, package metadata, exporter `glogarch_version`)

### Documentation
- README updated with installation SOP improvements
- install.sh now cleans `build/` cache before pip install
- Deployed and verified on fresh Ubuntu 22.04 LXC
- Repository URL corrected throughout README/CHANGELOG/`jt-glogarch.service` to `https://github.com/jasoncheng7115/jt-glogarch`
- New FAQ entry: scheduled job didn't run at expected time → check that the system timezone matches the timezone you wrote your cron expression in (APScheduler inherits the system timezone)

## [1.0.0] - 2026-04-06

### Added
- **Dual export mode**: Graylog API + OpenSearch Direct
- **OpenSearch single-scan export**: Scan entire index once, split into hourly archive files (5x faster)
- **Cross-mode deduplication**: Prevents re-exporting when switching between API and OpenSearch modes
- **GELF UDP import**: UDP sender (default) with protocol selector in Web UI
- **JVM memory guard**: Auto-stops API export if Graylog heap > 85%, sends admin notification
- **Verify schedule**: Scheduled SHA256 integrity checks (new job type)
- **Archive status**: `corrupted` and `missing` statuses with visual indicators
- **Dashboard sparklines**: Grafana-style area graph backgrounds on stat cards
- **Original size tracking**: Pre-compression size alongside compressed size
- **Notification language**: Bilingual messages (English / Traditional Chinese)
- **Sidebar collapse**: Persistent collapsible sidebar
- **Job detail display**: Current index/chunk shown during export
- **Elapsed time column**: Duration in job history and dashboard
- **Schedule Run Now**: All types (export, cleanup, verify) support immediate execution
- **Monthly schedule**: "1st Saturday 03:00" frequency option

### Changed
- API batch_size: 300 -> 1000, delay: 200ms -> 5ms (with JVM memory guard)
- OpenSearch batch_size: 10,000, delay: 2ms
- Export/Import pages merged into Schedules and Archive List
- "Scheduled Export" renamed to "Scheduled Jobs"

### Fixed
- Scheduled export 0-record bug (resume point cross-stream contamination)
- OpenSearch timestamp format mismatch
- Job ID mismatch between Web UI and DB
- DB thread safety, XSS vulnerabilities, permission issues

## [0.7.1] - 2026-03-29

### Added
- Initial release with core functionality
- Graylog API export with streaming write
- OpenSearch direct export (per-index)
- GELF TCP import
- Web UI with 7 pages
- CLI commands, APScheduler, 6-channel notifications
- Dark/light theme, English/zh-TW i18n
