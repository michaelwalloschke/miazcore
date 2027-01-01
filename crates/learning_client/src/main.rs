use std::{
    error::Error,
    ffi::OsString,
    fmt,
    path::{Path, PathBuf},
    time::Duration,
};

use bevy::{
    prelude::*,
    render::{
        RenderPlugin,
        settings::{InstanceFlags, WgpuSettings},
    },
    time::TimeUpdateStrategy,
    window::WindowPlugin,
};
use client_bevy::{
    LearningClientPlugin, RenderProofPlugin, SessionBridge, SharedHostProofConfig,
    SharedHostProofPlugin,
};
use client_session::{
    ClientConfig, LiveDiagnosticSession, LoadedClientConfig, OfflineSession,
    VisualDiagnosticsSession,
};

mod fixture_profile;
use fixture_profile::FixtureProfile;

fn main() {
    if let Err(error) = run() {
        eprintln!("learning client startup failed: {error}");
        std::process::exit(1);
    }
}

fn run() -> Result<(), StartupError> {
    let arguments = Arguments::parse(std::env::args_os().skip(1))?;
    let repository_root = std::env::current_dir().map_err(|_| StartupError::WorkingDirectory)?;
    ensure_repository_root(&repository_root)?;

    // Configuration and credentials are fully validated before Bevy or a session is constructed.
    if arguments.shared_host_proof_dir.is_some() && arguments.fixture_profile.is_none() {
        return Err(StartupError::SharedHostProofRequiresProfile);
    }
    let configuration = match arguments.fixture_profile {
        Some(profile) => fixture_profile::configuration(&repository_root, profile)?,
        None => ClientConfig::reference_realm(&repository_root)?,
    };
    let session = if arguments.visual_diagnostics {
        // The scripted run never connects, so it must not need or read credentials.
        SessionBridge::new(VisualDiagnosticsSession::start(
            configuration.identity().clone(),
        )?)
    } else {
        configured_session(&arguments, configuration.load()?)?
    };

    let mut app = App::new();
    let title = arguments.fixture_profile.map_or_else(
        || "Miazcore — Diagnostic World".to_owned(),
        |profile| {
            if arguments.shared_host_proof_dir.is_some() {
                format!("Miazcore — Diagnostic World — {}", profile.window_suffix())
            } else {
                "Miazcore — Diagnostic World".to_owned()
            }
        },
    );
    app.add_plugins(
        DefaultPlugins
            .set(WindowPlugin {
                primary_window: Some(Window {
                    title,
                    resolution: (1280, 720).into(),
                    ..default()
                }),
                ..default()
            })
            .set(render_plugin()),
    )
    .insert_resource(session)
    .add_plugins(LearningClientPlugin::windowed());

    if let Some(directory) = arguments.shared_host_proof_dir {
        let profile = arguments
            .fixture_profile
            .expect("shared-host proof profile checked before app construction");
        let proof = SharedHostProofConfig::admit(&repository_root, profile.token(), directory)
            .map_err(StartupError::SharedHostProof)?;
        app.add_plugins(SharedHostProofPlugin::new(proof));
    }

    if let Some(output) = arguments.proof_output {
        app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(
            1.0 / 60.0,
        )))
        .add_plugins(RenderProofPlugin::new(output));
    } else if let Some(output) = arguments.live_proof_output {
        app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(
            1.0 / 60.0,
        )))
        .add_plugins(RenderProofPlugin::live_entry(output));
    } else if let Some(output) = arguments.external_proof_output {
        app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(
            1.0 / 60.0,
        )))
        .add_plugins(RenderProofPlugin::external(output, false));
    } else if let Some(output) = arguments.live_external_proof_output {
        app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(
            1.0 / 60.0,
        )))
        .add_plugins(RenderProofPlugin::external(output, true));
    } else if let Some(output) = arguments.live_movement_external_proof_output {
        app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(
            1.0 / 60.0,
        )))
        .add_plugins(RenderProofPlugin::live_movement_external(output));
    } else if let Some(output) = arguments.persisted_movement_external_proof_output {
        app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(
            1.0 / 60.0,
        )))
        .add_plugins(RenderProofPlugin::persisted_movement_external(output));
    } else if let Some(output) = arguments.persisted_movement_fault_injection_external_proof_output
    {
        app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(
            1.0 / 60.0,
        )))
        .add_plugins(RenderProofPlugin::persisted_movement_external(output));
    } else if let Some(output) = arguments.persisted_movement_short_negative_external_proof_output {
        app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(
            1.0 / 60.0,
        )))
        .add_plugins(RenderProofPlugin::persisted_movement_short_negative_external(output));
    }

    app.run();
    Ok(())
}

