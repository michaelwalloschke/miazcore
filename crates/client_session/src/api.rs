use std::{error::Error, fmt, net::SocketAddr};

/// A scalar pose expressed in the Learning Client's engine-independent world vocabulary.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct WorldPose {
    pub map_id: u32,
    pub east: f32,
    pub north: f32,
    pub elevation: f32,
    pub orientation: f32,
}

impl WorldPose {
    #[must_use]
    pub const fn origin(map_id: u32) -> Self {
        Self {
            map_id,
            east: 0.0,
            north: 0.0,
            elevation: 0.0,
            orientation: 0.0,
        }
    }
}

/// Validation failure for a value allowed to cross the sanitized application boundary.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum IdentityError {
    Empty,
    TooLong,
    ControlCharacter,
    NonFinite,
}

impl fmt::Display for IdentityError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Empty => formatter.write_str("value must not be empty"),
            Self::TooLong => formatter.write_str("value exceeds the diagnostic length limit"),
            Self::ControlCharacter => {
                formatter.write_str("value contains a forbidden control character")
            }
            Self::NonFinite => formatter.write_str("value contains a non-finite coordinate"),
        }
    }
}

impl Error for IdentityError {}

/// Text that has passed the boundary's diagnostic-safety checks.
#[derive(Clone, Eq, Hash, PartialEq)]
pub struct SanitizedText(String);

impl SanitizedText {
    const MAX_LEN: usize = 160;

    /// Validate text before it crosses the application boundary.
    ///
    /// # Errors
    ///
    /// Returns an error when the value is empty, too long, or contains control characters.
    pub(crate) fn new(value: impl Into<String>) -> Result<Self, IdentityError> {
        let value = value.into();
        if value.trim().is_empty() {
            return Err(IdentityError::Empty);
        }
        if value.chars().count() > Self::MAX_LEN {
            return Err(IdentityError::TooLong);
        }
        if value.chars().any(char::is_control) {
            return Err(IdentityError::ControlCharacter);
        }
        Ok(Self(value))
    }

    pub(crate) fn from_static(value: &'static str) -> Self {
        Self(value.to_owned())
    }

    #[must_use]
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl fmt::Debug for SanitizedText {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter
            .debug_tuple("SanitizedText")
            .field(&self.0)
            .finish()
    }
}

impl fmt::Display for SanitizedText {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(&self.0)
    }
}

/// Non-secret identity projected into Bevy and diagnostics.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct SanitizedIdentity {
    realm_id: u32,
    realm_name: SanitizedText,
    character_name: SanitizedText,
    client_build: u16,
}

impl SanitizedIdentity {
    /// Construct the non-secret identity projected into diagnostics.
    ///
    /// # Errors
    ///
    /// Returns an error when either displayed name fails diagnostic sanitization.
    pub fn new(
        realm_id: u32,
        realm_name: impl Into<String>,
        character_name: impl Into<String>,
        client_build: u16,
    ) -> Result<Self, IdentityError> {
        Ok(Self {
            realm_id,
            realm_name: SanitizedText::new(realm_name)?,
            character_name: SanitizedText::new(character_name)?,
            client_build,
        })
    }

    #[must_use]
    pub const fn realm_id(&self) -> u32 {
        self.realm_id
    }

    #[must_use]
    pub fn realm_name(&self) -> &str {
        self.realm_name.as_str()
    }

    #[must_use]
    pub fn character_name(&self) -> &str {
        self.character_name.as_str()
    }

    #[must_use]
    pub const fn client_build(&self) -> u16 {
        self.client_build
    }
}

/// Sanitized result of authenticated realm discovery.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct DiscoveredRealm {
    realm_id: u32,
    realm_name: SanitizedText,
    client_build: u16,
    endpoint: SocketAddr,
}

impl DiscoveredRealm {
    pub(crate) fn new(
        realm_id: u32,
        realm_name: impl Into<String>,
        client_build: u16,
        endpoint: SocketAddr,
    ) -> Result<Self, IdentityError> {
        Ok(Self {
            realm_id,
            realm_name: SanitizedText::new(realm_name)?,
            client_build,
            endpoint,
        })
    }

    #[must_use]
    pub const fn realm_id(&self) -> u32 {
        self.realm_id
    }

