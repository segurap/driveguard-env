// Experimental P1-05 producer. Separate build only; never reads GNSS/localization.
#if DRIVEGUARD_TRUTH_EXPORTER
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Awsim.Common;
using Awsim.Scene.AutowareSimulationDemo;
using ROS2;
using UnityEngine;

public sealed class DriveGuardTruthExporter : MonoBehaviour
{
    [Serializable] public class Vector { public double x, y, z; }
    [Serializable] public class Rotation { public double x, y, z, w; }
    [Serializable] public class Contact
    {
        public string collider_id;
        public string object_path;
        public double last_observed_sim_seconds;
    }
    [Serializable] public class Frame
    {
        public int schema_version = 1;
        public string session_id;
        public long epoch, sequence;
        public int stamp_sec;
        public uint stamp_nanosec;
        public string frame_id = "map", child_frame_id = "awsim_ego_body";
        public string sampling_phase = "LateUpdate";
        public string pose_reference_path, rigidbody_path;
        public double physics_fixed_time_seconds;
        public Vector position_m, linear_velocity_body_mps, angular_velocity_body_radps;
        public Rotation orientation;
        public int active_contact_count;
        public Contact[] contacts;
        public bool initial_contact_state_known = false;
        public bool collision_truth_qualified = false;
        public bool base_link_mapping_qualified = false;
        public string qualification_case = "normal";
        public Vector base_link_offset_body_m;
        public bool contact_query_complete;
        public bool collision_seen_in_epoch;
        public int qualification_stamp_offset_seconds;
        public string collision_policy_id = "ego-nonwheel-body-v1";
    }

    private Transform poseReference;
    private Rigidbody body;
    private IPublisher<std_msgs.msg.String> publisher;
    private readonly Dictionary<string, Contact> contacts = new Dictionary<string, Contact>();
    private readonly string session = Guid.NewGuid().ToString("N");
    private long sequence, epoch, lastStamp = -1;
    private double nextPublish;
    private Transform baseMarker;
    private string testCase = "normal";
    private bool collisionSeen;
    private Collider[] bodyColliders;
    private Vector3? previousPosition;
    private int qualificationStampOffset;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void Install()
    {
        var egos = UnityEngine.Object.FindObjectsByType<EgoVehicle>();
        if (egos.Length != 1 || egos[0].Vehicle == null)
        {
            Debug.LogError("DriveGuard truth: expected exactly one ego vehicle; no exporter installed");
            return;
        }
        var bodies = egos[0].Vehicle.GetComponentsInChildren<Rigidbody>(true);
        if (bodies.Length != 1 || bodies[0].transform != egos[0].Vehicle.transform)
        {
            Debug.LogError("DriveGuard truth: ambiguous/missing ego rigidbody; no exporter installed");
            return;
        }
        var exporter = bodies[0].gameObject.AddComponent<DriveGuardTruthExporter>();
        exporter.body = bodies[0];
        exporter.poseReference = egos[0].Vehicle.transform;
    }

    private IEnumerator Start()
    {
        // Scene initialization establishes the AWSIM ROS node before the next frame.
        yield return null;
        if (body == null || poseReference == null || MgrsPosition.Instance == null)
        {
            Debug.LogError("DriveGuard truth: missing physics/reference/map origin");
            enabled = false;
            yield break;
        }
        publisher = AwsimRos2Node.CreatePublisher<std_msgs.msg.String>("/driveguard/ground_truth");
        var markers = poseReference.GetComponentsInChildren<Transform>(true).Where(t => t.name == "base_link").ToArray();
        if (markers.Length == 1) baseMarker = markers[0];
        bodyColliders = body.GetComponentsInChildren<Collider>(true).Where(c => c.attachedRigidbody == body && !c.isTrigger && !(c is WheelCollider)).ToArray();
        Debug.Log("DriveGuard truth exporter v1 ready: " + HierarchyPath(poseReference));
        if (Environment.GetCommandLineArgs().Contains("--driveguard-truth-qualification")) StartCoroutine(Qualify());
    }

    private static string HierarchyPath(Transform value)
    {
        return value.parent == null ? value.name : HierarchyPath(value.parent) + "/" + value.name;
    }

    private static Vector Convert(Vector3 value) => new Vector { x = value.x, y = value.y, z = value.z };

    private void BeginEpoch()
    {
        epoch++; sequence = 0; contacts.Clear(); collisionSeen = false; previousPosition = null;
    }

