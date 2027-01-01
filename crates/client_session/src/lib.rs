//! Engine-independent application/session boundary for the Learning Client.

mod api;
mod boundary;
mod character;
mod config;
mod headless;
mod machine;
mod movement;
mod movement_ready;
mod offline;
mod realm;
mod runtime;
mod visual_diagnostics;

#[cfg(test)]
mod replication_harness;

pub use api::{
    ClientEvent, ClientEventKind, ClientFailure, ClientPhase, ClientSnapshot, CommandKind,
    ControlCommand, CorrectionTarget, DiscoveredRealm, EntryStage, FailureCategory, IdentityError,
    MovementIntent, MovementIntentError, MovementProofEvidence, PoseSource, ProofStage,
    QueueCounters, Recovery, RecoveryAction, RemoteAvatarChange, RemoteAvatarFaultCategory,
    RemoteAvatarId, RemoteAvatarRemovalSource, RemoteAvatarSnapshot, SanitizedIdentity,
    SanitizedText, SelectedCharacter, SemanticDiagnostic, WorldPose,
};
pub use boundary::BoundaryError;
pub use character::{CharacterSelectionEvidence, CharacterSelectionSession};
pub use config::{
    ClientConfig, ClientConfigSpec, ConfigError, CredentialFileKind, CredentialFileProblem,
    CredentialPaths, LoadedClientConfig,
};
pub use movement_ready::{LiveDiagnosticSession, MovementReadyEvidence, MovementReadySession};
pub use offline::OfflineSession;
pub use realm::{RealmDiscoveryEvidence, RealmDiscoverySession};
pub use visual_diagnostics::VisualDiagnosticsSession;

/// Lossless semantic control operations wait in a bounded FIFO of this size.
pub const CONTROL_CAPACITY: usize = 16;

/// Lossless semantic events wait in a bounded FIFO of this size.
pub const EVENT_CAPACITY: usize = 64;
