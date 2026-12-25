"""Input Runner and Output Launcher module for the Multi-Tenant Agentic Factory Dashboard."""

import os
import re
import sys
import time
import json
import socket
import shutil
import mimetypes
import threading
import subprocess
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from fastapi import APIRouter, HTTPException, BackgroundTasks, Response, Query, Body
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel, Field, validator

logger = logging.getLogger("dashboard_io")

# 1) Constants & State
REPO_ROOT = Path(__file__).resolve().parents[2]
_INPUT_JOBS: dict[str, dict[str, Any]] = {}
_INPUT_LOCK = threading.Lock()
_RUNNING_APPS: dict[str, dict[str, Any]] = {}
_APPS_LOCK = threading.Lock()
ALLOWED_UPLOAD_EXTS = {'.md', '.txt', '.json', '.html', '.htm', '.csv', '.yaml', '.yml', '.py', '.css', '.js'}

io_router = APIRouter(tags=['dashboard-io'])


# 2) Pydantic Models
class UploadedDoc(BaseModel):
    filename: str
    content: str
    doc_type: str = 'auto'


class DashboardInputRequest(BaseModel):
    session: str
    project_id: str
    is_new_client: bool = False
    customer_name: str = ''
    target_dir: str = ''
    task_id: str = ''
    notes: str = ''
    documents: list[UploadedDoc] = Field(default_factory=list)
    run_sync: bool = False

    @validator('session')
    def validate_session(cls, v):
        v = (v or '').strip().lower()
        if not re.match(r'^session-\d{2}$', v):
            raise ValueError('Session must match format session-XX (e.g., session-09)')
        return v

    @validator('project_id')
    def validate_project_id(cls, v):
        v = (v or '').strip().lower()
        if not re.match(r'^[a-z0-9][a-z0-9_-]{1,32}$', v):
            raise ValueError('project_id must be lowercase alphanumeric with hyphens/underscores, 2-33 chars')
        return v


class DashboardOutputLaunchRequest(BaseModel):
    project_id: str
    action: str = 'launch'


# 3) Helper _sanitize_filename
def _sanitize_filename(name: str) -> str:
    base = Path(name).name
    # Keep only A-Za-z0-9._-
    cleaned = re.sub(r'[^A-Za-z0-9._-]', '_', base)
    ext = Path(cleaned).suffix.lower()
    if not cleaned or ext not in ALLOWED_UPLOAD_EXTS:
        raise HTTPException(status_code=400, detail=f'Invalid or disallowed file extension: {ext}')
    return cleaned


# 4) Helper _find_free_port
def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