/// Mesa's Apple Silicon driver does not report Vulkan conformance, so wgpu would
/// hide the only GPU on that Linux host.
fn render_plugin() -> RenderPlugin {
    let mut settings = WgpuSettings::default();
    if cfg!(target_os = "linux") {
        settings.instance_flags |= InstanceFlags::ALLOW_UNDERLYING_NONCOMPLIANT_ADAPTER;
    }
    RenderPlugin {
        render_creation: settings.into(),
        ..default()
    }
}

fn configured_session(
    arguments: &Arguments,
    loaded: LoadedClientConfig,
) -> Result<SessionBridge, StartupError> {
    Ok(
        if arguments.offline
            || arguments.proof_output.is_some()
            || arguments.external_proof_output.is_some()
        {
            SessionBridge::new(OfflineSession::start(loaded)?)
        } else if let Some(output) =
            &arguments.persisted_movement_fault_injection_external_proof_output
        {
            SessionBridge::new(LiveDiagnosticSession::start_with_proof_stage(
                loaded,
                output.with_extension("stage"),
            )?)
        } else {
            SessionBridge::new(LiveDiagnosticSession::start(loaded)?)
        },
    )
}

#[derive(Debug, Default, Eq, PartialEq)]
struct Arguments {
    proof_output: Option<PathBuf>,
    live_proof_output: Option<PathBuf>,
    external_proof_output: Option<PathBuf>,
    live_external_proof_output: Option<PathBuf>,
    live_movement_external_proof_output: Option<PathBuf>,
    persisted_movement_external_proof_output: Option<PathBuf>,
    persisted_movement_fault_injection_external_proof_output: Option<PathBuf>,
    persisted_movement_short_negative_external_proof_output: Option<PathBuf>,
    fixture_profile: Option<FixtureProfile>,
    shared_host_proof_dir: Option<PathBuf>,
    offline: bool,
    visual_diagnostics: bool,
}

