# Never Solve It Twice — ContextCon: Remember Everything

Multi-agent app where one agent's learning becomes every agent's advantage,
built for Yugabyte's ContextCon hackathon on the Meko context layer.
Theme: **Challenge 2 "Never Solve It Twice"**, with decision traces
(auditability), context-gap detection, and token-efficiency measurement.

![Live demo](assets/demo_live.png)
![Architecture](assets/architecture.png)

## Verified live on Meko Cloud (2026-12-13)
Datapack `meko_default_datapack` (`f4a275ac-3882-40e6-816a-f2ada4ff31b2`), conversation
`7db3d36e6a0e48969c0669fdf800e8fa`. Full trace: [`evidence/live_demo.json`](evidence/live_demo.json).

1. **Add** — coder agent `memory_add` → memory `664e76d9-bdf0-4b76-b777-0918b859441e`
   ("login loop after password reset … rotate session id on reset").
2. **Cross-agent search** — support agent (different `agent_id`)
   `memory_search` found it, score **0.637**,
   `learned_by=coder`, `reused=True`. Solved once, reused by another agent.
3. **Promote** — `memory_promote` → `inserted_ids=[664e76d9-bdf0-4b76-b777-0918b859441e]`.
   Promoted rows leave `memory_search` and list via
   `memory_get_all(promoted=true)` with `promoted_to_kb_at`.

Conversation flow is mandatory: `conversation_create` first, its id is
required by `memory_add` / `memory_search` / `memory_promote`.

## How it maps to Meko
| Meko concept | Prototype |
|---|---|
| Datapack | `MekoLiveDatapack` (live) / `LocalDatapack` (mock fallback) |
| Private agent memory | `memory_add` with `agent_id`, metadata scope/kind/tags |
| Collective memory | `memory_promote` → promoted/KB listing |
| Cross-agent retrieval | `memory_search` (cross-agent within datapack) |
| Decision traces | `traces` log + `why(memory_id)` audit query |
| Context gaps | unknown question → gap, not hallucination |

## Run
```sh
python3 src/memory_agent.py            # local mock demo, no key needed
python3 src/app.py                     # web demo http://127.0.0.1:8791 (/demo /live /health)
python3 -m unittest discover -s tests -v   # 7 tests
```

Live mode (key never stored in this repo):
```sh
export MEKO_API_KEY=<your free Meko key>        # direct MCP over HTTPS, or
export MEKO_HELPER=/path/to/meko_mcp.py         # subprocess helper owning credential
export MEKO_DATAPACK_ID=<datapack uuid>
python3 src/memory_agent.py --live
```
Without either variable it runs fully local on the mock datapack.

Demo story: coder fixes a login-loop bug; support and reviewer answer from
shared memory without re-solving; an unknown question surfaces a context
gap; retrieved-vs-full-dump context chars report token savings.

## Status
- [x] HackerEarth ContextCon registration
- [x] Live Meko add / cross-agent search / promote verified (evidence above)
- [x] Screenshots + presentation outline (`PRESENTATION.md`)
- [ ] Public repo push, demo video < 5 min, final HackerEarth submission
      (deadline 18 Jan 2027 14:59 WIB)