# 5) Helper discover_project_outputs
def discover_project_outputs() -> list[dict[str, Any]]:
    outputs = []
    seen_projects = set()
    seen_dirs: set[Path] = set()

    # Import PROJECTS registry dynamically if available
    projects_registry = {}
    try:
        from src.projects import PROJECTS
        projects_registry = PROJECTS
    except Exception as e:
        logger.debug(f'Could not load src.projects.PROJECTS: {e}')

    # A. Scan PROJECTS registry
    for pid, pconfig in projects_registry.items():
        seen_projects.add(pid)
        target_dir = Path(getattr(pconfig, 'checkout_dir', REPO_ROOT / pid))
        if not target_dir.is_absolute():
            target_dir = REPO_ROOT / target_dir
        seen_dirs.add(target_dir.resolve())

        customer = getattr(pconfig, 'customer', getattr(pconfig, 'name', pid))
        session = getattr(pconfig, 'session', 'session-01')
        task_id = getattr(pconfig, 'task_id', 'task-01')
        workflow_id = getattr(pconfig, 'workflow_id', 'feature_pipeline')
        status = getattr(pconfig, 'status', 'active')

        _build_output_record(outputs, pid, customer, target_dir, session, task_id, workflow_id, status)

    # B. Scan evidence/*/output_*.json manifests
    evidence_dir = REPO_ROOT / 'evidence'
    if evidence_dir.exists():
        for manifest_path in evidence_dir.glob('**/output_*.json'):
            try:
                with open(manifest_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            except Exception as e:
                logger.warning(f'Failed to parse manifest {manifest_path}: {e}')
                continue

            pid = data.get('project_id') or manifest_path.parent.name
            if pid in seen_projects:
                continue
            seen_projects.add(pid)

            customer = data.get('customer_name', pid)
            session = data.get('session', manifest_path.parent.name if 'session' in manifest_path.parent.name else 'session-01')
            target_dir_str = data.get('target_dir') or data.get('checkout_dir') or str(REPO_ROOT / pid)
            target_dir = Path(target_dir_str)
            if not target_dir.is_absolute():
                target_dir = REPO_ROOT / target_dir

            task_id = data.get('task_id', 'task-01')
            workflow_id = data.get('workflow_id', 'feature_pipeline')
            status = data.get('status', 'completed')

            _build_output_record(outputs, pid, customer, target_dir, session, task_id, workflow_id, status)

    # C. Scan client-* folders or root directories matching projects
    for path in REPO_ROOT.iterdir():
        try:
            is_candidate = path.is_dir() and (
                path.name.startswith('client-')
                or _safe_exists(path / 'app.py')
                or _safe_exists(path / 'index.html')
            )
        except OSError:
            continue
        if is_candidate:
            pid = path.name
            if pid in seen_projects or path.resolve() in seen_dirs or pid.startswith('.') or pid in {'src', 'tests', 'evidence', 'task sheets', '__pycache__'}:
                continue
            seen_projects.add(pid)
            seen_dirs.add(path.resolve())

            _build_output_record(outputs, pid, pid, path, 'session-01', 'task-01', 'feature_pipeline', 'active')

    return outputs


def _safe_exists(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:
        return False


def _build_output_record(outputs_list, pid, customer, target_dir, session, task_id, workflow_id, status):
    target_dir = Path(target_dir)
    has_app_py = _safe_exists(target_dir / 'app.py')
    has_app_main_py = _safe_exists(target_dir / 'app' / 'main.py')
    has_index_html = _safe_exists(target_dir / 'index.html')

    if has_app_py or has_app_main_py:
        output_type = 'web_app'
        entry_file = 'app.py' if has_app_py else 'app/main.py'
        uvicorn_target = 'app:app' if has_app_py else 'app.main:app'
        preview_url = None
        launch_command = f'python -m uvicorn {uvicorn_target} --host 127.0.0.1 --port <auto>'
    elif has_index_html:
        output_type = 'static_website'
        entry_file = 'index.html'
        preview_url = f'/api/dashboard/preview/{pid}/index.html'
        launch_command = 'Direkte HTML-Vorschau'
    else:
        output_type = 'library_cli'
        entry_file = 'main.py' if _safe_exists(target_dir / 'main.py') else 'README.md'
        preview_url = None
        launch_command = 'CLI / Library'

    try:
        has_tests = any(target_dir.glob('test_*.py')) or any(target_dir.glob('tests/test_*.py'))
    except OSError:
        has_tests = False

    files = []
    if _safe_exists(target_dir):
        try:
            for p in target_dir.rglob('*'):
                if p.is_file() and not any(part.startswith('.') or part == '__pycache__' for part in p.parts):
                    try:
                        files.append(str(p.relative_to(target_dir)))
                    except Exception:
                        pass
                    if len(files) >= 25:
                        break
        except OSError:
            pass

    # Check running state
    running = False
    running_url = None
    running_port = None
    with _APPS_LOCK:
        if pid in _RUNNING_APPS:
            app_info = _RUNNING_APPS[pid]
            running = app_info.get('running', False)
            running_url = app_info.get('url')
            running_port = app_info.get('port')

    pytest_summary = 'Not run'
    briefing_path = str(target_dir / f'issue_{task_id}.md')
    summary = f'Project {pid} output of type {output_type}.'

    outputs_list.append({
        'project_id': pid,
        'customer': customer,
        'target_dir': str(target_dir),
        'session': session,
        'task_id': task_id,
        'workflow_id': workflow_id,
        'status': status,
        'output_type': output_type,
        'entry_file': entry_file,
        'preview_url': preview_url,
        'launch_command': launch_command,
        'has_tests': has_tests,
        'files': files,
        'running': running,
        'running_url': running_url,
        'running_port': running_port,
        'pytest_summary': pytest_summary,
        'briefing_path': briefing_path,
        'summary': summary
    })


# 6) Helper _execute_input_pipeline
def _execute_input_pipeline(task_id: str, project_id: str, session: str, target_dir_rel: str, saved_files: list[str], notes: str) -> dict[str, Any]:
    start_time = time.time()
    job_key = f'{session}-{project_id}-{task_id}'

    with _INPUT_LOCK:
        if job_key in _INPUT_JOBS:
            _INPUT_JOBS[job_key]['status'] = 'running'

    try:
        from src.agents.backend_agent import my_backend_agent
        from src.projects import PROJECTS
        from src.workflows.feature_pipeline import EngineeringTask, run_feature_pipeline

        target_path = REPO_ROOT / target_dir_rel
        target_path.mkdir(parents=True, exist_ok=True)

        # Build prioritized input_files: start with project default_input_files (creating starter stubs if missing)
        input_files: list[str] = []
        proj_cfg = PROJECTS.get(project_id)
        if proj_cfg:
            for def_in in proj_cfg.default_input_files:
                stub_path = target_path / def_in
                if not stub_path.exists():
                    stub_path.parent.mkdir(parents=True, exist_ok=True)
                    if def_in.endswith('.py'):
                        stub_path.write_text('"""Starter module created by Factory Dashboard Input Runner."""\n', encoding='utf-8')
                    else:
                        stub_path.write_text('', encoding='utf-8')
                if def_in not in input_files:
                    input_files.append(def_in)

        # Include contract / briefing / data dictionary docs if present in target repo
        for spec_rel in ('docs/API_CONTRACT.md', 'data/DATA_DICTIONARY.md', 'docs/HarborFlow_Kundenbriefing_de.md'):
            if (target_path / spec_rel).exists() and spec_rel not in input_files:
                input_files.append(spec_rel)

        # Add existing code/html files from target_path
        for f in sorted(target_path.rglob('*')):
            if f.is_file() and not any(part.startswith('.') or part == '__pycache__' for part in f.parts):
                rel = f.relative_to(target_path).as_posix()
                if rel.endswith(('.py', '.html', '.css', '.js')) and not f.name.startswith('test_') and rel not in input_files:
                    input_files.append(rel)

        if not input_files:
            input_files = ['index.html']

        # Collect only ACTUALLY EXISTING test targets so QA never crashes with "Test target not found"
        existing_test_targets: list[str] = []
        if proj_cfg:
            for def_test in proj_cfg.default_test_targets:
                if (target_path / def_test).exists() and def_test not in existing_test_targets:
                    existing_test_targets.append(def_test)
        for f in sorted(target_path.rglob('test_*.py')):
            if f.is_file() and not any(part.startswith('.') or part == '__pycache__' for part in f.parts):
                rel = f.relative_to(target_path).as_posix()
                if rel not in existing_test_targets:
                    existing_test_targets.append(rel)

        issue_filename = f'issue_{task_id}.md'
        description_text = (
            f'Implement the customer requirements for project {project_id} ({session}) based on {issue_filename} '
            f'and the uploaded documents ({", ".join(saved_files)}). '
            f'Additional notes: {notes}'
        )

        task = EngineeringTask(
            task_id=task_id or 'task-01',
            description=description_text,
            project_id=project_id,
            target_dir=target_dir_rel,
            input_files=input_files[:10],
            test_targets=existing_test_targets,
            issue_file=issue_filename if (target_path / issue_filename).exists() else None,
        )

        logger.info(
            f'Starting feature pipeline for job {job_key} in {target_path} '
            f'(inputs={task.input_files}, tests={existing_test_targets}, run_pytest={bool(existing_test_targets)})'
        )
        result = run_feature_pipeline(
            task,
            interactive=False,
            full_company_mode=True,
            run_pytest_in_qa=bool(existing_test_targets),
            backend_agent_fn=my_backend_agent,
            max_impl_retries=2,
            session_folder=session,
            generate_docs=True
        )

        duration = time.time() - start_time
        output_data = {
            'status': 'completed',
            'project_id': project_id,
            'session': session,
            'task_id': task_id,
            'target_dir': str(target_path),
            'saved_files': saved_files,
            'notes': notes,
            'result': str(result),
            'duration': duration
        }

        # Write output manifest evidence/<session>/output_<task_id>.json
        evidence_session_dir = REPO_ROOT / 'evidence' / session
        evidence_session_dir.mkdir(parents=True, exist_ok=True)
        manifest_file = evidence_session_dir / f'output_{task_id or "task-01"}.json'
        with open(manifest_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, default=str)

        with _INPUT_LOCK:
            if job_key in _INPUT_JOBS:
                _INPUT_JOBS[job_key].update({
                    'status': 'completed',
                    'output': output_data,
                    'duration': duration
                })

        return output_data

    except Exception as e:
        logger.exception(f'Error in pipeline execution for job {job_key}: {e}')
        duration = time.time() - start_time
        err_data = {
            'status': 'failed',
            'error': str(e),
            'duration': duration
        }
        with _INPUT_LOCK:
            if job_key in _INPUT_JOBS:
                _INPUT_JOBS[job_key].update({
                    'status': 'failed',
                    'error': str(e),
                    'duration': duration
                })
        return err_data


# 7) FastAPI Routes on io_router
@io_router.post('/api/dashboard/input')
def api_dashboard_input(req: DashboardInputRequest, background_tasks: BackgroundTasks):
    if not req.documents and not req.notes.strip():
        raise HTTPException(status_code=400, detail='Either documents or notes must be provided.')

    task_id = req.task_id or f'task-{int(time.time())}'
    job_key = f'{req.session}-{req.project_id}-{task_id}'

    # Save uploaded documents into REPO_ROOT / 'task sheets' / req.session / sanitized_name
    task_sheets_dir = REPO_ROOT / 'task sheets' / req.session
    task_sheets_dir.mkdir(parents=True, exist_ok=True)

    saved_files = []
    for doc in req.documents:
        safe_name = _sanitize_filename(doc.filename)
        file_path = task_sheets_dir / safe_name
        try:
            file_path.write_text(doc.content, encoding='utf-8')
            saved_files.append(str(file_path.relative_to(REPO_ROOT)))
        except Exception as e:
            logger.error(f'Failed to save document {doc.filename}: {e}')
            raise HTTPException(status_code=500, detail=f'Failed to save document {doc.filename}: {e}')

    # Resolve target directory
    target_dir = None
    try:
        from src.projects import PROJECTS
        if req.project_id in PROJECTS:
            pconf = PROJECTS[req.project_id]
            target_dir = Path(getattr(pconf, 'checkout_dir', REPO_ROOT / req.project_id))
    except Exception:
        pass

    if not target_dir:
        if req.target_dir:
            sanitized_td = Path(req.target_dir).name
            target_dir = REPO_ROOT / sanitized_td
        else:
            target_dir = REPO_ROOT / f'{req.project_id}-app'

    target_dir.mkdir(parents=True, exist_ok=True)

    # Register ProjectConfig in PROJECTS in-memory if new/not present
    try:
        from src.projects import PROJECTS, ProjectConfig
        if req.project_id not in PROJECTS:
            PROJECTS[req.project_id] = ProjectConfig(
                project_id=req.project_id,
                customer=req.customer_name or req.project_id,
                checkout_dir=target_dir.relative_to(REPO_ROOT).as_posix() if target_dir.is_relative_to(REPO_ROOT) else str(target_dir),
                repository='local',
                default_input_files=('index.html',),
                default_test_targets=(),
            )
    except Exception as e:
        logger.debug(f'Could not register project in PROJECTS registry: {e}')

    # Write issue_<task_id>.md in target_dir including uploaded document contents
    issue_file = target_dir / f'issue_{task_id}.md'
    doc_sections = []
    for doc in req.documents:
        snippet = (doc.content or '').strip()
        if len(snippet) > 6000:
            snippet = snippet[:6000] + '\n\n...[gekuerzt]...'
        doc_sections.append(f'### Dokument: {doc.filename}\n\n{snippet}')
    docs_blob = '\n\n---\n\n'.join(doc_sections)
    issue_content = (
        f"# Task Briefing: {task_id}\n\n"
        f"**Project:** {req.project_id}\n**Session:** {req.session}\n**Customer:** {req.customer_name}\n\n"
        f"## Notes\n{req.notes}\n\n"
        f"## Saved Files\n" + "\n".join(f'- {f}' for f in saved_files) +
        (f"\n\n## Hochgeladene Aufgaben- & Kundendokumente\n\n{docs_blob}\n" if docs_blob else "\n")
    )
    try:
        issue_file.write_text(issue_content, encoding='utf-8')
    except Exception as e:
        logger.warning(f'Failed to write issue briefing file: {e}')

    job_data = {
        'job_id': job_key,
        'session': req.session,
        'project_id': req.project_id,
        'task_id': task_id,
        'status': 'queued',
        'target_dir': str(target_dir.relative_to(REPO_ROOT) if target_dir.is_relative_to(REPO_ROOT) else target_dir),
        'saved_files': saved_files,
        'created_at': time.time()
    }

    with _INPUT_LOCK:
        _INPUT_JOBS[job_key] = job_data

    target_dir_rel = str(target_dir.relative_to(REPO_ROOT) if target_dir.is_relative_to(REPO_ROOT) else target_dir)

    if req.run_sync:
        _execute_input_pipeline(task_id, req.project_id, req.session, target_dir_rel, saved_files, req.notes)
    else:
        background_tasks.add_task(_execute_input_pipeline, task_id, req.project_id, req.session, target_dir_rel, saved_files, req.notes)

    return job_data


@io_router.get('/api/dashboard/input/{job_id}')
def api_dashboard_get_job(job_id: str):
    with _INPUT_LOCK:
        if job_id not in _INPUT_JOBS:
            raise HTTPException(status_code=404, detail=f'Job {job_id} not found')
        return _INPUT_JOBS[job_id]


@io_router.get('/api/dashboard/outputs')
def api_dashboard_outputs():
    return {'outputs': discover_project_outputs()}


@io_router.get('/api/dashboard/preview/{project_id}/{file_path:path}')
def api_dashboard_preview(project_id: str, file_path: str):
    # Resolve project target_dir safely
    target_dir = REPO_ROOT / project_id
    try:
        from src.projects import PROJECTS
        if project_id in PROJECTS:
            pconf = PROJECTS[project_id]
            target_dir = Path(getattr(pconf, 'checkout_dir', REPO_ROOT / project_id))
    except Exception:
        pass

    if not target_dir.exists():
        # Fallback scan
        for p in REPO_ROOT.iterdir():
            if p.is_dir() and p.name == project_id:
                target_dir = p
                break

    base_dir = target_dir.resolve()
    resolved_file = (base_dir / file_path).resolve()

    # Enforce resolved.is_relative_to(base_dir) against path traversal
    try:
        if not resolved_file.is_relative_to(base_dir):
            raise HTTPException(status_code=403, detail='Access denied: path traversal attempt detected')
    except ValueError:
        raise HTTPException(status_code=403, detail='Access denied: path traversal attempt detected')

    if not resolved_file.exists() or not resolved_file.is_file():
        raise HTTPException(status_code=404, detail=f'File {file_path} not found in project {project_id}')

    media_type, _ = mimetypes.guess_type(str(resolved_file))
    media_type = media_type or 'application/octet-stream'

    return FileResponse(path=str(resolved_file), media_type=media_type)


@io_router.post('/api/dashboard/output/launch')
def api_dashboard_output_launch(req: DashboardOutputLaunchRequest):
    pid = req.project_id
    action = req.action

    # Find target dir for project
    target_dir = REPO_ROOT / pid
    try:
        from src.projects import PROJECTS
        if pid in PROJECTS:
            pconf = PROJECTS[pid]
            target_dir = Path(getattr(pconf, 'checkout_dir', REPO_ROOT / pid))
    except Exception:
        pass

    if not target_dir.exists():
        raise HTTPException(status_code=404, detail=f'Project {pid} directory not found')

    has_app_py = (target_dir / 'app.py').exists()
    has_app_main_py = (target_dir / 'app' / 'main.py').exists()
    has_index_html = (target_dir / 'index.html').exists()

    if action == 'launch':
        if has_index_html and not (has_app_py or has_app_main_py):
            return {
                'status': 'ready',
                'project_id': pid,
                'output_type': 'static_website',
                'preview_url': f'/api/dashboard/preview/{pid}/index.html',
                'message': 'Static website ready for direct HTML preview.'
            }
        elif has_app_py or has_app_main_py:
            with _APPS_LOCK:
                if pid in _RUNNING_APPS and _RUNNING_APPS[pid].get('running'):
                    app_info = _RUNNING_APPS[pid]
                    return {
                        'status': 'running',
                        'project_id': pid,
                        'url': app_info['url'],
                        'port': app_info['port'],
                        'pid': app_info['pid'],
                        'command': app_info['command']
                    }

            port = _find_free_port()
            uvicorn_target = 'app:app' if has_app_py else 'app.main:app'
            cmd = [sys.executable, '-m', 'uvicorn', uvicorn_target, '--host', '127.0.0.1', '--port', str(port)]
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(target_dir),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE
                )

                # Poll TCP up to 3s
                url = f'http://127.0.0.1:{port}'
                start_poll = time.time()
                up = False
                while time.time() - start_poll < 3.0:
                    if proc.poll() is not None:
                        stdout, stderr = proc.communicate()
                        raise RuntimeError(f'Uvicorn process exited early: {stderr.decode(errors="ignore")} {stdout.decode(errors="ignore")}')
                    try:
                        with socket.create_connection(('127.0.0.1', port), timeout=0.5):
                            up = True
                            break
                    except (socket.timeout, ConnectionRefusedError):
                        time.sleep(0.2)

                app_info = {
                    'running': True,
                    'project_id': pid,
                    'url': url,
                    'port': port,
                    'pid': proc.pid,
                    'command': ' '.join(cmd),
                    'process': proc
                }

                with _APPS_LOCK:
                    _RUNNING_APPS[pid] = app_info

                return {
                    'status': 'running',
                    'project_id': pid,
                    'url': url,
                    'port': port,
                    'pid': proc.pid,
                    'command': app_info['command']
                }

            except Exception as e:
                logger.exception(f'Failed to launch web app for project {pid}: {e}')
                raise HTTPException(status_code=500, detail=f'Failed to launch web app: {e}')
        else:
            raise HTTPException(status_code=400, detail=f'No launchable app.py or index.html found in project {pid}')

    elif action == 'stop':
        with _APPS_LOCK:
            if pid not in _RUNNING_APPS or not _RUNNING_APPS[pid].get('running'):
                return {'status': 'stopped', 'project_id': pid, 'message': 'App is not running.'}

            app_info = _RUNNING_APPS[pid]
            proc = app_info.get('process')
            try:
                if proc:
                    proc.terminate()
                    proc.wait(timeout=3)
            except Exception:
                try:
                    if proc:
                        proc.kill()
                except Exception:
                    pass

            _RUNNING_APPS[pid]['running'] = False
            _RUNNING_APPS.pop(pid, None)

        return {'status': 'stopped', 'project_id': pid, 'message': 'Application terminated successfully.'}

    elif action == 'test':
        has_tests = any(target_dir.glob('test_*.py')) or any(target_dir.glob('tests/test_*.py'))
        if not has_tests:
            return {
                'status': 'no_tests',
                'project_id': pid,
                'exit_code': 0,
                'output': 'No test_*.py files found in project target directory.'
            }

        cmd = [sys.executable, '-m', 'pytest', '-q']
        try:
            res = subprocess.run(
                cmd,
                cwd=str(target_dir),
                capture_output=True,
                text=True,
                timeout=30
            )
            return {
                'status': 'success' if res.returncode == 0 else 'failed',
                'project_id': pid,
                'exit_code': res.returncode,
                'output': res.stdout + '\n' + res.stderr
            }
        except subprocess.TimeoutExpired:
            return {
                'status': 'timeout',
                'project_id': pid,
                'exit_code': -1,
                'output': 'Pytest execution timed out after 30 seconds.'
            }
        except Exception as e:
            logger.exception(f'Error running pytest for project {pid}: {e}')
            raise HTTPException(status_code=500, detail=f'Error executing pytest: {e}')

    else:
        raise HTTPException(status_code=400, detail=f'Invalid action: {action}. Supported: launch, stop, test.')


# 8) Real Human Gate Endpoints (Manual Approval / Rejection directly from Dashboard)
class DashboardHumanGateRequest(BaseModel):
    session: str
    workflow_id: str
    reviewer_name: str
    decision: str
    note: str = ''
    review_seconds: float = 0.0
    reviewed_warnings: list[str] = Field(default_factory=list)
    product_commit: Optional[str] = None
    test_status: Optional[str] = None


def _resolve_trace_path(session: str, workflow_id: str) -> Path:
    sess = (session or '').strip().lower()
    wf = (workflow_id or '').strip()
    if not re.fullmatch(r'session-\d{2}', sess):
        raise HTTPException(status_code=422, detail='Ungueltiges Session-Format (erwartet session-XX).')
    if not re.fullmatch(r'[A-Za-z0-9_-]{6,64}', wf):
        raise HTTPException(status_code=422, detail='Ungueltige workflow_id.')
    trace_path = (REPO_ROOT / 'evidence' / sess / f'{wf}.jsonl').resolve()
    allowed_root = (REPO_ROOT / 'evidence').resolve()
    if not trace_path.is_relative_to(allowed_root) or not trace_path.exists():
        raise HTTPException(status_code=404, detail=f'Trace nicht gefunden: evidence/{sess}/{wf}.jsonl')
    return trace_path


@io_router.get('/api/dashboard/human-gate/{session}/{workflow_id}')
def api_get_human_gate_info(session: str, workflow_id: str):
    trace_path = _resolve_trace_path(session, workflow_id)
    from src.workflows.feature_pipeline import collect_pipeline_warnings

    lines = [json.loads(l) for l in trace_path.read_text(encoding='utf-8').splitlines() if l.strip()]
    summary = next((l for l in reversed(lines) if l.get('record_type') == 'workflow_summary'), None) or {}
    existing_approval = next((l for l in reversed(lines) if l.get('record_type') == 'human_approval_event'), None)
    result_state = summary.get('result_state') or {}
    warnings = collect_pipeline_warnings(result_state) if result_state else []
    impl = result_state.get('implementation') or {}
    qa_sec = result_state.get('qa_security') or {}
    pytest_exec = qa_sec.get('pytest_execution') or {}

    return {
        'session': session,
        'workflow_id': workflow_id,
        'task_id': summary.get('task_id') or 'unknown',
        'project_id': summary.get('project_id') or 'unknown',
        'status': summary.get('status') or 'unknown',
        'calls': summary.get('calls', 0),
        'estimated_cost_credits': summary.get('estimated_cost_credits', 0.0),
        'modified_files': impl.get('modified_files') or [],
        'pytest_summary': pytest_exec.get('summary') or '',
        'tests_passed': pytest_exec.get('tests_passed'),
        'warnings': warnings,
        'existing_approval': existing_approval,
    }


@io_router.post('/api/dashboard/human-gate')
def api_post_human_gate_decision(req: DashboardHumanGateRequest):
    if req.decision not in ('approved', 'changes_requested'):
        raise HTTPException(status_code=422, detail='Entscheidung muss "approved" oder "changes_requested" sein.')
    reviewer = (req.reviewer_name or '').strip()
    if not reviewer:
        raise HTTPException(status_code=422, detail='Reviewer-Name darf nicht leer sein.')

    trace_path = _resolve_trace_path(req.session, req.workflow_id)
    from src.workflows.feature_pipeline import record_human_decision

    try:
        event = record_human_decision(
            str(trace_path),
            reviewer_name=reviewer,
            decision=req.decision,  # type: ignore[arg-type]
            note=(req.note or '').strip() or f'Manuelle Human-Gate-Entscheidung ({req.decision}) im Dashboard durch {reviewer}.',
            review_seconds=max(0.1, round(float(req.review_seconds or 0.1), 2)),
            review_time_source='measured',
            reviewed_warnings=[w.strip() for w in (req.reviewed_warnings or []) if w.strip()],
            product_commit=(req.product_commit or '').strip() or None,
            test_status=(req.test_status or '').strip() or None,
        )
    except ValueError as ve:
        raise HTTPException(status_code=422, detail=str(ve))
    except Exception as exc:
        logger.exception(f'Human gate recording failed: {exc}')
        raise HTTPException(status_code=500, detail=str(exc))

    try:
        from src.observability.dashboard import generate_static_dashboard
        generate_static_dashboard()
    except Exception:
        pass

    return {
        'status': 'recorded',
        'workflow_id': req.workflow_id,
        'session': req.session,
        'decision': req.decision,
        'reviewed_by': reviewer,
        'event': event,
    }