    #[must_use]
    pub fn realm_name(&self) -> &str {
        self.realm_name.as_str()
    }

    #[must_use]
    pub const fn client_build(&self) -> u16 {
        self.client_build
    }

    #[must_use]
    pub const fn endpoint(&self) -> SocketAddr {
        self.endpoint
    }
}

pub(crate) struct SelectedCharacterFields {
    pub guid: u64,
    pub name: String,
    pub race: u8,
    pub class: u8,
    pub gender: u8,
    pub level: u8,
    pub area_id: u32,
    pub map_id: u32,
    pub position: [f32; 3],
}

/// Sanitized result of exact configured-character selection.
#[derive(Clone, Debug, PartialEq)]
pub struct SelectedCharacter {
    guid: u64,
    name: SanitizedText,
    race: u8,
    class: u8,
    gender: u8,
    level: u8,
    area_id: u32,
    map_id: u32,
    position: [f32; 3],
}

impl SelectedCharacter {
    pub(crate) fn new(fields: SelectedCharacterFields) -> Result<Self, IdentityError> {
        if !fields
            .position
            .iter()
            .all(|coordinate| coordinate.is_finite())
        {
            return Err(IdentityError::NonFinite);
        }
        Ok(Self {
            guid: fields.guid,
            name: SanitizedText::new(fields.name)?,
            race: fields.race,
            class: fields.class,
            gender: fields.gender,
            level: fields.level,
            area_id: fields.area_id,
            map_id: fields.map_id,
            position: fields.position,
        })
    }

    #[must_use]
    pub const fn guid(&self) -> u64 {
        self.guid
    }

    #[must_use]
    pub fn name(&self) -> &str {
        self.name.as_str()
    }

    #[must_use]
    pub const fn race(&self) -> u8 {
        self.race
    }

    #[must_use]
    pub const fn class(&self) -> u8 {
        self.class
    }

    #[must_use]
    pub const fn gender(&self) -> u8 {
        self.gender
    }

    #[must_use]
    pub const fn level(&self) -> u8 {
        self.level
    }

    #[must_use]
    pub const fn area_id(&self) -> u32 {
        self.area_id
    }

    #[must_use]
    pub const fn map_id(&self) -> u32 {
        self.map_id
    }

