# Arrow Legends V187.1 release guide

V187.1 includes the full V187 patch plus the Solo Ranked anti-cheat update. Apply these ZIPs directly over the original game and server repositories.

## Upload order

Keep the archive directory structure and replace files with the same names. Both ZIPs are patches for the existing repositories. Leave matching directories and all other files in place.

1. Back up the current Render PostgreSQL database. Keep its current `DATABASE_URL`.
2. Extract the server ZIP. Commit its root files to the root of [arrow-legends-server](https://github.com/PvPTime/arrow-legends-server/upload/main). Put `187_marketplace.sql` in [migrations](https://github.com/PvPTime/arrow-legends-server/upload/main/migrations), the three admin files in [admin187](https://github.com/PvPTime/arrow-legends-server/upload/main/admin187), and the test files in [tests](https://github.com/PvPTime/arrow-legends-server/upload/main/tests). A single Git commit is best. If GitHub has no admin187 directory yet, drag the extracted admin187 folder into the server root upload page or copy it into a local checkout and commit it. For separate browser uploads, pause Render Auto-Deploy until every file is present or trigger the deployment only after all uploads finish.
3. In [Render](https://dashboard.render.com/), deploy the complete server commit and check the server root returns `{"status":"Arrow Legends V187.1 ready"}`. The existing Uvicorn start command applies the migration on startup in a PostgreSQL transaction. Check startup logs for any database permissions or connection errors. No separate migration command is needed. The database role needs permission to create tables and indexes and alter the existing Royal settings table. The migration adds a defaulted XP field, catalogue, sales, admin logs and sessions, payment orders, and media. It leaves existing account IDs, currency balances, rankings, previous reward claims and ownership in place.
4. Extract the game ZIP. Commit `index.html` to the [game repository root](https://github.com/PvPTime/arrow-legends-game/upload/main), the JavaScript files to [js](https://github.com/PvPTime/arrow-legends-game/upload/main/js), `market187.css` to [css](https://github.com/PvPTime/arrow-legends-game/upload/main/css), and the browser regression test to [tests](https://github.com/PvPTime/arrow-legends-game/upload/main/tests). If using individual uploads, upload `js/` and `css/` before replacing the root `index.html`. Confirm the last commit in [Cloudflare](https://dash.cloudflare.com/).
5. Reload [Arrow Legends](https://spring-queen-3987.kgilaitis.workers.dev/) and open Updates to confirm V187.1. A cached V185 client may need a refresh before it can submit price-confirmed purchases.

### File map

| Repository directory | Files |
| --- | --- |
| Game root | `index.html` |
| Game `js/` | `account.js`, `game.js`, `market187.js`, `royal182.js`, `shop157.js` |
| Game `css/` | `market187.css` |
| Game `tests/` | `royal182.browser.cjs` |
| Server root | `administrator.py`, `main.py`, `marketplace.py`, `payments.py`, `ranked.py`, `ranked_play.py`, `ranked_boards.json.gz`, `royal.py`, `render.yaml`, `requirements.txt`, `V187_RELEASE.md` |
| Server `admin187/` | `index.html`, `admin.css`, `admin.js` |
| Server `migrations/` | `187_marketplace.sql` |
| Server `tests/` | `protocol182.py`, `test_market187.py`, `test_ranked_play.py`, `test_royal182.py` |

## Set up your administrator

1. Open Arrow Legends on the device with your existing progress. Choose **Link Google account** and record the player ID shown after linking. Linking a previously unused Google identity keeps the same player ID and the browser's campaign progress. A Google identity already linked to another player signs into that existing player through **Sign in with Google**. The server rejects an attempted merge of two player IDs.
2. In the existing Google OAuth web client, add `https://arrow-legends-server.onrender.com` to **Authorised JavaScript origins**. Keep the existing Cloudflare game origin. Retain that client's `GOOGLE_CLIENT_ID` on Render. See [Google Identity Services setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid).
3. As the database operator, look up the Google subject for your exact player ID. Substitute the number shown in your game for `12345`.

   ```sql
   SELECT player_id, google_sub
   FROM arrow_guest_accounts
   WHERE player_id = 12345 AND google_sub IS NOT NULL;
   ```

4. In the Render service's **Environment** tab set `ARROW_ADMIN_GOOGLE_SUBS` to that exact `google_sub` value. Use a comma-separated list only if authorising additional linked administrators. Keep this setting and `DATABASE_URL` in the server environment and out of GitHub. Deploy the configuration, then sign in with the same Google account at the [Royal Marketplace Admin Centre](https://arrow-legends-server.onrender.com/admin).

The sign-in page can be reached by URL. The catalogue editor, player accounts, statistics, activity and upload endpoints require a valid administrator session. Sessions expire after 15 minutes without an admin request and after eight hours total. Removing a subject from the allowlist cuts off its sessions once the server loads the updated configuration.

Set **Published** and a future release time to schedule a listing. Set an expiration time to limit availability. Clear **Published** to take an item off sale and retain it in its owners' collections. Discounts apply to both enabled currency prices, rounded up to the next whole unit. Dates entered in the Admin Centre use the device's local time and are stored with time-zone information. Sales reporting uses UTC and begins with V187-recorded transactions. Revenue is the gross amount from verified live checkouts.

## Payment setup

The Gold packs display with checkout disabled. Leave `ARROW_ENABLE_LIVE_CHECKOUT` unset until you approve real payments. When you approve real payments, create a Stripe webhook destination at `https://arrow-legends-server.onrender.com/market187/stripe-webhook` for `checkout.session.completed` and `checkout.session.async_payment_succeeded`. Configure these Render variables with credentials from the same Stripe account and mode.

| Variable | Purpose |
| --- | --- |
| `ARROW_ENABLE_LIVE_CHECKOUT` | Set to `1` only after approval and live payment setup |
| `ARROW_STRIPE_MODE` | `live` for the approved production configuration |
| `ARROW_STRIPE_SECRET_KEY` | Stripe server-side Checkout key matching the mode |
| `ARROW_STRIPE_WEBHOOK_SECRET` | Signing secret for that webhook destination |

Gold is credited once the server verifies the signature, paid status, Checkout session ID, currency, amount and live/test mode against the stored order. Returning to the game does not trigger a credit. Revenue reporting covers gross captured amounts and does not reconcile refunds or disputes. See [Stripe Checkout fulfillment](https://docs.stripe.com/checkout/fulfillment).

For a Stripe test-mode rehearsal, use a separate disposable database and a local or staging server. Set `ARROW_STRIPE_MODE=test`, the matching test key and signing secret, `ARROW_ALLOW_TEST_CHECKOUT=1`, and `ARROW_TEST_DATABASE_URL` equal to that service's disposable `DATABASE_URL`. Submit checkout via the API against the staging account. Test checkout is blocked for the production Render hostname, and the game displays the payment button only for live configuration. Keep test variables out of the production service.

## Test results

| Executed | Result |
| --- | --- |
| PostgreSQL 16 and FastAPI integration tests | 18 passed after the anti-cheat update. Covered a pre-V187 schema upgrade and repeat migration, linking with existing balances and loadouts, guest/linked ranked queue gates, administrator allowlist and expiry, cross-origin denial, catalogue and price edits, optional Gem pricing, discounts and availability, concurrent and duplicate purchases, ranked repeat-pairing and forfeit protection, insufficient balances, ownership retained after hiding, sales totals, audit history, and image upload validation. |
| Local WebSocket protocol suite | Passed private guest 1v1, linked Solo Ranked, guest 2v2, party invitations, and two players versus two bots on Easy, Normal, Hard and Expert. Covered round readiness, match history, ranked rewards from a server-validated two-round clear, fake finish and progress messages, stale and duplicate moves, rematches and disconnects. |
| Local Chromium-based browser smoke test | Passed admin form, item preview and save, and layout widths of 320, 360, 390 and 1280 px. Passed game account-link prompt, purchase, collection, disabled checkout, Story/Classic navigation, and Battle AI board generation and arrow release. Admin browser testing used a fixture session in a disposable database. |
| V187.1 two-player browser smoke test | Passed two local browser clients from account linking fixtures through matchmaking, ready screens, server-confirmed shield use, two cleared rounds, results, and a 25-Gem award. |
| Payment and Google integration boundaries | Ran signed webhook verification against the application and PostgreSQL with a mocked Stripe Checkout response, including malformed signatures, mismatched amount, unpaid events, disabled configuration and simultaneous duplicate delivery. Google tests used mocked verified claims and exercised account linking, the nonce, authorisation and expiry logic. |

The production database, actual Google sign-in on Render, Stripe-hosted Checkout and webhook delivery, iOS Safari, and live Cloudflare/Render deployment were outside the local tests.

Solo Ranked uses 64 validated, solvable 100-arrow layouts built from the game's dependency-first Battle AI generator. The server chooses a different layout each round and shuffles arrow IDs. It controls the puzzle, arrows, collisions, level-one hero abilities, ability durations, lives, winner and reward settlement. Move sequences and round IDs prevent replayed and stale input. The revised game client is required to enter Ranked. Both players must participate and the winner must clear at least one board before a best-of-three result awards RP or Gems. A disconnect after both players participate can cost the quitter 16 RP and does not award the other player RP or Gems. Only five rated pairings between the same two accounts count per 24 hours. These controls do not detect automation that submits legal moves or all collusion across multiple accounts.


To rerun the server checks against disposable PostgreSQL, install the server dependencies and `httpx`, set that database's `DATABASE_URL`, then run `python -m unittest discover -s tests -v`. Start Uvicorn on port 8765 and run `python tests/protocol182.py` for the multiplayer protocol suite.
