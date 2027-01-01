<!-- generated-by: gsd-doc-writer -->

# Miazcore

A private learning project for building a small, original game client that speaks to an AzerothCore Wrath of the Lich King 3.3.5a server.

> **Current status:** World-entry Acceptance, including persisted Movement Proof, passed on `15d5839`. The bounded two-client macOS Shared-Host Realm Replication proof passed on `5ea0169`. These are historical candidate-specific results, not a PASS on current `main`. Clean Peer Re-entry has measurement tooling but no accepted live result. Everything under `.scratch/learning-client/prototypes/` is disposable evidence, not production code.

## What this project is

Miazcore explores game-engine architecture and network protocol implementation through one deliberately narrow vertical slice:

1. authenticate against a real local AzerothCore realm;
2. select a pre-provisioned character;
3. enter the world;
4. render an original placeholder environment;
5. move the character; and
6. prove that the realm saved the submitted position.

The target is called the **World-entry Slice**. It is not an attempt to recreate the World of Warcraft client. The acceptance hosts are macOS and Linux with Hyprland, both on Apple Silicon; the architecture preserves a Windows path for later work.

No Blizzard client installation, data files, terrain, models, audio, or interface assets are required. The client will use project-owned primitives and diagnostic UI.

## Current state

| Area | State | What exists |
| --- | --- | --- |
| Reference Realm | Implemented and proven | A repository-owned, six-service Docker Compose stack with pinned AzerothCore images, deterministic fixture provisioning, health checks, and a real protocol smoke test |
| Protocol contract | Character-selection path implemented | Independent build-12340 login/world fixtures, SRP6, both authentication exchanges, realm and character decoding, and independently stateful encrypted header streams are production-tested |
| Client architecture | Live Diagnostic World worker implemented | A four-package workspace enforces engine-free protocol/session layers; dedicated headless and live-diagnostic targets use private transport, clock, and entropy ports beneath the bounded semantic boundary |
| Diagnostic experience | Live entry and bounded movement implemented | The Diagnostic World renders project-owned geometry, separates Rendered, Submitted, and Realm-observed Pose, and presents one Realm-replicated Avatar in the Fixture Pair scenario |
| Engine/platform path | Implemented foundation | The production shell renders on Apple Silicon through Metal (macOS) or Vulkan (Linux), runs headless adapter tests, and compile-checks the Windows MSVC target |
| Verification | Historical macOS acceptance | [World-entry Acceptance](.scratch/learning-client/issues/19-harden-world-entry-acceptance.md) and [Shared-Host replication evidence](docs/shared-host-replication-evidence.md) record different exact candidates and scope |

The headless verification targets stop at defined entry stages. The default Bevy client retains the live World session and enables bounded movement at `MovementReady`. Movement Proof compares the final stopped Submitted Pose with the Realm-observed Pose after a saving logout and fresh login.

## Architecture

The intended client keeps protocol correctness independent from rendering and input:

```mermaid
flowchart LR
    Realm["Local AzerothCore Reference Realm\nlogin :3724 / world :8085"]
    Protocol["client_protocol\ncodecs, crypto, framing, movement types"]
    Session["client_session\nsockets, state machine, bounded queues"]
    Bevy["client_bevy\ninput, presentation, camera, diagnostics"]
    App["learning_client\ncomposition binary"]

    Realm <-->|TCP| Session
    App --> Bevy
    Bevy --> Session
    Session --> Protocol
```

The responsibilities are intentionally strict:

- `client_protocol` is the engine-free byte boundary. It owns the build-12340 login and world authentication codecs, realm and character decoders, SRP6 proof verification, complete world framing, and independent inbound/outbound encrypted-header state.
- `client_session` owns immutable configuration, zeroizing credentials and session keys, semantic state, bounded queues, and session lifecycle. Its headless and live-Diagnostic targets own blocking login/world transport and ordered state, with private transport, monotonic-clock, and entropy ports for deterministic tests.
- `client_bevy` owns input, presentation, camera control, and redacted diagnostics. It sends movement intent through the semantic boundary; `client_session` owns prediction and frame submission.
- `learning_client` composes those layers without hiding protocol or retry behavior.

Control messages use a lossless FIFO with capacity 16 plus a latest-value movement intent. Session output uses a lossless FIFO with capacity 64 plus a latest-value client snapshot. The Bevy side processes systems in the order **Ingress → Input → Presentation → Camera → Diagnostics**.

