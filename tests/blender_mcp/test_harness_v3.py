import json
from dataclasses import replace
from pathlib import Path
import subprocess
from threading import Barrier, current_thread
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

from blender_orchestration.reference_manifest import build_manifest_with_primary, ReferenceManifestError
from blender_orchestration.v3.agents import detect_gemini_quota_error, invoke_isolated, response_failure, verify_agy_models
from blender_orchestration.v3.checkpoints import CheckpointManager, sha256_file, validate_state_against_registry
from blender_orchestration.v3.correction import CorrectionController
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.pipeline import Production
from blender_orchestration.v3.provenance import (
    DEFAULT_GPT_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID, GPT_FIRST_PROFILE, REQUIRED_PRODUCER_MODEL_ID,
    ProvenanceLedger, RoleViolationError, is_agy_model, validate_model_roles,
)
from blender_orchestration.v3.reviewer import IndependentReviewer, parse_review
from blender_orchestration.v3.status import StageLedger, StageLedgerError, StageStatus
from blender_orchestration.v3.work_orders import build_retry_work_order
from scripts.review_harness_v3_checkpoints import archived_candidate


def roles():
    return validate_model_roles(REQUIRED_PRODUCER_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID)


def test_codex_reviewer_uses_ephemeral_read_only_session_and_rejects_tool_items(tmp_path, monkeypatch):
    image = tmp_path / 'figure.png'
    Image.new('RGB', (4, 4)).save(image)
    events = [
        {'type': 'thread.started', 'thread_id': 'review-session'},
        {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Visual observations.'}},
        {'type': 'turn.completed', 'usage': {'input_tokens': 100}},
    ]
    invocations = []

    def run(cmd, **kwargs):
        invocations.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, '\n'.join(json.dumps(event) for event in events), '')

    monkeypatch.setattr(subprocess, 'run', run)
    reviewer = 'codex/gpt-6.2-sol'
    result = invoke_isolated(reviewer, 'Review.', files=[image], lock_path=tmp_path / 'lock')
    cmd, kwargs = invocations[0]
    assert cmd[:2] == ['codex', 'exec'] and '--ephemeral' in cmd and '--ignore-user-config' in cmd
    assert cmd[cmd.index('--sandbox') + 1] == 'read-only' and cmd[cmd.index('--model') + 1] == 'gpt-6.2-sol'
    assert cmd[cmd.index('--image') + 1] == str(image) and kwargs['input'] == 'Review.'
    assert not response_failure(result, reviewer) and result['session_id'] == 'review-session'
    events.insert(1, {'type': 'item.started', 'item': {'type': 'command_execution'}})
    result = invoke_isolated(reviewer, 'Review.', files=[image], lock_path=tmp_path / 'lock')
    assert 'command_execution' in response_failure(result, reviewer)


def test_gpt_transport_disables_tools_and_hides_candidate_path(tmp_path, monkeypatch):
    candidate = tmp_path / 'producer-name-attempt2'
    candidate.mkdir()
    image = candidate / 'front.png'
    Image.new('RGB', (4, 4)).save(image)
    events = [
        {'type': 'thread.started', 'thread_id': 'isolated'},
        {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': '{}'}},
        {'type': 'turn.completed'},
    ]

    def run(cmd, **kwargs):
        assert {'shell_tool', 'apps', 'browser_use', 'in_app_browser', 'mcp_servers={}'} <= set(cmd)
        attachment = Path(cmd[cmd.index('--image') + 1])
        assert attachment == Path('images/1/front.png') and str(candidate) not in cmd
        assert (Path(kwargs['cwd']) / attachment).read_bytes() == image.read_bytes()
        return subprocess.CompletedProcess(cmd, 0, '\n'.join(json.dumps(event) for event in events), '')

    monkeypatch.setattr(subprocess, 'run', run)
    response = invoke_isolated(DEFAULT_GPT_MODEL_ID, 'Review.', files=[image], strict_codex=True,
                               lock_path=tmp_path / 'lock')
    assert response_failure(response, DEFAULT_GPT_MODEL_ID) is None
    assert response['attached_files'] == [str(image)]


def test_only_qwen_source_dispatched(tmp_path):
    with pytest.raises(RoleViolationError):
        validate_model_roles(DEFAULT_REVIEWER_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID)
    assert roles().reviewer == 'agy/gemini-4-neon-medium'
    assert is_agy_model(DEFAULT_REVIEWER_MODEL_ID) and not is_agy_model(REQUIRED_PRODUCER_MODEL_ID)
    for name in (REQUIRED_PRODUCER_MODEL_ID, 'another/qwen-test', 'strata/alias'):
        with pytest.raises(RoleViolationError):
            validate_model_roles(REQUIRED_PRODUCER_MODEL_ID, name)
    ledger = ProvenanceLedger(roles())
    adapter = Mock()
    ex = BlenderExecutor(project_root=tmp_path, scene_name='Test', run_dir=tmp_path, mcp_env={}, ledger=ledger,
                         checkpoints=CheckpointManager(tmp_path), adapter=adapter)
    def register(code, model=roles().producer):
        return ledger.register_producer_output(model_id=model, session_id='qwen-1', work_order_id='unit',
                                               prompt='work', response_text=code, code=code)
    with pytest.raises(RoleViolationError):
        register('pass', roles().reviewer)
    rec = register('pass')
    with pytest.raises(RoleViolationError):
        ex.execute_producer_script('pass', replace(rec, session_id='wrong'), phase='test', rollback_checkpoint_id=None)
    with pytest.raises(RoleViolationError):
        ex.execute_producer_script('print(1)', rec, phase='test', rollback_checkpoint_id=None)
    for source in ('x = (', 'return', 'bpy.ops.wm.open_mainfile()', 'mesh.use_auto_smooth = True'):
        assert not ex.execute_producer_script(source, register(source), phase='test', rollback_checkpoint_id=None)['ok']
    adapter.execute_blender_json.assert_not_called()
    adapter.execute_blender_json.return_value = {'parsed': {'ok': True}}
    assert ex.execute_producer_script('pass', rec, phase='test', rollback_checkpoint_id=None)['ok']
    assert ex.calls[-1]['record_id'] == rec.record_id


def test_gpt_profile_authorizes_only_registered_producer_code(tmp_path):
    model = DEFAULT_GPT_MODEL_ID
    with pytest.raises(RoleViolationError):
        validate_model_roles(REQUIRED_PRODUCER_MODEL_ID, model, profile=GPT_FIRST_PROFILE)
    profile = validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)
    ledger = ProvenanceLedger(profile)
    adapter = Mock()
    adapter.execute_blender_json.return_value = {'parsed': {'ok': True}}
    executor = BlenderExecutor(project_root=tmp_path, scene_name='Test', run_dir=tmp_path, mcp_env={},
                               ledger=ledger, checkpoints=CheckpointManager(tmp_path), adapter=adapter)
    record = ledger.register_producer_output(model_id=model, session_id='producer', work_order_id='shape',
                                             prompt='work', response_text='```python\npass\n```', code='pass')
    with pytest.raises(RoleViolationError):
        executor.execute_producer_script('pass', replace(record, role='reviewer'), phase='test', rollback_checkpoint_id=None)
    adapter.execute_blender_json.assert_not_called()
    assert executor.execute_producer_script('pass', record, phase='test', rollback_checkpoint_id=None)['ok']


