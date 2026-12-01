# Instagram Business Login setup

This flow lets a merchant connect an Instagram Professional account from the Meridin dashboard. Meta hosts the authorization page; Meridin never receives the merchant's Instagram password. The server exchanges the one-time authorization code, stores the long-lived token encrypted, and subscribes the account to messaging webhooks.

## Configure the Meta app

1. Use the Meridin-owned Meta app in Business mode. Add the Instagram product and configure **API setup with Instagram Login / Business Login for Instagram**.
2. In the app's Instagram Business Login settings, add this exact OAuth redirect URI:
   `${INSTAGRAM_OAUTH_REDIRECT_URI}`
   If the variable is blank, the API derives `${PUBLIC_BASE_URL}/api/instagram/oauth/callback`.
3. Copy the app's Instagram App ID and App Secret into the API environment as `INSTAGRAM_APP_ID` and `INSTAGRAM_APP_SECRET`. Never put the secret in frontend code.
4. Request `instagram_business_basic` and `instagram_business_manage_messages`. For customers outside the app's roles, the app needs Advanced Access and Meta App Review approval.
5. In the Meta app's Instagram Webhooks setup, set the callback to `${PUBLIC_BASE_URL}/webhooks/instagram`, set a strong verify token in `INSTAGRAM_WEBHOOK_VERIFY_TOKEN`, and subscribe to `messages` and `messaging_postbacks`.
6. Set `INSTAGRAM_OAUTH_DASHBOARD_URL` to the exact client dashboard URL. If Meta provides an Embed URL in Business Login settings, set it as `INSTAGRAM_LOGIN_EMBED_URL`; Meridin validates the app ID, redirect URI, response type, and required scopes before using it.
7. Deploy the API with these variables and confirm the dashboard shows **Ready to connect**.

## Merchant connection

1. In the Meridin dashboard, open **Instagram integration** and select **Connect Instagram account**.
2. In Meta's popup, sign in to the Business or Creator account and approve the requested permissions.
3. Return to the dashboard. Meridin stores the token server-side and automatically subscribes the account to messaging webhooks.
4. If subscription is pending, select **Enable messaging** once setup is corrected.

## Token security and lifecycle

OAuth state is random, expires after ten minutes, and is consumed once. The short-lived token is exchanged server-side for a long-lived token; the app secret is never sent to the browser. Long-lived tokens are refreshed before expiry when the bot next sends a message or the account is subscribed. Tokens are encrypted with the existing `TOKEN_ENCRYPTION_KEY`.

Legacy manual-token connections remain available. The shared callback applies only to Business Login connections; existing client-specific callbacks continue to work.

## External setup that code cannot perform

Meta must approve the app, scopes, and business access in its own dashboard. Until Advanced Access is granted, only app-role/test accounts can connect. The redirect URI, webhook callback, and verify token must match exactly. These Meta-side approvals and a production OAuth run must be completed by the app owner after deployment.

Meta references:

- [Business Login for Instagram](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login)
- [Get started with Instagram Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/get-started)
