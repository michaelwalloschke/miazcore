use std::{
    sync::mpsc,
    thread::{self, JoinHandle},
    time::{Duration, Instant},
};

use crate::{
    ClientEvent, ClientFailure, ClientSnapshot, ControlCommand, CorrectionTarget, FailureCategory,
    MovementIntent, RecoveryAction, SanitizedIdentity, WorldPose,
    boundary::{BoundaryError, SessionClient, WorkerBoundary, new_boundary},
    movement::{GroundPrediction, PREDICTION_HZ},
};

const ANCHOR: WorldPose = WorldPose {
    map_id: 0,
    east: 0.0,
    north: 0.0,
    elevation: 0.0,
    orientation: 0.0,
};
const RUN_SPEED: f32 = 3.5;
/// Below the five-metre snap threshold, so the placeholder must interpolate.
const SMOOTH_CORRECTION_METRES: f32 = 3.0;
/// Above the five-metre snap threshold, so the placeholder must jump.
const SNAP_CORRECTION_METRES: f32 = 7.0;

/// Network-free and credential-free source for the manual correction and
/// failure checks.
///
/// Each [`ControlCommand::AdvanceVisualDiagnostics`] performs the next step:
/// smooth correction, snap correction, visible failure. Every pose and the
/// failure are scripted; nothing here is evidence about a realm.
pub struct VisualDiagnosticsSession {
    client: SessionClient,
    worker: Option<JoinHandle<()>>,
}

impl VisualDiagnosticsSession {
    /// Start the scripted worker behind the ordinary session boundary.
    ///
    /// # Errors
    ///
    /// Returns an error if initial event publication or worker creation fails.
    pub fn start(identity: SanitizedIdentity) -> Result<Self, BoundaryError> {
        let (client, mut boundary) = new_boundary(identity)?;
        let worker = thread::Builder::new()
            .name("miazcore-visual-diagnostics".to_owned())
            .spawn(move || {
                run_worker(&mut boundary);
                boundary.mark_stopped();
            })
            .map_err(|_| BoundaryError::WorkerStopped)?;
        Ok(Self {
            client,
            worker: Some(worker),
        })
    }

    /// Send a lossless semantic command to the scripted worker.
    ///
    /// # Errors
    ///
    /// Returns an error when the control FIFO is full or the worker has stopped.
    pub fn send_control(&self, command: ControlCommand) -> Result<(), BoundaryError> {
        self.client.send_control(command)
    }

    /// Replace the latest movement direction.
    ///
    /// # Errors
    ///
    /// Returns an error when the worker can no longer accept an intent edge.
    pub fn publish_movement_intent(&self, intent: MovementIntent) -> Result<(), BoundaryError> {
        self.client.publish_movement_intent(intent)
    }

    #[must_use]
    pub fn drain_events(&self) -> Vec<ClientEvent> {
        self.client.drain_events()
    }

    #[must_use]
    pub fn snapshot(&self) -> ClientSnapshot {
        self.client.snapshot()
    }
}

impl Drop for VisualDiagnosticsSession {
    fn drop(&mut self) {
        self.client.request_shutdown();
        if let Some(worker) = self.worker.take() {
            let _ = worker.join();
        }
    }
}

fn run_worker(boundary: &mut WorkerBoundary) {
    let tick_interval = Duration::from_secs(1) / PREDICTION_HZ;
    let mut script = Script::Offline;
    let mut last_tick = Instant::now();
    while !boundary.is_shutdown() {
        match boundary.receive_control(tick_interval) {
            Ok(ControlCommand::Disconnect) => {
                boundary.control_consumed();
                boundary.disconnect();
                return;
            }
            Ok(command) => {
                boundary.control_consumed();
                if !script.apply(boundary, command) {
                    return;
                }
            }
            Err(mpsc::RecvTimeoutError::Timeout) => {}
            Err(mpsc::RecvTimeoutError::Disconnected) => return,
        }
        while last_tick.elapsed() >= tick_interval {
            last_tick += tick_interval;
            script.tick(boundary);
        }
    }
}