def test_gpt_face_guide_is_source_bound_and_scoped_to_face_checkpoint(tmp_path):
    from blender_orchestration.base_mesh_ops import APPROVED_FACE_GUIDE

    model = DEFAULT_GPT_MODEL_ID
    profile = validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)
    source = {'object_name': 'GEO-body_male_stylized', 'manifest_path': 'pinned.json', 'sha256': 'pinned'}
    guide = source | {'object_name': APPROVED_FACE_GUIDE}
    ledger = ProvenanceLedger(profile, geometry={'base_mesh': source})
    adapter = Mock()
    adapter.execute_blender_json.return_value = {'parsed': {'ok': True}}
    checkpoints = Mock()
    checkpoints.verify.return_value.path = str(tmp_path / 'approved.blend')
    kwargs = dict(project_root=tmp_path, scene_name='Test', run_dir=tmp_path, mcp_env={}, ledger=ledger,
                  checkpoints=checkpoints, adapter=adapter)
    with pytest.raises(ValueError, match='pinned to the verified body library'):
        BlenderExecutor(**kwargs, approved_face_guide=guide | {'sha256': 'different bundle'})
    executor = BlenderExecutor(**kwargs, approved_face_guide=guide)

    def run(code, phase, checkpoint):
        record = ledger.register_producer_output(model_id=model, session_id='producer', work_order_id='guide',
                                                 prompt='work', response_text=code, code=code)
        return executor.execute_producer_script(code, record, phase=phase, rollback_checkpoint_id=checkpoint)

    assert not run('bmo.verify_and_read_face_guide(scene, {})', 'face', 'ckpt')['ok']
    adapter.execute_blender_json.assert_not_called()
    for phase, checkpoint, expected in [('face', None, False), ('hair', 'ckpt', False), ('face', 'ckpt', True)]:
        assert run('pass', phase, checkpoint)['ok']
        wrapper = adapter.execute_blender_json.call_args.args[0]
        compile(wrapper, '<test-face-guide-wrapper>', 'exec')
        assert ('def load_approved_face_guide():' in wrapper) is expected
        assert ('_base_evidence["face_guide"] = _guide_evidence' in wrapper) is expected


