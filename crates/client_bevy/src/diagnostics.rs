use std::fmt::Write as _;

use bevy::prelude::*;
use client_session::{ClientEventKind, ClientPhase, EntryStage};

use crate::{
    ClientScheduleSet, DiagnosticMode, DiagnosticView, SessionBridge,
    remote_avatar::{RemoteAvatarPresentation, RemoteAvatarPresentationState},
    world::{ActiveCorrection, CorrectionTreatment, DiagnosticPresentation, visible_correction},
};

const INK: Color = Color::srgb(0.93, 0.96, 0.93);
const MUTED: Color = Color::srgb(0.58, 0.65, 0.62);
const CYAN: Color = Color::srgb(0.41, 0.85, 0.86);
const AMBER: Color = Color::srgb(0.94, 0.74, 0.41);
const LIME: Color = Color::srgb(0.71, 0.95, 0.42);
const PANEL: Color = Color::srgba(0.025, 0.042, 0.034, 0.93);

#[derive(Component)]
enum DiagnosticText {
    Header,
    Ladder,
    Inspector,
    Events,
    Acceptance,
    Connect,
}

#[derive(Component)]
struct ConnectEntryAction;

#[derive(Debug, Default, Resource)]
struct ConnectActionFeedback(Option<&'static str>);

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum DisplayPhase {
    Offline,
    Entering(usize),
    MovementReady,
    Failed,
    Proving,
}

fn display_phase(phase: &ClientPhase) -> DisplayPhase {
    match phase {
        ClientPhase::Offline => DisplayPhase::Offline,
        ClientPhase::Entering(EntryStage::LoginConnection) => DisplayPhase::Entering(1),
        ClientPhase::Entering(EntryStage::LoginAuthentication) => DisplayPhase::Entering(2),
        ClientPhase::Entering(EntryStage::RealmSelection) => DisplayPhase::Entering(3),
        ClientPhase::Entering(EntryStage::WorldAuthentication) => DisplayPhase::Entering(4),
        ClientPhase::Entering(EntryStage::CharacterSelection) => DisplayPhase::Entering(5),
        ClientPhase::Entering(EntryStage::Bootstrap) => DisplayPhase::Entering(6),
        ClientPhase::Entering(EntryStage::ControlSynchronization) => DisplayPhase::Entering(7),
        ClientPhase::MovementReady => DisplayPhase::MovementReady,
        ClientPhase::Failed(_) => DisplayPhase::Failed,
        ClientPhase::ProvingMovement(_) => DisplayPhase::Proving,
    }
}

pub(crate) struct DiagnosticsPlugin;

impl Plugin for DiagnosticsPlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<ConnectActionFeedback>()
            .add_systems(Startup, setup_diagnostics)
            .add_systems(
                Update,
                update_diagnostics
                    .after(crate::remote_avatar::project_remote_avatar)
                    .in_set(ClientScheduleSet::Diagnostics),
            )
            .add_systems(
                Update,
                dispatch_connect_entry.in_set(ClientScheduleSet::Input),
            );
    }
}

