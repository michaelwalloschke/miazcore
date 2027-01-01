use std::f32::consts::TAU;

use bevy::prelude::*;

use crate::{
    ClientScheduleSet, DiagnosticView,
    camera::spawn_camera,
    remote_avatar::{RemoteAvatarPresentation, RemoteAvatarPresentationState},
};

const CYAN: Color = Color::srgb(0.41, 0.85, 0.86);
const AMBER: Color = Color::srgb(0.94, 0.74, 0.41);
const MAGENTA: Color = Color::srgb(0.94, 0.49, 0.78);
const PARKED_MARKER_HEIGHT: f32 = -1_000.0;
const CORRECTION_SNAP_DISTANCE_METRES: f32 = 5.0;
const CORRECTION_INTERPOLATION_SECONDS: f32 = 0.3;
const RENDER_RECONCILIATION_METRES_PER_SECOND: f32 = 8.0;

/// How the Rendered Pose reaches a pose that overrides local prediction.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum CorrectionTreatment {
    Smooth { elapsed_seconds: f32 },
    Snap,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct ActiveCorrection {
    /// Rendered Pose when the correction arrived.
    origin: client_session::WorldPose,
    target: client_session::WorldPose,
    pub(crate) treatment: CorrectionTreatment,
}

impl ActiveCorrection {
    fn new(
        origin: client_session::WorldPose,
        predicted: client_session::WorldPose,
        target: client_session::WorldPose,
    ) -> Self {
        let snaps = target.map_id != predicted.map_id
            || planar_distance(predicted, target) >= CORRECTION_SNAP_DISTANCE_METRES;
        Self {
            origin,
            target,
            treatment: if snaps {
                CorrectionTreatment::Snap
            } else {
                CorrectionTreatment::Smooth {
                    elapsed_seconds: 0.0,
                }
            },
        }
    }

    /// Distance between the two poses, or `None` across a map change.
    pub(crate) fn delta_metres(&self) -> Option<f32> {
        (self.origin.map_id == self.target.map_id)
            .then(|| planar_distance(self.origin, self.target))
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Resource)]
pub struct DiagnosticPresentation {
    pub rendered_planar: Vec2,
    pub heading: f32,
    pub(crate) entry_anchor: Option<client_session::WorldPose>,
    pub(crate) rendered_pose: Option<client_session::WorldPose>,
    pub(crate) correction: Option<ActiveCorrection>,
}

pub(crate) fn offline_planar_to_scene(planar: Vec2, height: f32) -> Vec3 {
    Vec3::new(planar.x, height, -planar.y)
}

fn world_pose_to_scene(
    anchor: client_session::WorldPose,
    pose: client_session::WorldPose,
    height: f32,
) -> Option<Vec3> {
    (anchor.map_id == pose.map_id).then(|| {
        offline_planar_to_scene(
            Vec2::new(pose.east - anchor.east, pose.north - anchor.north),
            height,
        )
    })
}

fn parked_marker_translation() -> Vec3 {
    Vec3::new(0.0, PARKED_MARKER_HEIGHT, 0.0)
}

fn rendered_avatar_translation(
    presentation: &DiagnosticPresentation,
    has_session_poses: bool,
) -> Vec3 {
    if has_session_poses && presentation.entry_anchor.is_none() {
        parked_marker_translation()
    } else {
        offline_planar_to_scene(presentation.rendered_planar, 0.74)
    }
}

impl DiagnosticPresentation {
    pub fn set_proof_pose(&mut self) {
        self.rendered_planar = Vec2::new(2.4, -1.6);
        self.heading = 2.16;
        self.entry_anchor = None;
        self.rendered_pose = None;
        self.correction = None;
    }

    pub(crate) fn rendered_pose(&self) -> Option<client_session::WorldPose> {
        self.rendered_pose
    }