#[derive(Clone, Copy)]
enum Step {
    SmoothCorrection,
    SnapCorrection,
    Failure,
}

enum Script {
    Offline,
    Ready {
        prediction: GroundPrediction,
        next: Step,
    },
    Failed,
}

impl Script {
    /// Apply one command. Returns false once the boundary stops accepting events.
    fn apply(&mut self, boundary: &mut WorkerBoundary, command: ControlCommand) -> bool {
        match (&mut *self, command) {
            // The worker reads the movement mailbox on every tick, so edges
            // carry no extra information.
            (_, ControlCommand::MovementTransition { .. }) => true,
            (Self::Offline, ControlCommand::StartEntry)
            | (Self::Failed, ControlCommand::RetryEntry) => {
                boundary.reset_for_retry();
                *self = Self::Ready {
                    prediction: prediction_from(ANCHOR),
                    next: Step::SmoothCorrection,
                };
                boundary.observe_entry_anchor(ANCHOR) && boundary.movement_ready(RUN_SPEED)
            }
            (Self::Ready { prediction, next }, ControlCommand::AdvanceVisualDiagnostics) => {
                let (distance, following) = match next {
                    Step::SmoothCorrection => (SMOOTH_CORRECTION_METRES, Step::SnapCorrection),
                    Step::SnapCorrection => (SNAP_CORRECTION_METRES, Step::Failure),
                    Step::Failure => {
                        *self = Self::Failed;
                        boundary.fail(
                            command.kind(),
                            ClientFailure::new(
                                FailureCategory::Transport,
                                "scripted visual diagnostics",
                                "scripted transport loss; no realm was contacted",
                                RecoveryAction::RetryExplicitly,
                            ),
                        );
                        return true;
                    }
                };
                // Publish the uncorrected pose first: observers measure the
                // correction as the distance between prediction and target.
                let predicted = prediction.predicted();
                boundary.predict_movement(predicted);
                let target = displaced_toward_anchor(predicted, distance);
                *prediction = prediction_from(target);
                *next = following;
                boundary.scripted_correction_target(CorrectionTarget::scripted(target))
            }
            (_, command) => boundary.reject(
                command.kind(),
                ClientFailure::new(
                    FailureCategory::Configuration,
                    "scripted visual diagnostics",
                    "command is not available at this step of the script",
                    RecoveryAction::RetryExplicitly,
                ),
            ),
        }
    }

    /// Advance local movement by one fixed tick. A correction stays visible
    /// until the next movement input or script step.
    fn tick(&mut self, boundary: &mut WorkerBoundary) {
        let Self::Ready { prediction, .. } = self else {
            return;
        };
        let intent = boundary.latest_movement_intent();
        if !intent.engaged() {
            return;
        }
        // Predict before clearing, so no frame falls back to the old pose.
        boundary.predict_movement(prediction.tick(intent).pose);
        boundary.clear_correction_target();
    }
}

fn prediction_from(pose: WorldPose) -> GroundPrediction {
    GroundPrediction::new(pose, RUN_SPEED).expect("scripted run speed is positive")
}

/// Correcting toward the anchor keeps every script step on the visible grid,
/// wherever the operator walked. At the anchor itself the direction is east.
fn displaced_toward_anchor(pose: WorldPose, distance: f32) -> WorldPose {
    let (east, north) = (ANCHOR.east - pose.east, ANCHOR.north - pose.north);
    let length = east.hypot(north);
    let (east, north) = if length <= f32::EPSILON {
        (1.0, 0.0)
    } else {
        (east / length, north / length)
    };
    WorldPose {
        east: pose.east + east * distance,
        north: pose.north + north * distance,
        ..pose
    }
}

#[cfg(test)]
mod tests {
    use super::{RUN_SPEED, SMOOTH_CORRECTION_METRES, SNAP_CORRECTION_METRES, Script};
    use crate::{
        ClientEventKind, ClientPhase, ClientSnapshot, CommandKind, ControlCommand, MovementIntent,
        RecoveryAction, SanitizedIdentity,
        boundary::{SessionClient, WorkerBoundary, new_boundary},
    };

