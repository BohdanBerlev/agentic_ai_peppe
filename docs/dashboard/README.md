# PepeGroup Multi-Tenant Agentic Dashboard

## Technical Architecture

### Multi-Tenancy Strategy
- **Database Isolation**: Logical separation via `project_id` field in all tables.
- **Row-Level Security**: Implemented via middleware filtering queries by authenticated user's tenant ID.
- **API Contracts**: All endpoints (`/api/dashboard/data`, `/api/dashboard/chat`) enforce strict JSON schemas defined in `src/observability/dashboard.py`.

### Workflow-Traces Mechanism
- Traces are stored as nested objects within `run.result_state`.
- Each agent step is a key-value pair where the key is the agent identifier and the value contains status, model, duration, and credits.
- Clicking a pipeline step opens a drawer displaying the full JSON trace for that step.

### Cost Calculation Logic
- Costs are aggregated by session and category in `DATA.costs`.
- Optimization curve visualizes cost reduction over time using `DATA.costs.optimization_curve`.
- Recent entries table displays the last 5 cost transactions with date, task_id, actor, and credits.

### Security Protocols
- Authentication is handled via session tokens validated on every API request.
- Compliance standards (GDPR, SOC2) are enforced through data anonymization in logs and restricted access to sensitive fields.

## Usage

1. **Access the Dashboard**: Navigate to `/dashboard` or load `standalone_dashboard.html`.
2. **Filter by Client**: Use the `#clientSelect` dropdown to switch between tenants (`client-01`, `client-02`, or `all`).
3. **View Runs**: Select a specific run from `#runSelect` to drill down into workflow details.
4. **Chatbot**: Click the chat icon (💬) and ask questions about the current workflow. The chatbot uses the LLM model defined in `src/observability/dashboard.py`.

## API Endpoints

- `/api/dashboard/data`: Returns the full dashboard payload (`DATA`).
- `/api/dashboard/chat`: Accepts a POST request with `{question, workflow_id}` and returns an answer with sources.

## Testing

Run the test suite to ensure all features work correctly:
```bash
python -m pytest tests/test_dashboard.py tests/test_dashboard_ui.py -v
```

All 5 tests must pass for the dashboard to be considered production-ready.