def test_gpt_profile_blind_review_receipts_bind_original_images_and_disallow_reused_context(tmp_path):
    ref = tmp_path / 'reference.png'
    Image.new('RGB', (12, 12), color='teal').save(ref)
    manifest = build_manifest_with_primary(tmp_path, ref.name)
    model = DEFAULT_GPT_MODEL_ID
    invoke = Mock(return_value={'returncode': 0, 'session_id': 'producer', 'model_id': model, 'text': '{}'})
    p = Production(run=tmp_path / 'run', root=tmp_path, goal='private goal', manifest=manifest,
                   roles=validate_model_roles(model, model, profile=GPT_FIRST_PROFILE), mode='static',
                   invoke=invoke, budget=3, timeout=20, samples=1)
    p.call('producer', 'a private work order', p.files, p.run / 'producer')
    assert p.files[0].read_bytes() == ref.read_bytes()
    prior = tmp_path / 'earlier.png'
    render = tmp_path / 'front.png'
    Image.new('RGB', (12, 12), color='white').save(prior)
    Image.new('RGB', (12, 12), color='gray').save(render)
    data = json.dumps({'stage_score_100': 80, 'passed': True, 'observations_by_view': {'front': ['grounded']}})
    params = dict(phase='silhouette', renders=[{'view': 'front', 'path': render}], reference_copies=p.copies,
                  goal_excerpt=p.goal, plan_excerpt='PRIVATE PRODUCER REASONING', producer_session_ids=p.sessions,
                  prior={'score': 42, 'summary': 'PRIVATE EARLIER SCORE', 'sheet': prior}, base_mesh=True)

    def review(case):
        out = tmp_path / case
        reviewer = IndependentReviewer(model, lambda *a, **kw: p.invoke_blind_review(out, *a, **kw), blind=True)
        return reviewer.review(**params, out_dir=out)

    assert review('producer_collision')['verdict'] == 'NOT_VERIFIED'
    invoke.return_value.update(session_id='reviewer', text=data, attached_files=[str(render), str(p.files[0])])
    assert review('blind')['verdict'] == 'PASS'
    request = json.loads((tmp_path / 'blind' / 'review_request.json').read_text())
    assert all(secret not in request['prompt'] for secret in ('private goal', 'PRIVATE', '42', 'starting mesh'))
    assert [item['path'] for item in request['images']] == [str(render), str(p.files[0])]
    assert review('reviewer_collision')['verdict'] == 'NOT_VERIFIED'
    state = json.loads(p.state_path.read_text())
    assert state['producer_sessions'] == ['producer'] and state['reviewer_sessions'] == ['reviewer']
    with pytest.raises(RuntimeError, match='reused'):
        p.call('producer', 'next private work order', p.files, p.run / 'producer2')


def test_head_neck_proportion_defect_retains_anatomical_repair_scope():
    p = Production.__new__(Production)
    p.silhouette_repair_region = None
    defect = {'region': 'head', 'category': 'head-neck-proportion', 'severity': 'MAJOR',
              'observed': 'The lower jaw is long above the narrow collar.'}
    batches = p.silhouette_defect_batches([defect])
    assert batches['proportions'] == [defect]
    assert batches['collar'] == [defect]


def test_native_blind_review_saves_three_concurrent_independent_receipts(tmp_path):
    ref = tmp_path / 'reference.png'
    render = tmp_path / 'front.png'
    Image.new('RGB', (12, 12), color='teal').save(ref)
    Image.new('RGB', (12, 12), color='gray').save(render)
    model = 'openai/gpt-6.2-sol'
    barrier = Barrier(3, timeout=5)

    def invoke(model_id, prompt, *, files, **kwargs):
        barrier.wait()
        return {'returncode': 0, 'session_id': current_thread().name, 'model_id': model_id,
                'attached_files': [str(path) for path in files], 'text': json.dumps({
                    'stage_score_100': 83, 'passed': True, 'observations_by_view': {'front': ['Grounded boots']},
                })}

    production = Production(run=tmp_path / 'run', root=Path(__file__).resolve().parents[2], goal='Private work order',
                            manifest=build_manifest_with_primary(tmp_path, ref.name),
                            roles=validate_model_roles(model, model, profile=GPT_FIRST_PROFILE), mode='static',
                            invoke=invoke, budget=3, timeout=10, samples=1, benchmark_spec='Original adventurer')
    out = production.run / 'review'
    review = production.review_original_design('silhouette', [{'view': 'front', 'path': render}], out)
    assert review['verdict'] == 'PASS'
    assert len(set(review['reviewer_session_ids'])) == 3
    assert json.loads(production.state_path.read_text())['reviewer_sessions'] == sorted(review['reviewer_session_ids'])
    for index in range(1, 4):
        request = json.loads((out / f'blind_review_{index:02d}' / 'review_request.json').read_text())
        assert request['images'] == review['evidence']
        assert 'Private work order' not in request['prompt']