    fn project_session_presentation(
        &mut self,
        snapshot: &client_session::ClientSnapshot,
        delta_seconds: f32,
    ) {
        let Some(anchor) = snapshot.entry_anchor else {
            return;
        };
        if self.entry_anchor != Some(anchor) {
            self.entry_anchor = Some(anchor);
            self.rendered_pose = Some(anchor);
            self.rendered_planar = Vec2::ZERO;
            self.heading = anchor.orientation;
        }
        let predicted = snapshot.predicted_pose.unwrap_or(anchor);
        let current = self.rendered_pose.unwrap_or(anchor);
        let correction_target = snapshot
            .movement_proof
            .and_then(|proof| proof.observed)
            .or_else(|| {
                snapshot
                    .correction_target
                    .map(client_session::CorrectionTarget::pose)
            });
        if let Some(target) = correction_target {
            self.advance_correction(anchor, current, predicted, target, delta_seconds);
            return;
        }
        self.correction = None;
        if predicted.map_id != anchor.map_id {
            return;
        }
        let distance = planar_distance(current, predicted);
        let step = (RENDER_RECONCILIATION_METRES_PER_SECOND * delta_seconds).max(0.0);
        let blend = if distance <= f32::EPSILON {
            1.0
        } else {
            (step / distance).min(1.0)
        };
        self.apply_rendered_pose(anchor, blend_pose(anchor, current, predicted, blend));
    }

    fn advance_correction(
        &mut self,
        anchor: client_session::WorldPose,
        current: client_session::WorldPose,
        predicted: client_session::WorldPose,
        target: client_session::WorldPose,
        delta_seconds: f32,
    ) {
        let mut correction = self
            .correction
            .filter(|active| active.target == target)
            .unwrap_or_else(|| ActiveCorrection::new(current, predicted, target));
        let rendered = match &mut correction.treatment {
            CorrectionTreatment::Snap => target,
            CorrectionTreatment::Smooth { elapsed_seconds } => {
                *elapsed_seconds =
                    (*elapsed_seconds + delta_seconds).min(CORRECTION_INTERPOLATION_SECONDS);
                blend_pose(
                    anchor,
                    correction.origin,
                    target,
                    *elapsed_seconds / CORRECTION_INTERPOLATION_SECONDS,
                )
            }
        };
        self.correction = Some(correction);
        if target.map_id == anchor.map_id {
            self.apply_rendered_pose(anchor, rendered);
        } else {
            self.rendered_pose = Some(target);
            self.rendered_planar = Vec2::ZERO;
            self.heading = target.orientation;
        }
    }

    fn apply_rendered_pose(
        &mut self,
        anchor: client_session::WorldPose,
        rendered: client_session::WorldPose,
    ) {
        self.rendered_pose = Some(rendered);
        self.rendered_planar =
            Vec2::new(rendered.east - anchor.east, rendered.north - anchor.north);
        self.heading = rendered.orientation;
    }
}

fn blend_pose(
    anchor: client_session::WorldPose,
    from: client_session::WorldPose,
    to: client_session::WorldPose,
    blend: f32,
) -> client_session::WorldPose {
    client_session::WorldPose {
        map_id: to.map_id,
        east: from.east + (to.east - from.east) * blend,
        north: from.north + (to.north - from.north) * blend,
        elevation: anchor.elevation,
        orientation: from.orientation + (to.orientation - from.orientation) * blend,
    }
}

/// A scripted correction or a reconnect that disagrees with the submitted
/// stop. A reconnect within tolerance is a passed proof, not a correction.
pub(crate) fn visible_correction<'a>(
    presentation: &'a DiagnosticPresentation,
    snapshot: &client_session::ClientSnapshot,
) -> Option<&'a ActiveCorrection> {
    presentation.correction.as_ref().filter(|_| {
        !snapshot
            .movement_proof
            .is_some_and(client_session::MovementProofEvidence::passed)
    })
}

fn planar_distance(left: client_session::WorldPose, right: client_session::WorldPose) -> f32 {
    (left.east - right.east).hypot(left.north - right.north)
}

#[derive(Component)]
struct RenderedAvatar;

#[derive(Component)]
struct SubmittedMarker;

#[derive(Component)]
struct RealmObservedMarker;

#[derive(Component)]
struct EntryAnchorMarker;

#[derive(Component)]
struct CorrectionTargetMarker;

#[derive(Component)]
struct CorrectionVectorMarker;

#[derive(Component)]
struct RemoteAvatarRoot(client_session::RemoteAvatarId);

pub(crate) struct DiagnosticWorldPlugin;