impl Arguments {
    fn parse(arguments: impl IntoIterator<Item = OsString>) -> Result<Self, StartupError> {
        let mut arguments = arguments.into_iter();
        let mut parsed = Self::default();
        while let Some(argument) = arguments.next() {
            if argument == "--proof-output"
                || argument == "--live-proof-output"
                || argument == "--external-proof-output"
                || argument == "--live-external-proof-output"
                || argument == "--live-movement-external-proof-output"
                || argument == "--persisted-movement-external-proof-output"
                || argument == "--persisted-movement-fault-injection-external-proof-output"
                || argument == "--persisted-movement-short-negative-external-proof-output"
            {
                if parsed.proof_output.is_some()
                    || parsed.live_proof_output.is_some()
                    || parsed.external_proof_output.is_some()
                    || parsed.live_external_proof_output.is_some()
                    || parsed.live_movement_external_proof_output.is_some()
                    || parsed.persisted_movement_external_proof_output.is_some()
                    || parsed
                        .persisted_movement_fault_injection_external_proof_output
                        .is_some()
                    || parsed
                        .persisted_movement_short_negative_external_proof_output
                        .is_some()
                {
                    return Err(StartupError::DuplicateProofOutput);
                }
                let output = Some(
                    arguments
                        .next()
                        .map(PathBuf::from)
                        .ok_or(StartupError::MissingProofOutput)?,
                );
                if argument == "--proof-output" {
                    parsed.proof_output = output;
                } else if argument == "--live-proof-output" {
                    parsed.live_proof_output = output;
                } else if argument == "--live-movement-external-proof-output" {
                    parsed.live_movement_external_proof_output = output;
                } else if argument == "--persisted-movement-external-proof-output" {
                    parsed.persisted_movement_external_proof_output = output;
                } else if argument == "--persisted-movement-fault-injection-external-proof-output" {
                    parsed.persisted_movement_fault_injection_external_proof_output = output;
                } else if argument == "--persisted-movement-short-negative-external-proof-output" {
                    parsed.persisted_movement_short_negative_external_proof_output = output;
                } else if argument == "--external-proof-output" {
                    parsed.external_proof_output = output;
                } else {
                    parsed.live_external_proof_output = output;
                }
            } else if argument == "--offline" {
                if parsed.offline {
                    return Err(StartupError::DuplicateOfflineMode);
                }
                parsed.offline = true;
            } else if argument == "--visual-diagnostics" {
                parsed.visual_diagnostics = true;
            } else if argument == "--fixture-profile" {
                if parsed.fixture_profile.is_some() {
                    return Err(StartupError::UnsupportedFixtureProfile);
                }
                parsed.fixture_profile = match arguments.next().as_deref() {
                    Some(value) if value == "pair-a" => Some(FixtureProfile::PairA),
                    Some(value) if value == "pair-b" => Some(FixtureProfile::PairB),
                    _ => return Err(StartupError::UnsupportedFixtureProfile),
                };
            } else if argument == "--shared-host-proof-dir" {
                if parsed.shared_host_proof_dir.is_some() {
                    return Err(StartupError::DuplicateSharedHostProofDirectory);
                }
                parsed.shared_host_proof_dir = Some(
                    arguments
                        .next()
                        .map(PathBuf::from)
                        .ok_or(StartupError::MissingSharedHostProofDirectory)?,
                );
            } else {
                return Err(StartupError::UnsupportedArgument);
            }
        }
        parsed.reject_mode_conflicts()?;
        Ok(parsed)
    }

    fn reject_mode_conflicts(&self) -> Result<(), StartupError> {
        if self.offline
            && (self.live_proof_output.is_some()
                || self.live_external_proof_output.is_some()
                || self.live_movement_external_proof_output.is_some()
                || self.persisted_movement_external_proof_output.is_some()
                || self
                    .persisted_movement_fault_injection_external_proof_output
                    .is_some()
                || self
                    .persisted_movement_short_negative_external_proof_output
                    .is_some())
        {
            return Err(StartupError::OfflineLiveConflict);
        }
        let only_visual_diagnostics = Self {
            visual_diagnostics: true,
            ..Self::default()
        };
        if self.visual_diagnostics && *self != only_visual_diagnostics {
            return Err(StartupError::VisualDiagnosticsConflict);
        }
        Ok(())
    }
}

#[derive(Debug)]
enum StartupError {
    UnsupportedArgument,
    MissingProofOutput,
    DuplicateProofOutput,
    DuplicateOfflineMode,
    OfflineLiveConflict,
    VisualDiagnosticsConflict,
    UnsupportedFixtureProfile,
    MissingSharedHostProofDirectory,
    DuplicateSharedHostProofDirectory,
    SharedHostProofRequiresProfile,
    SharedHostProof(String),
    WorkingDirectory,
    NotRepositoryRoot,
    Configuration(client_session::ConfigError),
    Boundary(client_session::BoundaryError),
}

