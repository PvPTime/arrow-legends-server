V120 — Tap, drag and release targeting; AI Ready button.
Arrow Legends V119
Deploy the entire extracted folder, not only index.html. Keep the existing Worker name and origin.
Artwork files are separate. Story scenes are enhanced from existing low-resolution crops, not newly generated native HD art. Core gameplay remains in one classic script to preserve execution order.

V108: replace index.html, js/game.js, css/style-13.css and README.txt. No server changes.

V108: Hero-specific drag trails and live target highlighting.

V109: replace index.html and js/game.js. Multi-target drag continuation fix. No server changes.

V110: Offline AI practice battles, seven difficulties. No server update. Upload index.html, js/game.js and README.txt.

V111: AI abilities and animated rival arrows; Phoenix vs Anubis defaults.

V112: Five AI difficulties, personality-based timing, risk, spell priorities and arrow selection. Upload index.html, js/game.js and README.txt. No server changes.

V115 combines AI campaign, 50 boss encounters and local AI stats. Classic shares existing hero progression. Bosses have one extra power at halfway. Upload index.html, js/game.js, README.txt. No server changes.

V116: Mode descriptions, explicit level selection, hidden public level total, and Classic without story scenes. Upload index.html, js/game.js and README.txt. No server changes.

V117: Refresh game script URL to fix stale cached menu handlers.

V118: temporary Story battle Change Level button. Test battles do not save results or progression. Set STORY_LEVEL_TEST118=false to disable. No server changes.

V119: Main menu button in Game menu, using existing exit and cleanup logic. Upload index.html and README.txt only. No server changes.

V121: Start targeted ability gestures anywhere on the player puzzle, including empty gaps. Rebind current ability buttons after rendering. Upload index.html, js/game.js and README.txt. No server update.

V122: Guest accounts require the V122 Render server and DATABASE_URL. Existing progress remains local.

V123: casual automatic matchmaking (fixed level 25), Google identity linking. Deploy server first. Keep DATABASE_URL. Set GOOGLE_CLIENT_ID to a Google OAuth Web application client ID with authorized JavaScript origin https://spring-queen-3987.kgilaitis.workers.dev. No client secret needed for Google Identity Services ID token flow. Existing guest credentials remain valid on linking. Google recovery rotates the linked account credential and invalidates its previous browser session; progress remains local. Private rooms remain available. Single server process queue; no ranked validation. Live testing required.

V182 Royal Command Centre
Deploy this server before updating the game. Keep the existing DATABASE_URL and
GOOGLE_CLIENT_ID. The Royal endpoint applies migrations/182_royal.sql idempotently
against the existing database. Accounts, wallet, ranked records and owned items
keep their existing tables. The migration adds only Royal settings, reward
claims and match-history indexes.

Against a disposable PostgreSQL DATABASE_URL, install requirements.txt and
httpx, then run: python -m unittest discover -s tests
For protocol checks, start uvicorn server:app --port 8765 with the same database
and run: python tests/protocol182.py