impl Plugin for DiagnosticWorldPlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<DiagnosticPresentation>()
            .insert_resource(ClearColor(Color::srgb(0.018, 0.028, 0.024)))
            .insert_resource(GlobalAmbientLight {
                color: Color::srgb(0.32, 0.42, 0.36),
                brightness: 260.0,
                affects_lightmapped_meshes: true,
            })
            .add_systems(Startup, setup_diagnostic_world)
            .add_systems(
                Update,
                (
                    project_authoritative_entry,
                    project_pose_markers,
                    project_correction_markers,
                    project_remote_avatar_marker.after(crate::remote_avatar::project_remote_avatar),
                )
                    .chain()
                    .in_set(ClientScheduleSet::Presentation),
            );
    }
}

fn project_remote_avatar_marker(
    mut commands: Commands,
    presentation: Res<RemoteAvatarPresentation>,
    local_presentation: Res<DiagnosticPresentation>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    existing: Query<(Entity, &RemoteAvatarRoot)>,
) {
    let RemoteAvatarPresentationState::Present {
        id, rendered_pose, ..
    } = presentation.state
    else {
        for (entity, _) in &existing {
            commands.entity(entity).despawn();
        }
        return;
    };
    let Some(anchor) = local_presentation.entry_anchor else {
        for (entity, _) in &existing {
            commands.entity(entity).despawn();
        }
        return;
    };
    let Some(translation) = world_pose_to_scene(anchor, rendered_pose, 0.0) else {
        for (entity, _) in &existing {
            commands.entity(entity).despawn();
        }
        return;
    };
    let mut matched = false;
    for (entity, known) in &existing {
        if known.0 == id && !matched {
            matched = true;
            commands.entity(entity).insert(
                Transform::from_translation(translation)
                    .with_rotation(Quat::from_rotation_y(rendered_pose.orientation)),
            );
        } else {
            commands.entity(entity).despawn();
        }
    }
    if !matched {
        commands
            .spawn((
                Name::new(format!("Remote Avatar 0x{}", id.display_shorthand())),
                RemoteAvatarRoot(id),
                Transform::from_translation(translation)
                    .with_rotation(Quat::from_rotation_y(rendered_pose.orientation)),
            ))
            .with_children(|parent| {
                let material = materials.add(StandardMaterial {
                    base_color: AMBER,
                    emissive: LinearRgba::new(0.32, 0.16, 0.03, 1.0),
                    perceptual_roughness: 0.34,
                    ..default()
                });
                parent.spawn((
                    Name::new("Remote Avatar faceted diamond"),
                    Mesh3d(meshes.add(Cuboid::new(0.42, 0.42, 0.42))),
                    MeshMaterial3d(material.clone()),
                    Transform::from_xyz(0.0, 0.62, 0.0)
                        .with_rotation(Quat::from_rotation_z(std::f32::consts::FRAC_PI_4)),
                ));
                parent.spawn((
                    Name::new("Remote Avatar pedestal"),
                    Mesh3d(meshes.add(Cylinder::new(0.26, 0.24))),
                    MeshMaterial3d(material.clone()),
                    Transform::from_xyz(0.0, 0.12, 0.0),
                ));
                parent.spawn((
                    Name::new("Remote Avatar heading arrow"),
                    Mesh3d(meshes.add(Cuboid::new(0.10, 0.08, 0.46))),
                    MeshMaterial3d(material),
                    Transform::from_xyz(0.0, 0.62, -0.42),
                ));
                parent.spawn((
                    Name::new("Remote Avatar GUID label"),
                    Text2d::new(format!("REMOTE 0x{}", id.display_shorthand())),
                    TextFont {
                        font_size: FontSize::Px(13.0),
                        ..default()
                    },
                    TextColor(AMBER),
                    Transform::from_xyz(0.0, 0.04, 0.48)
                        .with_rotation(Quat::from_rotation_x(-std::f32::consts::FRAC_PI_2)),
                ));
            });
    }
}