@pytest.mark.parametrize('rollback_failed', [True, False])
def test_native_recovery_requires_matching_failed_mcp_receipt(tmp_path, rollback_failed):
    ref = tmp_path / 'reference.png'
    Image.new('RGB', (12, 12), color='teal').save(ref)
    model = 'openai/gpt-6.2-sol'
    production = Production(run=tmp_path / 'run', root=Path(__file__).resolve().parents[2], goal='Original adventurer',
                            manifest=build_manifest_with_primary(tmp_path, ref.name),
                            roles=validate_model_roles(model, model, profile=GPT_FIRST_PROFILE), mode='static',
                            invoke=Mock(), budget=3, timeout=10, samples=1, benchmark_spec='Original adventurer')
    for stage in ('plan', 'silhouette'):
        production.ledger.start(stage)
        production.ledger.record_execution(stage, str(ref))
        production.ledger.finish(stage, StageStatus.PASS)
    production.ledger.start('face')
    reason = ('Blender execution failed: target scene missing' if rollback_failed
              else 'face: bounded technical retries exhausted: ')
    production.ledger.finish('face', StageStatus.NOT_VERIFIED, reason=reason)
    production.attempts['face'] = 4
    production.repair_analysis = 'Reopen the verified checkpoint and sample a copied surface.'
    candidate = production.run / 'candidates' / 'face' / '03'
    producer = candidate / ('producer_1' if rollback_failed else 'producer_3')
    producer.mkdir(parents=True)
    correction = candidate / 'correction.json'
    error_class = 'ROLLBACK_FAILED' if rollback_failed else 'BLENDER_RUNTIME_ERROR'
    correction.write_text(json.dumps({'events': [{'event': 'technical_error', 'class': error_class}]}))
    receipt = producer / 'mcp.json'
    if rollback_failed:
        attempt = {'ok': False, 'needs_recovery': True, 'error': 'target scene missing'}
        rejected = attempt | {'error': 'other failure'}
    else:
        attempt = {'ok': False, 'needs_recovery': False, 'error': '', 'scene_unchanged': True, 'rolled_back': True,
                   'traceback': 'File "producer_script.py", line 157\nAssertionError',
                   'rollback_fingerprint': {'before': 'a' * 64, 'restored': 'a' * 64}}
        rejected = attempt | {'rollback_fingerprint': {'before': 'a' * 64, 'restored': 'b' * 64}}
    receipt.write_text(json.dumps(rejected))
    with pytest.raises(ValueError, match='matching Blender execution receipt'):
        production.archive_resume('face')

    verified_diagnostic = Mock()
    verified_diagnostic.checkpoint_id = 'ckpt_002'
    verified_diagnostic.to_dict.return_value = {'checkpoint_id': 'ckpt_002'}
    production.manager.best_reviewed_entry = Mock(return_value=verified_diagnostic)
    alternate = Mock()
    alternate.checkpoint_id = 'ckpt_003'
    alternate.extra = production.geometry
    alternate.to_dict.return_value = {'checkpoint_id': 'ckpt_003'}
    production.repair_checkpoint = 'ckpt_003'
    production.manager.verify = Mock(return_value=alternate)
    production.failed_stage_review = Mock(return_value={'technical_passed': True})
    receipt.write_text(json.dumps(attempt))
    production.archive_resume('face')
    assert [call.args for call in production.failed_stage_review.call_args_list] == [('face', verified_diagnostic), ('face', alternate)]
    extension = json.loads((production.run / 'resume_history' / '01' / 'stage_extension.json').read_text())
    assert extension['unverified_attempt']['sha256'] == sha256_file(receipt)
    assert extension['retained_best_checkpoint'] == 'ckpt_002'
    assert extension['diagnostic_checkpoint']['checkpoint_id'] == 'ckpt_003'
    assert production.stage_correction_budgets == {'face': 4}
    assert production.ledger.status('face') == StageStatus.NOT_VERIFIED


def test_bmesh_reference_retry_explains_custom_data_order():
    context = 'Create all required layers first.'
    prompt = build_retry_work_order('Produce the measured face patch.', 'BMesh data of type BMVert has been removed', None)
    assert context in prompt
    assert 'reacquire BMVert, BMEdge and BMFace references afterward' in prompt
    assert context not in build_retry_work_order('Produce the measured face patch.', 'Different error', None)


@pytest.mark.parametrize('target', ['SM_Hair_CroppedScalp', 'SM_BaseBody'])
def test_native_scoped_face_repair_preserves_other_meshes(tmp_path, target):
    ref = tmp_path / 'reference.png'
    Image.new('RGB', (12, 12), color='teal').save(ref)
    model = 'openai/gpt-6.2-sol'
    options = dict(run=tmp_path / 'run', root=Path(__file__).resolve().parents[2], goal='Original adventurer',
                   manifest=build_manifest_with_primary(tmp_path, ref.name),
                   roles=validate_model_roles(model, model, profile=GPT_FIRST_PROFILE),
                   mode='static', invoke=Mock(), budget=3, timeout=10, samples=1,
                   benchmark_spec='Original adventurer')
    with pytest.raises(ValueError, match='Scoped face repairs require measured analysis'):
        Production(**options, face_repair_meshes=[target])
    production = Production(**options)
    production.repair_stage = 'face'
    production.face_repair_meshes = (target,)
    production.approved = 'ckpt_001'
    production.persist = Mock()
    executor = Mock()
    meshes = ('SM_BaseBody', 'SM_Hair_CroppedScalp', 'SM_Hair_BrowRoll', 'SM_Top_Coat', 'SM_Eye_Seated_R')
    executor.measure.return_value = {'audit': {'meshes': [{'name': name} for name in meshes]}}
    production.edit = Mock(side_effect=RuntimeError('stop before asset execution'))
    with pytest.raises(RuntimeError, match='stop before asset execution'):
        production.candidate(executor, 'face', {})
    assert production.edit.call_args.kwargs['protected_meshes'] == tuple(name for name in meshes if name != target)
    assert production.edit.call_args.kwargs['preserve_mesh_names'] is True
    assert f'Edit only {target} within the requested region' in production.edit.call_args.args[2]


def test_gpt_regional_edits_honor_correction_controller_scope():
    p = Production.__new__(Production)
    p.gpt_first = True
    p.silhouette_repair_region = None
    p.silhouette_defect_batches = Mock(return_value={})
    active = {'region': 'torso', 'severity': 'MAJOR'}
    exhausted = {'region': 'head', 'severity': 'MAJOR'}
    decision = Mock(defects=[active], regions=['torso'])
    with pytest.raises(RuntimeError, match='No actionable'):
        p.repair_seeded_silhouette(None, {}, None, 'ckpt_001', decision, {'defects': [active, exhausted]}, [],
                                   latest_defects=[exhausted])
    p.silhouette_defect_batches.assert_called_once_with([active], latest_defects=[])


