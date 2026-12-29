# HOTEM V298 — release and beta recruitment setup

Apply these changes over the V295 server repository. Deploy server first, then game. The server runs the idempotent beta298 migration automatically during startup using the existing DATABASE_URL. No new environment variables are required. Run the disposable PostgreSQL test using HOTEM_TEST_DATABASE_URL before production; never set this test variable to your production database.

1. Verify the Render health endpoint says HOTEM: Arrows V298 ready.
2. Upload the game files after the server is ready. The game update includes the V297 tutorial files so it also works on a V295 game.
3. Review the included privacy notice before deployment and review whether the existing Google Play Data safety declaration needs an update. No declaration or release has been submitted.
4. In the web game, register a voluntary adult test applicant. Verify the Google Play email with the tester; the registration does not independently verify email ownership.
5. In the Google-protected Admin Centre, select Beta Testers. Approve selected applicants. Export the CSV (approved, invited and installation-reported applicants; UTF-8, one email per line, no header). Merge any existing external email-list entries before importing because Google replaces the selected list when uploading a CSV.
6. Add approved emails in Play Console > Closed testing > Testers. Once the closed test is actually available, use Compose invitation email to prepare an individual email in your mail app, send it yourself, then record Invited in Admin Centre. Installation reported is a manual status, not Google verification.
7. Testers opt in at https://play.google.com/apps/testing/com.hotem.arrows and submit feedback in the game or to hotemarrows@gmail.com. Confirm real opted-in tester counts and duration in Play Console; in-game registrations and statuses do not count as opt-in.
8. If someone withdraws, the HOTEM record and feedback are deleted. Reconcile the Play Console tester list separately, including removing withdrawn HOTEM applicants. Delete leftover tester details after the closed test as appropriate.

Tests run locally: Python format/validation unit tests; game and administrator browser tests with mocked API, including the V297 tutorial regression. Disposable PostgreSQL is required for the included end-to-end database test and was not available locally. No live deployment, invites, or Play Console changes were made.
