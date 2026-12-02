"""Reference-guided character production. Model calls and scene dispatch are separate."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import re
from shutil import copyfile
from threading import Lock
from uuid import uuid4

from ..autonomous_harness import _format_compact_scene_inventory
from ..reference_manifest import (detect_reference_overlaps, load_reference_manifest,
                                  make_review_copies, snapshot_references, verify_image_integrity)
from ..rubric_evaluator import BlindRubricEvaluator, FROZEN_MIN_TOTAL_SCORE
from .checkpoints import CheckpointManager, sha256_file, validate_state_against_registry, write_json_atomic
from .agents import response_failure
from .correction import CorrectionController
from .geometry import BASE_BRIEF, BASE_BODY_EDIT, GPT_BASE_FACE_EDIT, resolve_geometry
from .opencode_gpt import REQUIRED_SKILLS, STAGE_SKILLS
from .provenance import GPT_FIRST_PROFILE, OPENCODE_PROFILE, ProvenanceLedger, sha256_text
from .reviewer import IndependentReviewer, _extract_json, aggregate_blind_reviews, verify_render_evidence
from .regional_review import REGIONS, region_sheet, review_region
from .reviewer import compose_sheet
from .script_validator import extract_python_block
from .status import StageLedger, StageStatus
from .visual_guidance import (attachment_prompt, check_attachment_intersections, compare_attachment_bounds,
                              load_attachment_profile, load_profile, measure_views, prompt_metrics)
from .work_orders import (SILHOUETTE_STEPS, build_correction_work_order, build_phase_work_order,
                          build_retry_work_order, plan_work_order, reference_analysis_prompt, silhouette_api_signatures,
                          silhouette_step_order)

STAGES = ['plan', 'silhouette', 'face', 'hair', 'costume', 'modeling_gate', 'materials', 'rigging', 'animation', 'final']
PREREQUISITES = {stage: [previous] for previous, stage in zip(STAGES, STAGES[1:])}
SKILLS = {
    'plan': ['blender-director'], 'silhouette': ['character-artist', 'stylized-style'],
    'face': ['character-artist', 'sculpting'], 'hair': ['hair-groom'],
    'costume': ['character-artist', 'cloth-sim'], 'materials': ['materials', 'uv-workflow'],
    'rigging': ['rigging'], 'animation': ['animation'], 'modeling_gate': ['qa-review'],
    'final': ['rendering', 'export-pipeline', 'qa-review'],
}
MAX_TECHNICAL_ATTEMPTS = 4
GPT_TECHNICAL_ATTEMPTS = 3
FACE_MESH_PREFIXES = ('SM_BaseBody', 'SM_Body', 'SM_Head', 'SM_Face', 'SM_Eye', 'SM_Lid', 'SM_Brow',
                      'SM_Lash', 'SM_Ear', 'SM_Nose', 'SM_Mouth', 'SM_Lip')
FACE_REPAIR_MESH_PREFIXES = (*FACE_MESH_PREFIXES, 'SM_Hair_')
BENCHMARK_POLICY = ('Design an original character according to the frozen design specification. Treat every attached '
                    'reference image as an execution quality benchmark for visual readability, anatomy, construction '
                    'and presentation. Use the design specification as the source of character identity, geometry, '
                    'costume, palette and measurable production landmarks.')
SILHOUETTE_REPAIR_GUIDANCE = {
    'proportions': ('Adjust the connected base and fitted companions together. Measure crown-to-chin separately '
                    'from the head vertex-group bounds. For a head or shoulder correction, use '
                    'bmo.reproportion_character_assembly with anchor_below_z at the measured waist or upper garment '
                    'edge to protect lower landmarks. Omit target_height_m and leave leg and torso length unchanged '
                    'unless the review calls for those corrections. Apply the edit and report the helper output or '
                    'evaluated world-space landmarks. The harness measures ground contact, joint placement, garment bounds '
                    'and the silhouette after execution. Leave reference-derived ratio tolerances to the visual review '
                    'instead of aborting the edit on a numerical estimate. Keep component construction outside this pass.'),
    'collar': ('Fit the referenced neckline to the measured neck and shoulder contours. Keep clearance around the chin '
               'and remove intersecting or detached shells. Preserve the base body.'),
    'ears': ('Match the ear outline, placement and projection visible in the reference using the existing attachment '
             'to the head. Preserve every other part of the base body and avoid duplicate ear shells.'),
    'boots': ('Fit the visible footwear envelope around measured feet and ankles. Derive the shaft or collar height, '
              'toe, heel, sole and any fastening from the reference. Preserve trouser overlap and the base body.'),
    'sleeves': ('Trace the existing shoulder, elbow and wrist to match sleeve coverage and transitions in the reference. '
                'Keep connected shell fit and any visible cuff or roll profile. Preserve the base body.'),
    'waist': ('Fit only the reference garment layers and transitions implicated by the findings. Derive hem, sash or '
              'other waist features from the reference. Use arm-excluded torso fit and preserve the base body.'),
    'hair': ('Match the visible scalp coverage and front, side and rear volumes. Derive length, mass and layered '
             'details from the reference. Use the measured cranium and preserve the base body.'),
}


class Blocked(RuntimeError):
    pass


class _ProducerTimeout(Blocked):
    pass


class Production:
    def __init__(self, *, run, root, goal, manifest, roles, mode, invoke, budget,
                 timeout, samples, resume=None, asset='Character', port=None, geometry_strategy='FROM_SCRATCH',
                 base_mesh_manifest=None, base_mesh_name=None, silhouette_repair_region=None,
                 anchor_proportion_repair=False, silhouette_guide=None, silhouette_hypothesis=None,
                 preserve_silhouette_meshes=(), silhouette_attachments=None, extend_stage=None, benchmark_spec='',
                 repair_analysis='', repair_checkpoint=None, face_repair_meshes=()):
        self.run, self.root, self.goal, self.roles = run, root, goal, roles
        self.opencode = roles.profile == OPENCODE_PROFILE
        self.gpt_first = roles.profile in {GPT_FIRST_PROFILE, OPENCODE_PROFILE}
        self.native_gpt = roles.uses_native_opencode
        self.technical_only = roles.reviewer is None
        self.benchmark_spec = benchmark_spec.strip()
        if not self.opencode and self.native_gpt != bool(self.benchmark_spec):
            raise ValueError('Native OpenCode GPT production requires a frozen original design specification')
        if self.native_gpt and (silhouette_guide or silhouette_repair_region):
            raise ValueError('Original character production uses its own design landmarks and correction work orders')
        self.resume_budget_limit = 4 if self.native_gpt else 3
        self.repair_analysis = repair_analysis.strip()
        self.repair_stage = extend_stage
        self.repair_checkpoint = repair_checkpoint
        self.face_repair_meshes = tuple(sorted(set(face_repair_meshes)))
        if self.repair_analysis and not (self.native_gpt and extend_stage):
            raise ValueError('Measured repair analysis requires a native GPT stage extension')
        if repair_checkpoint and not self.repair_analysis:
            raise ValueError('An alternate repair checkpoint requires measured stage repair analysis')
        if self.face_repair_meshes and (extend_stage != 'face' or not self.repair_analysis or
                                       any(not name.startswith(FACE_REPAIR_MESH_PREFIXES) for name in self.face_repair_meshes)):
            raise ValueError('Scoped face repairs require measured analysis and exact face or hair mesh names')
        if not goal.strip():
            raise ValueError('Empty production goal')
        self.mode, self.invoke, self.budget = mode, invoke, budget
        self.timeout, self.samples, self.asset = timeout, samples, asset
        self.geometry = resolve_geometry(geometry_strategy, base_mesh_manifest, base_mesh_name)
        self.base_source = self.geometry.get('base_mesh')
        self.base_context = ''
        self.target_height = None
        if silhouette_repair_region is not None and silhouette_repair_region not in REGIONS:
            raise ValueError(f'Unknown silhouette repair region: {silhouette_repair_region}')
        if anchor_proportion_repair and (silhouette_repair_region != 'proportions' or not self.base_source):
            raise ValueError('Anchored proportion repair requires BASE_MESH and silhouette repair region proportions')
        self.silhouette_repair_region = silhouette_repair_region
        self.anchor_proportion_repair = anchor_proportion_repair
        if bool(silhouette_guide) != bool(silhouette_hypothesis) or (silhouette_guide and silhouette_repair_region):
            raise ValueError('Integrated silhouette repair requires a guidance profile and hypothesis without a region selector')
        self.hypothesis = silhouette_hypothesis
        self.guidance = load_profile(silhouette_guide, manifest) if silhouette_guide else None
        self.attachment_guidance = load_attachment_profile(silhouette_attachments) if silhouette_attachments else None
        if self.attachment_guidance and (
            not self.guidance or self.attachment_guidance['focus'] not in tuple(REGIONS)
        ):
            raise ValueError('Attachment guidance requires integrated visual guidance and a valid focus region')
        if preserve_silhouette_meshes and not self.guidance:
            raise ValueError('Preserved silhouette meshes require integrated visual guidance')
        self.preserve_silhouette_meshes = tuple(sorted(set(preserve_silhouette_meshes)))
        self.identity = {'goal_sha256': sha256_text(goal), 'models': roles.to_dict(),
                         'references': manifest.to_dict() if manifest else None, 'animation_mode': mode, 'asset': asset,
                         **self.geometry, 'reference_mode': 'REFERENCE_GUIDED' if manifest else 'TEXT_ONLY',
                         'correction_budget': budget, 'blender_port': port}
        if self.gpt_first:
            self.identity['production_profile'] = roles.profile
            if self.native_gpt:
                skill_root = self.root / '.opencode' / 'skills'
                if self.benchmark_spec:
                    if manifest:
                        self.identity['reference_mode'] = 'QUALITY_BENCHMARKS'
                    self.identity['benchmark_spec_sha256'] = sha256_text(self.benchmark_spec)
                self.identity['native_skill_sha256'] = {skill: sha256_file(skill_root / skill / 'SKILL.md')
                                                        for skill in REQUIRED_SKILLS}
            else:
                self.identity['reasoning_effort'] = {'producer': 'high', 'reviewer': 'medium'}
        if silhouette_repair_region is not None:
            self.identity['silhouette_repair_region'] = silhouette_repair_region
        if anchor_proportion_repair:
            self.identity['anchor_proportion_repair'] = True
        if silhouette_guide:
            self.identity.update(silhouette_guide_sha256=sha256_file(silhouette_guide), silhouette_hypothesis=silhouette_hypothesis)
        if silhouette_attachments:
            self.identity['silhouette_attachments_sha256'] = sha256_file(silhouette_attachments)
        if self.preserve_silhouette_meshes:
            self.identity['preserve_silhouette_meshes'] = list(self.preserve_silhouette_meshes)
        if resume is None and run.exists() and any(run.iterdir()):
            raise ValueError('Fresh production requires an empty run directory')
        self.manager = CheckpointManager(run)
        self.provenance = ProvenanceLedger(roles, run / 'provenance.jsonl', geometry=self.geometry)
        self.state_path = run / 'production_state.json'
        self.refs_path = run / 'references' / 'reference_manifest.json'
        self.plan_path = run / 'handoffs' / 'plan.json'
        self.approved = None
        self.pending = None
        self.seed_checkpoint = None
        self.diagnostic_seed = False
        self.phase = None
        self._skill_text = {}
        self.sessions = set()
        self.review_sessions = set()
        self._review_session_lock = Lock()
        self.attempts = {}
        self.stage_correction_budgets = {}
        self.ledger = StageLedger(STAGES, PREREQUISITES)
        if extend_stage and (not self.gpt_first or resume is None or extend_stage not in STAGES[1:-1]):
            raise ValueError('A stage extension requires GPT-first resume at a reviewed production stage')
        if resume is not None:
            state = json.loads(self.state_path.read_text())
            if state['identity'] != self.identity or (run / 'goal.txt').read_text() != goal:
                raise ValueError('Resume identity mismatch')
            if validate_state_against_registry(state, self.manager):
                raise ValueError('Resume checkpoint registry/hash mismatch')
            for cid in state['checkpoint_hashes']:
                extra = self.manager.entries[cid].extra
                # Pre-integration FROM_SCRATCH entries lack this metadata.
                if (extra or self.base_source) and extra != self.geometry:
                    raise ValueError(f'Resume checkpoint geometry identity mismatch: {cid}')
            self.approved = state.get('approved_checkpoint_id', state['resume_checkpoint_id'])
            self.pending = state.get('pending_review')
            resume_id = state['resume_checkpoint_id']
            if resume_id is None and self.native_gpt and extend_stage:
                resume_id = state['best_reviewed'].get(extend_stage)
            if not resume_id or Path(self.manager.verify(resume_id).path) != resume.resolve():
                raise ValueError('Not the recorded resume checkpoint')
            self.ledger = StageLedger.from_dict(state['ledger'])
            if self.ledger.validate_consistency() or self.ledger.order != STAGES or self.ledger.prerequisites != PREREQUISITES:
                raise ValueError('Invalid stage ledger')
            if state['plan_sha256'] != sha256_file(self.plan_path):
                raise ValueError('Resume plan hash mismatch')
            snapshot = load_reference_manifest(self.refs_path) if manifest else None
            if snapshot and [e.to_dict() | {'path': ''} for e in snapshot.entries] != [e.to_dict() | {'path': ''} for e in manifest.entries]:
                raise ValueError('Reference snapshot differs from source manifest')
            self.attempts = state['attempts']
            self.stage_correction_budgets = state.get('stage_correction_budgets', {})
            if any(stage not in STAGES[1:-1] or type(limit) is not int or limit <= budget
                   or (not self.native_gpt and limit > self.resume_budget_limit)
                   for stage, limit in self.stage_correction_budgets.items()):
                raise ValueError('Invalid persisted stage correction limits')
            self.sessions = set(state.get('producer_sessions', []))
            self.review_sessions = set(state.get('reviewer_sessions', []))
            if self.gpt_first and (self.sessions & self.review_sessions or 'reviewer_sessions' not in state):
                raise ValueError('Invalid GPT producer/reviewer session history')
            self.seed_checkpoint = state.get('silhouette_seed_checkpoint')
            self.diagnostic_seed = state.get('diagnostic_silhouette_seed', False)
        else:
            (run / 'goal.txt').write_text(goal, encoding='utf-8')
            snapshot = None
            if manifest:
                if len({e.path.name for e in manifest.entries}) != len(manifest.entries):
                    raise ValueError('Reference filenames must be unique')
                _, snapshot = snapshot_references(manifest, self.refs_path.parent)
        entries = snapshot.entries if snapshot else ()
        for entry in entries:
            verify_image_integrity(entry.path)
        if self.gpt_first:
            # Preserve the original image bytes for both independent roles.
            copies = [{'source': str(e.path), 'source_sha256': e.sha256, 'role': e.role, 'purpose': e.purpose,
                       'review_copy': str(e.path), 'copy_sha256': e.sha256, 'copy_size': e.path.stat().st_size}
                      for e in entries]
        else:
            copies = make_review_copies(snapshot, run / 'references' / 'bounded')
        self.copies = copies
        self.files = [Path(c['review_copy']) for c in copies]
        self.lines = [f"{Path(c['review_copy']).name}: {'quality benchmark' if self.benchmark_spec else c['role']} — {c['purpose']}"
                      for c in copies]
        write_json_atomic(run / 'references' / 'delivery.json', copies)
        self.overlaps = detect_reference_overlaps(entries)
        self.reviewer = IndependentReviewer(roles.reviewer, invoke, timeout_sec=timeout) if roles.reviewer else None
        if resume is not None and self.gpt_first:
            self.archive_resume(extend_stage)
        self.persist()

    def failed_stage_review(self, stage, entry):
        if entry is None:
            raise ValueError('No independently reviewed failure to continue')
        path = Path(entry.review_path or '').resolve()
        if entry.stage != stage or not path.is_relative_to(self.run / 'candidates' / stage):
            raise ValueError('Failed checkpoint lacks review evidence in this run')
        review = json.loads(path.read_text())
        renders = review.get('renders') or []
        expected = [{'path': item['path'], 'sha256': item['sha256']} for item in renders]
        expected.extend({'path': item['review_copy'], 'sha256': item['copy_sha256']} for item in self.copies)
        if (review.get('phase') != stage or review.get('verdict') != 'FAIL' or review.get('passed') is not False
                or review.get('score') != entry.score or review.get('critical_defects') != entry.critical_defects
                or review.get('evidence') != expected
                or not {'front', 'side', 'three_quarter', 'rear'} <= {item['view'] for item in renders}
                or any(sha256_file(Path(item['path'])) != item['sha256'] for item in expected)):
            raise ValueError('Failed checkpoint review receipts do not match the established evidence')

        def verify_receipt(directory, judgment):
            receipt = json.loads((directory / 'review_response.json').read_text())
            request = json.loads((directory / 'review_request.json').read_text())
            sid = receipt.get('session_id')
            if (response_failure(receipt, self.roles.reviewer) or sid not in self.review_sessions
                    or sid != judgment.get('reviewer_session_id')
                    or any(model != self.roles.reviewer for model in (
                        request.get('model_id'), receipt.get('model_id'), judgment.get('reviewer_model_id')))
                    or receipt.get('attached_files') != [item['path'] for item in expected]
                    or judgment.get('evidence') != expected or request.get('images') != expected):
                raise ValueError('Failed checkpoint review receipts do not match the established evidence')

        if getattr(self, 'native_gpt', False):
            judgments = []
            for index in range(1, 4):
                directory = path.parent / f'blind_review_{index:02d}'
                judgment = json.loads((directory / 'review.json').read_text())
                verify_receipt(directory, judgment)
                judgments.append(judgment)
            aggregate = aggregate_blind_reviews(judgments, review['candidate_id'])
            if (aggregate['verdict'] == 'NOT_VERIFIED'
                    or aggregate['verdict'] != review.get('visual_verdict', review['verdict'])
                    or any(aggregate.get(key) != review.get(key) for key in
                           ('reviewer_session_ids', 'scores', 'verdicts', 'score'))):
                raise ValueError('Failed checkpoint aggregate does not match its three blind reviews')
        else:
            verify_receipt(path.parent, review)
        return review

    def archive_resume(self, extend_stage):
        extension = None
        analysis = getattr(self, 'repair_analysis', '')
        history = self.run / 'resume_history'
        if extend_stage:
            current = self.stage_correction_budgets.get(extend_stage, self.budget)
            used = self.attempts.get(extend_stage, 0)
            status = self.ledger.status(extend_stage)
            recovering_mcp = bool(self.native_gpt and analysis and status == StageStatus.NOT_VERIFIED)
            if (self.pending or (status != StageStatus.FAIL and not recovering_mcp)
                    or self.ledger.unmet_prerequisites(extend_stage) or used != current + 1
                    or (current >= getattr(self, 'resume_budget_limit', 3) and not analysis)):
                raise ValueError('The previous reviewed correction budget must be exhausted before extending it')
            analysis_sha = sha256_text(analysis) if analysis else None
            if analysis_sha:
                archived = (json.loads(p.read_text()) for p in history.glob('*/stage_extension.json'))
                if any(r.get('stage') == extend_stage and r.get('repair_analysis_sha256') == analysis_sha for r in archived):
                    raise ValueError('This measured repair analysis has already been used for the stage')
            last = self.run / 'candidates' / extend_stage / f'{used - 1:02d}' / 'correction.json'
            events = json.loads(last.read_text())['events']
            technical_receipt = None
            if recovering_mcp:
                event = events[-1] if events else {}
                reason = self.ledger.get(extend_stage).reason
                if event == {'event': 'technical_error', 'class': 'ROLLBACK_FAILED'}:
                    for path in last.parent.glob('producer_*/mcp.json'):
                        receipt = json.loads(path.read_text())
                        if (receipt.get('ok') is False and receipt.get('needs_recovery') is True
                                and (error := receipt.get('error')) and error in reason):
                            technical_receipt = path
                            break
                elif event == {'event': 'technical_error', 'class': 'BLENDER_RUNTIME_ERROR'}:
                    path = last.parent / f'producer_{GPT_TECHNICAL_ATTEMPTS}' / 'mcp.json'
                    if path.is_file():
                        receipt = json.loads(path.read_text())
                        fingerprint = receipt.get('rollback_fingerprint') or {}
                        if (receipt.get('ok') is False and receipt.get('needs_recovery') is False
                                and receipt.get('scene_unchanged') is True and receipt.get('rolled_back') is True
                                and fingerprint.get('before') and fingerprint['before'] == fingerprint.get('restored')
                                and 'File "producer_script.py"' in (receipt.get('traceback') or '')
                                and reason == f'{extend_stage}: bounded technical retries exhausted: {receipt.get("error")}'):
                            technical_receipt = path
                if technical_receipt is None:
                    raise ValueError('Technical recovery requires a matching Blender execution receipt')
            elif not events or events[-1].get('action') != 'EXHAUSTED':
                raise ValueError('Only an exhausted review can receive another correction')
            entry = self.manager.best_reviewed_entry(extend_stage)
            self.failed_stage_review(extend_stage, entry)
            if getattr(self, 'native_gpt', False):
                for alternative in tuple(self.manager.entries.values()):
                    if (alternative.stage != extend_stage or alternative.kind != 'reviewed' or not alternative.review_path
                            or alternative.score != entry.score or alternative.critical_defects != entry.critical_defects):
                        continue
                    alternate_review = json.loads(Path(alternative.review_path).read_text())
                    if alternate_review.get('verdict') != 'FAIL':
                        continue
                    self.failed_stage_review(extend_stage, alternative)
                    self.manager.consider_promotion(extend_stage, alternative.checkpoint_id,
                        prefer_fewer_major_regions=True)
                entry = self.manager.best_reviewed_entry(extend_stage)
            retained_best = entry.checkpoint_id
            if self.repair_checkpoint:
                entry = self.manager.verify(self.repair_checkpoint)
                alternate_review = self.failed_stage_review(extend_stage, entry)
                if entry.extra != self.geometry or alternate_review.get('technical_passed') is not True:
                    raise ValueError('Alternate repair checkpoint must match geometry identity and pass technical validation')
            self.stage_correction_budgets[extend_stage] = current + 1
            extension = {'stage': extend_stage, 'old_budget': current, 'new_budget': current + 1,
                         'diagnostic_checkpoint': entry.to_dict(), 'retained_best_checkpoint': retained_best,
                         'last_correction_sha256': sha256_file(last)}
            if analysis_sha:
                extension['repair_analysis_sha256'] = analysis_sha
            if self.face_repair_meshes:
                extension['face_repair_meshes'] = list(self.face_repair_meshes)
            if technical_receipt:
                extension['unverified_attempt'] = {'receipt': str(technical_receipt.relative_to(self.run)),
                                                    'sha256': sha256_file(technical_receipt)}
        history.mkdir(exist_ok=True)
        archive = history / f'{1 + len(list(history.iterdir())):02d}'
        archive.mkdir()
        for name in ('production_state.json', 'iteration_report.json', 'mcp_calls.json', 'benchmark_audit.json'):
            source = self.run / name
            if source.is_file():
                copyfile(source, archive / name)
        if extension:
            write_json_atomic(archive / 'stage_extension.json', extension)
            if analysis:
                (archive / 'stage_repair_analysis.txt').write_text(analysis, encoding='utf-8')

    def import_silhouette_seed(self, source, *, allow_reviewer_change: bool = False, diagnostic_checkpoint=None,
                               interrupted: bool = False, allow_gpt_producer_change: bool = False):
        """Copy a failed/interrupted diagnostic silhouette into a new run; copy no visual approval."""
        state = json.loads((source / 'production_state.json').read_text())
        sil_status = StageLedger.from_dict(state['ledger']).status('silhouette')
        report_path = source / 'iteration_report.json'
        if interrupted:
            exit_path = source.with_name(source.name + '.exit')
            if (not self.gpt_first or report_path.exists() or not exit_path.is_file()
                    or exit_path.read_text().strip() != '130' or sil_status != StageStatus.RUNNING
                    or state.get('pending_review') or state.get('approved_checkpoint_id')):
                raise ValueError('Interrupted seed requires a stopped GPT run with a completed failed review')
        else:
            report = json.loads(report_path.read_text())
            if (report['status'] != 'BLOCKED' or report['export_approved']
                    or sil_status not in {StageStatus.FAIL, StageStatus.NOT_VERIFIED}
                    or (sil_status == StageStatus.FAIL and state.get('pending_review'))):
                raise ValueError('Seed must be a blocked or interrupted run at silhouette')
        prior_models = state['identity'].get('models') or {}
        prior_reviewer = prior_models.get('reviewer')
        if allow_gpt_producer_change and not (self.gpt_first
                and state['identity'].get('production_profile') == GPT_FIRST_PROFILE
                and str(prior_models.get('producer', '')).startswith('codex/gpt-')):
            raise ValueError('Producer changes are restricted to GPT-first diagnostic lineage')
        for k, v in self.identity.items():
            if k in {'blender_port', 'correction_budget', 'silhouette_repair_region', 'anchor_proportion_repair',
                     'silhouette_guide_sha256', 'silhouette_hypothesis', 'preserve_silhouette_meshes',
                     'silhouette_attachments_sha256'}:
                continue
            if k == 'models' and (allow_reviewer_change or allow_gpt_producer_change):
                if prior_models.get('producer') != v.get('producer') and not allow_gpt_producer_change:
                    raise ValueError('Seed producer model identity mismatch')
                if prior_reviewer != v.get('reviewer') and not allow_reviewer_change:
                    raise ValueError('Seed reviewer model identity mismatch')
                continue
            if state['identity'].get(k) != v:
                raise ValueError('Seed production identity mismatch')
        manager = CheckpointManager(source)
        entry = manager.best_reviewed_entry('silhouette')
        if (not entry or entry.extra != self.geometry or state['best_reviewed'].get('silhouette') != entry.checkpoint_id
                or state['checkpoint_hashes'].get(entry.checkpoint_id) != entry.sha256):
            raise ValueError('Seed checkpoint identity mismatch')
        if interrupted:
            if not entry.review_path:
                raise ValueError('Interrupted seed has no archived silhouette review')
            review = json.loads(Path(entry.review_path).read_text())
            renders = review.get('renders') or []
            if (review['verdict'] != 'FAIL' or review['score'] != entry.score
                    or {r['view'] for r in renders} != {'front', 'side', 'three_quarter', 'rear'}):
                raise ValueError('Interrupted seed must have archived failed silhouette evidence')
            for render in renders:
                if sha256_file(Path(render['path'])) != render['sha256']:
                    raise ValueError('Interrupted seed review render hash mismatch')
        if diagnostic_checkpoint:
            entry = manager.verify(diagnostic_checkpoint)
            if (entry.stage != 'silhouette' or entry.kind != 'diagnostic' or entry.extra != self.geometry
                    or entry.checkpoint_id == state.get('approved_checkpoint_id')
                    or entry.checkpoint_id == state.get('silhouette_seed_checkpoint')):
                raise ValueError('Explicit seed must be an archived diagnostic silhouette proposal')
        plan = source / 'handoffs' / 'plan.json'
        if state['plan_sha256'] != sha256_file(plan):
            raise ValueError('Seed plan hash mismatch')
        path = self.manager.new_path('silhouette', 'seed')
        copyfile(entry.path, path)
        if sha256_file(path) != entry.sha256:
            raise ValueError('Seed copy hash mismatch')
        self.seed_checkpoint = self.manager.register(path, stage='silhouette', label='seed', kind='diagnostic',
                                                     extra=self.geometry).checkpoint_id
        self.diagnostic_seed = bool(diagnostic_checkpoint) or self.gpt_first
        self.plan_path.parent.mkdir(exist_ok=True)
        copyfile(plan, self.plan_path)
        self.sessions.update(state.get('producer_sessions', []))
        if self.gpt_first:
            self.review_sessions.update(state.get('reviewer_sessions', []))
        evidence = self.run / 'silhouette_seed.json'
        write_json_atomic(evidence, {
            'source_run': str(source), 'checkpoint': entry.to_dict(),
            'plan_sha256': state['plan_sha256'], 'local_checkpoint': self.seed_checkpoint,
            'previous_reviewer_model_id': prior_reviewer,
            'reviewer_model_id': self.roles.reviewer,
            'reviewer_changed': bool(allow_reviewer_change and prior_reviewer != self.roles.reviewer),
            'diagnostic_proposal': self.diagnostic_seed,
            **({'supervisor_interrupted_source': True} if interrupted else {}),
            **({'previous_producer_model_id': prior_models.get('producer'), 'producer_model_id': self.roles.producer,
                'producer_changed': prior_models.get('producer') != self.roles.producer}
               if allow_gpt_producer_change else {}),
        })
        accepted_reviewers = {self.roles.reviewer} | ({prior_reviewer} if allow_reviewer_change and prior_reviewer else set())
        handoff = {}
        for region in ('proportions', 'collar', 'ears', 'boots', 'sleeves', 'waist', 'hair', 'integrated'):
            paths = sorted(source.glob(f'candidates/silhouette/*/{region}/regional_qa/review.json'), reverse=True)
            for review_path in paths:
                review = json.loads(review_path.read_text())
                if review.get('reviewer_model_id') not in accepted_reviewers or not review.get('evidence'):
                    continue
                if any(sha256_file(Path(r['path'])) != r['sha256'] for r in review['evidence']):
                    raise ValueError(f'Seed regional review evidence hash mismatch: {review_path}')
                note = {k: review[k] for k in ('verdict', 'observed', 'next_correction', 'region_findings') if review.get(k)}
                if len(note) > 1:
                    handoff[region] = note | {
                        'source_review': str(review_path),
                        'sha256': sha256_file(review_path),
                        'source_reviewer_model_id': review.get('reviewer_model_id'),
                    }
                    break
        if handoff:
            write_json_atomic(self.run / 'silhouette_seed_feedback.json', handoff)
        self.ledger.start('plan')
        self.ledger.record_execution('plan', str(evidence))
        self.ledger.finish('plan', StageStatus.PASS)
        self.persist()

    def persist(self):
        pointers = self.manager.best_reviewed
        ids = set(pointers.values()) | ({self.approved} if self.approved else set())
        if self.seed_checkpoint:
            ids.add(self.seed_checkpoint)
        resume_id = self.pending['checkpoint'] if self.pending else self.approved
        if resume_id:
            ids.add(resume_id)
        write_json_atomic(self.state_path, {
            'schema': 'production_state.v3', 'identity': self.identity, 'ledger': self.ledger.to_dict(),
            'resume_checkpoint_id': resume_id, 'approved_checkpoint_id': self.approved,
            'pending_review': self.pending, 'best_reviewed': pointers,
            'silhouette_seed_checkpoint': self.seed_checkpoint,
            'diagnostic_silhouette_seed': self.diagnostic_seed,
            'checkpoint_hashes': {cid: self.manager.verify(cid).sha256 for cid in ids},
            'plan_sha256': sha256_file(self.plan_path) if self.plan_path.is_file() else None,
            'attempts': self.attempts, 'producer_sessions': sorted(self.sessions),
            **({'reviewer_sessions': sorted(self.review_sessions),
                'stage_correction_budgets': self.stage_correction_budgets} if self.gpt_first else {}),
        })

    def skills(self, stage):
        if getattr(self, 'native_gpt', False):
            return ''
        chunks = []
        for skill in SKILLS.get(stage, []):
            path = self.root / '.opencode' / 'skills' / skill / 'SKILL.md'
            if skill not in self._skill_text:
                self._skill_text[skill] = path.read_text()
            if self.gpt_first:
                chunks.append(f'\nInstalled {skill} workflow (MCP is executed by the harness):\n' + self._skill_text[skill])
            else:
                chunks.append(f'\n{skill} (local guidance excerpt):\n' + self._skill_text[skill][:1700])
        return '\n'.join(chunks)

    def call(self, role, prompt, files, directory, *, skill_ids=None):
        directory.mkdir(parents=True, exist_ok=False)
        model = getattr(self.roles, role)
        native = getattr(self, 'native_gpt', False)
        options = {}
        if native:
            if self.benchmark_spec:
                policy = BENCHMARK_POLICY if self.files else 'Use the frozen original design as the asset specification.'
                prompt = f'{policy}\n\nFROZEN ORIGINAL DESIGN SPECIFICATION\n{self.benchmark_spec}\n\n{prompt}'
            elif not self.files:
                prompt = ('This is text-only production. Derive the design from the written goal and the recorded plan. '
                          'Any attached candidate renders show work in progress.\n\n' + prompt)
            options = {'skill_root': self.root / '.opencode' / 'skills',
                       'skill_ids': skill_ids if skill_ids is not None else STAGE_SKILLS[self.phase]}
        elif self.gpt_first:
            options = {'codex_reasoning_effort': self.identity['reasoning_effort'][role]}
        (directory / 'prompt.txt').write_text(prompt, encoding='utf-8')
        print(f'{role}: {directory.relative_to(self.run)}', flush=True)
        r = self.invoke(model, prompt, files=files, timeout_sec=self.timeout, title='V3 ' + directory.name, **options)
        write_json_atomic(directory / 'response.json', r)
        if failure := response_failure(r, model):
            message = f'{role} call failed: {failure}'
            if (role == 'producer' and r.get('model_id') == model and r.get('returncode') == 124
                    and r.get('timed_out') is True and not r.get('quota_blocked')
                    and r.get('errors') == [f'Timed out after {self.timeout}s']):
                raise _ProducerTimeout(message)
            raise Blocked(message)
        if role == 'producer':
            if self.gpt_first and r['session_id'] in (self.sessions | self.review_sessions):
                raise Blocked('GPT producer reused an existing production or review context')
            self.sessions.add(r['session_id'])
            if self.gpt_first:
                self.persist()
        return r

    def invoke_blind_review(self, directory, model, prompt, *, files, **kwargs):
        """Record and enforce a one-turn, read-only reviewer session for each judgment."""
        directory.mkdir(parents=True, exist_ok=True)
        request = {'model_id': model, 'prompt': prompt,
                   'images': [{'path': str(path), 'sha256': sha256_file(path)} for path in files]}
        write_json_atomic(directory / 'review_request.json', request)
        if not getattr(self, 'native_gpt', False):
            kwargs['codex_reasoning_effort'] = self.identity['reasoning_effort']['reviewer']
        raw = self.invoke(model, prompt, files=files, **kwargs)
        write_json_atomic(directory / 'review_response.json', raw)
        recorded = request['images']
        if raw.get('attached_files') != [str(Path(item['path']).resolve()) for item in recorded] or any(
                sha256_file(Path(item['path'])) != item['sha256'] for item in recorded):
            return raw | {'returncode': 1, 'errors': ['Reviewer attachment identity or image digest mismatch']}
        sid = raw.get('session_id')
        if sid:
            with self._review_session_lock:
                if sid in self.sessions or sid in self.review_sessions:
                    return raw | {'returncode': 1, 'errors': ['GPT reviewer reused an existing production or review context']}
                self.review_sessions.add(sid)
                self.persist()
        return raw

    def preflight_native_skills(self):
        root = self.run / 'native_skill_preflight'
        root.mkdir(exist_ok=True)
        directory = root / f'attempt_{1 + len(list(root.glob("attempt_*"))):02d}'
        directory.mkdir()
        skill_root = self.root / '.opencode' / 'skills'
        loaded = set()
        for offset in range(0, len(REQUIRED_SKILLS), 5):
            group = REQUIRED_SKILLS[offset:offset + 5]
            receipt = self.invoke(self.roles.producer, 'Verify skill loading, then acknowledge completion.',
                                  title='Blender skill verification', skill_root=skill_root, skill_ids=group,
                                  timeout_sec=self.timeout)
            write_json_atomic(directory / f'group_{offset // 5 + 1:02d}.json', receipt)
            if failure := response_failure(receipt, self.roles.producer):
                raise Blocked(f'Native OpenCode skill verification failed: {failure}')
            loaded.update(receipt.get('native_skills_loaded', []))
        missing = set(REQUIRED_SKILLS) - loaded
        if missing:
            raise Blocked('Required OpenCode skills were not loaded: ' + ', '.join(sorted(missing)))
        write_json_atomic(directory / 'verified.json', {'model': self.roles.producer, 'loaded': sorted(loaded)})

    def plan(self):
        d = self.run / 'handoffs'
        benchmarks = bool(self.benchmark_spec and self.files)
        analysis = {'per_reference': []}
        if self.files:
            prompt = reference_analysis_prompt(self.goal, self.lines, self.overlaps, benchmarks=benchmarks)
            expected = sorted(p.name for p in self.files)
            for attempt in ('reference_analysis', 'reference_analysis_retry'):
                raw = self.call('producer', prompt, self.files, d / attempt)
                analysis = _extract_json(raw['text']) or {}
                entries = analysis.get('per_reference')
                names = sorted(str(e.get('file', '')) for e in entries if isinstance(e, dict)) if isinstance(entries, list) else []
                if names == expected:
                    break
                prompt += '\nYour previous response was invalid JSON or omitted required filenames. Produce compact valid JSON and list each exact filename once.'
            else:
                raise Blocked('Reference analysis was invalid JSON or did not account for the complete image set after retry')
        d.mkdir(exist_ok=True)
        write_json_atomic(d / 'reference_analysis.json', analysis)
        prompt = (plan_work_order(self.goal, self.lines, json.dumps(analysis), benchmarks=benchmarks,
                                  native_skills=getattr(self, 'native_gpt', False))
                  + self.skills('plan') + self.base_context)
        raw = self.call('producer', prompt, self.files, d / 'producer_plan')
        plan = _extract_json(raw['text'])
        keys = ('target_proportions', 'structural_geometry', 'face_landmarks', 'hair_masses', 'costume_layers',
                'accessories', 'materials', 'rigging_requirements', 'animation_requirements', 'assumptions')
        if not plan or not all(key in plan for key in keys):
            raise Blocked('Producer plan omitted required fields')
        write_json_atomic(self.plan_path, plan)
        self.ledger.record_execution('plan', str(d / 'producer_plan' / 'response.json'))
        return plan

    def edit(self, ex, stage, prompt, files, parent, rollback, *, step=None, protect_body=None, protected_meshes=(),
             preserve_mesh_names=False):
        measured_face_repair = (stage == 'face' and self.native_gpt and self.repair_stage == stage
                                and bool(self.repair_analysis))
        line_limit = 140
        if measured_face_repair:
            line_limit = 320
            prompt += ('\nComplete the scene edit inside the code fence. If you build a temporary BMesh or '
                       'mesh copy, write its final data into the scoped scene mesh and verify its evaluated geometry.')
        elif step == 'assembly' and not self.attachment_guidance:
            line_limit = 240
        original = (f'Keep the complete Python response under {line_limit} lines. Use reusable functions and compact data; '
                    'omit explanatory comments. Finish the closing code fence. Deliver the scoped stage, not later stages.\n\n'
                    'Use explicit keyword arguments and named dictionary fields for toolkit data. Avoid variable-length '
                    'positional tuple encodings for sections; check every call against its callee signature.\n\n'
                    + prompt + (self.skills(stage) if not step else ''))
        prompt = original
        code = None
        failures = []
        retried_timeout = False
        attempts = GPT_TECHNICAL_ATTEMPTS if self.gpt_first else MAX_TECHNICAL_ATTEMPTS
        step_skills = {
            'body': ('character-artist', 'stylized-style'),
            'head': STAGE_SKILLS['face'],
            'pose': ('character-artist',),
            'hair': STAGE_SKILLS['hair'],
            'clothing': STAGE_SKILLS['costume'],
        }
        options = {'skill_ids': step_skills[step]} if getattr(self, 'opencode', False) and step in step_skills else {}
        for retry in range(1, attempts + 1):
            directory = parent / f'producer_{retry}'
            try:
                r = self.call('producer', prompt, files, directory, **options)
            except _ProducerTimeout:
                if retried_timeout or retry == attempts:
                    raise
                retried_timeout = True
                prompt = ('The previous generation timed out before Blender execution. '
                          'Return the smallest complete edit for this work order. '
                          'Leave measurement and review to the harness.\n\n' + prompt)
                continue
            code = extract_python_block(r['text'])
            if code:
                record = self.provenance.register_producer_output(model_id=self.roles.producer, session_id=r['session_id'],
                    work_order_id=str(directory.relative_to(self.run)), prompt=prompt, response_text=r['text'], code=code)
                (directory / 'asset.py').write_text(code, encoding='utf-8')
                protected_meshes = self.preserve_silhouette_meshes if step == 'assembly' else protected_meshes
                protected = {'protected_meshes': protected_meshes} if protected_meshes else {}
                if preserve_mesh_names:
                    protected['preserve_mesh_names'] = True
                result = ex.execute_producer_script(code, record, phase=f'{stage}_{step}' if step else stage, **protected,
                    rollback_checkpoint_id=rollback, target_height=self.target_height,
                    protect_body=(bool(self.seed_checkpoint and self.base_source and step) if protect_body is None else protect_body))
                write_json_atomic(directory / 'mcp.json', result | {'provenance': record.to_dict()})
                if result.get('ok') and (result.get('audit') or {}).get('mesh_count'):
                    write_json_atomic(directory / 'skill_evidence.json', {
                        'selected_skills': r.get('native_skills_required', SKILLS.get(stage, [])),
                        'native_skills_loaded': r.get('native_skills_loaded', []), 'operation': 'execute_blender_code',
                        'producer_record': record.record_id, 'mcp_evidence': 'mcp.json',
                        'applied_skill_status': 'NOT_VERIFIED',
                    })
                    self.ledger.record_execution(stage, str(directory / 'mcp.json'))
                    if step:
                        write_json_atomic(parent / 'edit_summary.json', {
                            'source': str(directory / 'asset.py'), 'landmarks': result.get('landmarks'),
                            'world_health': result.get('world_health'),
                        })
                    return code
                if result.get('needs_recovery'):
                    raise Blocked('MCP execution or fingerprint rollback failed; restart from a verified checkpoint: ' + result['error'])
                if rollback and not result.get('scene_unchanged'):
                    ex.load_checkpoint(rollback)
                if not rollback and not result.get('scene_unchanged'):
                    ex.init_scene()
            else:
                result = {'error': 'No fenced Python block in producer reply'}
            error = str(result.get('traceback') or result.get('error') or 'No meshes')
            failures.append(str(result.get('error') or 'No meshes'))
            prompt = build_retry_work_order(original, error, code) + (
                '\nAvoid repeating any of these earlier failures: ' + json.dumps(failures)
                + '\nFix invalid indentation and top-level return before emitting the fence. For indexing or '
                'unpacking errors, use named fields rather than changing the tuple size in just one caller.')
        raise Blocked(f'{stage}: bounded technical retries exhausted: {result.get("error")}')

    def build_silhouette(self, ex, plan, directory):
        checkpoint, code = None, None
        landmarks = {}
        for step in ('body', 'head', 'pose', 'hair', 'clothing'):
            d = directory / step
            d.mkdir()
            measurement = ex.measure() if checkpoint else {}
            inventory = _format_compact_scene_inventory(measurement.get('audit', {}), measurement.get('anomalies'))
            inventory = ('Head world bounds: ' + json.dumps(measurement.get('head', {}))
                         + '\nProducer joint anchors (world metres, not independently measured): '
                         + json.dumps(landmarks)[:850]
                         + '\nMeasured anatomical points: ' + json.dumps(measurement.get('anatomy', {}))[:1500]
                         + '\n' + inventory)
            prompt = silhouette_step_order(step, self.goal, plan, inventory, self.lines, base_mesh=bool(self.base_source))
            if self.gpt_first:
                skill_stage = {'body': 'silhouette', 'head': 'face', 'hair': 'hair', 'clothing': 'costume'}.get(step)
                if skill_stage:
                    prompt += self.skills(skill_stage)
            if self.base_source:
                prompt += self.base_context + (BASE_BODY_EDIT if step == 'body' else '')
            code = self.edit(ex, 'silhouette', prompt, self.files, d, checkpoint, step=step)
            summary = json.loads((d / 'edit_summary.json').read_text())
            measured_anchors = summary.get('landmarks') or {}
            landmarks.update({k: v for k, v in measured_anchors.items() if isinstance(v, list) and len(v) == 3
                              and all(isinstance(x, (int, float)) and math.isfinite(x) for x in v)})
            checkpoint = ex.save_checkpoint(stage='silhouette', label=step, kind='diagnostic').checkpoint_id
            write_json_atomic(d / 'measurement.json', ex.measure() | {'checkpoint': checkpoint})
        return code

    def consider_pending_promotion(self, stage):
        if self.pending.get('retained_regions') == 0:
            return {'promoted': False, 'reason': 'No regional repair was retained', 'delta': None,
                    'previous_best': self.manager.best_reviewed.get(stage)}
        return self.manager.consider_promotion(stage, self.pending['checkpoint'],
                                               prefer_fewer_major_regions=getattr(self, 'native_gpt', False))

    def candidate(self, ex, stage, plan, edit=True):
        seeded = stage == 'silhouette' and bool(self.seed_checkpoint)
        budget = self.stage_correction_budgets.get(stage, self.budget)
        native = getattr(self, 'native_gpt', False)
        technical_only = getattr(self, 'technical_only', False)
        max_defects = 4 if seeded or (stage == 'silhouette' and self.base_source) else 3
        gate = CorrectionController(stage, max_attempts=budget, max_defects_per_order=max_defects,
                                    max_regions_per_order=max_defects if native else 2, distinct_regions=native)
        best, last_code, last_review, decision = None, None, None, None
        checkpoint_id = self.approved
        work_checkpoint_id = self.approved
        work_review = None
        consecutive_unpromoted = 0
        self._last_retained_regions = 0
        used = self.attempts.get(stage, 0)

        def accept_technical_candidate(directory, candidate):
            self.verify_candidate_renders(stage, directory)
            defects = self.candidate_technical_defects(stage)
            path = directory / 'technical_validation.json'
            write_json_atomic(path, {
                'passed': not defects, 'defects': defects,
                'inventory': self.pending.get('technical_inventory', {}),
                'visual_review': 'SKIPPED', 'checkpoint_sha256': candidate.sha256,
                'renders': self.pending['renders'],
            })
            if not defects:
                self.ledger.record_execution(stage, str(path))
            return defects

        if seeded and not self.pending and used == 0:
            checkpoint_id = self.seed_checkpoint
            work_checkpoint_id = self.seed_checkpoint
            ex.load_checkpoint(checkpoint_id)
        if self.pending:
            pending = self.pending
            if pending['stage'] != stage:
                raise Blocked('Pending review stage does not match the next gate')
            for render in pending['renders']:
                if sha256_file(Path(render['path'])) != render['sha256']:
                    raise Blocked('Pending render no longer matches its hash')
            checkpoint_id = pending['checkpoint']
            ex.load_checkpoint(checkpoint_id)
            candidate = self.manager.verify(checkpoint_id)
            d = Path(candidate.path).parent.parent / 'candidates' / stage / f"{pending['index']:02d}"
            review_dir = d / ('resume_review_' + str(len(list(d.glob('resume_review_*'))) + 1))
            if technical_only:
                defects = accept_technical_candidate(review_dir, candidate)
                self.pending = None
                if not defects:
                    return checkpoint_id, None
                work_checkpoint_id = checkpoint_id
                gate.attempts = max(0, used - 1)
                decision = gate.decide(passed=False, defects=defects)
                if decision.action != 'CORRECT':
                    raise Blocked(f'{stage}: technical validation failed: {decision.reason}')
            else:
                review = self.review_candidate(stage, plan, pending['renders'], review_dir, None, candidate)
                promotion = self.consider_pending_promotion(stage)
                if review['passed'] and promotion['promoted'] and not pending.get('diagnostic_seed'):
                    self.pending = None
                    return checkpoint_id, review['score']
                old = self.manager.best_reviewed_entry(stage)
                checkpoint_id = old.checkpoint_id
                work_checkpoint_id = checkpoint_id
                best = json.loads(Path(old.review_path).read_text())
                work_review = best
                ex.load_checkpoint(checkpoint_id)
                self.pending = None
                gate.attempts = max(0, used - 1)
                gate.observe_review(score=review['score'], passed=False, defects=review['defects'],
                                    accepted=promotion['promoted'])
                decision = gate.decide(passed=False, defects=best['defects'])
                correction = d / 'correction.json'
                if correction.exists():
                    correction = review_dir / 'correction.json'
                write_json_atomic(correction, gate.to_dict() | {'promotion': promotion, 'resumed_review': str(review_dir)})
                print(f"{stage} {pending['index']} resumed review: {review['score']}/100 "
                      f"{review['verdict']}; {decision.action}", flush=True)
                if decision.action == 'EXHAUSTED':
                    self.ledger.finish(stage, StageStatus.FAIL, reason='Review gate did not pass within the correction budget',
                                       score=best['score'])
                if decision.action != 'CORRECT':
                    raise Blocked(decision.reason)
        elif used and stage in self.stage_correction_budgets and used <= budget:
            entry = self.manager.best_reviewed_entry(stage)
            best = work_review = self.failed_stage_review(stage, entry)
            checkpoint_id = work_checkpoint_id = entry.checkpoint_id
            if stage == self.repair_stage and self.repair_checkpoint:
                alternate = self.manager.verify(self.repair_checkpoint)
                work_review = self.failed_stage_review(stage, alternate)
                work_checkpoint_id = alternate.checkpoint_id
            ex.load_checkpoint(work_checkpoint_id)
            gate.attempts = used - 1
            gate.observe_review(score=work_review['score'], passed=False, defects=work_review['defects'], accepted=True)
            decision = gate.decide(passed=False, defects=work_review['defects'])
            if decision.action != 'CORRECT':
                raise Blocked(decision.reason)
        for index in range(used, budget + 1):
            self.attempts[stage] = index + 1
            self.persist()
            d = self.run / 'candidates' / stage / f'{index:02d}'
            d.mkdir(parents=True, exist_ok=False)
            measurement = ex.measure() if work_checkpoint_id else {}
            inventory = _format_compact_scene_inventory(measurement.get('audit', {}), measurement.get('anomalies'))
            findings = measurement.get('face', {}).get('findings', [])
            face_protected = ()
            face_contact_meshes = self.face_repair_meshes if stage == self.repair_stage else ()
            if native and stage == 'face':
                names = [mesh['name'] for mesh in measurement.get('audit', {}).get('meshes', [])]
                if missing := set(face_contact_meshes).difference(names):
                    raise Blocked(f'Face contact mesh missing from the measured scene: {", ".join(sorted(missing))}')
                if face_contact_meshes:
                    face_protected = tuple(name for name in names if name not in face_contact_meshes)
                else:
                    face_protected = tuple(name for name in names if not name.startswith(FACE_MESH_PREFIXES))
            if decision:
                prompt = build_correction_work_order(phase=stage, goal=self.goal, plan=plan, inventory=inventory,
                    strategy=decision.strategy.value, regions=decision.regions, defects=decision.defects,
                    reference_lines=self.lines, previous_code=last_code, automated_findings=findings,
                    attempt=index, budget=budget)
                if native:
                    prompt += ('\nPreserve proportions and structures that cleared review in the saved working candidate. '
                               'Scope a remodel to the named defective shapes. If the head is continuous with SM_BaseBody, '
                               'refine its surface in place and only rebuild separate meshes that require it.')
                    if stage == getattr(self, 'repair_stage', None) and self.repair_analysis:
                        prompt += '\n\nMeasured repair analysis for this checkpoint:\n' + self.repair_analysis
                if stage == 'face' and stage in self.stage_correction_budgets and not face_contact_meshes:
                    prompt += (
                        '\nFACE REBUILD CHECKS\nCompare eyelid opening width and height, jaw width, and chin depth '
                        'to the original reference before adding secondary forms. Build a single readable opening '
                        'per eye and use the eye surface as support for both lid edges and corner joins. '
                        'Check the lower jaw from front and profile, then join it to the neck without an undercut seam. '
                        'Preserve the approved body silhouette and evaluate the crown and the adjacent hair interface. '
                        'Use explicit aperture boundary loops with a bounded visible sclera patch. '
                        'Join the upper and lower rims at both corners, transition the rim into the orbital skin, '
                        'and use surface normals and depths to keep the eyeball from projecting as a separate bulb. '
                        'Use matched, smoothly blended cross sections at the neck connection. '
                        'Prioritize those structures and the reference eye, nose and lip outlines over extra detail.'
                    )
            else:
                prompt = build_phase_work_order(phase=stage, goal=self.goal, plan=plan, inventory=inventory,
                    reference_lines=self.lines, automated_findings=findings)
            if face_protected and not face_contact_meshes:
                prompt += ('\nThe fitted hair and clothing meshes are locked for this facial pass. '
                           'Keep their current geometry. Hair and costume have separate production stages.')
            if native and stage == 'modeling_gate' and not decision:
                prompt += ('\nPerform the retopology pass now. Preserve the reviewed outline and primary forms. Establish '
                           'deformation edge loops at the face and joints, verify winding and face area, and record topology changes.')
            if native and stage == 'materials':
                prompt += ('\nCreate at least one actual image texture used by a visible export material. Verify UV layout '
                           'and texture linkage so the editable asset and the glTF preserve the same material intent.')
            self._last_retained_regions = 0
            segmented_repair = (stage == 'silhouette' and decision is not None and (seeded or self.base_source or self.guidance)
                                and not native)
            if decision or (edit and (native or stage != 'modeling_gate') and not (seeded and index == 0)):
                prompt += self.base_context
                if stage == 'face' and self.gpt_first and self.base_source:
                    prompt += GPT_BASE_FACE_EDIT
                if face_contact_meshes:
                    prompt += ('\nThe measured work order defines the scope for this attempt. '
                               'Edit only ' + ', '.join(face_contact_meshes) + ' within the requested region. '
                               'Preserve all other meshes and the complete mesh-object inventory. '
                               'Any defects outside the measured region remain in the independent review.')
                images = [Path(work_review['sheet'])] if work_review and work_review.get('sheet') else (
                    [Path(best['sheet'])] if best and best.get('sheet') else [])
                if native and stage in {'face', 'hair'}:
                    for render in (work_review or best or {}).get('renders', []):
                        if render['view'].startswith('face_'):
                            path = Path(render['path'])
                            if sha256_file(path) != render['sha256']:
                                raise Blocked(f'Corrective close-up no longer matches its reviewed evidence: {path}')
                            images.append(path)
                try:
                    if stage == 'silhouette' and not decision and not work_checkpoint_id:
                        new_code = self.build_silhouette(ex, plan, d)
                    elif stage == 'silhouette' and decision is not None and self.guidance:
                        new_code = self.repair_integrated_silhouette(ex, plan, d, work_checkpoint_id, work_review or best)
                    elif segmented_repair:
                        # Split apparel and hair/head repairs to prevent one large script from damaging both.
                        new_code = self.repair_seeded_silhouette(
                            ex, plan, d, work_checkpoint_id, decision, work_review or best, images,
                            latest_defects=(last_review or {}).get('defects', ()),
                        )
                    else:
                        options = {'protected_meshes': face_protected} if face_protected else {}
                        if face_contact_meshes:
                            options['preserve_mesh_names'] = True
                        new_code = self.edit(ex, stage, prompt, self.files + images, d, work_checkpoint_id, **options)
                except Blocked as exc:
                    gate.observe_technical_error(str(exc))
                    write_json_atomic(d / 'correction.json', gate.to_dict())
                    raise
            else:
                new_code = None
            candidate = ex.save_checkpoint(stage=stage, label=f'candidate_{index:02d}')
            measurement = ex.measure()
            write_json_atomic(d / 'measurement.json', measurement)
            if stage in {'rigging', 'animation'}:
                renders = ex.render_motion(d / 'renders', animation=stage == 'animation', samples=self.samples)
                if self.gpt_first:
                    renders += ex.render(d / 'renders', stage, mode='lookdev', res=(480, 600), samples=self.samples,
                                         face=False, comparison_bounds=self.body_review_frame(self.target_height))['render']['renders']
            elif stage == 'silhouette' and self.guidance:
                renders = self.comparison_renders(ex, d / 'renders', measurement)
            else:
                renders = ex.render(d / 'renders', stage, mode='lookdev' if stage == 'materials' else 'clay',
                    res=(480, 600), samples=self.samples, face=stage != 'silhouette',
                    **({'comparison_bounds': self.body_review_frame(self.target_height), 'landmarks': measurement.get('anatomy')}
                       if self.gpt_first else {}))['render']['renders']
                if native and stage == 'face':
                    material_views = ex.render(d / 'renders', 'face_material', mode='lookdev', res=(480, 600),
                                               samples=self.samples, face=False,
                                               body_views=('face_front', 'face_three_quarter'))['render']['renders']
                    renders.extend(r | {'view': f'{r["view"]}_material'} for r in material_views)
            self.pending = {'stage': stage, 'index': index, 'checkpoint': candidate.checkpoint_id,
                            'renders': [r | {'sha256': sha256_file(Path(r['path']))} for r in renders],
                            'measurement': measurement}
            if native and stage in {'modeling_gate', 'materials'}:
                self.pending['technical_inventory'] = ex.production_inventory()
            if self.gpt_first:
                write_json_atomic(d / 'renders' / 'evidence.json', self.pending['renders'])
            diagnostic_baseline = seeded and self.diagnostic_seed and index == 0
            if diagnostic_baseline:
                self.pending['diagnostic_seed'] = True
            retained_n = self._last_retained_regions
            if segmented_repair:
                self.pending['retained_regions'] = retained_n
            self.persist()
            if technical_only:
                defects = accept_technical_candidate(d, candidate)
                if not defects:
                    self.pending = None
                    return candidate.checkpoint_id, None
                decision = gate.decide(passed=False, defects=defects)
                write_json_atomic(d / 'correction.json', gate.to_dict())
                if decision.action != 'CORRECT':
                    self.ledger.finish(stage, StageStatus.FAIL, reason=decision.reason)
                    raise Blocked(f'{stage}: technical validation failed: {decision.reason}')
                work_checkpoint_id, last_code = candidate.checkpoint_id, new_code
                continue
            review = self.review_candidate(stage, plan, renders, d, work_review or best, candidate)
            promotion = self.consider_pending_promotion(stage)
            self.pending = None
            last_review = review
            kept_working_base = False
            if promotion['promoted']:
                best, last_code, checkpoint_id = review, new_code, candidate.checkpoint_id
                work_checkpoint_id, work_review = candidate.checkpoint_id, review
                consecutive_unpromoted = 0
            elif (stage == 'silhouette' and retained_n >= 2 and best is not None
                  and review['score'] >= best['score'] - 3.0 and consecutive_unpromoted < 1
                  and not review.get('passed')):
                work_checkpoint_id, work_review, last_code = candidate.checkpoint_id, review, new_code
                consecutive_unpromoted += 1
                kept_working_base = True
            else:
                work_checkpoint_id, work_review = checkpoint_id, best
                consecutive_unpromoted = 0
            eligible_pass = review['passed'] and not diagnostic_baseline
            gate.observe_review(score=review['score'], passed=eligible_pass, defects=review['defects'],
                                accepted=(promotion['promoted'] or kept_working_base))
            decision = gate.decide(passed=bool(promotion['promoted'] and eligible_pass), defects=(work_review or review)['defects'])
            write_json_atomic(d / 'correction.json', gate.to_dict() | {
                'promotion': promotion, 'retained_regions': retained_n, 'kept_working_base': kept_working_base,
                'diagnostic_baseline': diagnostic_baseline})
            print(f"{stage} {index}: {review['score']}/100 {review['verdict']}; {decision.action}", flush=True)
            self.persist()
            ex.load_checkpoint(work_checkpoint_id if decision.action == 'CORRECT' else checkpoint_id)
            if decision.action == 'PASS':
                return checkpoint_id, review['score']
            if decision.action != 'CORRECT':
                break
        self.ledger.finish(stage, StageStatus.FAIL, reason='Review gate did not pass within the correction budget',
                           score=best['score'] if best else None)
        raise Blocked(f'{stage}: mandatory review gate did not pass')

    def silhouette_defect_batches(self, defects, *, latest_defects=()):
        batches = {'proportions': [], 'collar': [], 'ears': [], 'boots': [], 'sleeves': [], 'waist': [], 'hair': []}
        combined = list(defects)
        seen_prop_best = any(str(d.get('region') or '').strip().lower() in {'proportions', 'proportion', 'scale'} for d in combined)
        if not seen_prop_best:
            for d in latest_defects:
                if d.get('severity') in {'MAJOR', 'CRITICAL'} and str(d.get('region') or '').strip().lower() in {'proportions', 'proportion', 'scale'}:
                    combined.append(d)
        for defect in combined:
            region = str(defect.get('region') or '').strip().lower()
            category = str(defect.get('category') or '').lower()
            cue = f"{category} {defect.get('observed', '')} {defect.get('object', '')}".lower()
            if defect['severity'] not in {'MAJOR', 'CRITICAL'} and region not in {'proportions', 'proportion', 'scale'}:
                continue
            key = {'collar': 'collar', 'neck': 'collar', 'neckline': 'collar',
                   'ears': 'ears',
                   'legs': 'boots', 'boots': 'boots', 'feet': 'boots',
                   'arms': 'sleeves', 'sleeves': 'sleeves', 'hands': 'sleeves',
                   'torso': 'waist', 'belt': 'waist', 'costume_top': 'waist', 'costume_bottom': 'waist',
                   'hair': 'hair'}.get(region)
            # A structured proportion defect may mention the crown or clothing as measurement landmarks.
            category = re.sub(r'[-\s]+', '_', category)
            if region in {'proportions', 'proportion', 'scale'} and (
                    self.silhouette_repair_region == 'proportions' or any(
                        term in category for term in ('head_body', 'head_to_body', 'crown_to_chin',
                                                      'head_height', 'head_scale', 'leg_to_torso', 'body_proportion'))):
                key = 'proportions'
            if key == 'waist' and any(w in cue for w in ('flat profile', 'bust', 'lumbar', 'glute', 'side profile', 'head-to-body', 'heads tall', 'posture', 'waist cinch', 'cinched waist', 'pinch the waist', 'hourglass', 'corset')):
                batches['proportions'].append(defect)
            has_collar = any(w in cue for w in (
                'collar', 'chin overlap', 'jaw_shelf', 'chin-guard', 'chin/jaw', 'jawline', 'lower jaw',
                'neck obstruction', 'hides the neck', 'obscuring the neck', 'erasing the neck',
                'no visible neck', 'turtleneck', 'wing-like flap', 'wing tab', 'bolero'))
            if key == 'waist' and has_collar:
                batches['collar'].append(defect)
            has_ear = re.search(r'(?<![a-z])ears?(?![a-z])', cue) is not None
            has_hair = any(w in cue for w in ('hair', 'braid', 'lock', 'bang', 'scalp', 'crown', 'bun', 'occiput'))
            if not key:
                if has_collar and region not in {'proportions', 'proportion', 'scale'}:
                    key = 'collar'
                    if has_ear:
                        batches['ears'].append(defect)
                elif has_hair:
                    key = 'hair'
                elif has_ear and region not in {'proportions', 'proportion', 'scale'} and not any(w in cue for w in ('proportion', 'head-to-body', 'heads tall', 'heads-tall', 'head size', 'head scale')):
                    key = 'ears'
                elif any(w in cue for w in ('sleeve', 'elbow', 'forearm', 'cuff', 'wrist')):
                    key = 'sleeves'
                elif (region in {'proportions', 'proportion', 'scale'}
                      or any(w in cue for w in ('proportion', 'head-to-body', 'heads tall', 'heads-tall', 'head size', 'head scale',
                                                'head-ratio', 'head_body_ratio', 'leg length', 'leg-to-torso', 'short legs',
                                                'shortened leg', 'stature', 'flat profile', 'side profile', 'posture'))):
                    key = 'proportions'
                    if has_collar:
                        batches['collar'].append(defect)
                    if has_ear:
                        batches['ears'].append(defect)
                elif any(w in cue for w in ('boot', 'calf', 'shin', 'ankle', 'toe', 'heel', 'foot', 'feet')):
                    key = 'boots'
                elif any(w in cue for w in ('waist', 'belt', 'hip', 'peplum', 'tab', 'panel', 'sash', 'corset', 'bodice', 'bust')):
                    key = 'waist'
                elif has_ear or region == 'ears':
                    key = 'ears'
                elif region == 'head':
                    key = 'hair'
            elif key == 'hair' and has_ear and not has_hair:
                key = 'ears'
            elif key == 'collar' and has_ear:
                batches['ears'].append(defect)
            if key:
                batches[key].append(defect)
            if region == 'head' and any(label in category.replace('-', '_') for label in (
                    'head_neck_proportion', 'head_body_ratio', 'head_to_body', 'crown_to_chin', 'head_height')):
                if defect not in batches['proportions']:
                    batches['proportions'].append(defect)
        return batches

    def repair_seeded_silhouette(self, ex, plan, directory, checkpoint, decision, best, images, *, latest_defects=()):
        defects = best['defects']
        if self.gpt_first and self.silhouette_repair_region is None:
            # Honor the correction controller's scope after failed or exhausted approaches.
            defects = decision.defects
            latest_defects = [defect for defect in latest_defects if defect.get('region') in decision.regions]
        batches = self.silhouette_defect_batches(defects, latest_defects=latest_defects)
        if self.silhouette_repair_region is not None:
            region = self.silhouette_repair_region
            batches = {region: batches[region]}
        if not any(batches.values()):
            raise Blocked('No actionable major silhouette defect for targeted repair')
        code = None
        retained_count = 0
        current = self.region_renders(ex, directory / 'before')
        for region, defects in batches.items():
            if not defects:
                continue
            step = 'proportions' if region == 'proportions' else ('hair' if region in {'hair', 'ears'} else 'clothing')
            sub = directory / region
            sub.mkdir()
            measurement = ex.measure()
            inventory = regional_inventory(measurement, region)
            before_crop = region_sheet(current, region, sub / 'before_region.png')
            before_full = compose_sheet([(p['view'], Path(p['path'])) for p in current], sub / 'before_full.png', tile=320)
            prompt = silhouette_step_order(step, self.goal, plan, inventory, self.lines, base_mesh=bool(self.base_source), repair=True)
            if region == 'proportions' and self.anchor_proportion_repair:
                prompt = ('Scope for this targeted run: correct the head and shoulder proportions while keeping the '
                          'waist, apron hem and lower body at their measured world positions. Call '
                          'bmo.reproportion_character_assembly with anchor_below_z set to the measured waist or '
                          'upper garment edge. Pass the affected fitted meshes as target_objects. Leave target_height_m '
                          'unset and leg_length and torso_length at zero. This scope takes priority over broader '
                          'proportion goals in the plan and review. Report the helper result after the edit.\n\n' + prompt)
            prompt += (f'\nSole target: {region}. Correction strategy: {decision.strategy.value}. '
                       'The two last images show the current crop and current full turnaround. Inspect them before selecting any dimensions. '
                       + SILHOUETTE_REPAIR_GUIDANCE[region] + ' ' +
                       'Return the smallest complete edit. Use the supplied helpers, not invented BMesh or VertexGroup APIs.')
            prompt += '\nIndependently verified defects to correct without regressing other parts:\n' + json.dumps(defects[:4])[:5200]
            prior = sorted(directory.parent.glob(f'*/{region}/regional_qa/review.json'))
            if prior:
                feedback = json.loads(prior[-1].read_text())
                prompt += '\nMost recent regional QA: ' + json.dumps({k: feedback.get(k) for k in ('verdict', 'observed', 'next_correction')})[:1200]
            source_feedback = self.run / 'silhouette_seed_feedback.json'
            if source_feedback.is_file():
                feedback = json.loads(source_feedback.read_text()).get(region)
                if feedback:
                    prompt += '\nPrevious run regional finding (do not repeat the regression): ' + json.dumps(feedback)[:1600]
            prompt += self.base_context
            write_json_atomic(sub / 'before_measurement.json', measurement)
            try:
                new_code = self.edit(ex, 'silhouette', prompt, self.files + [before_crop, before_full], sub, checkpoint,
                                     step=step, protect_body=(region not in {'proportions', 'ears'}))
            except Blocked as exc:
                if 'bounded technical retries exhausted' not in str(exc):
                    raise
                write_json_atomic(sub / 'decision.json', {'retained': False, 'reason': str(exc)})
                ex.load_checkpoint(checkpoint)
                continue
            proposed = ex.save_checkpoint(stage='silhouette', label=region + '_repair', kind='diagnostic').checkpoint_id
            write_json_atomic(sub / 'measurement.json', ex.measure() | {'checkpoint': proposed})
            try:
                after = self.region_renders(ex, sub / 'after')
                after_crop = region_sheet(after, region, sub / 'after_region.png')
                after_full = compose_sheet([(p['view'], Path(p['path'])) for p in after], sub / 'after_full.png', tile=320)
                review = review_region(self, sub / 'regional_qa', region, defects, before_crop, after_crop, before_full, after_full)
            except (ValueError, OSError) as exc:
                review = {'verdict': 'NOT_VERIFIED', 'reason': str(exc)}
            retained = review['verdict'] == 'IMPROVED'
            write_json_atomic(sub / 'decision.json', {'retained': retained, 'prior': checkpoint, 'proposal': proposed, 'review': review})
            print(f'Regional QA {region}: {review["verdict"]}', flush=True)
            if retained:
                checkpoint, current, code = proposed, after, new_code
                retained_count += 1
            else:
                ex.load_checkpoint(checkpoint)
        self._last_retained_regions = retained_count
        return code

    def comparison_renders(self, ex, directory, measurement):
        frame_path = self.run / 'comparison_frame.json'
        if frame_path.is_file():
            frame = json.loads(frame_path.read_text())
        else:
            lo, hi = (measurement['audit'][key] for key in ('bbox_min', 'bbox_max'))
            frame = {'min': lo, 'max': hi, 'center': [(a + b) / 2 for a, b in zip(lo, hi)],
                     'size': [b - a for a, b in zip(lo, hi)]}
            write_json_atomic(frame_path, frame)
        renders = ex.render(directory, 'silhouette', mode='clay', res=(480, 600), samples=self.samples, face=False,
                            comparison_bounds=frame, landmarks=measurement['anatomy'])['render']['renders']
        evidence = [r | {'sha256': sha256_file(Path(r['path']))} for r in renders]
        verify_render_evidence(evidence, full_body=True)
        write_json_atomic(directory / 'evidence.json', evidence)
        return evidence

    @staticmethod
    def body_review_frame(height):
        """Use the frozen plan scale so successive silhouette changes cannot reframe themselves."""
        half_width, half_depth = height * 0.30, height * 0.15
        return {'min': [-half_width, -half_depth, 0], 'max': [half_width, half_depth, height],
                'center': [0, 0, height / 2], 'size': [2 * half_width, 2 * half_depth, height]}

    def repair_integrated_silhouette(self, ex, plan, directory, checkpoint, best):
        sub = directory / 'integrated'
        sub.mkdir()
        recorded = best['renders']
        before = json.loads((Path(recorded[0]['path']).parent / 'evidence.json').read_text())
        if [(r['path'], r['sha256']) for r in before] != [(r['path'], r['sha256']) for r in recorded]:
            raise Blocked('Integrated repair requires the prior review’s verified render set')
        try:
            metrics, before_overlay = measure_views(*self.guidance, before, sub / 'before')
        except (ValueError, OSError) as exc:
            raise Blocked(f'Could not verify the integrated repair baseline: {exc}') from exc
        before_full = compose_sheet([(r['view'], Path(r['path'])) for r in before], sub / 'before_full.png')
        defects = [d for d in best['defects'] if d['severity'] in {'CRITICAL', 'MAJOR'}][:8]
        feedback_path = self.run / 'silhouette_seed_feedback.json'
        previous = json.loads(feedback_path.read_text()) if feedback_path.is_file() else {}
        recent = ''
        if self.gpt_first:
            reviews = sorted(directory.parent.glob('*/integrated/regional_qa/review.json'))
            if reviews:
                latest = json.loads(reviews[-1].read_text())
                if latest.get('evidence') and all(sha256_file(Path(p['path'])) == p['sha256'] for p in latest['evidence']):
                    recent = '\n\nLATEST SAME-RUN INDEPENDENT COMPARISON\n' + json.dumps({
                        key: latest.get(key) for key in ('verdict', 'observed', 'next_correction', 'region_findings')
                    })[:2400]
        measurement = ex.measure()
        if missing := set(self.preserve_silhouette_meshes) - {m['name'] for m in measurement['audit']['meshes']}:
            raise Blocked('Protected silhouette meshes missing from the measured baseline: ' + ', '.join(sorted(missing)))
        focus, attachment_context, closeups = 'proportions', '', []
        api_regions = ('proportions', 'hair', 'clothing')
        findings = json.dumps(defects)
        history = json.dumps(previous)[:3200]
        brief = 'AUTHORED GOAL AND PLAN EXCERPT\n' + self.goal[:1400] + '\n' + json.dumps(plan)[:2400]
        scope = ('Evaluate this one production hypothesis across the body, hair and fitted layers in the attached views. '
                 'Resolve coupled shape deficits as one coherent assembly.')
        if self.attachment_guidance:
            focus = self.attachment_guidance['focus']
            pairs = self.attachment_guidance['pairs']
            attachments = ex.measure_attachments(pairs)
            write_json_atomic(sub / 'before' / 'attachments.json', attachments)
            attachment_context = 'EVALUATED FIT IN DECLARED JOIN REGIONS\n' + attachment_prompt(attachments)
            closeups.append(region_sheet(before, focus, sub / 'before' / 'focus.png'))
            findings = '\n'.join(f"{d['region']} ({d['severity']}) {d['observed'][:290]}"
                                 for d in self.silhouette_defect_batches(best['defects'])[focus][:5])
            history = focused_silhouette_feedback(previous, focus)
            if focus in {'hair', 'ears'}:
                api_regions = ('hair', 'clothing')
            elif focus != 'proportions':
                api_regions = ('clothing',)
            brief = ('AUTHORED PROPORTION PLAN\n' + json.dumps(plan.get('target_proportions', {}))[:1500]
                     if focus == 'proportions' else '')
            scope = (f'Evaluate the {focus} hypothesis and declared surface relationships in the measured region. '
                     'Use the full turnaround to confirm continuity with neighboring shapes.')
        prompt = '\n\n'.join(filter(None, [
            'You are the sole designer and author for this integrated silhouette correction. ' + scope +
            ' Keep successful ground contact and garment landmarks and avoid degrading a fitted region. '
            'Build outer volumes with continuous roots and overlaps. Keep detailed surfacing, materials and rigging outside this pass.',
            'EXPERIMENT HYPOTHESIS\n' + self.hypothesis,
            ('PROTECTED FIT\nKeep the source and evaluated geometry, morphs and transforms of these meshes fixed. '
             'Fit neighboring layers to them: '
             + ', '.join(self.preserve_silhouette_meshes) if self.preserve_silhouette_meshes else ''),
            'APPROVED REFERENCES\n' + '\n'.join(self.lines) + '\nThe last two attachments are the current clay turnaround '
            'and a height-aligned contour overlap. Blue marks reference only, amber marks current only.',
            prompt_metrics(metrics, vertical_range=REGIONS[focus]),
            attachment_context,
            'MEASURED WORLD INVENTORY\n' + regional_inventory(measurement, focus),
            'INDEPENDENT VISUAL FINDINGS\n' + findings if findings else '',
            'PREVIOUS REVIEW EVIDENCE\n' + history if history else '', recent,
            brief,
            'EXACT TOOLKIT SIGNATURES\n' + silhouette_api_signatures(api_regions, base_mesh=bool(self.base_source),
                                                                  focus=focus if self.attachment_guidance else None),
            'BLENDER MESH API\nRead evaluated MeshVertex positions from vertex.co. For ShrinkwrapModifier use target, '
            'wrap_method, offset and vertex_group. Set local influence with source vertex-group weights. '
            'Use Mesh.vertices for unkeyed mesh coordinates. For a keyed mesh, iterate '
            'mesh.shape_keys.key_blocks and edit each KeyBlock.data. The Key datablock itself is not iterable. '
            'Read active_shape_key_index from the Blender Object. '
            'Blender RNA collections do not support slice strides. Iterate or convert to a Python list first. '
            'For a surface sample, keep the evaluated Object from object.evaluated_get(depsgraph). '
            'Call hit, location, normal, face_index = evaluated_object.closest_point_on_mesh(origin). '
            'Set origin = evaluated_object.matrix_world.inverted() @ world_point. Transform location back to world space. '
            'Import with from mathutils.kdtree import KDTree. Use KDTree(size), insert(co, index) for each point, then balance(). '
            'find(point) returns (co, index, distance). find_n(point, count) returns a list of those tuples. '
            'For BMesh topology edits create bm = bmesh.new(), read with bm.from_mesh(obj.data), then write with '
            'bm.to_mesh(obj.data), update the mesh and free bm. Call from_mesh on the BMesh. '
            'To copy evaluated mesh data use bpy.data.meshes.new_from_object(evaluated_object). '
            'Mesh.clear_geometry() clears geometry when replacing it. Mesh has no clear() method. '
            'For BMesh elements use is_valid. Use element identity or refresh indices with index_update() before using '
            'new vertex indices as keys. Keep the outer and inner layers of a closed shell separate when fitting. '
            'The harness measures the evaluated result.',
            'Return one fenced Python block applying the selected design to the active scene. Use the supplied bpy, bt, bmo, '
            'Vector, col_export and scene. Units are metres. -Y is front, +Z is up. Look up actual mesh objects and pass them '
            'to helpers by keyword. Check active shape keys before deforming a body. Direct edits to raw mesh vertices can '
            'leave its evaluated pose unchanged. Verify evaluated world-space landmarks and fitted contacts after edits. '
            'Keep the assembly linked '
            'in COL_Export and preserve the connected anatomical source topology. Use live geometry reads for construction. '
            'The harness owns the comparison measurements, rendering, review and rollback.',
        ]))
        try:
            code = self.edit(ex, 'silhouette', prompt, self.files + closeups + [before_full, before_overlay], sub, checkpoint,
                             step='assembly', protect_body=False)
        except Blocked as exc:
            if 'bounded technical retries exhausted' not in str(exc):
                raise
            write_json_atomic(sub / 'decision.json', {'retained': False, 'prior': checkpoint, 'reason': str(exc)})
            ex.load_checkpoint(checkpoint)
            return None
        proposal = ex.save_checkpoint(stage='silhouette', label='integrated_repair', kind='diagnostic').checkpoint_id
        after_measurement = ex.measure()
        write_json_atomic(sub / 'measurement.json', after_measurement | {'checkpoint': proposal})
        bound_checks, intersection_checks = [], []
        if self.attachment_guidance:
            after_attachments = ex.measure_attachments(pairs)
            write_json_atomic(sub / 'after' / 'attachments.json', after_attachments)
            bound_checks = compare_attachment_bounds(attachments, after_attachments)
            intersection_checks = check_attachment_intersections(after_attachments)
        try:
            after = self.comparison_renders(ex, sub / 'after' / 'renders', after_measurement)
            if {r['view']: r['camera'] for r in before} != {r['view']: r['camera'] for r in after}:
                raise ValueError('Integrated comparison camera changed')
            _, after_overlay = measure_views(*self.guidance, after, sub / 'after')
            after_full = compose_sheet([(r['view'], Path(r['path'])) for r in after], sub / 'after_full.png')
            if closeups:
                closeups.append(region_sheet(after, focus, sub / 'after' / 'focus.png'))
            review = review_region(self, sub / 'regional_qa', 'integrated', defects, before_overlay, after_overlay,
                                   before_full, after_full, focus_crops=closeups)
        except (ValueError, OSError) as exc:
            review = {'verdict': 'NOT_VERIFIED', 'reason': str(exc)}
        failed_geometry = any(not check['passed'] for check in (*bound_checks, *intersection_checks))
        retained = review['verdict'] == 'IMPROVED' and not failed_geometry
        decision = {'retained': retained, 'prior': checkpoint, 'proposal': proposal, 'review': review}
        if bound_checks:
            decision['attachment_bound_checks'] = bound_checks
        if intersection_checks:
            decision['attachment_intersection_checks'] = intersection_checks
        write_json_atomic(sub / 'decision.json', decision)
        print(f'Regional QA integrated: {review["verdict"]}', flush=True)
        if failed_geometry:
            print('Integrated proposal exceeded or could not verify declared attachment limits', flush=True)
        if retained:
            self._last_retained_regions = 1
            return code
        ex.load_checkpoint(checkpoint)
        return None

    def region_renders(self, ex, directory):
        frame = self.body_review_frame(self.target_height) if self.gpt_first else None
        renders = ex.render(directory, 'region', mode='clay', res=(480, 600), samples=self.samples,
                            face=False, comparison_bounds=frame)['render']['renders']
        evidence = [r | {'sha256': sha256_file(Path(r['path']))} for r in renders]
        verify_render_evidence(evidence, full_body=True)
        write_json_atomic(directory / 'evidence.json', evidence)
        return evidence

    def review_original_design(self, stage, renders, directory):
        candidate_id = uuid4().hex[:12]
        print(f'Blind review: {directory.relative_to(self.run)} ({len(renders)} views, three sessions)', flush=True)

        def run_review(index):
            out = directory / f'blind_review_{index:02d}'

            def invoke(model, prompt, **kwargs):
                return self.invoke_blind_review(out, model, prompt, **kwargs)

            reviewer = IndependentReviewer(self.roles.reviewer, invoke, timeout_sec=self.timeout, blind=True)
            review = reviewer.review(phase=stage, renders=renders, reference_copies=self.copies, goal_excerpt=self.goal,
                                     plan_excerpt='', out_dir=out, producer_session_ids=self.sessions,
                                     benchmark_spec=self.benchmark_spec, candidate_id=candidate_id,
                                     share_goal=getattr(self, 'opencode', False))
            write_json_atomic(out / 'review.json', review)
            return review

        with ThreadPoolExecutor(max_workers=3) as pool:
            reviews = list(pool.map(run_review, range(1, 4)))
        return aggregate_blind_reviews(reviews, candidate_id)

    def verify_candidate_renders(self, stage, directory):
        try:
            verify_render_evidence(self.pending['renders'], full_body=stage not in {'rigging', 'animation'})
        except (ValueError, OSError) as exc:
            write_json_atomic(directory / 'render_failure.json', {'reason': str(exc), 'score': None})
            raise Blocked(f'Technical render failure (unscored): {exc}') from exc

    def review_candidate(self, stage, plan, renders, directory, best, candidate):
        self.verify_candidate_renders(stage, directory)

        def run_review(out):
            reviewer = self.reviewer
            if self.gpt_first:
                def invoke(model, prompt, **kwargs):
                    return self.invoke_blind_review(out, model, prompt, **kwargs)

                reviewer = IndependentReviewer(self.roles.reviewer, invoke, timeout_sec=self.timeout, blind=True)
            return reviewer.review(phase=stage, renders=renders, reference_copies=self.copies, goal_excerpt=self.goal,
                plan_excerpt=json.dumps(plan), out_dir=out, producer_session_ids=self.sessions, prior=best,
                base_mesh=bool(self.base_source))

        native = getattr(self, 'native_gpt', False)
        review = self.review_original_design(stage, renders, directory) if native else run_review(directory)
        if (not native and self.gpt_first and stage == 'silhouette' and self.pending['index'] == 0
                and review['verdict'] != 'NOT_VERIFIED'):
            repeat_dir = directory / 'blind_repeat'
            repeat = run_review(repeat_dir)
            write_json_atomic(repeat_dir / 'review.json', repeat)
            if repeat['verdict'] != 'NOT_VERIFIED':
                if repeat['evidence'] != review['evidence']:
                    raise Blocked('Identical-image review received different evidence')
                write_json_atomic(repeat_dir / 'variance.json', {
                    'primary': review['score'], 'repeat': repeat['score'],
                    'absolute_delta': abs(review['score'] - repeat['score']),
                    'same_image_digests': True, 'release_uses_primary': True,
                })
        defects = self.candidate_technical_defects(stage)
        if native:
            write_json_atomic(directory / 'technical_validation.json', {
                'passed': not defects, 'defects': defects, 'inventory': self.pending.get('technical_inventory', {}),
            })
            review['visual_verdict'] = review['verdict']
            review['technical_passed'] = not defects
        if defects and review['verdict'] != 'NOT_VERIFIED':
            review.update(verdict='FAIL', passed=False, critical_defects=review['critical_defects'] + len(defects))
            review['defects'].extend(defects)
        path = directory / 'review.json'
        write_json_atomic(path, review)
        if review['verdict'] == 'NOT_VERIFIED':
            raise Blocked(review['reason'])
        self.ledger.record_execution(stage, str(path))
        self.manager.attach_review(candidate.checkpoint_id, score=review['score'],
            critical_defects=review['critical_defects'], review_path=str(path))
        return review

    def candidate_technical_defects(self, stage):
        pending = self.pending or {}
        audit = pending.get('measurement', {}).get('audit', {})
        face = pending.get('measurement', {}).get('face', {})
        defects = []
        if stage in {'face', 'modeling_gate'}:
            for finding in face.get('findings', []):
                if finding['code'] in {'REVERSED_FACE', 'EMBEDDED_EYE'}:
                    defects.append({'defect_id': finding['code'], 'category': finding['code'].lower(), 'region': 'eyes',
                        'object': finding['object'], 'observed': finding['detail'], 'severity': 'CRITICAL', 'structural': True,
                        'expected_correction': 'Rebuild the eye and socket relationship in the forward-facing head',
                        'verification_criterion': 'Eyes visible in front and profile; automated placement flag cleared'})
        if stage == 'materials' and audit and (audit.get('uv_missing_objects') or any(not m['materials'] for m in audit['meshes'])):
            defects.append({'defect_id': 'UV_MATERIAL', 'region': 'materials', 'severity': 'CRITICAL',
                'observed': 'Export meshes lack UVs or assigned materials', 'expected_correction': 'Unwrap and assign materials',
                'verification_criterion': 'Every export mesh has UVs and a material'})
        if getattr(self, 'native_gpt', False):
            inventory = pending.get('technical_inventory', {})
            invalid_topology = {name: metrics for name, metrics in inventory.get('topology', {}).items()
                                if any(metrics.values())}
            if invalid_topology:
                defects.append({'defect_id': 'TOPOLOGY', 'region': 'technical', 'severity': 'CRITICAL', 'structural': True,
                    'observed': json.dumps(invalid_topology), 'expected_correction': 'Repair the affected topology in Blender',
                    'verification_criterion': 'No nonmanifold branches, inconsistent winding or zero-area faces'})
            export = inventory.get('export', {})
            if stage == 'materials' and (not export.get('texture_count') or export.get('missing_images')):
                defects.append({'defect_id': 'IMAGE_TEXTURE', 'region': 'materials', 'severity': 'CRITICAL',
                    'observed': 'No image texture in the export materials or missing image data',
                    'expected_correction': 'Create and bind valid image textures to the applicable material nodes',
                    'verification_criterion': 'Export material inventory contains an image texture and no missing images'})
        return defects

    def release(self, ex, plan):
        if any(self.ledger.status(s) not in {StageStatus.PASS, StageStatus.NOT_APPLICABLE} for s in STAGES[:-1]):
            raise Blocked('Release prerequisites not satisfied')
        directory = self.run / 'diagnostics'
        if self.gpt_first:
            directory.mkdir(exist_ok=True)
            directory = directory / f'final_review_{1 + len(list(directory.glob("final_review_*"))):02d}'
            directory.mkdir(exist_ok=False)
        else:
            directory.mkdir(exist_ok=True)
        renders = ex.render(directory / 'renders', 'final', mode='lookdev', res=(768, 960), samples=self.samples * 2,
                            **({'comparison_bounds': self.body_review_frame(production_height(plan))}
                               if self.gpt_first else {}))['render']['renders']
        verify_render_evidence([r | {'sha256': sha256_file(Path(r['path']))} for r in renders], full_body=True)
        pending = directory / f'{self.asset}.glb'
        technical = ex.export_glb(pending, mode=self.mode)
        write_json_atomic(directory / 'export_validation.json', technical)
        def invoke_review(model, prompt, **kwargs):
            response = (self.invoke_blind_review(directory, model, prompt, **kwargs)
                        if self.gpt_first else self.invoke(model, prompt, **kwargs))
            failure = response_failure(response, self.roles.reviewer)
            return response | {'returncode': 1, 'errors': [failure]} if failure else response

        technical_only = getattr(self, 'technical_only', False)
        if getattr(self, 'native_gpt', False):
            write_json_atomic(directory / 'geometry_material_validation.json',
                              {'measurement': ex.measure(), 'inventory': ex.production_inventory()})
            if technical.get('valid') is not True or not pending.is_file():
                raise Blocked('Final export failed technical validation')
            if self.files:
                label = 'Benchmark' if self.benchmark_spec else 'Reference'
                compose_sheet([(f'Blender {r["view"]}', Path(r['path'])) for r in renders]
                              + [(f'{label} {p.name}', p) for p in self.files],
                              directory / f'{label.lower()}_comparison.png')
            review = None if technical_only else self.review_original_design('final', renders, directory)
            if review is not None:
                review['total_score'] = review['score']
        else:
            evaluator = BlindRubricEvaluator(model_id=self.roles.reviewer, timeout_sec=self.timeout, invoke_fn=invoke_review)
            review = evaluator.evaluate(renders=renders, producer_session_ids=self.sessions, reference_mode='REFERENCE_GUIDED',
                approved_reference_path=self.files[0], additional_references=self.files[1:],
                frozen_design_spec='' if self.gpt_first else json.dumps(plan),
                technical_gates_passed=technical.get('valid') is True)
        if review is not None:
            write_json_atomic(directory / 'final_review.json', review)
            if not (review.get('passed') is True and review.get('total_score', 0) >= FROZEN_MIN_TOTAL_SCORE
                    and technical.get('valid') is True and pending.is_file()):
                raise Blocked('Final technical or independent rubric gate failed')
        checkpoint = self.manager.verify(self.approved)
        if self.gpt_first:
            reopened = ex.load_checkpoint(self.approved)
            write_json_atomic(directory / 'blend_reopen.json', {
                'checkpoint': checkpoint.to_dict(), 'audit': reopened['audit'],
            })
        final = self.run / ('generated' if technical_only else 'final')
        release_files = directory / 'release' if self.gpt_first else final
        release_files.mkdir(exist_ok=False)
        blend = release_files / f'{self.asset}.blend'
        copyfile(checkpoint.path, blend)
        if self.gpt_first and sha256_file(blend) != checkpoint.sha256:
            raise Blocked('Release copy differs from the reopened approved Blender checkpoint')
        pending.replace(release_files / pending.name)
        if self.gpt_first:
            release_files.rename(final)
        evidence = directory / ('export_validation.json' if technical_only else 'final_review.json')
        self.ledger.record_execution('final', str(evidence))
        return review['total_score'] if review is not None else None

    def execute(self, ex):
        native = getattr(self, 'native_gpt', False)

        def inspect_base_mesh():
            selection = ex.inspect_base_mesh(self.base_source)
            self.base_context = '\nVerified source selection: ' + json.dumps(selection) + '\n' + BASE_BRIEF
            write_json_atomic(self.run / 'base_mesh_preflight.json', {'source': self.base_source, 'selection': selection})

        try:
            if self.base_source and not native:
                inspect_base_mesh()
            if self.gpt_first and not native:
                ex.adapter.discover_capabilities()
            plan = None
            if self.ledger.status('plan') == StageStatus.PASS:
                if native:
                    ex.adapter.discover_capabilities()
                    if self.base_source:
                        inspect_base_mesh()
                if self.approved:
                    ex.load_checkpoint(self.approved)
                elif not self.pending:
                    ex.init_scene()
                plan = json.loads(self.plan_path.read_text())
            for stage in STAGES:
                if self.ledger.status(stage) in {StageStatus.PASS, StageStatus.NOT_APPLICABLE}:
                    continue
                self.phase = stage
                if stage == 'rigging' and self.mode == 'static' or stage == 'animation' and self.mode != 'animated':
                    self.ledger.finish(stage, StageStatus.NOT_APPLICABLE, reason=f'animation mode is {self.mode}')
                    continue
                self.ledger.start(stage)
                self.persist()
                score = None
                if stage == 'plan':
                    if native and not getattr(self, 'opencode', False):
                        self.preflight_native_skills()
                    plan = self.plan()
                    if native:
                        ex.adapter.discover_capabilities()
                        if self.base_source:
                            inspect_base_mesh()
                    ex.init_scene()
                elif stage == 'final':
                    score = self.release(ex, plan)
                else:
                    self.target_height = production_height(plan)
                    if self.gpt_first:
                        ex.adapter.call_tool('get_scene_info', stage=f'{stage}_before')
                    checkpoint, score = self.candidate(ex, stage, plan)
                    if self.gpt_first:
                        ex.adapter.call_tool('get_scene_info', stage=f'{stage}_after')
                    self.approved = checkpoint
                self.ledger.finish(stage, StageStatus.PASS, score=score)
                self.persist()
            reason = None
        except (RuntimeError, OSError, ValueError, KeyError) as exc:
            reason = str(exc)
            if self.phase and self.ledger.status(self.phase) == StageStatus.RUNNING:
                self.ledger.finish(self.phase, StageStatus.NOT_VERIFIED, reason=reason)
            print(f'BLOCKED: {reason}', flush=True)
        finally:
            self.persist()
            write_json_atomic(self.run / 'mcp_calls.json', ex.adapter.call_trace)
            ex.close()
        technical_only = getattr(self, 'technical_only', False)
        exported = not reason and self.ledger.status('final') == StageStatus.PASS
        write_json_atomic(self.run / 'iteration_report.json', {'status': 'BLOCKED' if reason else 'PASS',
            'identity': self.identity,
            'reason': reason, 'ledger': self.ledger.to_dict(), 'checkpoint_registry': self.manager.summary(),
            'visual_review': 'SKIPPED' if technical_only else self.ledger.status('final').value,
            'artifact_dir': str(self.run / ('generated' if technical_only else 'final')) if exported else None,
            'export_approved': exported and not technical_only})
        if exported:
            output = self.run / ('generated' if technical_only else 'final')
            print(f'Assets saved to {output}', flush=True)
        return 1 if reason else 0


def production_height(plan):
    p = plan.get('target_proportions')
    height = p.get('height_m') if isinstance(p, dict) else None
    if isinstance(height, bool) or not isinstance(height, (int, float)) or not math.isfinite(height) or not .3 <= height <= 4:
        raise Blocked('Producer plan must specify finite target_proportions.height_m in metres')
    return float(height)


def focused_silhouette_feedback(previous, focus):
    if focus == 'proportions':
        notes = previous
    else:
        group = {'boots': 'legs_footwear', 'hair': 'head_hair', 'ears': 'head_hair',
                 'collar': 'waist_costume', 'waist': 'waist_costume', 'sleeves': 'arms_sleeves'}[focus]
        integrated = previous.get('integrated', {}).get('region_findings', {})
        notes = {focus: previous.get(focus, {}), group: integrated.get(group, {})}
    return '\n'.join(f"{region} ({note.get('verdict', 'REVIEWED')}) "
                     f"{note.get('next_correction', note.get('observed', ''))[:380]}"
                     for region, note in notes.items() if note.get('next_correction') or note.get('observed'))


def regional_inventory(measurement, region):
    if region == 'proportions':
        anchors = ('ground_z', 'ankle_', 'knee_', 'hips', 'waist', 'shoulder_', 'neck', 'chin', 'head_center', 'head_top_z', 'height_m')
        points = {k: v for k, v in measurement.get('anatomy', {}).items() if k.startswith(anchors)}
        props = {k: measurement.get(k) for k in ('proportions', 'head') if measurement.get(k)}
        meshes = {m['name']: [m.get('bbox_min'), m.get('bbox_max')] for m in measurement['audit']['meshes']}
        return ('Measured proportions: ' + json.dumps(props)
                + '\nMeasured landmarks (world metres): ' + json.dumps(points)
                + '\nExisting mesh bounds: ' + json.dumps(meshes))
    anchors, tokens = {
        'collar': (('chin', 'neck', 'shoulder_', 'chest'), ('collar', 'bolero', 'strap', 'chest', 'top', 'undershirt')),
        'ears': (('head_center', 'head_top_z', 'ear_', 'eye_'), ('ear', 'hair', 'head')),
        'boots': (('knee_', 'ankle_', 'foot_', 'ground_z'), ('boot', 'shin', 'trouser', 'cuff')),
        'sleeves': (('shoulder_', 'elbow_', 'wrist_'), ('sleeve', 'glove', 'bolero', 'cuff', 'acc')),
        'waist': (('waist', 'hips'), ('belt', 'hip', 'undershirt', 'trouser', 'pouch', 'bolero', 'top', 'bodice', 'peplum', 'skirt', 'tunic')),
        'hair': (('head_center', 'head_top_z', 'cranium_', 'neck', 'ear_', 'eye_', 'shoulder_'), ('hair', 'ear')),
    }[region]
    points = {k: v for k, v in measurement.get('anatomy', {}).items() if k.startswith(anchors)}
    meshes = {m['name']: [m.get('bbox_min'), m.get('bbox_max')] for m in measurement['audit']['meshes']
              if any(t in m['name'].lower() for t in tokens)}
    out = 'Measured landmarks (world metres): ' + json.dumps(points) + '\nExisting mesh bounds: ' + json.dumps(meshes)
    if region in {'hair', 'ears', 'collar'} and measurement.get('head'):
        out += '\nHead bounds: ' + json.dumps(measurement['head'])
    return out