    // Exact shape overlap at each heartbeat establishes initial coverage for supported
    // body colliders. WheelCollider support contacts are deliberately excluded.
    private bool QueryContacts(int sec, uint nsec)
    {
        contacts.Clear();
        bool complete = bodyColliders.Length > 0;
        foreach (var own in bodyColliders)
        {
            if (!own.enabled || !own.gameObject.activeInHierarchy) continue;
            if (!(own is BoxCollider || own is SphereCollider || own is CapsuleCollider || (own is MeshCollider mesh && mesh.convex)))
            { complete = false; continue; }
            var bounds = own.bounds;
            foreach (var other in Physics.OverlapBox(bounds.center, bounds.extents + Vector3.one * 0.001f, Quaternion.identity, ~0, QueryTriggerInteraction.Ignore))
            {
                if (other.attachedRigidbody == body || other is WheelCollider || Physics.GetIgnoreLayerCollision(own.gameObject.layer, other.gameObject.layer) || Physics.GetIgnoreCollision(own, other)) continue;
                if (!Physics.ComputePenetration(own, own.transform.position, own.transform.rotation,
                    other, other.transform.position, other.transform.rotation, out var direction, out var distance) || distance <= 0.0001f) continue;
                var id = other.GetEntityId().ToString();
                contacts[id] = new Contact { collider_id = id, object_path = HierarchyPath(other.transform), last_observed_sim_seconds = sec + nsec / 1e9 };
            }
        }
        if (contacts.Count > 0) collisionSeen = true;
        return complete;
    }

    private void LateUpdate()
    {
        if (publisher == null || Time.realtimeSinceStartupAsDouble < nextPublish) return;
        nextPublish = Time.realtimeSinceStartupAsDouble + 0.1;
        AwsimRos2Node.GetTime(out var sec, out var nsec);
        sec -= qualificationStampOffset;
        long stamp = (long)sec * 1000000000L + nsec;
        var elapsed = lastStamp < 0 ? 0 : (stamp - lastStamp) / 1e9;
        var jumped = previousPosition.HasValue && elapsed >= 0 &&
            Vector3.Distance(previousPosition.Value, body.position) > Math.Max(5.0, body.linearVelocity.magnitude * elapsed * 2 + 0.5);
        if ((lastStamp >= 0 && stamp < lastStamp) || jumped)
        {
            BeginEpoch();
        }
        lastStamp = stamp;
        previousPosition = body.position;
        // Physics state, not renderer-interpolated Transform state. Install verifies
        // that the declared pose reference is this rigidbody's root object.
        var rotation = Ros2Utility.UnityToRosRotation(body.rotation).normalized;
        var position = Ros2Utility.UnityToRos2Position(body.position) + MgrsPosition.Instance.Mgrs.Position;
        var localVelocity = Quaternion.Inverse(body.rotation) * body.GetPointVelocity(body.position);
        var localAngular = Quaternion.Inverse(body.rotation) * body.angularVelocity;
        var queryComplete = QueryContacts(sec, nsec);
        var offset = baseMarker == null ? Vector3.zero : poseReference.InverseTransformPoint(baseMarker.position);
        var mappingKnown = baseMarker != null && Vector3.Distance(offset, new Vector3(0, 0.04f, 0)) < 0.0001f &&
            Quaternion.Angle(Quaternion.Inverse(poseReference.rotation) * baseMarker.rotation, Quaternion.identity) < 0.001f;
        var frame = new Frame
        {
            session_id = session, epoch = epoch, sequence = sequence++, stamp_sec = sec, stamp_nanosec = nsec,
            pose_reference_path = HierarchyPath(poseReference), rigidbody_path = HierarchyPath(body.transform),
            physics_fixed_time_seconds = Time.fixedTimeAsDouble,
            position_m = Convert(position),
            orientation = new Rotation { x = rotation.x, y = rotation.y, z = rotation.z, w = rotation.w },
            linear_velocity_body_mps = Convert(Ros2Utility.UnityToRos2Position(localVelocity)),
            angular_velocity_body_radps = Convert(Ros2Utility.UnityToRos2AngularVelocity(localAngular)),
            active_contact_count = contacts.Count, contacts = contacts.Values.OrderBy(c => c.collider_id).ToArray(),
            qualification_case = testCase, contact_query_complete = queryComplete,
            initial_contact_state_known = queryComplete, collision_seen_in_epoch = collisionSeen,
            qualification_stamp_offset_seconds = qualificationStampOffset,
            collision_truth_qualified = queryComplete, base_link_mapping_qualified = mappingKnown,
            base_link_offset_body_m = baseMarker == null ? null : Convert(Ros2Utility.UnityToRos2Position(poseReference.InverseTransformPoint(baseMarker.position)))
        };
        publisher.Publish(new std_msgs.msg.String { Data = JsonUtility.ToJson(frame) });
    }