def test_interrupted_gpt_seed_requires_terminal_receipt_and_valid_failed_render(tmp_path):
    ref = tmp_path / 'reference.png'
    Image.new('RGB', (12, 12), color='teal').save(ref)
    model = DEFAULT_GPT_MODEL_ID
    options = dict(root=tmp_path, goal='goal', manifest=build_manifest_with_primary(tmp_path, ref.name),
                   roles=validate_model_roles(model, model, profile=GPT_FIRST_PROFILE), mode='static',
                   invoke=Mock(), budget=3, timeout=20, samples=1)
    source = Production(run=tmp_path / 'source', **options)
    source.plan_path.parent.mkdir()
    source.plan_path.write_text('{"target_proportions": {"height_m": 1.7}}')
    source.ledger.start('plan')
    source.ledger.record_execution('plan', str(source.plan_path))
    source.ledger.finish('plan', StageStatus.PASS)
    source.ledger.start('silhouette')
    blend = source.manager.new_path('silhouette', 'failed')
    blend.write_bytes(b'BLENDER' + b'x' * 4096)
    entry = source.manager.register(blend, stage='silhouette', label='failed', extra=source.geometry)
    review = source.run / 'review.json'
    review.write_text(json.dumps({'score': 69, 'verdict': 'FAIL',
        'renders': [{'view': view, 'path': str(ref), 'sha256': sha256_file(ref)}
                    for view in ('front', 'three_quarter', 'side', 'rear')]}))
    source.manager.attach_review(entry.checkpoint_id, score=69, critical_defects=0, review_path=str(review))
    source.manager.consider_promotion('silhouette', entry.checkpoint_id)
    source.persist()
    target = Production(run=tmp_path / 'target', **options)
    with pytest.raises(ValueError, match='stopped GPT run'):
        target.import_silhouette_seed(source.run, interrupted=True)
    (tmp_path / 'source.exit').write_text('130\n')
    target.import_silhouette_seed(source.run, interrupted=True)
    copied = target.manager.verify(target.seed_checkpoint)
    assert copied.sha256 == entry.sha256 and copied.kind == 'diagnostic'
    assert target.diagnostic_seed and target.approved is None
    replacement = 'codex/gpt-6.2-astra'
    roles_for_retry = validate_model_roles(replacement, model, profile=GPT_FIRST_PROFILE)
    changed = Production(run=tmp_path / 'changed', **(options | {'roles': roles_for_retry}))
    with pytest.raises(ValueError, match='Seed production identity mismatch'):
        changed.import_silhouette_seed(source.run, interrupted=True)
    changed.import_silhouette_seed(source.run, interrupted=True, allow_gpt_producer_change=True)
    receipt = json.loads((changed.run / 'silhouette_seed.json').read_text())
    assert receipt['previous_producer_model_id'] == model and receipt['producer_model_id'] == replacement
    assert receipt['producer_changed'] and changed.approved is None


def test_status_and_dependencies():
    ledger = StageLedger(['a', 'b', 'c'], {'b': ['a'], 'c': ['b']})
    with pytest.raises(StageLedgerError):
        ledger.finish('a', StageStatus.PASS)
    ledger.start('a')
    ledger.finish('a', StageStatus.NOT_VERIFIED)
    with pytest.raises(StageLedgerError):
        ledger.start('b')
    ledger.start('a')
    ledger.record_execution('a', 'verified')
    ledger.finish('a', StageStatus.PASS)
    ledger.finish('b', StageStatus.NOT_APPLICABLE, reason='static')
    ledger.start('c')
    assert not ledger.validate_consistency()


def test_budget_above_two():
    controller = CorrectionController('silhouette', max_attempts=4)
    for i in range(5):
        score = 40 + i * 3
        defects = [{'region': 'proportions', 'category': str(i), 'severity': 'MAJOR'}]
        controller.observe_review(score=score, passed=False, defects=defects, accepted=True)
        assert controller.decide(passed=False, defects=defects).action == ('CORRECT' if i < 4 else 'EXHAUSTED')


def test_checkpoint_preservation_and_interrupted_state(tmp_path):
    manager = CheckpointManager(tmp_path)
    def candidate(label, score):
        p = manager.new_path('face', label)
        p.write_bytes(b'BLENDER' + label.encode() * 2000)
        e = manager.register(p, stage='face', label=label)
        manager.attach_review(e.checkpoint_id, score=score, critical_defects=1, review_path=None)
        return e, manager.consider_promotion('face', e.checkpoint_id)
    best, _ = candidate('old', 70)
    newer, promotion = candidate('new', 60)
    assert not promotion['promoted'] and manager.best_technical_id == newer.checkpoint_id
    state = {'resume_checkpoint_id': best.checkpoint_id, 'checkpoint_hashes': {best.checkpoint_id: best.sha256}}
    restored = CheckpointManager(tmp_path)
    assert not validate_state_against_registry(state, restored)
    assert restored.best_reviewed_entry('face') == best
    Path(best.path).write_bytes(b'changed')
    assert validate_state_against_registry(state, restored)


def test_state_validation_checks_seed_and_recorded_digests(tmp_path):
    manager = CheckpointManager(tmp_path)
    seed = manager.new_path('silhouette', 'seed')
    seed.write_bytes(b'BLENDER' + b'x' * 2000)
    entry = manager.register(seed, stage='silhouette', label='seed', kind='diagnostic')
    state = {'silhouette_seed_checkpoint': entry.checkpoint_id,
             'checkpoint_hashes': {entry.checkpoint_id: entry.sha256}, 'best_reviewed': {}}
    assert not validate_state_against_registry(state, manager)
    assert validate_state_against_registry(state | {'pending_review': {}}, manager)
    assert validate_state_against_registry(state | {'checkpoint_hashes': {}}, manager)
    seed.write_bytes(b'altered checkpoint')
    assert any('checkpoint hash mismatch' in problem for problem in validate_state_against_registry(state, manager))


