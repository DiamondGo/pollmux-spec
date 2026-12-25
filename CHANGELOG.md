# Changelog

All notable changes to the pollmux wire protocol specification.
Revisions follow [GOVERNANCE.md](GOVERNANCE.md).

## 1.0.0 — unreleased

First written specification. It describes `protocol_version: 1` as
implemented by the Go reference implementation pollmux v0.2.3, without
changing it:

- [PROTOCOL.md](PROTOCOL.md): transport protocol.
- [YAMUX_PROFILE.md](YAMUX_PROFILE.md): constraints on the yamux session
  carried over a pollmux connection.
- [CAPABILITIES.md](CAPABILITIES.md): negotiated capabilities and the
  reference release that introduced each.
- [`vectors/`](vectors/): normative test vectors.