#[allow(clippy::too_many_lines)]
fn setup_diagnostic_world(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
) {
    let ground_material = materials.add(StandardMaterial {
        base_color: Color::srgb(0.035, 0.065, 0.052),
        perceptual_roughness: 0.96,
        metallic: 0.02,
        ..default()
    });
    commands.spawn((
        Name::new("Project-owned Diagnostic ground"),
        Mesh3d(meshes.add(Plane3d::default().mesh().size(32.0, 32.0))),
        MeshMaterial3d(ground_material),
    ));

    let grid_minor_material = materials.add(Color::srgb(0.075, 0.15, 0.12));
    let grid_major_material = materials.add(Color::srgb(0.19, 0.48, 0.38));
    let grid_mesh_x = meshes.add(Cuboid::new(0.018, 0.012, 24.0));
    let grid_mesh_z = meshes.add(Cuboid::new(24.0, 0.012, 0.018));
    for coordinate in -12_i16..=12_i16 {
        let material = if coordinate % 5 == 0 {
            grid_major_material.clone()
        } else {
            grid_minor_material.clone()
        };
        commands.spawn((
            Mesh3d(grid_mesh_x.clone()),
            MeshMaterial3d(material.clone()),
            Transform::from_xyz(f32::from(coordinate), 0.008, 0.0),
        ));
        commands.spawn((
            Mesh3d(grid_mesh_z.clone()),
            MeshMaterial3d(material),
            Transform::from_xyz(0.0, 0.008, f32::from(coordinate)),
        ));
    }

    let anchor_material = materials.add(StandardMaterial {
        base_color: CYAN,
        emissive: LinearRgba::new(0.05, 0.48, 0.46, 1.0),
        ..default()
    });
    let cross_mesh = meshes.add(Cuboid::default());
    for scale in [Vec3::new(1.35, 0.06, 0.08), Vec3::new(0.08, 0.06, 1.35)] {
        commands.spawn((
            Name::new("Entry Anchor marker"),
            EntryAnchorMarker,
            Mesh3d(cross_mesh.clone()),
            MeshMaterial3d(anchor_material.clone()),
            Transform::from_translation(parked_marker_translation()).with_scale(scale),
        ));
    }

    let envelope_material = materials.add(StandardMaterial {
        base_color: Color::srgba(0.41, 0.85, 0.86, 0.65),
        emissive: LinearRgba::new(0.03, 0.25, 0.27, 1.0),
        ..default()
    });
    let envelope_segment = meshes.add(Cuboid::new(0.72, 0.025, 0.035));
    for index in 0_u16..48 {
        let angle = f32::from(index) / 48.0 * TAU;
        commands.spawn((
            Name::new("Five-metre offline display guide"),
            Mesh3d(envelope_segment.clone()),
            MeshMaterial3d(envelope_material.clone()),
            Transform::from_xyz(angle.cos() * 5.0, 0.035, angle.sin() * 5.0)
                .with_rotation(Quat::from_rotation_y(-angle)),
        ));
    }

    commands.spawn((
        Name::new("Rendered Pose placeholder"),
        RenderedAvatar,
        Mesh3d(meshes.add(Capsule3d::new(0.38, 0.72))),
        MeshMaterial3d(materials.add(StandardMaterial {
            base_color: CYAN,
            emissive: LinearRgba::new(0.02, 0.23, 0.24, 1.0),
            perceptual_roughness: 0.38,
            ..default()
        })),
        Transform::from_xyz(0.0, 0.74, 0.0),
    ));

    commands.spawn((
        Name::new("Submitted Pose marker"),
        SubmittedMarker,
        Mesh3d(meshes.add(Torus::new(0.46, 0.52))),
        MeshMaterial3d(materials.add(StandardMaterial {
            base_color: CYAN,
            emissive: LinearRgba::new(0.02, 0.30, 0.31, 1.0),
            ..default()
        })),
        Transform::from_translation(parked_marker_translation())
            .with_rotation(Quat::from_rotation_x(std::f32::consts::FRAC_PI_2)),
    ));

    commands.spawn((
        Name::new("Realm-observed Pose marker"),
        RealmObservedMarker,
        Mesh3d(meshes.add(Sphere::new(0.27).mesh().ico(2).expect("valid ico sphere"))),
        MeshMaterial3d(materials.add(StandardMaterial {
            base_color: AMBER,
            emissive: LinearRgba::new(0.28, 0.15, 0.03, 1.0),
            perceptual_roughness: 0.5,
            ..default()
        })),
        Transform::from_translation(parked_marker_translation()),
    ));

    let correction_material = materials.add(StandardMaterial {
        base_color: MAGENTA,
        emissive: LinearRgba::new(0.60, 0.08, 0.36, 1.0),
        ..default()
    });
    commands.spawn((
        Name::new("Correction Target marker"),
        CorrectionTargetMarker,
        Mesh3d(meshes.add(Torus::new(0.60, 0.72))),
        MeshMaterial3d(correction_material.clone()),
        Transform::from_translation(parked_marker_translation()),
    ));
    commands.spawn((
        Name::new("Correction vector"),
        CorrectionVectorMarker,
        Mesh3d(meshes.add(Cuboid::new(0.09, 0.05, 1.0))),
        MeshMaterial3d(correction_material),
        Transform::from_translation(parked_marker_translation()),
    ));

    commands.spawn((
        DirectionalLight {
            illuminance: 8_500.0,
            shadow_maps_enabled: true,
            ..default()
        },
        Transform::from_rotation(Quat::from_euler(EulerRot::XYZ, -0.82, -0.58, 0.0)),
    ));
    spawn_camera(&mut commands);
}