def test_archived_pending_candidate_preserves_source_and_rejects_changed_render(tmp_path):
    reference = tmp_path / 'reference.png'
    Image.new('RGB', (12, 12)).save(reference)
    production = Production(run=tmp_path / 'run', root=tmp_path, goal='A generic test object',
                            manifest=build_manifest_with_primary(tmp_path, reference.name), roles=roles(),
                            mode='static', invoke=Mock(), budget=1, timeout=10, samples=1)
    production.plan_path.parent.mkdir()
    production.plan_path.write_text('{}')
    checkpoint = production.manager.new_path('silhouette', 'candidate_00')
    checkpoint.write_bytes(b'BLENDER' + b'x' * 2000)
    entry = production.manager.register(checkpoint, stage='silhouette', label='candidate_00', extra=production.geometry)
    directory = production.run / 'candidates' / 'silhouette' / '00'
    (directory / 'renders').mkdir(parents=True)
    renders = []
    for view in ('front', 'three_quarter', 'side', 'rear'):
        image = Image.new('RGB', (480, 600), 'white')
        ImageDraw.Draw(image).rectangle((100, 80, 380, 520), fill='black')
        path = directory / 'renders' / f'{view}.png'
        image.save(path)
        renders.append({'path': str(path), 'sha256': sha256_file(path), 'view': view, 'mode': 'clay',
                        'resolution': [480, 600], 'framing': {'valid': True}})
    production.pending = {'stage': 'silhouette', 'index': 0, 'checkpoint': entry.checkpoint_id, 'renders': renders}
    production.persist()
    production.provenance.log_path.touch()
    (directory / 'review.json').write_text(json.dumps({
        'phase': 'silhouette', 'verdict': 'NOT_VERIFIED', 'reviewer_model_id': roles().reviewer,
        'renders': renders, 'evidence': [],
    }))
    original_state = production.state_path.read_bytes()
    reviewer = 'openai/gpt-6.2-sol'
    archive, *_ = archived_candidate(production.run, entry.checkpoint_id, reviewer)
    assert archive['pending_in_source'] and archive['old_reviewer_model_id'] == roles().reviewer
    assert production.state_path.read_bytes() == original_state
    Path(renders[0]['path']).write_bytes(b'changed')
    with pytest.raises(ValueError, match='Render hash mismatch'):
        archived_candidate(production.run, entry.checkpoint_id, reviewer)


def test_full_reference_delivery_and_reviewer_isolation(tmp_path):
    refs = tmp_path / 'sources'
    refs.mkdir()
    for name in ['face.png', 'turn.png', 'official.png']:
        Image.new('RGB', (12, 12)).save(refs / name)
    m = build_manifest_with_primary(refs, 'official.png')
    assert len(m.entries) == 3 and m.primary.path.name == 'official.png'
    payload = json.dumps({'stage_score_100': 91, 'passed': True, 'observations_by_view': {'front': ['grounded']}})
    invoke = Mock(return_value={'returncode': 0, 'session_id': 'q', 'text': payload, 'model_id': roles().producer})
    p = Production(run=tmp_path / 'run', root=tmp_path, goal='exact\n', manifest=m, roles=roles(), mode='static',
                   invoke=invoke, budget=3, timeout=10, samples=1)
    p.call('producer', 'plan', p.files, p.run / 'test_call')
    assert invoke.call_args.kwargs['files'] == p.files
    invoke.return_value['model_id'] = roles().reviewer
    result = IndependentReviewer(roles().reviewer, invoke).review(phase='silhouette',
        renders=[{'view': 'front', 'path': m.primary.path}], reference_copies=p.copies, goal_excerpt='goal',
        plan_excerpt='', out_dir=tmp_path / 'review', producer_session_ids={'q'})
    assert result['verdict'] == 'NOT_VERIFIED'
    assert invoke.call_args.kwargs['files'][1:] == p.files
    invoke.return_value.update(session_id='gpt', errors=['HTTP 402 insufficient_quota'])
    result = IndependentReviewer(roles().reviewer, invoke).review(phase='silhouette',
        renders=[{'view': 'front', 'path': m.primary.path}], reference_copies=p.copies, goal_excerpt='goal',
        plan_excerpt='', out_dir=tmp_path / 'review', producer_session_ids={'q'})
    assert result['verdict'] == 'NOT_VERIFIED' and '402' in result['reason']
    assert parse_review(payload + '\n```python\npass\n```', phase='silhouette', render_views=['front'])['verdict'] == 'NOT_VERIFIED'
    (refs / 'missing.jpg').write_text('not an image')
    with pytest.raises(ReferenceManifestError):
        build_manifest_with_primary(refs, 'official.png')
    assert parse_review('{"passed":true}', phase='silhouette', render_views=['front'])['verdict'] == 'NOT_VERIFIED'
    with pytest.raises(RuntimeError, match='prerequisites'):
        p.release(None, {})