The production workspace pins Rust 1.97.1, Bevy 0.19.0, every direct dependency, and `Cargo.lock`.

## Installation

Clone the repository to run the production offline client, the Reference Realm, or the disposable prototypes:

```sh
git clone git@github.com:michaelwalloschke/miazcore.git
cd miazcore
```

The root `rust-toolchain.toml` installs the exact compiler, Rustfmt, Clippy, and Windows MSVC compile target through Rustup. The production client also requires the Reference Realm secret files to exist and be private, even though slice 1 never opens a socket.

## Quick start: Offline Diagnostic World

From the repository root, create or retain the ignored `0600` credential files:

```sh
infra/azerothcore/realm init-secrets
```

Launch the explicitly offline Diagnostic World:

```sh
cargo run --locked -p learning_client -- --offline
```

Use camera-relative `WASD` for display-only movement inside the five-metre offline display guide, right-mouse drag or the arrow keys to orbit, and the mouse wheel or `Q`/`E` to zoom. The client remains visibly `Offline`; its display placeholder moves while Submitted Pose and Realm-observed Pose remain unavailable and their markers stay hidden.

Launch the scripted visual diagnostics:

```sh
cargo run --locked -p learning_client -- --visual-diagnostics
```

This mode opens no sockets and reads no credentials. Use it for the
`correction_and_visible_failure_presentation` check of the manual gate.
The button performs one step at a time:

1. Start: `WASD` moves the placeholder.
2. Smooth correction: the placeholder glides 3 m in about 300 ms.
3. Snap correction: the placeholder jumps 7 m at once.
4. Visible failure: the failure and its recovery action appear, and `WASD` does nothing.
5. Retry: the run returns to step 1.

A magenta ring marks the Correction Target. A magenta bar shows the correction
vector. Both stay visible until you move or take the next step. If the
placeholder hides the bar, orbit the camera. All poses are
scripted, so a run is not evidence about the Reference Realm.

Run the complete routine code/platform gate:

```sh
scripts/check.sh
```

Produce and validate a bounded screenshot plus semantic sidecar:

```sh
scripts/render-smoke.sh
```

Generated render artifacts go under the ignored `artifacts/` directory by default.

## Quick start: Live Diagnostic World entry

Start the production Bevy application in its default live-entry mode:

```sh
cargo run --locked -p learning_client
```

Click **Connect & Enter Reference Realm** once. The application drives the one
complete `StartEntry` operation, shows each sanitized session stage, then renders
the project-owned placeholder at the real Entry Anchor after `MovementReady`.
Realm-observed and Rendered Pose are labelled separately even when they
coincide at entry. Submitted Pose becomes available only after the client
writes a movement frame. Camera orbit, zoom, focus, and window controls
remain available throughout entry.

Run the reset-scoped render proof for this live path:

```sh
scripts/live-diagnostic-world.sh
```

## Quick start: Authenticated realm discovery

Start and verify the local Reference Realm first, then run the serial headless gate:

```sh
infra/azerothcore/realm up
scripts/live-realm-discovery.sh
```

The gate acquires a repository-scoped lock, checks realm health, runs the production `client_session` worker with the ignored `0600` fixture credentials, and checks health again. A pass reports only sanitized semantics:

```text
realm discovery: PASS realm=1 name=Miazcore Reference Realm build=12340 endpoint=127.0.0.1:8085 semantic_events=8 disconnected=true
```

The worker sends `StartEntry` only through the engine-independent harness. It authenticates the login connection, selects and verifies the realm, closes the login socket, and stops. It does not connect to `127.0.0.1:8085`, select a character, or alter the offline Bevy UI.

The committed fixture corpus under `crates/client_protocol/tests/fixtures/v1/` contains only synthetic credentials, entropy, keys, and manually specified frames. Every payload has a versioned manifest with build, direction, opcode, semantics, length, SHA-256, provenance, and upstream pin. Live credentials, session keys, and authenticated captures are forbidden.

## Quick start: Authenticated character selection

With the Reference Realm running, execute the serial live gate:

```sh
scripts/live-character-selection.sh
```

The gate holds the same repository-scoped realm lock, restores the label-scoped realm state while preserving the server-data cache, and checks layered health before and after. It runs the two non-destructive negative probes first, followed by one successful production session:

- exact `Miaztest` selection must authenticate both sockets and end disconnected without player login;
- a temporary nonexistent account must fail as `Authentication`; and
- valid credentials plus `Miazmissing` must fail as `Configuration`.

