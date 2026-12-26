# Meridin Instagram Automation — Client-ready MVP

This project is a production-oriented MVP for Instagram DM automation for clothing/fashion sellers.

## Included features

1. Client management
2. Catalogue/product CRUD
3. Stock and quantity
4. Product -> Instagram media mapping
5. Rule + ML intent classification
6. Entity extraction
7. English + Manglish/Malayalam rule coverage
8. LLM structured fallback
9. Safe server-side LLM tools
10. Database-backed responses
11. Conversation context
12. Human takeover/resume
13. JWT authentication
14. Tenant isolation
15. Instagram account management
16. Meta OAuth flow
17. Instagram webhook verification/signature handling
18. Duplicate message protection
19. Semantic catalogue search
20. Functional web dashboard

## Architecture

Instagram -> Meta webhook -> FastAPI -> normalization -> rules/ML -> entity extraction -> conversation context -> catalogue filters/semantic search -> deterministic response or validated LLM fallback -> Instagram.

The catalogue is the source of truth. The LLM is never trusted for price, stock, sizes, colours, product links, delivery policy, or business policy.

## Requirements

Python 3.12 is recommended. MongoDB 7+ or MongoDB Atlas is required.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set at least:

```env
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB=meridin_instagram
JWT_SECRET=<long-random-secret>
META_VERIFY_TOKEN=<random-webhook-token>
```

For LLM:

```env
LLM_ENABLED=true
LLM_API_KEY=<provider-key>
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4.1-mini
```

Any OpenAI-compatible `/chat/completions` provider can be used if it supports JSON response format.

Run:

```powershell
uvicorn app.main:app --reload --port 8000
```

Open:
- http://localhost:8000/docs
- http://localhost:8000/dashboard/
- http://localhost:8000/health

## First client

1. Register at `/dashboard/`.
2. Add business information.
3. Add catalogue products.
4. Reindex catalogue from `/docs` using `POST /api/search/reindex`.
5. Enable LLM only after setting the server LLM credentials.
6. Connect Instagram with the Meta OAuth button.
7. Configure the Meta webhook to `https://YOUR_DOMAIN/webhooks/instagram`.
8. Use the Meta webhook verification token from `.env`.
9. Test real DMs.

## Security

- Client ID is derived from the JWT for authenticated APIs.
- Every tenant-owned database query includes client_id.
- Passwords use Argon2 through pwdlib.
- JWTs are signed server-side.
- Instagram access tokens are never returned by the account-list API.
- Webhook HMAC verification is enabled when META_APP_SECRET is configured.
- `.env` is ignored by git.

## LLM safety

The LLM returns a constrained structured understanding object. Server code then executes catalogue/business tools. The model cannot directly write catalogue facts into a response.

Known flows are deterministic. LLM is used for ambiguous language and search interpretation.

## Production

See `DEPLOY_VERCEL_AND_META.md` for the single-project Vercel deployment, custom domains, environment variables, Meta webhook migration, and production verification. Use a managed MongoDB deployment and Cloudflare R2 for persistent product images. Preserve existing JWT and token-encryption keys during domain migrations.

The Meta API scopes/endpoints can change over time. Configure the scopes and Graph version supported by the Meta product enabled in your developer application. The code keeps these values in environment variables instead of hardcoding a tutorial-specific version.

### Instagram inbox handover

Each conversation has its own mode. Workspace pauses and expired access still stop automation.

- **AI Active** handles normal enquiries. An order, payment, complaint or other escalation flags the thread for staff and switches it to Smart Handover.
- **Smart Handover** keeps product and supported store questions eligible for automatic replies. After a seller replies from the dashboard or Instagram, each eligible new question waits two minutes before delivery. Another seller reply, a staff-only request or a manual mode change invalidates pending automatic replies. The default return to AI Active is 15 minutes. Select 5, 15, 30 minutes or manual in the inbox. Seller activity restarts the timer.
- **Human Only** blocks automated replies until the seller changes the mode. Existing manually paused threads remain paused.

The visible client dashboard checks recent activity every 20 seconds. The alert is in-app only. For reliable delayed delivery across restarts or serverless timeouts, run `python -m app.services.instagram_recovery` continuously with the same database and settings as the API. Monitor the `instagram_recovery` heartbeat in `service_health`.