#[allow(clippy::too_many_lines)]
fn setup_diagnostics(mut commands: Commands) {
    spawn_text_panel(
        &mut commands,
        DiagnosticText::Header,
        "",
        20.0,
        INK,
        Node {
            position_type: PositionType::Absolute,
            top: px(0),
            left: px(0),
            right: px(0),
            height: px(76),
            padding: UiRect::axes(px(22), px(13)),
            ..default()
        },
    );
    spawn_text_panel(
        &mut commands,
        DiagnosticText::Ladder,
        "",
        13.0,
        MUTED,
        Node {
            position_type: PositionType::Absolute,
            top: px(77),
            bottom: px(174),
            left: px(0),
            width: px(214),
            padding: UiRect::all(px(18)),
            ..default()
        },
    );
    spawn_text_panel(
        &mut commands,
        DiagnosticText::Inspector,
        "",
        12.0,
        INK,
        Node {
            position_type: PositionType::Absolute,
            top: px(77),
            right: px(0),
            bottom: px(174),
            width: px(320),
            padding: UiRect::all(px(18)),
            ..default()
        },
    );
    spawn_text_panel(
        &mut commands,
        DiagnosticText::Events,
        "",
        12.0,
        MUTED,
        Node {
            position_type: PositionType::Absolute,
            left: px(214),
            right: px(360),
            bottom: px(0),
            height: px(173),
            padding: UiRect::all(px(16)),
            ..default()
        },
    );
    spawn_text_panel(
        &mut commands,
        DiagnosticText::Acceptance,
        "",
        12.0,
        LIME,
        Node {
            position_type: PositionType::Absolute,
            right: px(0),
            bottom: px(0),
            width: px(360),
            height: px(173),
            padding: UiRect::all(px(16)),
            ..default()
        },
    );
    commands.spawn((
        Name::new("Connect & Enter Reference Realm action"),
        DiagnosticText::Connect,
        ConnectEntryAction,
        Button,
        Text::new(""),
        TextFont {
            font_size: FontSize::Px(13.0),
            ..default()
        },
        TextColor(INK),
        Node {
            position_type: PositionType::Absolute,
            left: px(18),
            bottom: px(18),
            width: px(178),
            height: px(62),
            padding: UiRect::all(px(10)),
            ..default()
        },
        BackgroundColor(Color::srgba(0.16, 0.38, 0.34, 0.88)),
        ZIndex(11),
    ));
}

fn spawn_text_panel(
    commands: &mut Commands,
    marker: DiagnosticText,
    value: &str,
    font_size: f32,
    color: Color,
    node: Node,
) {
    commands.spawn((
        marker,
        Text::new(value),
        TextFont {
            font_size: FontSize::Px(font_size),
            ..default()
        },
        TextColor(color),
        node,
        BackgroundColor(PANEL),
        ZIndex(10),
    ));
}