The worker decrypts only world headers; packet bodies remain plaintext according to the build-12340 protocol. It reads every unknown packet as a complete bounded frame before skipping it, so the directional ciphers remain aligned. Character selection still stops before `CMSG_PLAYER_LOGIN` and sends no movement.

## Quick start: Movement-ready world entry

Run the next serial live gate against the reset-scoped Reference Realm:

```sh
scripts/live-movement-ready.sh
```

This production session selects `Miaztest`, sends `CMSG_PLAYER_LOGIN`, validates
the Entry Anchor against the selected character and authoritative self create,
retains the realm-provided run speed, and completes time and no-flight
acknowledgements. It must emit `MovementReady` exactly once, submit no movement,
disconnect cleanly, and leave the realm healthy. This headless gate stops at
readiness; it does not exercise movement or Movement Proof.

### Reference Realm prerequisites

Both hosts need:

- Docker Compose;
- Bash, OpenSSL, and Python 3.11 or newer for the verification scripts;
- about 20 GB of free disk; and
- outbound access to Docker Hub and GitHub Releases.

The pinned AzerothCore containers target `linux/amd64`, so each host needs one more thing to run them.

**macOS:** use Docker Desktop with the **Apple Virtualization Framework** and **Rosetta** enabled. The QEMU-only path crashed the pinned worldserver during the feasibility proof.

**Linux on Apple Silicon:** the 16K-page kernel cannot run those images, even through QEMU or FEX. Build the same locked AzerothCore source natively once:

```sh
infra/azerothcore/realm build-native
```

The build takes 10 to 20 minutes. It uses four compile jobs; set `MIAZCORE_NATIVE_BUILD_JOBS` to change that. `realm` then uses the resulting image, and asks for a new build when the recipe changes.

The rendered gates on Linux also need a Hyprland session, `hyprctl`, and `grim`, which Omarchy includes. During a capture the client window floats at 1280x720. Keep both Pair windows on monitors with the same scale. See [the Linux host decision](.scratch/learning-client/issues/20-accept-on-linux-host.md).

The first bootstrap downloads an approximately 1.2 GB compressed server-data archive and several container images. The extracted data and databases remain in Docker volumes on the local host.

## Quick start: Reference Realm

Run all commands from the repository root.

1. Create the ignored local secrets:

   ```sh
   infra/azerothcore/realm init-secrets
   ```

2. Pull, initialize, provision, and start the realm:

   ```sh
   infra/azerothcore/realm up
   ```

3. Check orchestration, sockets, realm metadata, and the fixture character:

   ```sh
   infra/azerothcore/realm health
   ```

4. Exercise real build-12340 authentication and character enumeration:

   ```sh
   infra/azerothcore/realm smoke
   ```

5. Stop the realm while retaining its state:

   ```sh
   infra/azerothcore/realm down
   ```

After bootstrap, the local fixture is:

| Property | Value |
| --- | --- |
| Realm ID | `1` |
| Realm name | `Miazcore Reference Realm` |
| Client build | `12340` |
| Account | `MIAZTEST` |
| Character | `Miaztest` |
| Login endpoint | `127.0.0.1:3724` |
| World endpoint | `127.0.0.1:8085` |

The generated account password is stored locally in `infra/azerothcore/secrets/fixture-password`. The helper scripts consume it without printing credentials or session material.

## Reference Realm operations

[`infra/azerothcore/realm`](infra/azerothcore/realm) is the supported entry point for the local environment.

| Command | Effect |
| --- | --- |
| `init-secrets` | Creates or retains eight ignored secret files with mode `0600` |
| `build-native` | Builds the locked AzerothCore source for `linux/arm64` and pins the image; required once on Apple Silicon Linux |
| `up` | Validates configuration, pulls locked images, initializes data and databases, provisions the fixture, starts the servers, and runs health checks |
| `health` | Checks Compose state, both host sockets, realm metadata, account state, and the exact fixture character |
| `smoke` | Performs a real SRP6 login, realm discovery, world authentication, and exact single-character enumeration |
| `down` | Stops and removes service containers while retaining database and server-data volumes |
| `reset-state` | Removes only the labeled database volume, preserves downloaded server data, then boots a fresh realm |
| `reset-all` | Removes both labeled volumes, including downloaded server data, then performs a complete bootstrap |