fn project_authoritative_entry(
    view: Res<DiagnosticView>,
    mut presentation: ResMut<DiagnosticPresentation>,
    time: Res<Time>,
) {
    if view.mode.has_session_poses() {
        presentation.project_session_presentation(view.snapshot(), time.delta_secs());
    }
}

fn project_correction_markers(
    presentation: Res<DiagnosticPresentation>,
    view: Res<DiagnosticView>,
    mut target_marker: Single<
        &mut Transform,
        (
            With<CorrectionTargetMarker>,
            Without<CorrectionVectorMarker>,
        ),
    >,
    mut vector_marker: Single<&mut Transform, With<CorrectionVectorMarker>>,
) {
    let ends = presentation
        .entry_anchor
        .zip(visible_correction(&presentation, view.snapshot()))
        .and_then(|(anchor, correction)| {
            world_pose_to_scene(anchor, correction.origin, 0.10).zip(world_pose_to_scene(
                anchor,
                correction.target,
                0.10,
            ))
        });
    let Some((origin, target)) = ends else {
        target_marker.translation = parked_marker_translation();
        vector_marker.translation = parked_marker_translation();
        return;
    };
    target_marker.translation = target;
    **vector_marker = correction_vector_transform(origin, target);
}

/// Stretch the unit-length vector mesh, which points along Z, between two points.
fn correction_vector_transform(origin: Vec3, target: Vec3) -> Transform {
    let offset = target - origin;
    Transform::from_translation(origin.midpoint(target))
        .with_rotation(Quat::from_rotation_arc(
            Vec3::Z,
            offset.normalize_or(Vec3::Z),
        ))
        .with_scale(Vec3::new(1.0, 1.0, offset.length()))
}

#[allow(clippy::type_complexity)]
fn project_pose_markers(
    presentation: Res<DiagnosticPresentation>,
    view: Res<DiagnosticView>,
    mut avatar: Single<
        &mut Transform,
        (
            With<RenderedAvatar>,
            Without<SubmittedMarker>,
            Without<RealmObservedMarker>,
            Without<EntryAnchorMarker>,
        ),
    >,
    mut submitted: Single<
        &mut Transform,
        (
            With<SubmittedMarker>,
            Without<RenderedAvatar>,
            Without<RealmObservedMarker>,
            Without<EntryAnchorMarker>,
        ),
    >,
    mut observed: Single<
        &mut Transform,
        (
            With<RealmObservedMarker>,
            Without<RenderedAvatar>,
            Without<SubmittedMarker>,
            Without<EntryAnchorMarker>,
        ),
    >,
    mut entry_anchor: Query<&mut Transform, With<EntryAnchorMarker>>,
) {
    let has_session_poses = view.mode.has_session_poses();
    avatar.translation = rendered_avatar_translation(&presentation, has_session_poses);
    if !(has_session_poses && presentation.entry_anchor.is_none()) {
        avatar.rotation = Quat::from_rotation_y(presentation.heading);
    }

    let anchor = presentation.entry_anchor;
    if let (Some(anchor), Some(submitted_pose)) = (anchor, view.snapshot().submitted_pose) {
        submitted.translation = world_pose_to_scene(anchor, submitted_pose, 0.08)
            .unwrap_or_else(parked_marker_translation);
    } else {
        submitted.translation = parked_marker_translation();
    }

    if let (Some(anchor), Some(observed_pose)) = (anchor, view.snapshot().realm_observed_pose) {
        observed.translation = world_pose_to_scene(anchor, observed_pose, 0.34)
            .unwrap_or_else(parked_marker_translation);
    } else {
        observed.translation = parked_marker_translation();
    }

    let translation = if anchor.is_some() {
        Vec3::new(0.0, 0.055, 0.0)
    } else {
        parked_marker_translation()
    };
    for mut marker in &mut entry_anchor {
        marker.translation = translation;
    }
}