fn update_diagnostics(
    view: Res<DiagnosticView>,
    presentation: Res<DiagnosticPresentation>,
    remote_avatar: Res<RemoteAvatarPresentation>,
    feedback: Res<ConnectActionFeedback>,
    mut texts: Query<(&DiagnosticText, &mut Text, &mut TextColor)>,
) {
    let snapshot = view.snapshot();
    for (marker, mut text, mut color) in &mut texts {
        match marker {
            DiagnosticText::Header => {
                text.0 = format!(
                    "{}  /  DIAGNOSTIC WORLD\n{}  /  REALM {}  /  BUILD {}  /  {}",
                    match view.mode {
                        DiagnosticMode::LiveEntry => "REFERENCE REALM",
                        DiagnosticMode::Offline => "OFFLINE",
                        DiagnosticMode::VisualDiagnostics => "SCRIPTED / NO REALM CONNECTION",
                    },
                    snapshot.identity.realm_name(),
                    snapshot.identity.realm_id(),
                    snapshot.identity.client_build(),
                    snapshot.identity.character_name(),
                );
                color.0 = INK;
            }
            DiagnosticText::Ladder => {
                text.0 = format_session_ladder(display_phase(&snapshot.phase), view.mode);
                color.0 = MUTED;
            }
            DiagnosticText::Inspector => {
                let counters = snapshot.queue_counters;
                let rendered = if view.mode.has_session_poses() {
                    format_pose("RENDERED POSE", presentation.rendered_pose())
                } else {
                    format!(
                        "RENDERED / OFFLINE DISPLAY\nspace       {:>7.2}  {:>7.2}",
                        presentation.rendered_planar.x, presentation.rendered_planar.y,
                    )
                };
                let anchor = format_pose("ENTRY ANCHOR", snapshot.entry_anchor);
                let predicted = format_pose("PREDICTED POSE", snapshot.predicted_pose);
                let submitted = format_pose("SUBMITTED POSE", snapshot.submitted_pose);
                let observed = format_pose("REALM-OBSERVED POSE", snapshot.realm_observed_pose);
                let correction = snapshot.correction_target.map_or_else(
                    || "SCRIPTED CORRECTION\nNOT ACTIVE".to_owned(),
                    |target| {
                        let treatment = visible_correction(&presentation, snapshot)
                            .map_or_else(String::new, format_correction_treatment);
                        format_pose(
                            &format!("SCRIPTED CORRECTION{treatment}"),
                            Some(target.pose()),
                        )
                    },
                );
                let mut remote = format_remote_avatar(&remote_avatar.state);
                if let Some(diagnostic) = remote_avatar.last_ingress_diagnostic {
                    let _ = write!(remote, "\nINGRESS {diagnostic}");
                }
                text.0 = format!(
                    "IDENTITY & POSES\n\n{rendered}\n\n{anchor}\n\n{predicted}\n\n{submitted}\n\n{observed}\n\n{correction}\n\n{remote}\n\nRUN SPEED\n{}\n\nBOUNDARY\ncontrol {}/16 events {}/64 intent {}\n\n{}",
                    format_run_speed(snapshot.run_speed, view.mode),
                    counters.control_queued,
                    counters.event_queued,
                    counters.movement_revision,
                    match view.mode {
                        DiagnosticMode::LiveEntry => {
                            "BOUNDED GROUND MOVEMENT\nNo realm acceptance or persistence claim"
                        }
                        DiagnosticMode::Offline => "NO SOCKETS / NO PACKETS",
                        DiagnosticMode::VisualDiagnostics => {
                            "ALL POSES ARE SCRIPTED\nNO SOCKETS / NO PACKETS"
                        }
                    },
                );
                color.0 = if matches!(
                    remote_avatar.state,
                    RemoteAvatarPresentationState::Fault { .. }
                ) {
                    Color::srgb(0.95, 0.32, 0.28)
                } else {
                    CYAN
                };
            }
            DiagnosticText::Events => {
                text.0 = format_event_tail(&view);
                color.0 = MUTED;
            }
            DiagnosticText::Acceptance => {
                let (value, accepted) = format_acceptance(snapshot, view.mode, feedback.0);
                text.0 = value;
                color.0 = if accepted { LIME } else { AMBER };
            }
            DiagnosticText::Connect => {
                let display_phase = display_phase(&snapshot.phase);
                text.0 = format_connect_action(display_phase, view.mode, snapshot);
                let actionable = match view.mode {
                    DiagnosticMode::LiveEntry => {
                        matches!(display_phase, DisplayPhase::Offline | DisplayPhase::Failed)
                    }
                    DiagnosticMode::Offline => false,
                    DiagnosticMode::VisualDiagnostics => true,
                };
                color.0 = if actionable { LIME } else { MUTED };
            }
        }
    }
}

fn format_remote_avatar(state: &RemoteAvatarPresentationState) -> String {
    match state {
        RemoteAvatarPresentationState::Absent => "REMOTE AVATAR\nABSENT".to_owned(),
        RemoteAvatarPresentationState::Present {
            id,
            realm_observed_pose,
            rendered_pose,
            smooth,
        } => format!(
            "REMOTE AVATAR\n{} / PRESENT\nREALM-OBSERVED map {}  {:.2}  {:.2}  {:.2}\nRENDERED map {}  {:.2}  {:.2}  {:.2}\nPROJECTION {}",
            id.display_shorthand(),
            realm_observed_pose.map_id,
            realm_observed_pose.east,
            realm_observed_pose.north,
            realm_observed_pose.elevation,
            rendered_pose.map_id,
            rendered_pose.east,
            rendered_pose.north,
            rendered_pose.elevation,
            if *smooth { "SMOOTH" } else { "SNAP" },
        ),
        RemoteAvatarPresentationState::Fault { id, category } => format!(
            "REMOTE AVATAR FAULT\n{} / {category:?}",
            id.display_shorthand()
        ),
        RemoteAvatarPresentationState::MapContextUnavailable { id } => format!(
            "REMOTE AVATAR\n{} / PROJECTION SNAP / MAP CONTEXT UNAVAILABLE",
            id.display_shorthand()
        ),
    }
}

