# Compatibility

Conformance levels are defined in [PROTOCOL.md](PROTOCOL.md) §18:
L0 batch, L1 streamed download, L2 streamed upload and probe, L3 WebSocket,
L4 resumable.

## Implementations

| Implementation | Language | Version | Spec revision | Client levels | Server levels |
|---|---|---|---|---|---|
| [pollmux](https://github.com/DiamondGo/pollmux) (reference) | Go | v0.2.3+ | 1.0.0 | L0–L4 | L0–L4 |
| [pollmux-py](https://github.com/DiamondGo/pollmux-py) | Python | 0.1.0.dev0 | 1.0.0 | L0, L1 | L0–L2 |
| [pollmux-rs](https://github.com/DiamondGo/pollmux-rs) | Rust | 0.1.0-dev.0 | 1.0.0 | L0, L1 | L0–L2 |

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
