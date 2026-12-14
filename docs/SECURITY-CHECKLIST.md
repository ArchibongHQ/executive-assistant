# Pre-launch security checklist (27)
States: Fixed / Verified / Open: owner / N/A with reason. Target 0 critical open.
1 Auth — Open: owner (Clerk, Phase 1 dashboard)
2 API keys hidden — Verified: none in repo, vault-only rule in README
3 Database locked — N/A yet (no DB in Phase 1 core)
4 HTTPS — Open: owner (hosting Phase 1)
5 Password hashing — N/A (no passwords stored)
6 Server validation — Verified: classifier is pure, queue validates ids
7 XSS — Verified: prototype escapes via textContent patterns, no innerHTML of mail
8 Suspicious activity log — Open: audit log Phase 1
9 Admin routes — N/A yet
10 Parameterized queries — N/A yet (no SQL)
11 Env vars — Verified: .gitignore covers .env/secrets
12 Rate limiting — Open: heartbeat/ingestion Phase 1
13 CORS — N/A yet
14 Security headers — Open: hosting Phase 1
15 Session cookies — N/A yet
16 CSRF — N/A yet
17 Reset links — N/A (auth provider)
18 Uploads restricted — Open: document sandbox Phase 2
19 Prices server-verified — N/A (no payments)
20 Debug off — Verified: no debug endpoints
21 Dependencies updated — Verified: stdlib only
22 Unused packages — Verified: none
23 Exposed files — Verified: grep clean, no .env in tree
24 Git history secrets — Verified: fresh repo, scrubbed before first push
25 Leaked keys rotated — N/A: none leaked
26 Full review — Open: before Phase 1 launch
27 Test fixes + report — Verified: tests in tests/, CI workflow