impl fmt::Display for StartupError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::UnsupportedArgument => formatter.write_str("unsupported command-line argument"),
            Self::MissingProofOutput => {
                formatter.write_str("--proof-output requires a non-secret path")
            }
            Self::DuplicateProofOutput => {
                formatter.write_str("only one render-proof output may be supplied")
            }
            Self::DuplicateOfflineMode => {
                formatter.write_str("--offline may be supplied only once")
            }
            Self::OfflineLiveConflict => {
                formatter.write_str("--offline cannot be combined with a live render proof")
            }
            Self::VisualDiagnosticsConflict => {
                formatter.write_str("--visual-diagnostics cannot be combined with another option")
            }
            Self::UnsupportedFixtureProfile => formatter.write_str("unsupported fixture profile"),
            Self::MissingSharedHostProofDirectory => {
                formatter.write_str("--shared-host-proof-dir requires a parent-owned path")
            }
            Self::DuplicateSharedHostProofDirectory => {
                formatter.write_str("--shared-host-proof-dir may be supplied only once")
            }
            Self::SharedHostProofRequiresProfile => {
                formatter.write_str("shared-host proof requires --fixture-profile pair-a or pair-b")
            }
            Self::SharedHostProof(error) => write!(formatter, "shared-host proof: {error}"),
            Self::WorkingDirectory => formatter.write_str("working directory is unavailable"),
            Self::NotRepositoryRoot => {
                formatter.write_str("run the Learning Client from the repository root")
            }
            Self::Configuration(error) => write!(formatter, "configuration: {error}"),
            Self::Boundary(error) => write!(formatter, "session: {error}"),
        }
    }
}

impl Error for StartupError {}

impl From<client_session::ConfigError> for StartupError {
    fn from(error: client_session::ConfigError) -> Self {
        Self::Configuration(error)
    }
}

impl From<client_session::BoundaryError> for StartupError {
    fn from(error: client_session::BoundaryError) -> Self {
        Self::Boundary(error)
    }
}

fn ensure_repository_root(path: &Path) -> Result<(), StartupError> {
    if path.join("Cargo.toml").is_file() && path.join("infra/azerothcore/realm").is_file() {
        Ok(())
    } else {
        Err(StartupError::NotRepositoryRoot)
    }
}

#[cfg(test)]
mod tests {
    use std::ffi::OsString;

    use super::{Arguments, FixtureProfile, StartupError};

    #[test]
    fn shared_host_proof_is_closed_to_a_fixture_profile_and_one_directory() {
        let parsed = Arguments::parse([
            OsString::from("--fixture-profile"),
            OsString::from("pair-a"),
            OsString::from("--shared-host-proof-dir"),
            OsString::from(".scratch/attempt/pair-a"),
        ])
        .unwrap();
        assert!(parsed.fixture_profile.is_some());
        assert!(parsed.shared_host_proof_dir.is_some());
        assert!(matches!(
            Arguments::parse([OsString::from("--shared-host-proof-dir")]),
            Err(StartupError::MissingSharedHostProofDirectory)
        ));
        assert!(matches!(
            Arguments::parse([
                OsString::from("--shared-host-proof-dir"),
                OsString::from("a"),
                OsString::from("--shared-host-proof-dir"),
                OsString::from("b"),
            ]),
            Err(StartupError::DuplicateSharedHostProofDirectory)
        ));
    }

