# Accept the World-entry Slice on a Linux Host

Type: decision and implementation
Status: claimed
Blocked by: [Harden and Accept the World-entry Candidate](19-harden-world-entry-acceptance.md)

## Question

macOS is currently unavailable. Can Miazcore run and be accepted on Apple Silicon Linux with Hyprland (Omarchy) without weakening the evidence?

## Decision

Linux with Hyprland is a second acceptance host beside macOS. A pass on either host accepts the candidate. The evidence records the host, so one host's pass is never presented as the other's.

| Concern | macOS | Linux |
| --- | --- | --- |
| Renderer | Metal | Vulkan |
| Exact-window capture | ScreenCaptureKit | Hyprland window ID read by `grim -T` |
| AzerothCore services | locked `linux/amd64` images through Rosetta | native `linux/arm64` build of the locked `source_sha` |
| Exclusive publication | `renamex_np` | `renameat2` |

The gate named `metal` is now `render`. The World-entry bundle schema is `v3` and its manual attestation schema is `v2`. Older bundles need the validator from their own commit.

## Why the Realm is built natively

The locked AzerothCore images exist only for `linux/amd64`. On a kernel with 16K pages:

- QEMU user emulation cannot map the images' 4K-aligned libraries.
- FEX starts the binary, but its bundled jemalloc is compiled for 4K pages and aborts.
- Upstream's own Dockerfile has the same jemalloc limit on ARM, so `native.Dockerfile` builds with `NOJEM=1`.

## Differences from the locked images

- The native build uses the system allocator instead of jemalloc.
- The upstream images also contain the unpinned `mod-ale` module. The native image does not.
- The image is built locally, so its ID differs between machines. `native-image.lock` pins it, and both evidence bundles hash that file into the Realm image identity.
- On this host MySQL does not flush to disk, because the import's roughly 15,000 flushes made a reset take ten minutes. The database still survives a process restart, which is all that a Movement Proof needs.

## Evidence so far

On an M1 Max running Omarchy, `scripts/check.sh`, the offline render gate, and every live gate passed on uncommitted development states. The Pair capture also passed with two real clients. These runs are development checks, not an acceptance.

Still open: one World-entry Acceptance and one Role-reversed Replication Proof on a clean commit. Both need a person at the screen.