fn dispatch_connect_entry(
    interactions: Query<&Interaction, (Changed<Interaction>, With<ConnectEntryAction>)>,
    session: Res<SessionBridge>,
    view: Res<DiagnosticView>,
    mut feedback: ResMut<ConnectActionFeedback>,
) {
    for interaction in &interactions {
        if *interaction != Interaction::Pressed || !view.mode.has_session_poses() {
            continue;
        }
        let result = match display_phase(&view.snapshot().phase) {
            DisplayPhase::Offline => session.start_entry(),
            DisplayPhase::Failed => session.retry_entry(),
            DisplayPhase::Entering(_) | DisplayPhase::Proving => {
                continue;
            }
            DisplayPhase::MovementReady if view.is_live_entry() => {
                session.verify_persisted_movement()
            }
            DisplayPhase::MovementReady => session.advance_visual_diagnostics(),
        };
        feedback.0 = result
            .err()
            .map(|_| "ENTRY CONTROL UNAVAILABLE / restart the Diagnostic World and retry");
        if result.is_ok() {
            feedback.0 = None;
        }
    }
}

fn format_pose(label: &str, pose: Option<client_session::WorldPose>) -> String {
    if let Some(pose) = pose {
        format!(
            "{label}\nmap {:>4}  {:>7.2}  {:>7.2}  {:>7.2}",
            pose.map_id, pose.east, pose.north, pose.elevation
        )
    } else {
        format!("{label}\nNOT AVAILABLE / NO REALM EVIDENCE")
    }
}

fn format_correction_treatment(correction: &ActiveCorrection) -> String {
    let treatment = match correction.treatment {
        CorrectionTreatment::Smooth { .. } => "SMOOTH",
        CorrectionTreatment::Snap => "SNAP",
    };
    correction.delta_metres().map_or_else(
        || format!(" / {treatment} map change"),
        |delta| format!(" / {treatment} {delta:.2}m"),
    )
}

fn format_run_speed(run_speed: Option<f32>, mode: DiagnosticMode) -> String {
    let source = if mode.is_live_entry() {
        "realm-provided"
    } else {
        "scripted"
    };
    run_speed.map_or_else(
        || "NOT AVAILABLE / INPUT GATED".to_owned(),
        |speed| format!("{speed:.3} m/s / {source}"),
    )
}

fn format_session_ladder(phase: DisplayPhase, mode: DiagnosticMode) -> String {
    match mode {
        DiagnosticMode::LiveEntry => {}
        DiagnosticMode::Offline => {
            return "SESSION LADDER\n\n>  OFFLINE\n-  LOGIN\n-  REALM SELECTION\n-  WORLD AUTH\n-  CHARACTER\n-  BOOTSTRAP\n-  MOVEMENT READY\n\nOFFLINE PRESENTATION\nNetwork capability is absent."
                .to_owned();
        }
        DiagnosticMode::VisualDiagnostics => {
            return "SCRIPTED STEPS\n\n1  START\nWASD moves\n\n2  SMOOTH CORRECTION\n3m in about 300 ms\n\n3  SNAP CORRECTION\n7m at once\n\n4  VISIBLE FAILURE\nWASD does nothing\n\n5  RETRY\nback to step 1\n\nMagenta ring: target\nMagenta bar: vector\nHidden? RMB orbits"
                .to_owned();
        }
    }
    let active = match phase {
        DisplayPhase::Offline | DisplayPhase::Proving | DisplayPhase::Failed => 0,
        DisplayPhase::Entering(active) => active,
        DisplayPhase::MovementReady => 8,
    };
    let stages = [
        "OFFLINE",
        "LOGIN CONNECT",
        "LOGIN AUTH",
        "REALM SELECTION",
        "WORLD AUTH",
        "CHARACTER",
        "BOOTSTRAP",
        "CONTROL SYNC",
        "MOVEMENT READY",
    ];
    let mut output = String::from("SESSION LADDER\n\n");
    for (index, stage) in stages.iter().enumerate() {
        let marker = if phase == DisplayPhase::Failed {
            if index == 0 { "!" } else { "-" }
        } else if index < active {
            "+"
        } else if index == active {
            ">"
        } else {
            "-"
        };
        let _ = writeln!(output, "{marker}  {stage}");
    }
    output.push_str(
        "\nOne configured entry operation.\nBounded ground movement only; persistence is deferred.",
    );
    output
}

