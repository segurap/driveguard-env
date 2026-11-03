"""Propose a short same-lanelet route near captured ego truth; never send commands.

Candidate geometry only. Lane direction, actual routing and localization must be
confirmed with Autoware before this becomes an executable baseline scenario.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from truth_goal import rotate


def distance(a, b):
    return math.hypot(a[0]-b[0], a[1]-b[1])


def lengths(points):
    result = [0.0]
    for a, b in zip(points, points[1:]):
        result.append(result[-1]+distance(a, b))
    return result


def at(points, cumulative, position):
    for i in range(len(points)-1):
        if cumulative[i+1] >= position and cumulative[i+1] > cumulative[i]:
            fraction = (position-cumulative[i])/(cumulative[i+1]-cumulative[i])
            return [a+(b-a)*fraction for a, b in zip(points[i], points[i+1])]
    return points[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--map', required=True, type=Path)
    parser.add_argument('--truth-run', required=True, type=Path)
    args = parser.parse_args()
    topic = args.truth_run/'topics.json'
    capture = json.loads(topic.read_text())
    frame = capture['frames'][-1]
    if capture['status'] != 'passed' or frame.get('qualification_case') != 'normal' or not frame.get('base_link_mapping_qualified'):
        raise ValueError('Need normal-mode truth with available marker mapping')
    delta = rotate(frame['orientation'], [frame['base_link_offset_body_m'][a] for a in 'xyz'])
    start = [frame['position_m'][a]+delta[i] for i, a in enumerate('xyz')]
    q = frame['orientation']
    yaw = math.atan2(2*(q['w']*q['z']+q['x']*q['y']), 1-2*(q['y']**2+q['z']**2))
    root = ET.parse(args.map).getroot()
    nodes = {}
    for node in root.findall('node'):
        tags = {t.attrib['k']: t.attrib['v'] for t in node.findall('tag')}
        if all(k in tags for k in ('local_x', 'local_y', 'ele')):
            nodes[node.attrib['id']] = [float(tags[k]) for k in ('local_x', 'local_y', 'ele')]
    ways = {w.attrib['id']: [nodes[n.attrib['ref']] for n in w.findall('nd') if n.attrib['ref'] in nodes]
            for w in root.findall('way')}
    candidates = []
    for relation in root.findall('relation'):
        tags = {t.attrib['k']: t.attrib['v'] for t in relation.findall('tag')}
        if tags.get('type') != 'lanelet' or tags.get('subtype') != 'road':
            continue
        members = {m.attrib['role']: m.attrib['ref'] for m in relation.findall('member') if m.attrib['type'] == 'way'}
        if not all(k in members and len(ways.get(members[k], [])) >= 2 for k in ('left', 'right')):
            continue
        left, right = ways[members['left']], ways[members['right']]
        if distance(left[0], right[0]) > distance(left[0], right[-1]):
            right = list(reversed(right))
        ll, rr = lengths(left), lengths(right)
        count = max(2, math.ceil(max(ll[-1], rr[-1])))
        center = [[(a+b)/2 for a, b in zip(at(left,ll,ll[-1]*i/count), at(right,rr,rr[-1]*i/count))]
                  for i in range(count+1)]
        cumulative = lengths(center)
        for i, (a, b) in enumerate(zip(center, center[1:])):
            dx, dy = b[0]-a[0], b[1]-a[1]
            if dx*dx+dy*dy == 0:
                continue
            fraction = max(0, min(1, ((start[0]-a[0])*dx+(start[1]-a[1])*dy)/(dx*dx+dy*dy)))
            projection = [x+(y-x)*fraction for x, y in zip(a,b)]
            heading = math.atan2(dy, dx)
            angle = abs(math.atan2(math.sin(heading-yaw), math.cos(heading-yaw)))
            along = cumulative[i]+fraction*distance(a,b)
            forward = min(20.0, cumulative[-1]-along-2)
            error = distance(start, projection)
            if error > 3 or angle > 0.5 or forward < 10:
                continue
            goal = at(center, cumulative, along+forward)
            before = at(center, cumulative, along+forward-0.5)
            goal_yaw = math.atan2(goal[1]-before[1],goal[0]-before[0])
            goal[2] += start[2]-projection[2]
            candidates.append(dict(lanelet_id=relation.attrib['id'], lateral_distance_m=error,
                                   heading_error_rad=angle, forward_distance_m=forward,
                                   start=dict(zip(('x','y','z'),start),yaw=yaw),
                                   goal=dict(zip(('x','y','z'),goal),yaw=goal_yaw)))
    if not candidates:
        raise ValueError('No nearby forward road lanelet with at least 10 m remaining; do not invent a goal')
    chosen = min(candidates,key=lambda c:c['lateral_distance_m']+c['heading_error_rad'])
    result = dict(status='candidate_only', route_validated=False, engage_requested=False,
                  selection='Nearest heading-aligned road lanelet; goal 10-20 m forward on the same approximate centerline',
                  candidate=chosen, inputs=[dict(path=str(p.resolve()),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in (args.map,topic)])
    output=args.map.parent/'route-candidate.json'
    output.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
