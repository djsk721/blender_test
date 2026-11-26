"""Compare actual Blender render crops without treating a regional verdict as stage approval."""
import json
from pathlib import Path

from PIL import Image, ImageDraw

from .agents import response_failure
from .checkpoints import sha256_file, write_json_atomic
from .reviewer import _extract_json, verify_render_evidence

# Fractions of the projected standing figure measured upward from its feet.
REGIONS = {'proportions': (0.0, 1.0), 'collar': (0.72, 0.96), 'ears': (0.78, 1.0), 'boots': (0, .36), 'sleeves': (.47, .86), 'waist': (.40, .78), 'hair': (.47, 1.0)}


def region_sheet(renders, region, path):
    verify_render_evidence(renders, full_body=True)
    low, high = REGIONS[region]
    sheet = Image.new('RGB', (1440, 460), '#222227')
    draw = ImageDraw.Draw(sheet)
    for i, view in enumerate(('front', 'three_quarter', 'side', 'rear')):
        entry = next(r for r in renders if r['view'] == view)
        x0, y0, x1, y1 = entry['framing']['rect']
        dy = y1 - y0
        with Image.open(entry['path']) as im:
            w, h = im.size
            box = (max(0, int((x0 - .04) * w)), max(0, int((1 - y0 - dy * high - .035) * h)),
                   min(w, int((x1 + .04) * w)), min(h, int((1 - y0 - dy * low + .035) * h)))
            crop = im.convert('RGB').crop(box)
            crop.thumbnail((355, 430))
        sheet.paste(crop, (i * 360 + (360 - crop.width) // 2, 24))
        draw.text((i * 360 + 10, 7), f'{region} · {view}', fill='white')
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)
    return path


def regional_verdict(text):
    data = _extract_json(text)
    if not data or '```python' in text.lower() or '```py\n' in text.lower():
        return {'verdict': 'NOT_VERIFIED', 'reason': 'No valid comparison tied to rendered and reference evidence'}
    observed = data.get('observed')
    if isinstance(observed, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in observed.items()):
        observed = '; '.join(f'{k}: {v}' for k, v in observed.items() if v.strip())
    elif isinstance(observed, list) and all(isinstance(item, str) for item in observed):
        observed = '; '.join(item for item in observed if item.strip())
    if (
            data.get('verdict') not in {'IMPROVED', 'UNCHANGED', 'REGRESSED'}
            or not isinstance(observed, str) or not observed.strip()
            or not isinstance(data.get('reference_match'), str) or not data['reference_match'].strip()):
        return {'verdict': 'NOT_VERIFIED', 'reason': 'No valid comparison tied to rendered and reference evidence'}
    return data | {'observed': observed}


def review_region(prod, directory, region, defects, current, candidate, current_full, candidate_full):
    for ref in prod.copies:
        if sha256_file(Path(ref['review_copy'])) != ref['copy_sha256']:
            raise ValueError('Reference attachment hash mismatch')
    files = [current, candidate, current_full, candidate_full, *prod.files]
    hashes = [{'path': str(p), 'sha256': sha256_file(p)} for p in files]
    prompt = (f'Independently compare the current and proposed {region} on the actual Blender images. '
              'Attachment order: current crop, proposed crop, current full turnaround, proposed full turnaround, then all references. '
              'Retain only a measurable improvement in reference shape and fit without losing resolved contours anywhere. '
              'Reject as REGRESSED if the proposal introduces bulky/oversized volumes, detached gaps, unreferenced lumps, or crude primitives, even if one prior defect improved. '
              + ('Distinguish knee cuffs from lower rings and verify continuous shafts and fully enclosed toes in side and three-quarter views. '
                 if region == 'boots' else
                 'Verify overall head-to-body ratio, leg-to-torso length balance, and aligned costume/hair fit after proportion adjustment. '
                 if region == 'proportions' else
                 'Verify clean separation between the jawline/chin and standing collar, an unobstructed slender neck, and flush shoulder/upper-chest neckline fit with no chin overlap or floating chest tabs. '
                 if region == 'collar' else
                 'Verify ear size, projection past the hair silhouette, angle, and clean attachment to the head in front, three-quarter, and rear views. '
                 if region == 'ears' else '') +
              'Do not expect finished color or facial details. No code, no score, no full-character approval. '
              'Return JSON with verdict IMPROVED, UNCHANGED, or REGRESSED; observed (one text string naming views and changes); '
              'reference_match (cite the specific reference cue); and next_correction (one short instruction).\n'
              + '\n'.join(prod.lines) + '\nDefects: ' + json.dumps(defects)[:2600])
    directory.mkdir(exist_ok=False)
    (directory / 'prompt.txt').write_text(prompt)
    raw = prod.invoke(prod.roles.reviewer, prompt, files=files, timeout_sec=prod.timeout,
                      title=f'V3 independent regional QA: {region}')
    write_json_atomic(directory / 'response.json', raw)
    failure = response_failure(raw, prod.roles.reviewer)
    if failure or raw.get('session_id') in prod.sessions or any(sha256_file(Path(p['path'])) != p['sha256'] for p in hashes):
        result = {'verdict': 'NOT_VERIFIED', 'reason': failure or 'Non-independent session or altered image evidence'}
    else:
        result = regional_verdict(raw.get('text') or '')
    write_json_atomic(directory / 'review.json', result | {'evidence': hashes, 'region': region,
                      'reviewer_model_id': prod.roles.reviewer, 'reviewer_session_id': raw.get('session_id')})
    return result