fn format_connect_action(
    phase: DisplayPhase,
    mode: DiagnosticMode,
    snapshot: &client_session::ClientSnapshot,
) -> String {
    match mode {
        DiagnosticMode::LiveEntry => {}
        DiagnosticMode::Offline => return "OFFLINE MODE\nNo realm connection".to_owned(),
        DiagnosticMode::VisualDiagnostics => {
            return match phase {
                DisplayPhase::Offline => "START\nSCRIPTED RUN",
                DisplayPhase::Failed => "RETRY ENTRY\nSCRIPTED RUN",
                _ => "NEXT\nSCRIPTED STEP",
            }
            .to_owned();
        }
    }
    match phase {
        DisplayPhase::Offline => "CONNECT & ENTER\nREFERENCE REALM".to_owned(),
        DisplayPhase::MovementReady => {
            let eligible = snapshot.movement_proof.is_none()
                && snapshot
                    .entry_anchor
                    .zip(snapshot.submitted_pose)
                    .is_some_and(|(anchor, submitted)| {
                        !snapshot
                            .predicted_pose
                            .is_some_and(|predicted| predicted != submitted)
                            && (submitted.east - anchor.east).hypot(submitted.north - anchor.north)
                                >= 2.0
                    });
            if eligible {
                "VERIFY PERSISTED\nMOVEMENT".to_owned()
            } else {
                "MOVE, STOP AT 2m\nTHEN VERIFY".to_owned()
            }
        }
        DisplayPhase::Failed => "RETRY ENTRY\nREFERENCE REALM".to_owned(),
        DisplayPhase::Entering(_) | DisplayPhase::Proving => {
            "ENTERING REFERENCE REALM\nPlease wait".to_owned()
        }
    }
}

fn format_acceptance(
    snapshot: &client_session::ClientSnapshot,
    mode: DiagnosticMode,
    control_feedback: Option<&str>,
) -> (String, bool) {
    // A scripted failure deliberately falls through to the live failure text:
    // that presentation is what the operator has to judge.
    if mode == DiagnosticMode::VisualDiagnostics
        && !matches!(snapshot.phase, ClientPhase::Failed(_))
    {
        return (
            "VISUAL DIAGNOSTICS\n\nThe button performs one step at a time.\nA correction stays visible until you move\nor take the next step.\n\nA scripted run is not realm evidence.".to_owned(),
            false,
        );
    }
    if mode == DiagnosticMode::Offline {
        let offline = snapshot.phase == ClientPhase::Offline;
        return (
            format!(
                "{}  OFFLINE GATE\n\nWASD  display-only movement\nRMB   orbit camera\nWHEEL / Q E   zoom\nARROWS   orbit fallback\n\nSubmitted and Realm-observed poses are unavailable. Their markers remain hidden. No network claim.",
                if offline { "PASS" } else { "WAIT" }
            ),
            offline,
        );
    }
    match display_phase(&snapshot.phase) {
        DisplayPhase::MovementReady => (
            "MOVEMENT READY\n\nWASD  bounded ground movement\nSTOP at least 2m from Entry Anchor\nthen VERIFY PERSISTED MOVEMENT\n\nSubmitted pose is client-written only until a fresh reconnect comparison passes.".to_owned(),
            true,
        ),
        DisplayPhase::Failed => (
            {
                let ClientPhase::Failed(recovery) = &snapshot.phase else {
                    unreachable!("display phase only reports failure for failed snapshots");
                };
                format!(
                "ENTRY FAILED\n\n{:?} / {:?}\n\n{}{}\n\nRETRY ENTRY restarts one complete configured operation.\nInput stays gated. Submitted pose evidence, if present, remains available.{}",
                recovery.category,
                recovery.action,
                snapshot
                    .latest_failure
                    .as_ref()
                    .map_or("No additional diagnostic", client_session::ClientFailure::context),
                snapshot.movement_proof.map_or_else(String::new, |proof| {
                    format!("\n\n{}", format_movement_proof(proof))
                }),
                control_feedback.map_or_else(String::new, |message| format!("\n\n{message}")),
                )
            },
            false,
        ),
        DisplayPhase::Proving => {
            let proof = snapshot.movement_proof;
            let detail = proof.map_or_else(
                || "No proof oracle available".to_owned(),
                format_movement_proof,
            );
            let passed = proof.is_some_and(client_session::MovementProofEvidence::passed);
            (
                format!(
                    "{}\n\n{detail}\n\nInput is frozen; old transport and cipher are discarded before reconnect.",
                    if passed { "PASS  PERSISTED MOVEMENT PROOF" } else { "PERSISTED MOVEMENT PROOF" }
                ),
                passed,
            )
        }
        DisplayPhase::Offline | DisplayPhase::Entering(_) => (
            "WAITING FOR ENTRY\n\nConnect & Enter starts one complete configured operation.\n\nInput stays gated until the realm reaches MovementReady.".to_owned(),
            false,
        ),
    }
}

