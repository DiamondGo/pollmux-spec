# Compatibility

Conformance levels are defined in [PROTOCOL.md](PROTOCOL.md) §18:
L0 batch, L1 streamed download, L2 streamed upload and probe, L3 WebSocket,
L4 resumable.

## Implementations

| Implementation | Language | Version | Spec revision | Client levels | Server levels |
|---|---|---|---|---|---|
| [pollmux](https://github.com/DiamondGo/pollmux) (reference) | Go | v0.2.3+ | 1.0.0 | L0–L4 | L0–L4 |
| [pollmux-py](https://github.com/DiamondGo/pollmux-py) | Python | v0.2.0+ | 1.0.0 | L0–L4 | L0–L4 |
| [pollmux-rs](https://github.com/DiamondGo/pollmux-rs) | Rust | v0.2.3+ | 1.0.0 | L0–L4 | L0–L4 |
| [pollmux-cpp](https://github.com/DiamondGo/pollmux-cpp) | C++20 | v0.1.0+ | 1.0.0 | L0–L4 | L0–L4 |
| [pollmux-java](https://github.com/DiamondGo/pollmux-java) | Java 21 | v0.1.0+ | 1.0.0 | L0–L4 | L0–L4 |

Every server listed passes the reference's conformance suite (see
[README.md](README.md#writing-a-new-implementation)) at the levels it offers,
and every client is tested against the reference server.

## Reference implementation history

Older reference releases speak `protocol_version: 1` with fewer
capabilities, and interoperate with newer peers through negotiation.

| Reference version | Capabilities |
|---|---|
| v0.1.0 | batch, streamed download |
| v0.1.2 | + streamed upload |
| v0.1.3 | + upload probe header |
| v0.1.4 | + WebSocket |
| v0.2.0 | + resumable WebSocket and two-way stream |
| v0.2.3 | + resumable batch directions (`batch_resume`), `poll_interval_ms` |

See [CAPABILITIES.md](CAPABILITIES.md) for the field-level registry.

### Known defects in old reference releases

These affect every peer, whatever its implementation, and are fixed in the
next release:

| Reference version | Defect | Peer workaround |
|---|---|---|
| v0.1.0 | A streamed poll on a session closed server-side ends with End instead of Gone, so the client keeps reopening polls | none; batch download notices (410) |
| v0.1.2 | Streamed upload without the probe header: the probe's filler is taken as session data | do not probe (always stream, or batch upload) |
| v0.2.1 | An idle WebSocket attachment may never detach, so resume answers 503 until the grace runs out | none |
