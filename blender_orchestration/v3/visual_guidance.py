"""Measure projected shape differences for producer guidance, independently of QA scores."""
from __future__ import annotations

from collections import deque
from pathlib import Path
import json
import math
from statistics import median

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .checkpoints import sha256_file, write_json_atomic
from .reviewer import verify_render_evidence

BANDS = {'head': (.84, 1.), 'shoulders_and_arms': (.60, .84), 'waist_and_hips': (.40, .60),
         'legs': (.12, .40), 'feet': (0., .12)}
HEIGHT = 240
WIDTH = 480


def load_profile(path, manifest):
    """Bind measured panels to the exact approved source image."""
    profile = json.loads(Path(path).read_text())
    source = next((e for e in manifest.entries if e.sha256 == profile['reference_sha256']), None)
    if source is None or sha256_file(source.path) != source.sha256:
        raise ValueError('Visual guidance requires a matching approved reference')
    views = profile['views']
    if not views or set(views) - {'front', 'three_quarter', 'side', 'rear'}:
        raise ValueError('Visual guidance requires named full-body reference panels')
    for spec in views.values():
        x0, y0, x1, y1 = spec['crop_px']
        if not (0 <= x0 < x1 <= source.width and 0 <= y0 < y1 <= source.height and y1 - y0 >= 100):
            raise ValueError('Invalid visual guidance panel crop')
        if not 0 <= spec.get('background_tolerance', 12) <= 127:
            raise ValueError('Invalid visual guidance background tolerance')
        for landmark in spec.get('landmarks', {}).values():
            x, y = landmark['px']
            radius = landmark['radius_px']
            if not (x0 <= x < x1 and y0 <= y < y1 and 0 <= radius < y1 - y0):
                raise ValueError('Invalid visual guidance landmark')
    return profile, source.path


def load_attachment_profile(path):
    profile = json.loads(Path(path).read_text())
    if not isinstance(profile, dict) or not isinstance(profile.get('pairs'), list) or not profile['pairs']:
        raise ValueError('Attachment guidance requires a nonempty list of pairs')

    def finite(value):
        return type(value) in (int, float) and math.isfinite(value)

    pairs = []
    for pair in profile['pairs']:
        if not isinstance(pair, dict) or any(
            not isinstance(pair.get(key), str) or not pair[key].strip() for key in ('subject', 'support')
        ) or pair['subject'] == pair['support']:
            raise ValueError('Attachment guidance requires distinct subject and support surfaces')
        if any(not finite(pair.get(key)) or pair[key] < 0 for key in ('clearance_m', 'penetration_m')):
            raise ValueError('Attachment guidance requires finite nonnegative tolerances in metres')
        bounds = pair.get('bounds')
        if bounds is not None and (
            not isinstance(bounds, list) or len(bounds) != 2
            or any(not isinstance(pt, list) or len(pt) != 3 or not all(map(finite, pt)) for pt in bounds)
            or any(lo >= hi for lo, hi in zip(*bounds))
        ):
            raise ValueError('Attachment guidance requires ordered 3D world bounds')
        normalized = {k: pair[k] for k in ('subject', 'support', 'clearance_m', 'penetration_m')} | {'bounds': bounds}
        if 'max_bound_shift_m' in pair:
            limits = pair['max_bound_shift_m']
            if not isinstance(limits, dict) or not limits or any(
                axis not in ('x', 'y', 'z') or not finite(limit) or limit < 0 for axis, limit in limits.items()
            ):
                raise ValueError('Attachment guidance requires finite nonnegative world-axis limits in metres')
            normalized['max_bound_shift_m'] = limits
        if 'max_intersecting_triangle_pairs' in pair:
            limit = pair['max_intersecting_triangle_pairs']
            if type(limit) is not int or limit < 0:
                raise ValueError('Attachment guidance requires a nonnegative integer intersection limit')
            normalized['max_intersecting_triangle_pairs'] = limit
        pairs.append(normalized)
    return {'focus': profile.get('focus'), 'pairs': pairs}