Both reset commands show the exact target volumes and ask for confirmation. Pass `--yes` only when a non-interactive destructive reset is intentional:

```sh
infra/azerothcore/realm reset-state --yes
```

The reset implementation verifies both the project label and the expected volume-kind label before deletion. It refuses mismatched or unlabeled volumes.

### Configuration

<!-- Canonical project and endpoint policy from infra/azerothcore/realm and compose.yaml. -->
The Reference Realm uses the fixed Compose project `miazcore-reference-realm`. The launcher rejects `MIAZCORE_COMPOSE_PROJECT` and `MIAZCORE_REALM_ADDRESS` overrides, including in `.env`. Only the login and world ports are published, both on `127.0.0.1`. MySQL stays on the private Compose network. Do not run live gates concurrently from separate checkouts: they address the same Compose project.

### Secrets

`init-secrets` creates these ignored files under `infra/azerothcore/secrets/`:

- `database-password`
- `database-root-password`
- `fixture-account`
- `fixture-password`
- `fixture-pair-a-account` and `fixture-pair-a-password`
- `fixture-pair-b-account` and `fixture-pair-b-password`

The committed Compose file refers only to the filenames. Never commit their contents. See the [secrets notes](infra/azerothcore/secrets/README.md) for the exact boundary.

### Reproducibility

The repository does not vendor or fork AzerothCore. [`infra/azerothcore/artifacts.lock`](infra/azerothcore/artifacts.lock) records:

- the upstream AzerothCore source commit used to produce the server images;
- exact image digests for MySQL, authserver, worldserver, database import, and client data; and
- the exact server-data URL, size, and SHA-256 checksum.

All AzerothCore entries should be updated atomically. Runtime databases, downloaded server data, secrets, and generated server configuration remain outside Git.

## Explore the disposable prototypes

The prototypes capture design and feasibility evidence. They are useful for understanding the target, but their code must not be promoted into the production client.

### Diagnostic World-entry browser mock

From the repository root:

```sh
python3 -m http.server 4173 --directory .scratch/learning-client/prototypes/diagnostic-world-entry
```

Open <http://localhost:4173/>. The selected viewport-first cockpit demonstrates scripted connection states, `WASD` movement, orbit/zoom controls, Rendered/Submitted/Realm-observed pose diagnostics, and correction feedback.

Read its [prototype notes](.scratch/learning-client/prototypes/diagnostic-world-entry/README.md) before using it as a design reference.

### Bevy shell and platform proof

The Bevy prototype is a separate Rust workspace. Run it from its directory:

```sh
cd .scratch/learning-client/prototypes/bevy-shell-platform
cargo run --locked
```

Move with `WASD`, orbit with the arrow keys or left-mouse drag, and zoom with `Q`/`E`.

Run its engine-free scripted tests:

```sh
cargo test --locked
```

Produce the native Metal render proof and exit automatically:

```sh
WGPU_BACKEND=metal cargo run --locked -- --proof-output artifacts/macos-shell.png
```

From macOS, compile-check the library, binary, and tests for Windows MSVC:

```sh
CC_x86_64_pc_windows_msvc=clang \
  cargo check --locked --all-targets --target x86_64-pc-windows-msvc
```

That command proves target compilation only. It does not link or run a Windows executable. A real Windows build, test, and render check remains required before Windows becomes an accepted runtime platform. See the [Bevy proof notes](.scratch/learning-client/prototypes/bevy-shell-platform/README.md) for details.

## Network and movement contract

The client targets the AzerothCore-compatible Wrath of the Lich King 3.3.5a protocol for build 12340. Login and world connections are separate ordered TCP state machines.

The minimum world-entry path includes:

1. SRP6 login authentication;
2. **complete:** authenticated realm discovery through the headless production worker;
3. world-session authentication with encrypted headers;
4. exact fixture-character enumeration and login;
5. world verification, time synchronization, and no-flight synchronization;
6. bounded decoding of the authoritative self `CreateObject2` update;
7. server-derived run speed; and
8. ground-movement start, heartbeat, and stop frames.

The protocol layer owns an AzerothCore-specific movement codec because an upstream message-library representation differs from the server layout in two important details: `fall_time` is a `u32`, and pitch/transport trigonometric fields use AzerothCore's ordering.

The initial movement model is intentionally small:

- heading-aligned planar movement;
- local prediction at 60 Hz;
- network heartbeat at 10 Hz while moving;
- lossless start and stop transitions;
- a five-metre prediction envelope;
- the run speed received from the realm; and
- immediate movement halt on transmission failure.

