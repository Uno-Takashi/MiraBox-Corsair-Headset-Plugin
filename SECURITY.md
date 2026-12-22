# Security policy

Please report a security problem privately through
[GitHub's private vulnerability reporting](https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/security/advisories/new)
instead of a public issue. Expect a first answer within a week.

The plugin runs locally, opens no network ports (it connects only to MiraBox Stream Dock's local WebSocket), talks
only to the Corsair receivers and headsets in its device table (two read-only requests) and to the operating
system's audio settings. Release builds are made by GitHub Actions from tagged commits; each release lists the
SHA-256 of its files and carries build provenance attestations.