def test_resume_pending_review_never_marks_stage_passed(tmp_path):
    ref = tmp_path / 'ref.png'
    Image.new('RGB', (12, 12)).save(ref)
    manifest = build_manifest_with_primary(tmp_path, ref.name)
    options = dict(run=tmp_path / 'run', root=tmp_path, goal='goal\n', manifest=manifest, roles=roles(), mode='animated',
                   invoke=Mock(), budget=3, timeout=10, samples=1)
    p = Production(**options)
    p.plan_path.parent.mkdir()
    p.plan_path.write_text('{}')
    p.ledger.start('plan')
    p.ledger.record_execution('plan', str(p.plan_path))
    p.ledger.finish('plan', StageStatus.PASS)
    p.ledger.start('silhouette')
    file = p.manager.new_path('silhouette', 'candidate')
    file.write_bytes(b'BLENDER' + b'x' * 2000)
    entry = p.manager.register(file, stage='silhouette', label='candidate')
    p.pending = {'stage': 'silhouette', 'index': 0, 'checkpoint': entry.checkpoint_id, 'renders': []}
    p.persist()
    resumed = Production(**options, resume=file)
    assert resumed.pending == p.pending
    assert resumed.approved is None
    assert resumed.ledger.status('rigging') == StageStatus.NOT_STARTED

    def fail_review(stage, plan, renders, directory, best, candidate):
        directory.mkdir(parents=True)
        path = directory / 'review.json'
        review = {'score': 73, 'passed': False, 'verdict': 'FAIL', 'defects': []}
        path.write_text(json.dumps(review))
        resumed.manager.attach_review(candidate.checkpoint_id, score=73, critical_defects=0, review_path=str(path))
        return review

    resumed.review_candidate = fail_review
    resumed.attempts['silhouette'] = 4
    with pytest.raises(RuntimeError, match='correction budget'):
        resumed.candidate(Mock(), 'silhouette', {})
    assert resumed.ledger.status('silhouette') == StageStatus.FAIL
    correction = resumed.run / 'candidates/silhouette/00/correction.json'
    assert json.loads(correction.read_text())['events'][-1]['action'] == 'EXHAUSTED'
    file.unlink()
    with pytest.raises(ValueError, match='checkpoint'):
        Production(**options, resume=file)


def test_gpt_stage_extension_archives_failure_and_reuses_only_verified_feedback(tmp_path):
    ref = tmp_path / 'ref.png'
    Image.new('RGB', (12, 12), color='teal').save(ref)
    model = DEFAULT_GPT_MODEL_ID
    options = dict(run=tmp_path / 'run', root=tmp_path, goal='goal',
                   manifest=build_manifest_with_primary(tmp_path, ref.name),
                   roles=validate_model_roles(model, model, profile=GPT_FIRST_PROFILE), mode='animated',
                   invoke=Mock(), budget=1, timeout=10, samples=1)
    production = Production(**options)
    production.plan_path.parent.mkdir()
    production.plan_path.write_text('{}')
    for stage in ('plan', 'silhouette'):
        production.ledger.start(stage)
        production.ledger.record_execution(stage, str(production.plan_path))
        production.ledger.finish(stage, StageStatus.PASS)
    baseline = production.manager.new_path('silhouette', 'approved')
    baseline.write_bytes(b'BLENDER' + b'a' * 2000)
    production.approved = production.manager.register(
        baseline, stage='silhouette', label='approved', extra=production.geometry).checkpoint_id
    production.ledger.start('face')
    attempt = production.run / 'candidates' / 'face' / '01'
    attempt.mkdir(parents=True)
    (attempt / 'correction.json').write_text(json.dumps({'events': [{'action': 'EXHAUSTED'}]}))
    defect = {'region': 'eyes', 'category': 'socket', 'severity': 'CRITICAL', 'observed': 'Lids cover the eyes'}
    renders = []
    for view in ('front', 'side', 'three_quarter', 'rear'):
        image = attempt / f'{view}.png'
        Image.new('RGB', (12, 12), color='gray').save(image)
        renders.append({'view': view, 'path': str(image), 'sha256': sha256_file(image)})
    evidence = [{key: render[key] for key in ('path', 'sha256')} for render in renders]
    evidence.append({'path': str(production.files[0]), 'sha256': sha256_file(production.files[0])})
    review_path = attempt / 'review.json'
    review_path.write_text(json.dumps({'phase': 'face', 'score': 60, 'verdict': 'FAIL', 'passed': False,
                                      'critical_defects': 1, 'defects': [defect], 'evidence': evidence, 'renders': renders,
                                      'reviewer_session_id': 'blind', 'reviewer_model_id': model}))
    (attempt / 'review_request.json').write_text(json.dumps({'model_id': model, 'images': evidence}))
    response_path = attempt / 'review_response.json'
    response = {'session_id': 'blind', 'text': '{}', 'returncode': 0, 'model_id': model,
                'attached_files': [item['path'] for item in evidence]}
    response_path.write_text(json.dumps(response))
    file = production.manager.new_path('face', 'diagnostic')
    file.write_bytes(b'BLENDER' + b'b' * 2000)
    diagnostic = production.manager.register(file, stage='face', label='diagnostic', extra=production.geometry)
    production.manager.attach_review(diagnostic.checkpoint_id, score=60, critical_defects=1, review_path=str(review_path))
    production.manager.consider_promotion('face', diagnostic.checkpoint_id)
    production.ledger.record_execution('face', str(review_path))
    production.ledger.finish('face', StageStatus.FAIL, score=60)
    production.review_sessions.add('blind')
    production.attempts['face'] = 2
    production.persist()
    old_state = production.state_path.read_bytes()
    with pytest.raises(ValueError, match='exhausted'):
        Production(**options, resume=baseline, extend_stage='silhouette')
    response_path.write_text(json.dumps(response | {'attached_files': []}))
    with pytest.raises(ValueError, match='receipts'):
        Production(**options, resume=baseline, extend_stage='face')
    response_path.write_text(json.dumps(response))
    resumed = Production(**options, resume=baseline, extend_stage='face')
    archived = resumed.run / 'resume_history' / '01'
    assert (archived / 'production_state.json').read_bytes() == old_state
    assert resumed.stage_correction_budgets == {'face': 2}
    assert resumed.approved == production.approved
    assert resumed.ledger.status('face') == StageStatus.FAIL
    executor = Mock()
    executor.measure.return_value = {}
    resumed.edit = Mock(side_effect=RuntimeError('stop before asset execution'))
    with pytest.raises(RuntimeError, match='stop before asset execution'):
        resumed.candidate(executor, 'face', {})
    executor.load_checkpoint.assert_called_once_with(diagnostic.checkpoint_id)
    assert 'Lids cover the eyes' in resumed.edit.call_args.args[2]
    assert (resumed.run / 'candidates' / 'face' / '02').is_dir()