AzerothCore does not send an ordinary movement acknowledgement back to the moving player. The authoritative proof is therefore persistence: move by at least 2 metres, submit the final pose, save/logout, reconnect, and observe the same map within 0.25 metres of the submitted position.

The detailed contracts live in the [learning-client decision index](.scratch/learning-client/map.md).

## Verification contract

A release candidate for the World-entry Slice must pass four independent gates on the same clean candidate:

1. **Deterministic core:** codec, crypto, framing, session-transition, queue-pressure, malformed-input, redaction, and movement-state tests.
2. **Bevy/platform:** engine-free Bevy tests, locked native build, rendered smoke evidence, and the documented Windows target compile check.
3. **Live Reference Realm:** clean isolated bootstrap followed by authenticated world entry and the persisted-position Movement Proof.
4. **Manual acceptance:** on the same macOS or Linux host, enter the Diagnostic World, verify the intended camera and controls, move smoothly, inspect Rendered/Submitted/Realm-observed diagnostics, and complete a clean disconnect.

Evidence is retained as one hashed, redacted bundle. Hidden retries are not allowed: attempts and failures remain visible so a later pass cannot erase the diagnostic history.

## Implementation route

The production client grows through eight cumulative capability slices:

1. **complete:** offline production scaffold and Diagnostic World;
2. authenticated realm discovery;
3. authenticated character selection;
4. movement-ready world-entry protocol handling;
5. live Diagnostic World entry;
6. predicted and submitted movement;
7. persisted Movement Proof and recovery behavior; and
8. full four-gate acceptance hardening.

Each slice keeps the engine-independent boundary intact and admits only work required by its exit condition. The detailed dependency and scope gates are recorded in [the implementation-slices decision](.scratch/learning-client/issues/09-define-implementation-slices.md).

## Repository layout

```text
.
├── Cargo.toml                         Production Rust workspace
├── Cargo.lock                         Exact transitive dependency lock
├── rust-toolchain.toml                Rust, component, and target pin
├── crates/
│   ├── client_protocol/               Engine-independent protocol boundary
│   │   └── tests/fixtures/v1/          Synthetic manifested login/crypto corpus
│   ├── client_session/                Configuration, real login worker, and semantic boundary
│   ├── client_bevy/                   Thin Bevy adapter and Diagnostic World
│   └── learning_client/               Composition binary
├── scripts/                            Routine, dependency, render, and platform gates
├── CONTEXT.md                         Project vision and standing constraints
├── docs/
│   └── agents/                        Repository conventions for automation
├── infra/
│   └── azerothcore/                   Runnable local Reference Realm
└── .scratch/
    └── learning-client/
        ├── map.md                     Decision index and destination
        ├── issues/                    Research and architecture records
        ├── research/                  Protocol and feasibility evidence
        └── prototypes/                Disposable browser and Bevy proofs
```

Production code lives in the root Cargo workspace. The scratch prototypes remain deliberately isolated so their shortcuts cannot become accidental architecture.

## Scope boundaries

The World-entry Slice includes one local realm, one pre-provisioned account and character, a project-owned placeholder scene, a single controlled avatar, diagnostics, and enough protocol support to prove persisted movement.

It intentionally excludes:

- multiplayer behavior or a second simultaneous client;
- Windows runtime acceptance in the first slice;
- Azeroth terrain, art, models, audio, interface, or installed-client data;
- combat, quests, NPC interaction, inventory, chat, social systems, and broad gameplay parity;
- account creation, character creation/management, and multi-realm selection;
- vendoring or maintaining an AzerothCore fork; and
- public distribution or release-readiness work.

The separate Shared-Host Realm Replication milestone is loopback-only. Its tooling runs on macOS and Linux. Windows runtime, LAN, and broader multiplayer still require their own acceptance gates.

## Further reading

- [Project context](CONTEXT.md)
- [Learning Client decision index](.scratch/learning-client/map.md)
- [Reference Realm operations](infra/azerothcore/README.md)
- [Reference Realm artifact lock](infra/azerothcore/artifacts.lock)

## Project boundary and provenance

This repository is for private learning use and currently declares no top-level software license. AzerothCore is an external open-source project: its source is not included here, and its locked container artifacts retain their own upstream licensing and provenance. Any future redistribution requires a separate review of project code, third-party dependencies, assets, trademarks, and upstream license obligations.
