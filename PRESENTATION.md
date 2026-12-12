# Presentation outline (< 5 min video)
1. Problem (30s): agents re-solve the same bug; context dies with the session.
2. Idea (30s): Never Solve It Twice — one datapack, every agent reuses.
3. Live demo (2m): coder memory_add → support memory_search (score, reused)
   → memory_promote → promoted listing. Show evidence/live_demo.json.
4. Architecture (1m): assets/architecture.png; conversation flow; mock fallback.
5. Trust (30s): decision traces why(), context-gap instead of hallucinating,
   token-savings measurement.
6. Close (30s): what we'd build next — datapack per project, review-before-promote.