    private void ObserveContact(Collision collision)
    {
        var other = collision.collider;
        if (other == null || other.transform.IsChildOf(body.transform)) return;
        AwsimRos2Node.GetTime(out var sec, out var nsec);
        var id = other.GetEntityId().ToString();
        contacts[id] = new Contact
        {
            collider_id = id, object_path = HierarchyPath(other.transform),
            last_observed_sim_seconds = sec + nsec / 1000000000.0
        };
        collisionSeen = true;
    }
    private void OnCollisionEnter(Collision collision) { if (publisher != null) ObserveContact(collision); }
    private void OnCollisionStay(Collision collision) { if (publisher != null) ObserveContact(collision); }
    private void OnCollisionExit(Collision collision) { contacts.Remove(collision.collider.GetEntityId().ToString()); }
    private void OnDestroy()
    {
        if (publisher != null) AwsimRos2Node.RemovePublisher<std_msgs.msg.String>(publisher);
    }

    // Explicit opt-in fixture test, not a drive/route baseline. Disable the demo's
    // control loop, lift the actual ego clear of road/NPCs and command physics only.
    private IEnumerator Qualify()
    {
        yield return new WaitForSecondsRealtime(8);
        var demos = UnityEngine.Object.FindObjectsByType<Awsim.Scene.AutowareSimulationDemo.AutowareSimulationDemo>();
        foreach (var demo in demos) demo.enabled = false;
        body.isKinematic = false; body.constraints = RigidbodyConstraints.None;
        body.useGravity = false;
        body.interpolation = RigidbodyInterpolation.None;
        body.position += Vector3.up * 100;
        body.rotation = Quaternion.identity;
        body.linearVelocity = Vector3.zero; body.angularVelocity = Vector3.zero;
        Physics.SyncTransforms(); BeginEpoch();
        testCase = "stationary";
        yield return new WaitForSecondsRealtime(2);
        testCase = "straight"; body.WakeUp(); body.linearVelocity = Vector3.forward * 2;
        yield return new WaitForSecondsRealtime(3);
        testCase = "turn"; body.linearVelocity = Vector3.zero; body.angularVelocity = Vector3.up * 0.3f;
        yield return new WaitForSecondsRealtime(3);
        body.angularVelocity = Vector3.zero;
        testCase = "teleport"; body.position += Vector3.right * 10; Physics.SyncTransforms();
        yield return new WaitForSecondsRealtime(2);
        // Explicit labelled timestamp injection tests the producer's backward-time
        // branch; it does not claim the AWSIM UI can rewind Unity's physics clock.
        testCase = "rewind"; qualificationStampOffset = 5;
        yield return new WaitForSecondsRealtime(2);
        // A dedicated sphere above the car isolates the controlled contact from
        // wheel/road support and the vehicle's existing mesh geometry.
        var sphere = body.gameObject.AddComponent<SphereCollider>();
        sphere.center = Vector3.up * 20; sphere.radius = 0.5f;
        bodyColliders = bodyColliders.Concat(new Collider[] { sphere }).ToArray();
        var obstacle = GameObject.CreatePrimitive(PrimitiveType.Cube);
        obstacle.name = "DriveGuardQualificationContact";
        obstacle.transform.position = body.position + Vector3.up * 20;
        obstacle.transform.localScale = Vector3.one * 0.5f;
        Physics.SyncTransforms(); testCase = "contact";
        // First sample sees initial overlap before the dynamic solver separates it.
        for (int i = 0; i < 30; i++)
        {
            obstacle.transform.position = body.position + Vector3.up * 20;
            Physics.SyncTransforms();
            yield return new WaitForSecondsRealtime(0.1f);
        }
        Destroy(obstacle); Destroy(sphere);
        bodyColliders = bodyColliders.Where(c => c != sphere).ToArray();
        body.linearVelocity = Vector3.zero; body.angularVelocity = Vector3.zero;
        testCase = "clear";
        yield return new WaitForSecondsRealtime(2);
        testCase = "complete";
    }
}
#endif