fn format_movement_proof(proof: client_session::MovementProofEvidence) -> String {
    format!(
        "EXPECTED map {}  {:.2}  {:.2}  {:.2}  heading {:.2}\nOBSERVED {}\nDELTA {} / tolerance {:.2}m\nSOURCE fresh reconnect LOGIN_VERIFY_WORLD",
        proof.expected.map_id,
        proof.expected.east,
        proof.expected.north,
        proof.expected.elevation,
        proof.expected.orientation,
        proof.observed.map_or_else(
            || "waiting".to_owned(),
            |pose| format!(
                "map {}  {:.2}  {:.2}  {:.2}  heading {:.2}",
                pose.map_id, pose.east, pose.north, pose.elevation, pose.orientation
            )
        ),
        proof
            .delta_metres()
            .map_or_else(|| "map mismatch".to_owned(), |delta| format!("{delta:.3}m")),
        proof.tolerance_metres,
    )
}

fn format_event_tail(view: &DiagnosticView) -> String {
    let mut output = String::from("RECENT SEMANTIC EVENTS\n");
    for event in view.recent_events().rev().take(4) {
        let description = match &event.kind {
            ClientEventKind::PhaseChanged { phase } => format!("phase -> {phase:?}"),
            ClientEventKind::IdentityConfigured { identity } => format!(
                "identity -> realm {} / {}",
                identity.realm_id(),
                identity.character_name()
            ),
            ClientEventKind::RealmDiscovered { realm } => format!(
                "realm discovered -> {} / {}",
                realm.realm_id(),
                realm.endpoint()
            ),
            ClientEventKind::CharacterSelected { character } => format!(
                "character selected -> {} / {}",
                character.guid(),
                character.name()
            ),
            ClientEventKind::PoseObserved { source, .. } => format!("pose observed / {source:?}"),
            ClientEventKind::MovementSubmitted { .. } => "movement submitted".to_owned(),
            ClientEventKind::CleanLogoutRequestSubmitted => {
                "clean logout request submitted".to_owned()
            }
            ClientEventKind::ScriptedCorrection { .. } => "scripted correction target".to_owned(),
            ClientEventKind::RemoteAvatar { change } => match change {
                client_session::RemoteAvatarChange::Created { id, .. } => {
                    format!("remote avatar created / {}", id.display_shorthand())
                }
                client_session::RemoteAvatarChange::Updated { id, .. } => {
                    format!("remote avatar updated / {}", id.display_shorthand())
                }
                client_session::RemoteAvatarChange::Removed { id, source } => {
                    format!(
                        "remote avatar removed / {} / {source:?}",
                        id.display_shorthand()
                    )
                }
                client_session::RemoteAvatarChange::Faulted { id, category } => {
                    format!(
                        "remote avatar faulted / {} / {category:?}",
                        id.display_shorthand()
                    )
                }
            },
            ClientEventKind::CommandRejected { command, failure } => format!(
                "{command:?} rejected / {:?} / {}",
                failure.category(),
                failure.context()
            ),
            ClientEventKind::Disconnected => "disconnected".to_owned(),
        };
        let _ = write!(output, "\n+{:04}  {description}", event.sequence);
    }
    output
}