def compare_attachment_bounds(before, after):
    """Check the declared limits on evaluated whole-subject bounds, independent of the join crop."""
    checks = []
    for prior, proposal in zip(before, after, strict=True):
        for axis, limit in prior.get('max_bound_shift_m', {}).items():
            initial = prior.get('subject_world_bounds')
            final = proposal.get('subject_world_bounds')
            check = {'subject': prior['subject'], 'support': prior['support'], 'axis': axis, 'limit_m': limit}
            if initial is None or final is None:
                checks.append(check | {'passed': False, 'status': 'NOT_MEASURED'})
                continue
            i = 'xyz'.index(axis)
            low_shift = final[0][i] - initial[0][i]
            high_shift = final[1][i] - initial[1][i]
            passed = max(abs(low_shift), abs(high_shift)) <= limit + 1e-6
            checks.append(check | {
                'passed': passed, 'status': 'WITHIN_LIMIT' if passed else 'EXCEEDED',
                'min_bound_delta_m': round(low_shift, 6), 'max_bound_delta_m': round(high_shift, 6),
            })
    return checks


def check_attachment_intersections(reports):
    checks = []
    for report in reports:
        if 'max_intersecting_triangle_pairs' not in report:
            continue
        limit = report['max_intersecting_triangle_pairs']
        count = report.get('intersecting_triangle_pairs')
        passed = count is not None and count <= limit
        checks.append({
            'subject': report['subject'], 'support': report['support'], 'limit': limit, 'observed': count,
            'passed': passed,
            'status': 'NOT_MEASURED' if count is None else ('WITHIN_LIMIT' if passed else 'EXCEEDED'),
        })
    return checks


def attachment_prompt(reports):
    lines = []
    for report in reports:
        label = f"{report['subject']} to {report['support']}"
        summary = [f"{label}: {report['status']}"]
        islands = report.get('islands', [])
        samples = sum(i['samples'] for i in islands)
        if samples:
            contacts = sum(i.get('within_tolerance', 0) for i in islands)
            summary.append(f"{contacts}/{samples} samples within tolerance")
        for i, island in enumerate(islands, 1):
            n = island['samples']
            if n and island['within_tolerance'] < n:
                summary.append(f"island {i}: {n - island['within_tolerance']}/{n} outside tolerance, "
                               f"max outside {island['max_gap_m']:.3f} m, inside {island['max_penetration_m']:.3f} m"
                               + (', unattached' if island['unattached'] else ''))
        summary.append(f"join limits +{report['clearance_m']:.3f}/-{report['penetration_m']:.3f} m")
        if report.get('bounds'):
            summary.append(f"world bounds {report['bounds']}")
        if limits := report.get('max_bound_shift_m'):
            summary.append('Keep both evaluated subject bounds within these world-axis shifts: '
                           + ', '.join(f"{axis.upper()} {limit:g} m" for axis, limit in limits.items()))
        if 'intersecting_triangle_pairs' in report:
            summary.append(f"{report['intersecting_triangle_pairs']} intersecting triangle pairs")
        if 'max_intersecting_triangle_pairs' in report:
            summary.append(f"Limit intersecting triangle pairs to {report['max_intersecting_triangle_pairs']}")
        lines.append('. '.join(summary))
    return '\n'.join(lines)


def _largest_component(mask):
    pixels = bytearray(mask.tobytes())
    width, height = mask.size
    longest = []
    for start, marked in enumerate(pixels):
        if not marked:
            continue
        pixels[start] = 0
        queue = deque([start])
        component = [start]
        while queue:
            index = queue.popleft()
            x, y = index % width, index // width
            for neighbor in (index - 1 if x else -1, index + 1 if x + 1 < width else -1,
                             index - width if y else -1, index + width if y + 1 < height else -1):
                if neighbor >= 0 and pixels[neighbor]:
                    pixels[neighbor] = 0
                    component.append(neighbor)
                    queue.append(neighbor)
        if len(component) > len(longest):
            longest = component
    result = bytearray(width * height)
    for index in longest:
        result[index] = 255
    return Image.frombytes('L', (width, height), bytes(result))


