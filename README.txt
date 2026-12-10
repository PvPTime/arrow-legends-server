V140 - Level 102: 5 very small, 5 small, 15 medium, 45 long and 80 very long or longer arrows. Story AI reaction delays doubled; Battle AI unchanged. No server update.
V139 - Level 102: 150 arrows, longer paths and rectangular board. Other levels and Google account logic unchanged. No server changes.
V138 - Level 102: 200 arrows, rectangular board. Restore verified linked account automatically; hide Google controls after verification; attempt Google One Tap for unlinked sessions. Google may require confirmation. No server changes.
V137 - Fixed-position Ready button for AI battles, 12 CSS pixel finger targeting with screen-space distance, rectangular level 101. No server update.
V136 - Fit puzzle bounds independently to both board axes. Shapes may stretch to match the board; arrow paths and counts unchanged. No server update.
V135 - Fit original puzzle bounds with small margins; start at full-board Fit zoom. Both arena boards use the same bounds. No puzzle or server changes.
V134 - Repair malformed Updates dialog, add fixed Exit button, show exactly 10 entries and correct menu version label. V133 gameplay unchanged. No server update.
V133 - Restore multiplayer arrow flight on local and opponent boards. No server update. Remote removals animate as flights because progress messages do not distinguish ability destruction.
V132 - Regular generated levels 40-350 arrows; levels 100, 300 and multiples of 500 through 5000 use 40-400. Counts rise progressively. No server update.
V131 - All Story levels use Normal AI, including bosses. Battle AI unchanged. No server update.
V130 - Progressive arrow counts and dragon, castle and final cosmic silhouettes. Level 3500 is the dragon test. No server update.
V129 - Story AI and bosses retain at least one life after collisions, with normal Phoenix rebirth preserved. Battle AI unchanged. No server update.
V128 — Starts at 2× zoom for physical spacing; Fit / 2× restores overview. Nearest visible arrow within 3 CSS pixels, safe collision retry in all modes, queued releases hidden until animation. No server update.
V127 — Story Normal 1–500, Hard 501–5000. Double gap-to-stroke ratio on adjacent parallel arrows; unchanged grid and touch targets. No server update.
V126 — Mutual match confirmation, cancellation retry, result navigation.
V125 — Emerald matchmaking panel, automatic start and retry. Deploy server first.
V124: deploy server main.py first, then index.html and js/account.js. Existing credentials preserved; new device sessions table created automatically. Progress remains local.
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

V141: deploy server main.py first. Social tables created automatically. Friends, blocks, recent match history; presence approximate. Parties deferred.

V142: adaptive touch radius based on on-screen grid spacing; ambiguous gap taps ignored. Mouse targeting, puzzle generation, AI and social server unchanged. Parties and dual battles not included.
