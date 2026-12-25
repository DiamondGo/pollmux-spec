# yamux Profile for pollmux

- **Specification revision:** 1.0.0-draft
- **Normative base:** the yamux specification, `spec.md` in
  [hashicorp/yamux](https://github.com/hashicorp/yamux) at tag **v0.1.2**
  (commit `17017e907efcfb40ef55c8e52ca6149d676375c7`):
  <https://github.com/hashicorp/yamux/blob/17017e907efcfb40ef55c8e52ca6149d676375c7/spec.md>
- **Reference peer:** hashicorp/yamux v0.1.2 configured as in pollmux's
  `YamuxConfig()`.

pollmux carries one yamux session over each virtual connection (see
[PROTOCOL.md](PROTOCOL.md) §1). This document does not restate the yamux
specification. It summarises the wire format for convenience, and adds the
constraints a peer must meet to interoperate with the reference peer. Where
the summary and the base specification differ, the base specification wins;
where this profile adds a constraint, the constraint applies.

RFC 2119 keywords are used as in PROTOCOL.md.

## 1. Wire format summary

Each frame is a 12-byte header, all fields big-endian, followed by a payload
for Data frames only:

```text
+---------+--------+----------+--------------+--------------+
| version | type   | flags    | stream id    | length       |
| u8 = 0  | u8     | u16      | u32          | u32          |
+---------+--------+----------+--------------+--------------+
```

| Type | Name | `length` means |
|---|---|---|
| `0x00` | Data | number of payload bytes that follow |
| `0x01` | WindowUpdate | receive window increment (delta) |
| `0x02` | Ping | opaque value, echoed in the reply |
| `0x03` | GoAway | code: `0` normal, `1` protocol error, `2` internal error |

| Flag | Name | Meaning |
|---|---|---|
| `0x0001` | SYN | open a stream; on Ping, a request |
| `0x0002` | ACK | accept a stream; on Ping, a reply |
| `0x0004` | FIN | half-close: the sender will send no more data on the stream |
| `0x0008` | RST | reset the stream immediately |

Stream flags may ride on Data or WindowUpdate frames. Stream ID 0 is the
session; Ping and GoAway always use it. The yamux **client** uses odd stream
IDs starting at 1; the **server** uses even IDs starting at 2. Which end of a
pollmux connection is the yamux client is decided by the application (for
HttpBroker, see its `docs/PROTOCOL.md`).

## 2. Constraints

### 2.1 Version and types

A peer MUST send version 0. The reference peer ends the session on any other
version, or on a type above `0x03`.

### 2.2 Opening streams

1. A peer opens a stream by sending a WindowUpdate (the reference peer sends
   WindowUpdate, `flags = SYN`, `length = 0`) or a Data frame with SYN, using
   a fresh ID of its parity.
2. The opener MAY send data immediately after the SYN, without waiting for
   the ACK.
3. The accepting peer MUST answer a SYN with a frame carrying ACK (the
   reference peer sends WindowUpdate, `flags = ACK`, `length = 0`), or with
   RST to refuse. It SHOULD do so as soon as it accepts the stream.
4. **The reference peer closes the whole yamux session** if a stream it
   opened is not acknowledged within **75 s**. A peer MUST therefore ACK (or
   RST) every SYN well within that time, even if the application is slow to
   handle the stream.
5. The reference peer allows at most **256** of its own stream opens to be
   un-ACKed at a time; further opens wait.
6. The reference peer queues at most **256** incoming streams that its
   application has not accepted yet; beyond that, it refuses new SYNs with
   RST. Openers MUST handle RST on a newly opened stream.
7. A duplicate SYN for an existing stream ID is a protocol error: the
   reference peer sends GoAway(1) and ends the session.

### 2.3 Flow control

1. Every stream starts with a **256 KiB (262 144 bytes)** send window in each
   direction. Only Data payload bytes count against the window.
2. A sender MUST NOT send more Data payload on a stream than the receiver's
   current window allows. **Exceeding it makes the reference peer end the
   whole session** (GoAway(1)).
3. The reference peer's maximum receive window is 256 KiB: it never grants
   more than that in total. A peer MAY grant the reference peer a larger
   window; the reference peer will use it.
4. A receiver returns window as the application consumes data, by sending
   WindowUpdate with the consumed amount as delta. The reference peer sends
   an update once at least half the window (128 KiB) can be returned. A peer
   SHOULD do the same or better; returning window late stalls the stream
   (each stream moves at most one window per round trip).

### 2.4 Closing streams

1. FIN is a **half-close**. After sending FIN a peer MUST keep receiving and
   delivering data on the stream until it receives the peer's FIN or an RST.
   Applications rely on this (for example, one direction finishing while the
   other is still transferring).
2. A stream is fully closed when FIN has been both sent and received.
3. RST aborts a stream at once, in both directions.
4. The reference peer resets (RST) a stream if, 5 minutes after it sent FIN,
   it still has not received the peer's FIN.
5. Data for an unknown or already closed stream ID MUST be discarded (the
   reference peer reads and drops it); this is not a session error.

### 2.5 Ping

1. A peer MUST answer every Ping with `flags = SYN` by a Ping with
   `flags = ACK` and the same `length` value.
2. A peer MUST NOT use Ping round trips for liveness or keepalive timeouts,
   and SHOULD NOT send Pings at all. Over long polling a reply can be delayed
   by up to a full poll timeout, so a ping-based keepalive declares healthy
   connections dead. The reference peer runs with keepalive disabled;
   liveness belongs to the pollmux transport.

### 2.6 Session end

1. The reference peer **does not send GoAway** when it closes a session. It
   closes the pollmux connection underneath, so a peer observes the session
   ending as the pollmux connection ending (for example 410, a Gone frame, or
   the WebSocket closing; see PROTOCOL.md §15.4).
2. A peer that receives GoAway(0) MUST stop opening new streams; existing
   streams continue. GoAway(1) or GoAway(2) ends the session.
3. A peer MAY send GoAway(0) before closing.

### 2.7 Write timeouts

The reference peer has a 10 s write timeout towards the underlying
connection. pollmux connections accept writes without blocking, so this never
fires in practice, and peers need not emulate it.

## 3. Minimal implementation subsets

Applications frequently use yamux in one direction only. A peer that only
ever opens streams, or only ever accepts them, MAY implement just the
corresponding subset; it MUST still meet all of §2 that applies to frames it
can receive.

### 3.1 Every peer

- Encode and decode the header; reject version ≠ 0 and unknown types.
- Per-stream send window tracking (§2.3.2) and window return (§2.3.4).
- Data, FIN, RST handling, including half-close (§2.4).
- Discarding frames for unknown streams (§2.4.5).
- Ping reply (§2.5.1).
- GoAway handling (§2.6.2).

### 3.2 Opening-only peer

- Allocate IDs of its parity; send SYN; accept ACK; handle RST in reply.

### 3.3 Accepting-only peer

- Accept SYN and reply ACK promptly (§2.2.3–2.2.4).
- Refuse with RST beyond its own backlog.
- The reference peer does not check the parity of incoming stream IDs; a
  peer MAY, but need not.

## 4. Notes for implementers

- **Go:** use hashicorp/yamux with pollmux's `YamuxConfig()`.
- **Rust:** the `yamux` crate (libp2p) implements the same wire format.
  Verify against the reference peer in particular §2.2.4 (ACK timing when
  the application accepts late) and §2.3 (never exceed the advertised
  window; the crate may advertise larger windows, which is allowed).
- **Python:** no widely used standalone implementation is assumed; the
  subsets of §3 are small enough to implement directly.

Test vectors for this profile are in [`vectors/yamux.json`](vectors/yamux.json).