def _reference_mask(panel, tolerance):
    if 'A' in panel.getbands() and panel.getchannel('A').getextrema()[0] < 128:
        return panel.getchannel('A').point(lambda p: 255 if p >= 128 else 0)
    rgb = panel.convert('RGB')
    w, h = rgb.size
    edge = [rgb.getpixel((x, y)) for y in (0, h - 1) for x in range(w)]
    edge += [rgb.getpixel((x, y)) for x in (0, w - 1) for y in range(h)]
    bg = tuple(int(median(channel)) for channel in zip(*edge))
    channels = ImageChops.difference(rgb, Image.new('RGB', rgb.size, bg)).split()
    distance = ImageChops.lighter(ImageChops.lighter(*channels[:2]), channels[2])
    mask = distance.point(lambda p: 255 if p > tolerance else 0)
    return _largest_component(mask.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5)))


def _normalize(mask):
    bounds = mask.getbbox()
    if not bounds:
        raise ValueError('Empty silhouette mask')
    x0, y0, x1, y1 = bounds
    if x0 == 0 or y0 == 0 or x1 == mask.width or y1 == mask.height:
        raise ValueError('Silhouette touches a crop edge')
    height = y1 - y0
    width = max(1, round((x1 - x0) * HEIGHT / height))
    if height < .45 * mask.height or width > WIDTH:
        raise ValueError('Expected one complete, upright figure in the silhouette crop')
    normalized = Image.new('L', (WIDTH, HEIGHT))
    normalized.paste(mask.crop(bounds).resize((width, HEIGHT), Image.Resampling.NEAREST), ((WIDTH - width) // 2, 0))
    return bounds, normalized


def _relative(point, bounds):
    x, y = point
    x0, y0, x1, y1 = bounds
    height = y1 - y0
    return ((x - (x0 + x1) / 2) / height, (y1 - y) / height)


def _areas(ref, render):
    return ImageChops.darker(ref, render).histogram()[255], ImageChops.lighter(ref, render).histogram()[255]


def _band_metrics(ref, render, low, high):
    box = (0, round(HEIGHT * (1 - high)), WIDTH, round(HEIGHT * (1 - low)))
    a, b = ref.crop(box), render.crop(box)
    intersection, union = _areas(a, b)
    ref_row, render_row = [], []
    for y in range(a.height):
        ref_row.append(a.crop((0, y, WIDTH, y + 1)).histogram()[255])
        render_row.append(b.crop((0, y, WIDTH, y + 1)).histogram()[255])
    center = len(ref_row) // 2
    sample_range = slice(max(0, center - 3), center + 4)
    spans, gaps = [], []
    for mask in (a, b):
        row_shapes = []
        for y in range(*sample_range.indices(mask.height)):
            xs = [x for x, visible in enumerate(mask.crop((0, y, WIDTH, y + 1)).tobytes()) if visible]
            if xs:
                row_shapes.append((xs[-1] - xs[0] + 1, max((r - l - 1 for l, r in zip(xs, xs[1:])), default=0)))
        spans.append(round(median([span for span, _ in row_shapes]) / HEIGHT, 3) if row_shapes else 0.0)
        gaps.append(round(median([gap for _, gap in row_shapes]) / HEIGHT, 3) if row_shapes else 0.0)
    return {'iou': round(intersection / union, 3) if union else None,
            'mean_occupied_width_delta_per_height': round((sum(render_row) - sum(ref_row)) / (HEIGHT * len(ref_row)), 3),
            'midband_outer_span_per_height': spans, 'midband_inner_gap_per_height': gaps,
            'midband_occupied_width_per_height': [round(median(rows[sample_range]) / HEIGHT, 3) for rows in (ref_row, render_row)]}


def measure_views(profile, source, renders, directory):
    """Save height-aligned contours, panel landmarks and hashed metric evidence."""
    verify_render_evidence(renders, full_body=True)
    if sha256_file(source) != profile['reference_sha256']:
        raise ValueError('Guidance reference digest changed')
    by_view = {r['view']: r for r in renders}
    result = {'reference_sha256': profile['reference_sha256'], 'normalization': 'sole=0, apex=1, x relative to silhouette midpoint',
              'views': {}}
    overlay = Image.new('RGB', (len(profile['views']) * 360, 275), '#25282d')
    draw = ImageDraw.Draw(overlay)
    with Image.open(source) as image:
        for index, (view, spec) in enumerate(profile['views'].items()):
            r = by_view.get(view)
            if r is None:
                raise ValueError(f'Missing matching render for {view}')
            crop = spec['crop_px']
            panel = image.crop(crop)
            reference = _reference_mask(panel, spec.get('background_tolerance', 12))
            mirrored = spec.get('mirror', False)
            if mirrored:
                reference = reference.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            with Image.open(r['path']) as rendered:
                if 'A' not in rendered.getbands():
                    raise ValueError('Projected silhouette evidence requires alpha-mask renders')
                rendered_mask = rendered.getchannel('A').point(lambda p: 255 if p >= 128 else 0)
            ref_bounds, ref = _normalize(reference)
            render_bounds, render = _normalize(rendered_mask)
            points = {}
            for name, landmark in spec.get('landmarks', {}).items():
                px, py = landmark['px']
                x, y = px - crop[0], py - crop[1]
                x = reference.width - 1 - x if mirrored else x
                target = _relative((x, y), ref_bounds)
                tolerance = landmark['radius_px'] / (ref_bounds[3] - ref_bounds[1])
                current = r.get('projected_landmarks', {}).get(name)
                if current is not None:
                    current = _relative((current[0] * rendered_mask.width, current[1] * rendered_mask.height), render_bounds)
                points[name] = {'target': [round(t, 3) for t in target],
                                'radius': round(tolerance, 3),
                                'render': [round(t, 3) for t in current] if current is not None else None}
            intersection, union = _areas(ref, render)
            result['views'][view] = {'mirrored_reference': mirrored, 'render_sha256': r['sha256'],
                'iou': round(intersection / union, 3), 'reference_mask_bounds': list(ref_bounds),
                'render_mask_bounds': list(render_bounds), 'landmarks': points,
                'bands': {k: _band_metrics(ref, render, lo, hi) for k, (lo, hi) in BANDS.items()}}
            overlap = Image.new('RGB', ref.size, '#25282d')
            overlap.paste('#55b9e0', (0, 0), ref)
            overlap.paste('#e9a456', (0, 0), render)
            overlap.paste('#d8dadd', (0, 0), ImageChops.darker(ref, render))
            overlay.paste(overlap.crop((60, 0, WIDTH - 60, HEIGHT)), (index * 360, 24))
            draw.text((index * 360 + 8, 7), f'{view}  blue=reference  amber=render', fill='white')
    directory.mkdir(parents=True, exist_ok=True)
    sheet = directory / 'silhouette_overlay.png'
    overlay.save(sheet)
    result['overlay_sha256'] = sha256_file(sheet)
    write_json_atomic(directory / 'visual_guidance.json', result)
    return result, sheet


def prompt_metrics(result, *, vertical_range=(0., 1.)):
    """Keep numeric context tied to observable views and explicit landmark tolerance."""
    lines = ['Projected differences. Y is height above soles, normalized by the visible figure height. '
             'X is relative to the silhouette midpoint in the same units. Values reflect poses, projection and contours. '
             'For each point, reference radius is the reading tolerance. Render points are anatomical estimates where available. '
             'A mirrored profile compares envelope only. Check the original images for asymmetric details.']
    bottom, top = vertical_range
    for view, values in result['views'].items():
        lines.append(f'{view} (mirrored reference={values["mirrored_reference"]}, silhouette IoU={values["iou"]}):')
        for name, v in values['bands'].items():
            band_bottom, band_top = BANDS[name]
            if band_top <= bottom or band_bottom >= top:
                continue
            a, b = v['midband_occupied_width_per_height']
            line = f'  {name} IoU {v["iou"]}; mid-band occupied width reference {a:.3f}, render {b:.3f}.'
            if name in {'legs', 'feet'} and view in {'front', 'rear'}:
                line += (f' Reference/render outer span {v["midband_outer_span_per_height"]}; '
                         f'inner gap {v["midband_inner_gap_per_height"]}.')
            lines.append(line)
        for name, v in values['landmarks'].items():
            if bottom <= v['target'][1] <= top:
                lines.append(f'  {name}: reference XY {v["target"]} ±{v["radius"]:.3f}; render {v["render"]}.')
    return '\n'.join(lines)