#[cfg(test)]
mod tests {
    use bevy::prelude::Vec3;
    use client_session::{
        ClientSnapshot, CorrectionTarget, MovementProofEvidence, SanitizedIdentity, WorldPose,
    };

    use super::{
        CorrectionTreatment, DiagnosticPresentation, PARKED_MARKER_HEIGHT,
        correction_vector_transform, rendered_avatar_translation, visible_correction,
        world_pose_to_scene,
    };

    #[test]
    fn entry_anchor_is_the_local_diagnostic_world_origin() {
        let anchor = WorldPose {
            map_id: 0,
            east: -8949.95,
            north: -132.493,
            elevation: 83.5312,
            orientation: 0.0,
        };
        assert_eq!(
            world_pose_to_scene(anchor, anchor, 0.34),
            Some(Vec3::new(0.0, 0.34, 0.0))
        );

        let other_map = WorldPose {
            map_id: 1,
            ..anchor
        };
        assert_eq!(world_pose_to_scene(anchor, other_map, 0.34), None);
    }

    #[test]
    fn live_avatar_is_parked_until_an_authoritative_entry_anchor_exists() {
        let presentation = DiagnosticPresentation::default();
        assert_eq!(
            rendered_avatar_translation(&presentation, true),
            Vec3::new(0.0, PARKED_MARKER_HEIGHT, 0.0)
        );
        assert_eq!(
            rendered_avatar_translation(&presentation, false),
            Vec3::new(0.0, 0.74, 0.0)
        );
    }

    #[test]
    fn scripted_correction_smooths_below_five_metres_and_snaps_at_the_boundary() {
        let identity = SanitizedIdentity::new(1, "Realm", "Character", 12_340).unwrap();
        let anchor = WorldPose {
            map_id: 0,
            east: 0.0,
            north: 0.0,
            elevation: 0.0,
            orientation: 0.0,
        };
        let mut snapshot = ClientSnapshot::offline(identity);
        snapshot.entry_anchor = Some(anchor);
        snapshot.correction_target = Some(CorrectionTarget::scripted(WorldPose {
            east: 4.0,
            ..anchor
        }));
        let mut presentation = DiagnosticPresentation::default();
        presentation.project_session_presentation(&snapshot, 0.15);
        assert!((presentation.rendered_pose.unwrap().east - 2.0).abs() < 0.001);
        presentation.project_session_presentation(&snapshot, 0.15);
        assert!((presentation.rendered_pose.unwrap().east - 4.0).abs() < 0.001);

        snapshot.correction_target = Some(CorrectionTarget::scripted(WorldPose {
            east: 7.0,
            ..anchor
        }));
        presentation.project_session_presentation(&snapshot, 0.01);
        assert_eq!(
            presentation.rendered_pose.unwrap().east.to_bits(),
            7.0_f32.to_bits()
        );
        assert_eq!(snapshot.realm_observed_pose, None);
    }

    #[test]
    fn smooth_correction_takes_the_same_time_at_any_distance() {
        for distance in [0.5, 2.5, 4.9] {
            let anchor = WorldPose::origin(0);
            let identity = SanitizedIdentity::new(1, "Realm", "Character", 12_340).unwrap();
            let mut snapshot = ClientSnapshot::offline(identity);
            snapshot.entry_anchor = Some(anchor);
            snapshot.correction_target = Some(CorrectionTarget::scripted(WorldPose {
                east: distance,
                ..anchor
            }));
            let mut presentation = DiagnosticPresentation::default();
            presentation.project_session_presentation(&snapshot, 0.27);
            assert!(presentation.rendered_pose.unwrap().east < distance);
            presentation.project_session_presentation(&snapshot, 0.03);
            assert!((presentation.rendered_pose.unwrap().east - distance).abs() < 0.001);
        }
    }