    #[must_use]
    pub const fn position(&self) -> [f32; 3] {
        self.position
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum EntryStage {
    LoginConnection,
    LoginAuthentication,
    RealmSelection,
    WorldAuthentication,
    CharacterSelection,
    Bootstrap,
    ControlSynchronization,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum ProofStage {
    SavingLogout,
    WaitingOffline,
    Reconnecting,
    Comparing,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum FailureCategory {
    Configuration,
    Authentication,
    Transport,
    ProtocolIncompatibility,
    UnsupportedSelfControl,
    Timeout,
    InternalBackpressure,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum RecoveryAction {
    FixConfiguration,
    CheckCredentials,
    CheckReferenceRealm,
    RetryExplicitly,
    RestartClient,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Recovery {
    pub category: FailureCategory,
    pub action: RecoveryAction,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum ClientPhase {
    Offline,
    Entering(EntryStage),
    MovementReady,
    ProvingMovement(ProofStage),
    Failed(Recovery),
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CommandKind {
    StartEntry,
    BeginMovementProof,
    MovementTransition,
    AdvanceVisualDiagnostics,
    Disconnect,
    RetryEntry,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum ControlCommand {
    StartEntry,
    BeginMovementProof,
    /// Internal deterministic driver for the repository-owned persistence proof.
    ScriptedMovementProofStart,
    MovementTransition {
        engaged: bool,
    },
    /// Perform the next step of the scripted, network-free diagnostics run.
    AdvanceVisualDiagnostics,
    Disconnect,
    /// Saving logout without a persistence comparison or reconnect.
    CleanLogout,
    RetryEntry,
}

impl ControlCommand {
    #[must_use]
    pub const fn kind(self) -> CommandKind {
        match self {
            Self::StartEntry => CommandKind::StartEntry,
            Self::BeginMovementProof => CommandKind::BeginMovementProof,
            Self::ScriptedMovementProofStart | Self::MovementTransition { .. } => {
                CommandKind::MovementTransition
            }
            Self::AdvanceVisualDiagnostics => CommandKind::AdvanceVisualDiagnostics,
            Self::Disconnect | Self::CleanLogout => CommandKind::Disconnect,
            Self::RetryEntry => CommandKind::RetryEntry,
        }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum MovementIntentError {
    NonFinite,
}

impl fmt::Display for MovementIntentError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str("movement intent must contain finite values")
    }
}

impl Error for MovementIntentError {}

/// Latest replaceable planar movement intent in world coordinates.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct MovementIntent {
    east: f32,
    north: f32,
    engaged: bool,
}

impl MovementIntent {
    #[must_use]
    pub const fn idle() -> Self {
        Self {
            east: 0.0,
            north: 0.0,
            engaged: false,
        }
    }

    /// Normalize a finite planar direction without allowing its magnitude to exceed one.
    ///
    /// # Errors
    ///
    /// Returns an error when either component is not finite.
    pub fn planar(east: f32, north: f32) -> Result<Self, MovementIntentError> {
        if !east.is_finite() || !north.is_finite() {
            return Err(MovementIntentError::NonFinite);
        }
        let length = east.hypot(north);
        if length <= f32::EPSILON {
            return Ok(Self::idle());
        }
        let scale = length.max(1.0);
        Ok(Self {
            east: east / scale,
            north: north / scale,
            engaged: true,
        })
    }

    #[must_use]
    pub const fn east(self) -> f32 {
        self.east
    }

    #[must_use]
    pub const fn north(self) -> f32 {
        self.north
    }

    #[must_use]
    pub const fn engaged(self) -> bool {
        self.engaged
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct ClientFailure {
    category: FailureCategory,
    stage: SanitizedText,
    context: SanitizedText,
    recommended_recovery: RecoveryAction,
}

impl ClientFailure {
    pub(crate) fn new(
        category: FailureCategory,
        stage: &'static str,
        context: &'static str,
        recommended_recovery: RecoveryAction,
    ) -> Self {
        Self {
            category,
            stage: SanitizedText::from_static(stage),
            context: SanitizedText::from_static(context),
            recommended_recovery,
        }
    }

    #[must_use]
    pub const fn category(&self) -> FailureCategory {
        self.category
    }

    #[must_use]
    pub fn stage(&self) -> &str {
        self.stage.as_str()
    }

    #[must_use]
    pub fn context(&self) -> &str {
        self.context.as_str()
    }

    #[must_use]
    pub const fn recommended_recovery(&self) -> RecoveryAction {
        self.recommended_recovery
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PoseSource {
    EntryObservation,
    MovementWrite,
    ReconnectObservation,
    Correction,
}

/// Sanitized, protocol-visible evidence for the deliberately narrow persisted
/// movement proof.  The expected pose is frozen at the submitted stop; only a
/// fresh `SMSG_LOGIN_VERIFY_WORLD` can populate `observed`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MovementProofEvidence {
    pub expected: WorldPose,
    pub observed: Option<WorldPose>,
    pub tolerance_metres: f32,
}

impl MovementProofEvidence {
    #[must_use]
    pub fn delta_metres(self) -> Option<f32> {
        let observed = self.observed?;
        if observed.map_id != self.expected.map_id {
            return None;
        }
        Some(
            (observed.east - self.expected.east)
                .hypot(observed.north - self.expected.north)
                .hypot(observed.elevation - self.expected.elevation),
        )
    }

    #[must_use]
    pub fn passed(self) -> bool {
        self.delta_metres()
            .is_some_and(|delta| delta <= self.tolerance_metres)
    }
}

/// A deliberately internal-to-the-learning-client correction input.
///
/// This represents scripted test evidence only.  It is not a claim that the
/// Reference Realm accepted, persisted, or even transmitted this pose.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CorrectionTarget {
    pose: WorldPose,
}

/// The only identity retained for a selected remote Realm player.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct RemoteAvatarId(u64);

impl RemoteAvatarId {
    /// Construct an identity from a non-zero Realm GUID.
    #[must_use]
    pub const fn from_realm_guid(guid: u64) -> Option<Self> {
        if guid == 0 { None } else { Some(Self(guid)) }
    }

    #[must_use]
    pub const fn realm_guid(self) -> u64 {
        self.0
    }

    /// Stable display-only identifier; it is not a character name or model key.
    #[must_use]
    pub fn display_shorthand(self) -> String {
        format!("{:016x}", self.0)
    }
}

/// The source of a normal Remote Avatar removal.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum RemoteAvatarRemovalSource {
    DestroyObject,
    OutOfRange,
}

/// Redacted reason why an accepted Remote Avatar can no longer be represented.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum RemoteAvatarFaultCategory {
    InvalidPose,
    UnsupportedMovement,
    InconsistentLifecycle,
}

/// One lossless semantic Remote Avatar transition.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum RemoteAvatarChange {
    Created {
        id: RemoteAvatarId,
        realm_observed_pose: WorldPose,
    },
    Updated {
        id: RemoteAvatarId,
        realm_observed_pose: WorldPose,
    },
    Removed {
        id: RemoteAvatarId,
        source: RemoteAvatarRemovalSource,
    },
    Faulted {
        id: RemoteAvatarId,
        category: RemoteAvatarFaultCategory,
    },
}

/// Latest immutable remote Realm observation, keyed only by Realm GUID.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct RemoteAvatarSnapshot {
    pub id: RemoteAvatarId,
    pub realm_observed_pose: WorldPose,
    pub source_sequence: u64,
}

impl CorrectionTarget {
    #[must_use]
    pub const fn scripted(pose: WorldPose) -> Self {
        Self { pose }
    }

    #[must_use]
    pub const fn pose(self) -> WorldPose {
        self.pose
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum ClientEventKind {
    PhaseChanged {
        phase: ClientPhase,
    },
    IdentityConfigured {
        identity: SanitizedIdentity,
    },
    RealmDiscovered {
        realm: DiscoveredRealm,
    },
    CharacterSelected {
        character: SelectedCharacter,
    },
    PoseObserved {
        source: PoseSource,
        pose: WorldPose,
    },
    MovementSubmitted {
        pose: WorldPose,
        stopped: bool,
    },
    /// The complete clean-logout request was written, not merely queued.
    CleanLogoutRequestSubmitted,
    ScriptedCorrection {
        target: CorrectionTarget,
    },
    RemoteAvatar {
        change: RemoteAvatarChange,
    },
    CommandRejected {
        command: CommandKind,
        failure: ClientFailure,
    },
    Disconnected,
}

#[derive(Clone, Debug, PartialEq)]
pub struct ClientEvent {
    pub sequence: u64,
    pub kind: ClientEventKind,
}

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub struct QueueCounters {
    pub control_queued: usize,
    pub event_queued: usize,
    pub movement_revision: u64,
    pub snapshot_revision: u64,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct SemanticDiagnostic {
    sequence: u64,
    message: SanitizedText,
}

impl SemanticDiagnostic {
    pub(crate) fn new(sequence: u64, message: &'static str) -> Self {
        Self {
            sequence,
            message: SanitizedText::from_static(message),
        }
    }

    pub(crate) fn from_failure(sequence: u64, failure: &ClientFailure) -> Self {
        Self {
            sequence,
            message: failure.context.clone(),
        }
    }

    #[must_use]
    pub const fn sequence(&self) -> u64 {
        self.sequence
    }

    #[must_use]
    pub fn message(&self) -> &str {
        self.message.as_str()
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct ClientSnapshot {
    pub identity: SanitizedIdentity,
    pub phase: ClientPhase,
    pub discovered_realm: Option<DiscoveredRealm>,
    pub selected_character: Option<SelectedCharacter>,
    pub entry_anchor: Option<WorldPose>,
    pub predicted_pose: Option<WorldPose>,
    pub submitted_pose: Option<WorldPose>,
    /// Whether the latest submitted movement frame was an explicit stop.
    pub submitted_pose_is_stopped: bool,
    pub realm_observed_pose: Option<WorldPose>,
    pub correction_target: Option<CorrectionTarget>,
    pub remote_avatar: Option<RemoteAvatarSnapshot>,
    pub remote_avatar_invalidated_through: u64,
    pub movement_proof: Option<MovementProofEvidence>,
    pub run_speed: Option<f32>,
    pub queue_counters: QueueCounters,
    pub latest_failure: Option<ClientFailure>,
    pub diagnostics: Vec<SemanticDiagnostic>,
}

impl ClientSnapshot {
    #[must_use]
    pub fn offline(identity: SanitizedIdentity) -> Self {
        Self {
            identity,
            phase: ClientPhase::Offline,
            discovered_realm: None,
            selected_character: None,
            entry_anchor: None,
            predicted_pose: None,
            submitted_pose: None,
            submitted_pose_is_stopped: false,
            realm_observed_pose: None,
            correction_target: None,
            remote_avatar: None,
            remote_avatar_invalidated_through: 0,
            movement_proof: None,
            run_speed: None,
            queue_counters: QueueCounters::default(),
            latest_failure: None,
            diagnostics: vec![SemanticDiagnostic::new(
                1,
                "Offline presentation source active",
            )],
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{
        ClientEvent, ClientEventKind, ClientFailure, ClientPhase, ClientSnapshot, CommandKind,
        ControlCommand, DiscoveredRealm, EntryStage, FailureCategory, IdentityError,
        MovementIntent, MovementIntentError, PoseSource, ProofStage, Recovery, RecoveryAction,
        SanitizedIdentity, SanitizedText, SelectedCharacter, SelectedCharacterFields,
        SemanticDiagnostic, WorldPose,
    };
    use crate::{
        BoundaryError, ConfigError, CredentialFileKind, CredentialFileProblem, QueueCounters,
    };

    #[test]
    fn sanitized_text_rejects_empty_long_and_control_values() {
        assert!(SanitizedText::new("   ").is_err());
        assert!(SanitizedText::new("x".repeat(161)).is_err());
        assert!(SanitizedText::new("line\nbreak").is_err());
        assert_eq!(SanitizedText::new("Miaztest").unwrap().as_str(), "Miaztest");
    }

    #[test]
    fn movement_intent_normalizes_and_rejects_non_finite_values() {
        assert_eq!(
            MovementIntent::planar(0.0, 0.0).unwrap(),
            MovementIntent::idle()
        );
        let intent = MovementIntent::planar(3.0, 4.0).unwrap();
        assert!((intent.east() - 0.6).abs() < f32::EPSILON);
        assert!((intent.north() - 0.8).abs() < f32::EPSILON);
        assert!(intent.engaged());
        assert!(MovementIntent::planar(f32::NAN, 0.0).is_err());
    }

    #[test]
    fn every_public_semantic_format_is_structurally_secret_free() {
        let identity =
            SanitizedIdentity::new(1, "Miazcore Reference Realm", "Miaztest", 12_340).unwrap();
        let pose = WorldPose {
            map_id: 0,
            east: 1.0,
            north: 2.0,
            elevation: 3.0,
            orientation: 4.0,
        };
        let failure = ClientFailure::new(
            FailureCategory::Configuration,
            "offline",
            "network capability deferred",
            RecoveryAction::RestartClient,
        );
        let events = semantic_events(&identity, &failure, pose);
        let discovered = DiscoveredRealm::new(
            1,
            "Miazcore Reference Realm",
            12_340,
            "127.0.0.1:8085".parse().unwrap(),
        )
        .unwrap();
        let selected = SelectedCharacter::new(SelectedCharacterFields {
            guid: 0x1234,
            name: "Miaztest".to_owned(),
            race: 1,
            class: 1,
            gender: 0,
            level: 80,
            area_id: 1,
            map_id: 0,
            position: [1.25, -2.5, 3.75],
        })
        .unwrap();
        let snapshot = populated_snapshot(
            identity.clone(),
            discovered,
            selected,
            failure.clone(),
            pose,
        );

        let values = [
            format!(
                "{:?}",
                [
                    ControlCommand::StartEntry,
                    ControlCommand::BeginMovementProof,
                    ControlCommand::Disconnect,
                    ControlCommand::RetryEntry,
                ]
            ),
            format!("{events:?}"),
            format!("{snapshot:?}"),
            format!("{:?}", snapshot.diagnostics),
            public_phase_formats(),
            public_error_formats(),
            format!(
                "{} {} {} {} {} {} {} {} {}",
                failure.category() as u8,
                failure.stage(),
                failure.context(),
                failure.recommended_recovery() as u8,
                identity.realm_id(),
                identity.realm_name(),
                identity.character_name(),
                identity.client_build(),
                snapshot.diagnostics[0].message(),
            ),
        ];

        for formatted in values {
            assert!(!formatted.contains("never-print-this-password"));
            assert!(!formatted.contains("never-print-this-session-key"));
        }
    }

    fn semantic_events(
        identity: &SanitizedIdentity,
        failure: &ClientFailure,
        pose: WorldPose,
    ) -> Vec<ClientEvent> {
        [
            ClientEventKind::PhaseChanged {
                phase: ClientPhase::Offline,
            },
            ClientEventKind::IdentityConfigured {
                identity: identity.clone(),
            },
            ClientEventKind::RealmDiscovered {
                realm: DiscoveredRealm::new(
                    1,
                    "Miazcore Reference Realm",
                    12_340,
                    "127.0.0.1:8085".parse().unwrap(),
                )
                .unwrap(),
            },
            ClientEventKind::CharacterSelected {
                character: SelectedCharacter::new(SelectedCharacterFields {
                    guid: 0x1234,
                    name: "Miaztest".to_owned(),
                    race: 1,
                    class: 1,
                    gender: 0,
                    level: 80,
                    area_id: 1,
                    map_id: 0,
                    position: [1.25, -2.5, 3.75],
                })
                .unwrap(),
            },
            ClientEventKind::PoseObserved {
                source: PoseSource::EntryObservation,
                pose,
            },
            ClientEventKind::MovementSubmitted {
                pose,
                stopped: true,
            },
            ClientEventKind::CommandRejected {
                command: CommandKind::StartEntry,
                failure: failure.clone(),
            },
            ClientEventKind::Disconnected,
        ]
        .into_iter()
        .enumerate()
        .map(|(index, kind)| ClientEvent {
            sequence: u64::try_from(index).unwrap(),
            kind,
        })
        .collect()
    }

    fn populated_snapshot(
        identity: SanitizedIdentity,
        discovered: DiscoveredRealm,
        selected: SelectedCharacter,
        failure: ClientFailure,
        pose: WorldPose,
    ) -> ClientSnapshot {
        let mut snapshot = ClientSnapshot::offline(identity);
        snapshot.discovered_realm = Some(discovered);
        snapshot.selected_character = Some(selected);
        snapshot.entry_anchor = Some(pose);
        snapshot.predicted_pose = Some(pose);
        snapshot.submitted_pose = Some(pose);
        snapshot.realm_observed_pose = Some(pose);
        snapshot.run_speed = Some(7.0);
        snapshot.queue_counters = QueueCounters {
            control_queued: 1,
            event_queued: 2,
            movement_revision: 3,
            snapshot_revision: 4,
        };
        snapshot.latest_failure = Some(failure);
        snapshot
            .diagnostics
            .push(SemanticDiagnostic::new(2, "safe semantic diagnostic"));
        snapshot
    }

    fn public_phase_formats() -> String {
        format!(
            "{:?}",
            [
                ClientPhase::Offline,
                ClientPhase::Entering(EntryStage::LoginConnection),
                ClientPhase::MovementReady,
                ClientPhase::ProvingMovement(ProofStage::SavingLogout),
                ClientPhase::Failed(Recovery {
                    category: FailureCategory::InternalBackpressure,
                    action: RecoveryAction::RestartClient,
                }),
            ]
        )
    }

    fn public_error_formats() -> String {
        format!(
            "{} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
            IdentityError::Empty,
            IdentityError::TooLong,
            IdentityError::ControlCharacter,
            IdentityError::NonFinite,
            MovementIntentError::NonFinite,
            BoundaryError::ControlBackpressure,
            BoundaryError::EventBackpressure,
            BoundaryError::InputGated,
            BoundaryError::WorkerStopped,
            BoundaryError::WorkerPanicked,
            ConfigError::InvalidIdentity(IdentityError::Empty),
            ConfigError::UnsupportedBuild {
                configured: 1,
                required: 12_340,
            },
            ConfigError::NonLoopbackEndpoint,
            ConfigError::InvalidTimeout,
            ConfigError::DuplicateCredentialPath,
            ConfigError::CredentialFile {
                kind: CredentialFileKind::Password,
                problem: CredentialFileProblem::InvalidCharacters,
            },
        )
    }
}