#[cfg(test)]
mod tests {
    use client_session::{
        ClientEvent, ClientEventKind, ClientPhase, ClientSnapshot, MovementProofEvidence,
        ProofStage, RemoteAvatarFaultCategory, RemoteAvatarId, SanitizedIdentity, WorldPose,
    };

    use crate::remote_avatar::RemoteAvatarPresentationState;
    use crate::{DiagnosticMode, DiagnosticView};

    use super::{
        format_acceptance, format_event_tail, format_movement_proof, format_pose,
        format_remote_avatar,
    };

    #[test]
    fn semantic_event_tail_contains_no_credential_vocabulary() {
        let identity =
            SanitizedIdentity::new(1, "Miazcore Reference Realm", "Miaztest", 12_340).unwrap();
        let view = DiagnosticView {
            snapshot: ClientSnapshot::offline(identity.clone()),
            recent_events: [ClientEvent {
                sequence: 1,
                kind: ClientEventKind::IdentityConfigured { identity },
            }]
            .into(),
            mode: DiagnosticMode::Offline,
        };

        let output = format_event_tail(&view).to_ascii_lowercase();
        assert!(!output.contains("password"));
        assert!(!output.contains("session key"));
        assert!(!output.contains("packet body"));
    }

    #[test]
    fn absent_pose_is_never_formatted_as_an_origin_observation() {
        let output = format_pose("REALM-OBSERVED POSE", None);
        assert!(output.contains("NOT AVAILABLE"));
        assert!(!output.contains("map 0"));
    }

    #[test]
    fn completed_persisted_proof_is_presented_as_pass() {
        let identity = SanitizedIdentity::new(1, "Realm", "Character", 12_340).unwrap();
        let pose = WorldPose::origin(0);
        let mut snapshot = ClientSnapshot::offline(identity);
        snapshot.phase = ClientPhase::ProvingMovement(ProofStage::Comparing);
        snapshot.movement_proof = Some(MovementProofEvidence {
            expected: pose,
            observed: Some(pose),
            tolerance_metres: 0.25,
        });
        let (text, accepted) = format_acceptance(&snapshot, DiagnosticMode::LiveEntry, None);
        assert!(accepted);
        assert!(text.starts_with("PASS  PERSISTED MOVEMENT PROOF"));
    }

    #[test]
    fn failed_persisted_proof_shows_complete_expected_and_observed_pose_evidence() {
        let expected = WorldPose {
            map_id: 0,
            east: 12.25,
            north: -4.5,
            elevation: 83.53,
            orientation: 1.57,
        };
        let observed = WorldPose {
            map_id: 1,
            east: 9.0,
            north: -3.0,
            elevation: 90.0,
            orientation: 0.25,
        };
        let text = format_movement_proof(MovementProofEvidence {
            expected,
            observed: Some(observed),
            tolerance_metres: 0.25,
        });
        for value in [
            "12.25", "-4.50", "83.53", "1.57", "9.00", "-3.00", "90.00", "0.25",
        ] {
            assert!(text.contains(value), "missing {value} from {text}");
        }
        assert!(text.contains("map mismatch"));
        assert!(text.contains("fresh reconnect LOGIN_VERIFY_WORLD"));
    }

    #[test]
    fn remote_fault_diagnostic_uses_only_guid_shorthand_and_category() {
        let id = RemoteAvatarId::from_realm_guid(0x0bad_f00d).unwrap();
        let text = format_remote_avatar(&RemoteAvatarPresentationState::Fault {
            id,
            category: RemoteAvatarFaultCategory::InvalidPose,
        });
        assert!(text.contains(&id.display_shorthand()));
        assert!(text.contains("InvalidPose"));
        assert!(!text.to_ascii_lowercase().contains("password"));
        assert!(!text.to_ascii_lowercase().contains("packet body"));
    }
}