    #[test]
    fn correction_stays_visible_after_arrival_until_it_is_cleared() {
        let anchor = WorldPose::origin(0);
        let identity = SanitizedIdentity::new(1, "Realm", "Character", 12_340).unwrap();
        let mut snapshot = ClientSnapshot::offline(identity);
        snapshot.entry_anchor = Some(anchor);
        snapshot.correction_target = Some(CorrectionTarget::scripted(WorldPose {
            north: 3.0,
            ..anchor
        }));
        let mut presentation = DiagnosticPresentation::default();
        presentation.project_session_presentation(&snapshot, 1.0);
        let correction = visible_correction(&presentation, &snapshot).unwrap();
        assert_eq!(correction.delta_metres(), Some(3.0));
        assert!(matches!(
            correction.treatment,
            CorrectionTreatment::Smooth { .. }
        ));

        snapshot.correction_target = None;
        presentation.project_session_presentation(&snapshot, 0.01);
        assert_eq!(visible_correction(&presentation, &snapshot), None);
    }

    #[test]
    fn only_a_disagreeing_reconnect_is_shown_as_a_correction() {
        for (east, shown) in [(0.1, false), (1.0, true)] {
            let anchor = WorldPose::origin(0);
            let identity = SanitizedIdentity::new(1, "Realm", "Character", 12_340).unwrap();
            let mut snapshot = ClientSnapshot::offline(identity);
            snapshot.entry_anchor = Some(anchor);
            snapshot.predicted_pose = Some(anchor);
            snapshot.movement_proof = Some(MovementProofEvidence {
                expected: anchor,
                observed: Some(WorldPose { east, ..anchor }),
                tolerance_metres: 0.25,
            });
            let mut presentation = DiagnosticPresentation::default();
            presentation.project_session_presentation(&snapshot, 0.01);
            assert_eq!(
                visible_correction(&presentation, &snapshot).is_some(),
                shown
            );
        }
    }

    #[test]
    fn correction_vector_spans_origin_to_target_in_every_direction() {
        let origin = Vec3::new(1.0, 0.1, 2.0);
        for offset in [Vec3::X, Vec3::NEG_X, Vec3::Z, Vec3::NEG_Z] {
            let target = origin + offset * 3.0;
            let vector = correction_vector_transform(origin, target);
            assert!(vector.transform_point(Vec3::Z * -0.5).distance(origin) < 0.001);
            assert!(vector.transform_point(Vec3::Z * 0.5).distance(target) < 0.001);
        }
    }

    #[test]
    fn scripted_correction_snaps_on_map_change_without_relabelling_realm_observation() {
        let identity = SanitizedIdentity::new(1, "Realm", "Character", 12_340).unwrap();
        let anchor = WorldPose {
            map_id: 0,
            east: 1.0,
            north: 2.0,
            elevation: 3.0,
            orientation: 0.0,
        };
        let target = WorldPose {
            map_id: 1,
            east: 9.0,
            ..anchor
        };
        let mut snapshot = ClientSnapshot::offline(identity);
        snapshot.entry_anchor = Some(anchor);
        snapshot.predicted_pose = Some(anchor);
        snapshot.realm_observed_pose = Some(anchor);
        snapshot.correction_target = Some(CorrectionTarget::scripted(target));
        let mut presentation = DiagnosticPresentation::default();
        presentation.project_session_presentation(&snapshot, 0.01);
        assert_eq!(presentation.rendered_pose, Some(target));
        assert_eq!(presentation.rendered_planar, bevy::prelude::Vec2::ZERO);
        assert_eq!(snapshot.realm_observed_pose, Some(anchor));
    }

    #[test]
    fn reconnect_observation_snaps_at_the_same_five_metre_boundary() {
        let identity = SanitizedIdentity::new(1, "Realm", "Character", 12_340).unwrap();
        let anchor = WorldPose::origin(0);
        let reconnect = WorldPose {
            east: 5.0,
            ..anchor
        };
        let mut snapshot = ClientSnapshot::offline(identity);
        snapshot.entry_anchor = Some(anchor);
        snapshot.predicted_pose = Some(anchor);
        snapshot.realm_observed_pose = Some(reconnect);
        snapshot.movement_proof = Some(MovementProofEvidence {
            expected: anchor,
            observed: Some(reconnect),
            tolerance_metres: 0.25,
        });

        let mut presentation = DiagnosticPresentation::default();
        presentation.project_session_presentation(&snapshot, 0.01);
        assert_eq!(presentation.rendered_pose, Some(reconnect));
    }
}
