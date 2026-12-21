# Meridin engineering guide

## Where to start

| Area | Entry point | Responsibility |
| --- | --- | --- |
| API and static pages | `app/main.py` | FastAPI routers, database lifecycle, Client Dashboard and Admin Dashboard mounts |
| Identity and tenant boundaries | `app/core/security.py`, `app/api/routes/auth.py` | Login, signup, token verification, tenant scope and admin roles |
| Instagram connection | `app/api/routes/instagram.py`, `app/services/instagram_oauth_service.py` | OAuth, manual account verification, subscriptions and webhook intake |
| Reply processing | `app/services/conversation_service.py` | Idempotency, message batching handoff, conversation state and durable delivery records |
| Intent and response | `app/services/intent_router.py`, `app/services/response_service.py` | Rules and ML, optional LLM enrichment, catalogue and policy replies |
| Recovery | `app/services/instagram_recovery.py`, `app/services/instagram_delivery.py` | Retry eligible inbound events and pending outbound messages |
| Dashboards | `frontend/client`, `frontend/admin` | Workspace UI and administration |

## Follow an Instagram DM

1. The webhook verifies Meta's signature on the raw request body and resolves the connected account to a workspace.
2. The handler persists the event. Text messages can be grouped into a short batch before processing.
3. The conversation service checks the workspace and thread automation settings, resolves catalogue context, and builds a response. An order review can be queued without taking over the entire thread.
4. Outbound text and attachments are stored before the delivery service calls Meta. The recovery worker handles eligible failures. An uncertain send requires checking the Instagram inbox before resending.

The workspace automation switch is temporary. **Take over** pauses a specific thread. Threads paused by earlier versions require review before using **Resume automation**.

## Release checks

GitHub CI runs the backend suite against MongoDB. The security workflow scans reachable Git history with redacted output and checks dependency advisories. Meridin 2.0 also has a separate intent release evaluation. A passing backend suite does not establish model accuracy or live DM delivery.

Before deployment, verify the selected branch and model artifact, confirm production secrets and explicit CORS origins in the hosting environment, and exercise the live OAuth, inbound DM, outbound reply and staff order-review paths using a test workspace. Stored Meta tokens require the same encryption key across deployments. Custom manual Graph API settings must use an official Meta origin. Older manually connected accounts using the shared webhook need token re-verification.

For production visual indexing, host catalogue images on the configured storage domain or a Meta image host. External URLs can still be displayed in the dashboard.

Treat deployment configuration, database and storage permissions, edge rate limiting and log redaction as separate controls. Run a staging access-control review and authenticated smoke test before promoting the branch.