def test_agy_isolated_invocation_quota_and_errors(tmp_path, monkeypatch):
    img = tmp_path / 'render.png'
    Image.new('RGB', (16, 16), (120, 40, 40)).save(img)
    seen = {}

    def fake_run(cmd, *, cwd, capture_output, text, timeout, check):
        seen['cmd'] = cmd
        seen['staged'] = sorted(p.name for p in (Path(cwd) / 'attachments').iterdir())
        payload = {
            'conversation_id': 'gem-conv-1',
            'status': 'SUCCESS',
            'response': '{"stage_score_100": 82, "passed": true}',
            'usage': {'input_tokens': 120, 'output_tokens': 45, 'thinking_tokens': 10, 'cache_read_tokens': 30},
        }
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr='')

    monkeypatch.setattr(subprocess, 'run', fake_run)
    res = invoke_isolated(
        'agy/gemini-4-neon-medium',
        'Do not call tools.\nInspect the image.',
        files=[img],
        timeout_sec=45,
        lock_path=tmp_path / 'lock',
    )
    assert res['returncode'] == 0 and res['session_id'] == 'gem-conv-1' and res['transport'] == 'agy'
    assert res['model_id'] == 'agy/gemini-4-neon-medium' and not res['errors']
    assert res['tokens'] == {'input': 120, 'output': 45, 'reasoning': 10, 'cache': {'read': 30, 'write': 0}}
    assert '--model' in seen['cmd'] and 'gemini-4-neon-medium' in seen['cmd']
    assert seen['staged'] == ['01_render.png']
    assert 'Use ONLY your `read_file` tool' in seen['cmd'][-1]

    def fake_quota(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout='{"conversation_id":"x","status":"ERROR","error":"RESOURCE_EXHAUSTED 429 quota"}', stderr='rate_limit')

    monkeypatch.setattr(subprocess, 'run', fake_quota)
    qres = invoke_isolated('agy/gemini-4-neon-medium', 'review', files=[img], timeout_sec=30, lock_path=tmp_path / 'lock')
    assert qres['quota_blocked'] and qres['quota_blocked']['quota_exceeded']
    assert detect_gemini_quota_error(['RESOURCE_EXHAUSTED'], '')['quota_exceeded']

    sleeps = []
    calls = {'n': 0}

    def fake_short_quota_then_ok(cmd, **kwargs):
        calls['n'] += 1
        if calls['n'] == 1:
            return subprocess.CompletedProcess(
                cmd,
                1,
                stdout='{"conversation_id":"x","status":"ERROR","error":"Individual quota reached. Resets in 18s."}',
                stderr='',
            )
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout='{"conversation_id":"gem-retry","status":"SUCCESS","response":"{\\"passed\\": true}","usage":{}}',
            stderr='',
        )

    monkeypatch.setattr('blender_orchestration.v3.agents.time.sleep', sleeps.append)
    monkeypatch.setattr(subprocess, 'run', fake_short_quota_then_ok)
    rres = invoke_isolated('agy/gemini-4-neon-medium', 'review', files=[img], timeout_sec=30, lock_path=tmp_path / 'lock')
    assert calls['n'] == 2 and sleeps == [22] and rres['returncode'] == 0 and rres['session_id'] == 'gem-retry'

    long_calls = {'n': 0}

    def fake_long_quota(cmd, **kwargs):
        long_calls['n'] += 1
        return subprocess.CompletedProcess(
            cmd,
            1,
            stdout='{"conversation_id":"x","status":"ERROR","error":"Individual quota reached. Resets in 2h."}',
            stderr='',
        )

    sleeps.clear()
    monkeypatch.setattr(subprocess, 'run', fake_long_quota)
    lres = invoke_isolated('agy/gemini-4-neon-medium', 'review', files=[img], timeout_sec=30, lock_path=tmp_path / 'lock')
    assert long_calls['n'] == 1 and sleeps == [] and lres['quota_blocked']

    def fake_timeout(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 5, output=b'')

    monkeypatch.setattr(subprocess, 'run', fake_timeout)
    tres = invoke_isolated('agy/gemini-4-neon-medium', 'review', files=[img], timeout_sec=5, lock_path=tmp_path / 'lock')
    assert tres['timed_out'] and tres['returncode'] == 124 and any('Timed out' in e for e in tres['errors'])

    verify_agy_models({'agy/gemini-4-neon-medium'}, list_fn=lambda: {'gemini-4-neon-medium'})
    with pytest.raises(ValueError, match='unavailable'):
        verify_agy_models({'agy/missing-model'}, list_fn=lambda: {'gemini-4-neon-medium'})