    #[test]
    fn only_non_secret_render_proof_output_is_accepted() {
        assert_eq!(
            Arguments::parse([
                OsString::from("--proof-output"),
                OsString::from("artifacts/offline.png"),
            ])
            .unwrap(),
            Arguments {
                proof_output: Some("artifacts/offline.png".into()),
                ..Arguments::default()
            }
        );
        assert_eq!(
            Arguments::parse([
                OsString::from("--live-movement-external-proof-output"),
                OsString::from("artifacts/live-movement.png"),
            ])
            .unwrap(),
            Arguments {
                live_movement_external_proof_output: Some("artifacts/live-movement.png".into()),
                ..Arguments::default()
            }
        );
        assert_eq!(
            Arguments::parse([
                OsString::from("--persisted-movement-external-proof-output"),
                OsString::from("artifacts/persisted-movement.png"),
            ])
            .unwrap(),
            Arguments {
                persisted_movement_external_proof_output: Some(
                    "artifacts/persisted-movement.png".into(),
                ),
                ..Arguments::default()
            }
        );
        assert_eq!(
            Arguments::parse([
                OsString::from("--persisted-movement-fault-injection-external-proof-output"),
                OsString::from("artifacts/persisted-movement-fault.png"),
            ])
            .unwrap(),
            Arguments {
                persisted_movement_fault_injection_external_proof_output: Some(
                    "artifacts/persisted-movement-fault.png".into(),
                ),
                ..Arguments::default()
            }
        );
        assert_eq!(
            Arguments::parse([
                OsString::from("--persisted-movement-short-negative-external-proof-output"),
                OsString::from("artifacts/persisted-short-negative.png"),
            ])
            .unwrap(),
            Arguments {
                persisted_movement_short_negative_external_proof_output: Some(
                    "artifacts/persisted-short-negative.png".into(),
                ),
                ..Arguments::default()
            }
        );
        assert_eq!(
            Arguments::parse([
                OsString::from("--external-proof-output"),
                OsString::from("artifacts/compositor.png"),
            ])
            .unwrap(),
            Arguments {
                external_proof_output: Some("artifacts/compositor.png".into()),
                ..Arguments::default()
            }
        );
        assert_eq!(
            Arguments::parse([
                OsString::from("--live-proof-output"),
                OsString::from("artifacts/live.png"),
            ])
            .unwrap(),
            Arguments {
                proof_output: None,
                live_proof_output: Some("artifacts/live.png".into()),
                ..Arguments::default()
            }
        );
        assert!(matches!(
            Arguments::parse([
                OsString::from("--offline"),
                OsString::from("--live-proof-output"),
                OsString::from("artifacts/live.png"),
            ]),
            Err(StartupError::OfflineLiveConflict)
        ));
        assert!(matches!(
            Arguments::parse([OsString::from("--password")]),
            Err(StartupError::UnsupportedArgument)
        ));
    }

    #[test]
    fn visual_diagnostics_cannot_be_combined_with_another_mode() {
        let flag = || OsString::from("--visual-diagnostics");
        assert!(Arguments::parse([flag()]).unwrap().visual_diagnostics);
        for other in [
            vec!["--offline"],
            vec!["--live-proof-output", "artifacts/live.png"],
            vec!["--fixture-profile", "pair-a"],
        ] {
            let arguments = std::iter::once(flag()).chain(other.into_iter().map(OsString::from));
            assert!(matches!(
                Arguments::parse(arguments),
                Err(StartupError::VisualDiagnosticsConflict)
            ));
        }
    }

    #[test]
    fn unsupported_argument_error_never_echoes_argument_content() {
        let secret = "do-not-log-this-secret";
        let error = Arguments::parse([OsString::from(secret)]).unwrap_err();
        assert!(!error.to_string().contains(secret));
    }

    #[test]
    fn fixture_profile_is_closed_and_redacted() {
        assert_eq!(
            Arguments::parse([
                OsString::from("--fixture-profile"),
                OsString::from("pair-a")
            ])
            .unwrap()
            .fixture_profile,
            Some(FixtureProfile::PairA)
        );
        for invalid in [None, Some("pair-c"), Some("do-not-echo-this")] {
            let mut values = vec![OsString::from("--fixture-profile")];
            if let Some(value) = invalid {
                values.push(OsString::from(value));
            }
            let error = Arguments::parse(values).unwrap_err();
            assert!(matches!(error, StartupError::UnsupportedFixtureProfile));
            assert!(!error.to_string().contains("do-not-echo-this"));
        }
    }
}