    fn started() -> (SessionClient, WorkerBoundary, Script) {
        let identity = SanitizedIdentity::new(1, "Realm", "Character", 12_340).unwrap();
        let (client, mut boundary) = new_boundary(identity).unwrap();
        let mut script = Script::Offline;
        assert!(script.apply(&mut boundary, ControlCommand::StartEntry));
        (client, boundary, script)
    }

    fn advance(script: &mut Script, boundary: &mut WorkerBoundary) {
        assert!(script.apply(boundary, ControlCommand::AdvanceVisualDiagnostics));
    }

    fn correction_distance(snapshot: &ClientSnapshot) -> f32 {
        let predicted = snapshot.predicted_pose.unwrap();
        let target = snapshot.correction_target.unwrap().pose();
        (target.east - predicted.east).hypot(target.north - predicted.north)
    }

    #[test]
    fn script_steps_from_smooth_to_snap_to_recoverable_failure() {
        let (client, mut boundary, mut script) = started();
        assert_eq!(client.snapshot().phase, ClientPhase::MovementReady);
        let observed = client.snapshot().realm_observed_pose;

        advance(&mut script, &mut boundary);
        let smooth = client.snapshot();
        assert!((correction_distance(&smooth) - SMOOTH_CORRECTION_METRES).abs() < 0.001);
        assert_eq!(smooth.realm_observed_pose, observed);

        advance(&mut script, &mut boundary);
        let snap = client.snapshot();
        assert!((correction_distance(&snap) - SNAP_CORRECTION_METRES).abs() < 0.001);
        assert_eq!(snap.realm_observed_pose, observed);

        advance(&mut script, &mut boundary);
        let failed = client.snapshot();
        let ClientPhase::Failed(recovery) = failed.phase else {
            panic!("the last step must fail visibly");
        };
        assert_eq!(recovery.action, RecoveryAction::RetryExplicitly);

        assert!(script.apply(&mut boundary, ControlCommand::RetryEntry));
        let retried = client.snapshot();
        assert_eq!(retried.phase, ClientPhase::MovementReady);
        assert_eq!(retried.correction_target, None);
        assert_eq!(retried.latest_failure, None);
    }

    #[test]
    fn movement_continues_from_the_corrected_pose_and_dismisses_the_correction() {
        let (client, mut boundary, mut script) = started();
        advance(&mut script, &mut boundary);
        let target = client.snapshot().correction_target.unwrap().pose();

        script.tick(&mut boundary);
        assert!(client.snapshot().correction_target.is_some());

        client
            .publish_movement_intent(MovementIntent::planar(0.0, 1.0).unwrap())
            .unwrap();
        script.tick(&mut boundary);
        let moved = client.snapshot();
        assert_eq!(moved.correction_target, None);
        let predicted = moved.predicted_pose.unwrap();
        assert!((predicted.north - target.north - RUN_SPEED / 60.0).abs() < 0.001);
        assert!((predicted.east - target.east).abs() < 0.001);
    }

    #[test]
    fn failure_ignores_movement_input() {
        let (client, mut boundary, mut script) = started();
        for _ in 0..3 {
            advance(&mut script, &mut boundary);
        }
        let before = client.snapshot().predicted_pose;
        client
            .publish_movement_intent(MovementIntent::planar(0.0, 1.0).unwrap())
            .unwrap();
        script.tick(&mut boundary);
        assert_eq!(client.snapshot().predicted_pose, before);
    }

    #[test]
    fn out_of_order_commands_are_rejected_without_changing_phase() {
        let (client, mut boundary, mut script) = started();
        client.drain_events();
        assert!(script.apply(&mut boundary, ControlCommand::BeginMovementProof));
        assert_eq!(client.snapshot().phase, ClientPhase::MovementReady);
        assert!(client.drain_events().iter().any(|event| matches!(
            event.kind,
            ClientEventKind::CommandRejected {
                command: CommandKind::BeginMovementProof,
                ..
            }
        )));
    }
}
