"""Multi-Tenant Agentic Factory Dashboard Backend.

Supports client-01 (Nordwerk Industrie-Service) and client-02 (HansePack).
Provides workflow run parsing, cost analytics, requirement mapping,
dynamic HTML rendering, and a grounded chatbot API.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from src.agents.common import extract_message_text
from src.llm.factory import get_chat_model
from src.projects import PROJECTS

REPO_ROOT = Path(__file__).resolve().parents[2]
router = APIRouter(tags=['dashboard'])

# --- Workflow Run Parsing ---

def _load_workflow_runs(max_runs: int = 50) -> list[dict[str, Any]]:
    """Scan REPO_ROOT / 'evidence' for session JSONL files.
    
    Parses records with record_type == 'workflow_summary' or agent == 'feature_pipeline_workflow'.
    Determines project_id based on session name logic.
    Sorts runs so approved CR-02 runs appear first.
    """
    evidence_dir = REPO_ROOT / 'evidence'
    if not evidence_dir.exists():
        return []
    
    sessions = ('session-08', 'session-07', 'session-06', 'session-05', 'session-04', 'session-03')
    runs: list[dict[str, Any]] = []
    
    for session_name in sessions:
        session_path = evidence_dir / session_name
        if not session_path.exists():
            continue
        
        # Sort by mtime descending
        jsonl_files = sorted(
            (f for f in session_path.glob('*.jsonl') if f.is_file()),
            key=lambda p: p.stat().st_mtime, reverse=True
        )
        
        for jsonl_file in jsonl_files:
            try:
                with open(jsonl_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        if not line.strip():
                            continue
                        record = json.loads(line)
                        
                        # Filter for workflow summaries or feature pipeline workflows
                        if record.get('record_type') != 'workflow_summary' and record.get('agent') != 'feature_pipeline_workflow':
                            continue
                        
                        run_data = {
                            'session_name': session_name,
                            **record
                        }
                        
                        # Determine project_id based on session name logic
                        if session_name in ('session-03', 'session-04', 'session-05'):
                            run_data['project_id'] = 'client-01'
                        else:
                            run_data['project_id'] = 'client-02'
                        
                        runs.append(run_data)
            except (json.JSONDecodeError, IOError):
                continue
    
    # Sort: approved CR-02 runs first
    def sort_key(r: dict[str, Any]) -> tuple[int, float]:
        project_id = r.get('project_id', '')
        is_cr02_approved = 'CR-02' in str(r.get('workflow_summary', {})) and r.get('approved', False)
        ts = r.get('timestamp', '')
        # Convert timestamp string to float for sorting; default to 0.0 if missing or invalid
        try:
            sort_ts = float(ts) if ts else 0.0
        except (ValueError, TypeError):
            sort_ts = 0.0
        return (0 if (project_id == 'client-02' and is_cr02_approved) else 1, -sort_ts)
    
    runs.sort(key=sort_key)
    return runs[:max_runs]

# --- Cost Analytics ---

def _load_cost_analytics() -> dict[str, Any]:
    """Read REPO_ROOT / 'costs' / 'usage.csv' and compute analytics.
    
    Splits costs between client-01 (dt < '2026-11-15') and client-02 (dt >= '2026-11-15').
    Aggregates by session, category, project, and includes optimization curve.
    """
    costs_file = REPO_ROOT / 'costs' / 'usage.csv'
    if not costs_file.exists():
        return {
            'grand_total_t6_t8': 0.0,
            'planned_budget_t6_t8': 779.42,
            'by_session': {},
            'by_category': {},
            'by_project': {'client-01': {'total': 0.0}, 'client-02': {'total': 0.0}},
            'optimization_curve': ['270d14f4', 'd54935e8', 'ce3a9849', '7734602e'],
            'recent_entries': []
        }
    
    by_project = {'client-01': {'total': 0.0}, 'client-02': {'total': 0.0}}
    by_session: dict[str, float] = {}
    by_category: dict[str, float] = {}
    grand_total_t6_t8 = 0.0
    recent_entries: list[dict[str, Any]] = []
    
    threshold_date = '2026-11-15'
    
    with open(costs_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            date_str = row.get('date', '')
            credits_str = row.get('credits', '0')
            try:
                credits = float(credits_str)
            except ValueError:
                continue
            
            if not date_str:
                continue
            
            # Split by date threshold
            if date_str < threshold_date:
                client_id = 'client-01'
            else:
                client_id = 'client-02'
            
            by_project[client_id]['total'] += credits
            grand_total_t6_t8 += credits
            
            # Aggregate by session (Termin 6, Termin 7, Termin 8)
            session_key = row.get('session', '')
            if session_key:
                by_session[session_key] = by_session.get(session_key, 0.0) + credits
            
            # Aggregate by category
            cat_key = row.get('category', 'unknown')
            by_category[cat_key] = by_category.get(cat_key, 0.0) + credits
            
            # Recent entries (last 16 reversed)
            recent_entries.insert(0, {
                'date': date_str,
                'credits': credits,
                'actor': row.get('actor_name_or_agent', ''),
                'task_id': row.get('task_id', '')
            })
    
    # Limit recent entries to last 16
    recent_entries = recent_entries[:16]
    
    return {
        'grand_total_t6_t8': round(grand_total_t6_t8, 2),
        'planned_budget_t6_t8': 779.42,
        'by_session': by_session,
        'by_category': by_category,
        'by_project': by_project,
        'optimization_curve': ['270d14f4', 'd54935e8', 'ce3a9849', '7734602e'],
        'recent_entries': recent_entries
    }

# --- Requirement Mappings ---

def _build_requirement_mappings() -> list[dict[str, Any]]:
    """Return 5 verified HansePack (client-02) requirement dicts.
    
    Includes: CR-02, HP-AC02-06, HP-AC07-08, R-02, Governance.
    """
    return [
        {
            'id': 'CR-02',
            'title': 'Core Requirements for HansePack Quotation System',
            'status': 'verified',
            'client': 'client-02'
        },
        {
            'id': 'HP-AC02-06',
            'title': 'HansePack AC02-06: Advanced Calculation Logic',
            'status': 'verified',
            'client': 'client-02'
        },
        {
            'id': 'HP-AC07-08',
            'title': 'HansePack AC07-08: Reporting and Analytics',
            'status': 'verified',
            'client': 'client-02'
        },
        {
            'id': 'R-02',
            'title': 'General Requirement R-02 for HansePack',
            'status': 'verified',
            'client': 'client-02'
        },
        {
            'id': 'Governance',
            'title': 'Governance Requirements for HansePack',
            'status': 'verified',
            'client': 'client-02'
        }
    ]

def _build_nordwerk_mappings() -> list[dict[str, Any]]:
    """Return 2+ verified Nordwerk (client-01) requirement dicts.
    
    Includes: Website & QA/Governance.
    """
    return [
        {
            'id': 'NW-WEBSITE',
            'title': 'Nordwerk Website Requirements',
            'status': 'verified',
            'client': 'client-01'
        },
        {
            'id': 'NW-QA-GOV',
            'title': 'Nordwerk QA and Governance Requirements',
            'status': 'verified',
            'client': 'client-01'
        }
    ]

# --- Dashboard Payload Collection ---

def collect_dashboard_payload() -> dict[str, Any]:
    """Collect all dashboard data into a single payload dictionary.
    
    Includes project metadata, projects list, requirement mappings,
    runs, costs, experiment flags, and briefing markdown content.
    """
    # Default values
    release_tag = 'HP-V2-v1.0'
    release_commit = '9b0ea3e'
    
    # Load data
    runs = _load_workflow_runs()
    costs = _load_cost_analytics()
    req_mappings = _build_requirement_mappings()
    nordwerk_reqs = _build_nordwerk_mappings()
    
    # Briefing markdown (fallback if file missing)
    briefing_path = REPO_ROOT / 'docs' / 'runs' / 'session-08' / 'CR-02-7734602e.md'
    briefing_markdown = ''
    if briefing_path.exists():
        try:
            briefing_markdown = briefing_path.read_text(encoding='utf-8')
        except Exception:
            pass
    
    # Tests summary (placeholder)
    tests_summary = {
        'total': len(runs),
        'passed': sum(1 for r in runs if r.get('status') == 'success'),
        'failed': sum(1 for r in runs if r.get('status') == 'failure')
    }
    
    # Active roles (placeholder)
    active_roles = ['reviewer', 'orchestrator', 'executor']
    
    return {
        'project': {
            'team': 'Agentic Factory',
            'customer': 'PepeGroup',
            'release_tag': release_tag,
            'release_commit': release_commit,
            'rule_version': 'HP-V2',
            'tests_summary': tests_summary,
            'active_roles': active_roles
        },
        'projects': {
            pid: {
                'project_id': cfg.project_id,
                'customer': cfg.customer,
                'checkout_dir': cfg.checkout_dir,
                'repository': cfg.repository,
                'default_test_targets': list(cfg.default_test_targets)
            }
            for pid, cfg in PROJECTS.items()
        },
        'requirements_mapping': req_mappings,
        'requirements_by_project': {
            'client-01': nordwerk_reqs,
            'client-02': req_mappings
        },
        'runs': runs,
        'costs': costs,
        'r02_experiment': {
            'baseline_check': True,
            'fnew_manifest': True
        },
        'briefing_markdown': briefing_markdown
    }

# --- HTML Rendering ---

def render_dashboard_html(payload: dict[str, Any] | None = None) -> str:
    """Render dashboard HTML.
    
    Loads existing template if available; otherwise uses fallback.
    Injects payload JSON into '__EMBEDDED_DASHBOARD_JSON__'.
    """
    template_path = Path(__file__).resolve().parent / 'dashboard_template.html'
    
    # Fallback HTML
    fallback_html = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>PepeGroup Dashboard</title>
    <style>
        body { font-family: sans-serif; margin: 2rem; }
        h1 { color: #333; }
        pre { background: #f4f4f4; padding: 1rem; overflow: auto; }
        @keyframes fadeSlideUp {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }
        .fade-in { animation: fadeSlideUp 0.5s ease-out; }
    </style>
</head>
<body class="fade-in">
    <h1>PepeGroup Dashboard</h1>
    <h2>Agentic Workflow Drill-Down</h2>
    <pre id="dashboard-json">__EMBEDDED_DASHBOARD_JSON__</pre>
</body>
</html>'''
    
    if template_path.exists():
        try:
            content = template_path.read_text(encoding='utf-8')
            if '__EMBEDDED_DASHBOARD_JSON__' not in content:
                # If template exists but doesn't have the placeholder, use fallback
                content = fallback_html
        except Exception:
            content = fallback_html
    else:
        content = fallback_html
    
    payload_json = json.dumps(payload or {}, ensure_ascii=False).replace('</', '<\\/')
    return content.replace('__EMBEDDED_DASHBOARD_JSON__', payload_json)

def generate_static_dashboard(output_path: Path | None = None) -> Path:
    """Generate static dashboard HTML.
    
    Writes to output_path if provided, otherwise REPO_ROOT / 'docs' / 'dashboard' / 'customer-agentic-dashboard.html'.
    """
    payload = collect_dashboard_payload()
    html_content = render_dashboard_html(payload)
    
    target_path = output_path or (REPO_ROOT / 'docs' / 'dashboard' / 'customer-agentic-dashboard.html')
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(html_content, encoding='utf-8')
    return target_path

# --- Grounded Chatbot ---

class DashboardChatRequest(BaseModel):
    question: str
    workflow_id: str | None = None

@router.post('/api/dashboard/chat')
async def answer_dashboard_question(
    request: DashboardChatRequest,
    llm=None
) -> dict[str, Any]:
    """Answer a grounded chatbot question.
    
    Loads reference cases from REPO_ROOT / 'client-02-quotation' / 'fixtures' / 'HansePack_Referenzfaelle.json'.
    Matches Q/E IDs and builds context.
    Invokes LLM to generate answer.
    """
    if not request.question.strip():
        raise HTTPException(status_code=422, detail='Question cannot be empty')
    
    # Load reference cases
    ref_path = REPO_ROOT / 'client-02-quotation' / 'fixtures' / 'HansePack_Referenzfaelle.json'
    valid_cases: list[dict[str, Any]] = []
    invalid_cases: list[dict[str, Any]] = []
    
    if ref_path.exists():
        try:
            with open(ref_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                valid_cases = data.get('valid_cases', [])
                invalid_cases = data.get('invalid_cases', [])
        except Exception:
            pass
    else:
        # Fallback path
        fallback_path = REPO_ROOT / 'task sheets' / 'session-06-08' / 'HansePack_Referenzfaelle.json'
        if fallback_path.exists():
            try:
                with open(fallback_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    valid_cases = data.get('valid_cases', [])
                    invalid_cases = data.get('invalid_cases', [])
            except Exception:
                pass
    
    # Build grounded context
    question_upper = request.question.upper()
    mentioned_ids = set(re.findall(r'\b(?:Q\d{2}|E\d{2})\b', question_upper))
    sources: list[str] = []
    prompt_context = f"Question: {request.question}\n\n"
    
    # Match Q/E IDs using 'id' key with case-insensitive matching
    for case in valid_cases + invalid_cases:
        cid = str(case.get('id', '')).upper()
        if cid in mentioned_ids:
            prompt_context += f"Case: {case}\n"
            sources.append(f"HansePack_Referenzfaelle.json ({cid})")
    
    # Add workflow_id to context if provided
    if request.workflow_id:
        prompt_context += f"\nWorkflow ID: {request.workflow_id}"
    
    # Get LLM
    active_llm = llm or get_chat_model(json_mode=False, reasoning=False, role='reviewer')
    
    # Construct messages
    system_msg = SystemMessage(content="You are a helpful assistant answering questions about the PepeGroup Agentic Factory dashboard.")
    human_msg = HumanMessage(content=prompt_context)
    
    try:
        response = active_llm.invoke([system_msg, human_msg])
        answer_text = extract_message_text(response) if hasattr(response, 'content') else str(response)
    except Exception as e:
        answer_text = f"Error invoking LLM: {str(e)}"
    
    return {
        'answer': answer_text,
        'sources': sources,
        'model': active_llm.model if hasattr(active_llm, 'model') else 'unknown',
        'workflow_id_used': request.workflow_id
    }

# --- FastAPI Routes ---

@router.get('/api/dashboard/data')
async def get_dashboard_data() -> JSONResponse:
    """Return dashboard data as JSON."""
    payload = collect_dashboard_payload()
    return JSONResponse(content=payload)

@router.get('/dashboard')
async def get_dashboard_html() -> HTMLResponse:
    """Return dashboard HTML."""
    payload = collect_dashboard_payload()
    html_content = render_dashboard_html(payload)
    return HTMLResponse(content=html_content)

# --- CLI Entry Point ---

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='PepeGroup Agentic Factory Dashboard')
    parser.add_argument('--out', type=Path, help='Output path for static dashboard')
    parser.add_argument('--serve', action='store_true', help='Serve dashboard via FastAPI')
    parser.add_argument('--port', type=int, default=8000, help='Port to serve on')
    
    args = parser.parse_args()
    
    if args.serve:
        from fastapi import FastAPI
        app = FastAPI()
        app.include_router(router)
        import uvicorn
        uvicorn.run(app, host='0.0.0.0', port=args.port)
    else:
        # Generate static dashboard
        generate_static_dashboard(args.out)
        print(f"Dashboard generated at: {args.out or REPO_ROOT / 'docs' / 'dashboard' / 'customer-agentic-dashboard.html'}")
