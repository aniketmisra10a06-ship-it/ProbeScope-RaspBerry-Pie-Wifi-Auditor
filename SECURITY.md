# Security policy

## Supported versions

The latest release on `main` receives fixes.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's *Report a vulnerability* (Security → Advisories) on this repository, or email the maintainers at `security@YOUR-DOMAIN.example`. Expect an acknowledgement within 5 working days.

Areas of particular interest: malformed 802.11 frames that crash or hang the parser, SSID-based injection into HTML/CSV/SQL, command injection through interface names, file-permission problems with the secret key or database, and any way to recover raw MAC addresses from stored data.

## Hardening notes

* The parser treats every frame as hostile input (bounded element walk, validated RSSI, sanitised SSIDs).
* Interface names are validated and external commands run without a shell.
* HTML/map output escapes all data; CSV export neutralises formulas.
* Secret key and database are created with mode `0600`; run the service as an unprivileged user with only `CAP_NET_RAW`/`CAP_NET_ADMIN` (see `deploy/probescope.service`).
