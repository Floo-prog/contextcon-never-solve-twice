"""Never Solve It Twice — shared-memory multi-agent prototype for ContextCon.

Context layer abstraction mirrors Meko concepts (datapack, private memory,
collective memory, shared knowledge, decision traces) so the local mock can be
swapped for Meko Cloud / local Meko via environment variables:
  MEKO_API_KEY   - if set, MekoRestClient is used instead of the local mock
  MEKO_BASE_URL  - REST base (default https://mcp.mekodata.ai)
No paid key is required to run the demo or tests.
"""
from __future__ import annotations
import json, math, os, re, subprocess, sys, time, urllib.request, uuid
from collections import Counter
from dataclasses import dataclass, field, asdict

STOP = set("the a an and or to of in is it for on with as at by from".split())

def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]

def relevance(query: str, text: str) -> float:
    q, d = Counter(tokens(query)), Counter(tokens(text))
    if not q or not d:
        return 0.0
    dot = sum(q[t] * d[t] for t in q)
    return dot / (math.sqrt(sum(v*v for v in q.values())) * math.sqrt(sum(v*v for v in d.values())))

@dataclass
class Memory:
    id: str
    agent: str
    text: str
    kind: str = "memory"          # memory | knowledge | decision
    scope: str = "private"        # private | collective
    tags: list = field(default_factory=list)
    created: float = field(default_factory=time.time)
    uses: int = 0

class LocalDatapack:
    """In-process stand-in for a Meko datapack (one governed context per project)."""
    def __init__(self, name: str = "never-solve-it-twice"):
        self.name = name
        self.memories: list[Memory] = []
        self.traces: list[dict] = []

    def add(self, agent: str, text: str, kind: str = "memory",
            scope: str = "private", tags: list | None = None) -> Memory:
        m = Memory(uuid.uuid4().hex[:8], agent, text, kind, scope, tags or [])
        self.memories.append(m)
        self._trace(agent, "add_memory", {"id": m.id, "scope": scope, "kind": kind})
        return m

    def promote(self, memory_id: str, by_agent: str) -> Memory:
        """Private -> collective: one agent's learning becomes every agent's."""
        m = next(x for x in self.memories if x.id == memory_id)
        m.scope = "collective"
        self._trace(by_agent, "promote_to_collective", {"id": m.id})
        return m

    def search(self, agent: str, query: str, limit: int = 5) -> list[dict]:
        visible = [m for m in self.memories
                   if m.scope == "collective" or m.agent == agent]
        scored = sorted(((relevance(query, m.text), m) for m in visible),
                        key=lambda x: -x[0])
        hits = [{"score": round(s, 3), **asdict(m)} for s, m in scored[:limit] if s > 0]
        for h in hits:
            next(m for m in self.memories if m.id == h["id"]).uses += 1
        self._trace(agent, "search", {"query": query, "hits": [h["id"] for h in hits]})
        return hits

    def _trace(self, agent: str, action: str, detail: dict) -> None:
        self.traces.append({"ts": time.time(), "agent": agent,
                            "action": action, "detail": detail})

    def why(self, memory_id: str) -> list[dict]:
        """Auditability: decision trace touching one memory, in order."""
        return [t for t in self.traces if t["detail"].get("id") == memory_id
                or memory_id in t["detail"].get("hits", [])]


class MekoLiveDatapack:
    """Live Meko Cloud datapack via MCP.

    Two credential routes, neither stores a key in this repo:
    - MEKO_HELPER=/path/to/meko_mcp.py  (subprocess; helper owns credential)
    - MEKO_API_KEY in environment      (direct MCP over HTTPS, for repo users)
    Conversation flow: conversation_create first, its id is required by
    memory_add / memory_search / memory_promote.
    """
    def __init__(self, datapack_id=None, helper=None, api_key=None, runner=None):
        self.datapack_id = datapack_id or os.environ.get("MEKO_DATAPACK_ID")
        self.helper = helper or os.environ.get("MEKO_HELPER")
        self.api_key = api_key or os.environ.get("MEKO_API_KEY")
        self.runner = runner or subprocess.run
        self.conversation_id = None
        self.traces = []
        self._session = None; self._seq = 0
        if not self.helper and not self.api_key:
            raise RuntimeError("set MEKO_HELPER or MEKO_API_KEY")

    # -- transport -------------------------------------------------------
    def _call(self, name, arguments):
        if self.helper:
            cmd = [sys.executable, self.helper, "call-tool", name, json.dumps(arguments)]
            r = self.runner(cmd, capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                raise RuntimeError(f"meko helper {name} failed: {r.stderr.strip()[:300]}")
            result = json.loads(r.stdout)
        else:
            result = self._mcp_call(name, arguments)
        if result.get("isError"):
            raise RuntimeError(f"meko {name} error: {str(result)[:300]}")
        text = result["content"][0]["text"]
        return json.loads(text) if text.strip().startswith(("{","[")) else {"text": text}

    def _mcp(self, method, params, notification=False):
        self._seq += 1
        body = {"jsonrpc":"2.0","method":method,"params":params}
        if not notification: body["id"] = self._seq
        headers = {"Authorization": f"Bearer {self.api_key}",
                   "Content-Type":"application/json",
                   "Accept":"application/json, text/event-stream",
                   "User-Agent":"meko-mcp-installer/1.0"}
        if self._session: headers["Mcp-Session-Id"] = self._session
        req = urllib.request.Request("https://mcp.mekodata.ai/mcp",
            data=json.dumps(body).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=45) as resp:
            self._session = resp.headers.get("Mcp-Session-Id", self._session)
            raw = resp.read().decode()
        if notification: return {}
        for line in raw.splitlines():
            if line.startswith("data:"):
                msg = json.loads(line[5:])
                if msg.get("id") == self._seq: return msg["result"]
        return json.loads(raw)["result"]

    def _mcp_call(self, name, arguments):
        if self._seq == 0:
            self._mcp("initialize", {"protocolVersion":"2025-11-25","capabilities":{},
                "clientInfo":{"name":"never-solve-it-twice","version":"1"}})
            self._mcp("notifications/initialized", {}, notification=True)
        return self._mcp("tools/call", {"name": name, "arguments": arguments})

    # -- datapack interface (same shape as LocalDatapack) ----------------
    def _conversation(self, agent):
        if not self.conversation_id:
            args = {"title":"Never Solve It Twice demo","agent_id":agent}
            if self.datapack_id: args["datapack_id"] = self.datapack_id
            self.conversation_id = self._call("conversation_create", args)["id"]
            self._trace(agent,"conversation_create",{"id":self.conversation_id})
        return self.conversation_id

    def _trace(self, agent, action, detail):
        self.traces.append({"ts":time.time(),"agent":agent,"action":action,"detail":detail})

    def add(self, agent, text, kind="memory", scope="private", tags=None):
        args = {"text":text,"conversation_id":self._conversation(agent),
                "agent_id":agent,
                "metadata":json.dumps({"kind":kind,"scope":scope,"tags":tags or []})}
        if self.datapack_id: args["datapack_id"] = self.datapack_id
        out = self._call("memory_add", args)
        mid = out["results"][0]["id"]
        self._trace(agent,"add_memory",{"id":mid,"scope":scope,"kind":kind})
        return Memory(mid, agent, text, kind, scope, tags or [])

    def promote(self, memory_id, by_agent):
        args = {"conversation_id":self._conversation(by_agent),
                "memory_ids":[memory_id],"agent_id":by_agent}
        if self.datapack_id: args["datapack_id"] = self.datapack_id
        out = self._call("memory_promote", args)
        self._trace(by_agent,"promote_to_collective",{"id":memory_id,"result":out})
        return out

    def search(self, agent, query, limit=5):
        args = {"query":query,"conversation_id":self._conversation(agent),
                "agent_id":agent,"limit":limit}
        if self.datapack_id: args["datapack_id"] = self.datapack_id
        out = self._call("memory_search", args)
        hits = [{"score":round(r.get("score",0),3),"id":r["id"],
                 "agent":r.get("agent_id","?"),"text":r.get("memory",""),
                 "kind":"memory","scope":"collective","tags":[],"uses":0}
                for r in out.get("results",[])]
        self._trace(agent,"search",{"query":query,"hits":[h["id"] for h in hits]})
        return hits

    def why(self, memory_id):
        return [t for t in self.traces if t["detail"].get("id")==memory_id
                or memory_id in t["detail"].get("hits",[])]

def demo_live() -> dict:
    """Coder learns on live Meko, support (different agent) reuses, promote."""
    dp = MekoLiveDatapack()
    coder, support = Agent("coder", dp), Agent("support", dp)
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    fix = coder.learn(f"[{stamp}] Bug: login loop after password reset. "
        "Root cause: stale session cookie not invalidated. Fix: rotate "
        "session id on reset and clear cookie. Verified in staging.",
        promote=False, tags=["auth","bugfix"])
    # Cross-agent reuse first (memory_search is cross-agent in a datapack),
    # then promote to collective/KB (promoted rows leave memory_search and
    # are listed via memory_get_all promoted=true).
    a1 = support.ask("customer stuck in login loop after password reset, what fix?")
    promoted = dp.promote(fix.id, "coder")
    return {"mode":"live-meko","datapack_id":dp.datapack_id,
            "conversation_id":dp.conversation_id,"fix_memory":fix.id,
            "promote_result":promoted,"support_reuse":a1,"traces":dp.traces}

class MekoRestClient:
    """Thin client for a real Meko endpoint; only used when MEKO_API_KEY is set.
    Kept dependency-free; failures raise so callers can fall back to local."""
    def __init__(self, api_key: str, base_url: str = "https://mcp.mekodata.ai"):
        self.api_key, self.base_url = api_key, base_url.rstrip("/")

    def _post(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(
            self.base_url + path, data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json",
                     "User-Agent": "contextcon-prototype/0.1"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read() or b"{}")

    def list_datapacks(self) -> dict:
        return self._post("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                   "params": {"name": "datapack_list", "arguments": {}}})

def get_context():
    if os.environ.get("MEKO_HELPER") or os.environ.get("MEKO_API_KEY"):
        return MekoLiveDatapack()
    return LocalDatapack()  # local mock fallback, no key needed

class Agent:
    def __init__(self, name: str, datapack: LocalDatapack):
        self.name, self.dp = name, datapack

    def learn(self, text: str, promote: bool = True, tags=None) -> Memory:
        m = self.dp.add(self.name, text, tags=tags)
        if promote:
            self.dp.promote(m.id, self.name)
        return m

    def ask(self, question: str) -> dict:
        hits = self.dp.search(self.name, question)
        if hits and (hits[0]["score"] >= 0.25 or isinstance(self.dp, MekoLiveDatapack)):
            return {"agent": self.name, "answer": hits[0]["text"],
                    "source_memory": hits[0]["id"], "learned_by": hits[0]["agent"],
                    "reused": hits[0]["agent"] != self.name, "hits": hits}
        return {"agent": self.name, "answer": None, "hits": hits,
                "gap": "no relevant collective memory — solve once, then promote"}

def demo() -> dict:
    dp = LocalDatapack()
    coder, support, reviewer = Agent("coder", dp), Agent("support", dp), Agent("reviewer", dp)
    # Agent 1 solves a bug and promotes the fix to collective memory.
    fix = coder.learn("Bug: login loop after password reset. Root cause: stale "
                      "session cookie not invalidated. Fix: rotate session id on "
                      "reset and clear cookie. Verified in staging.",
                      tags=["auth", "bugfix"])
    coder.learn("Decision: all auth endpoints must rotate session ids on "
                "credential change (security review 2026-12).", tags=["decision"])
    # Other agents reuse it without re-solving.
    a1 = support.ask("customer stuck in login loop after password reset, what fix?")
    a2 = reviewer.ask("do auth endpoints rotate session id on credential change?")
    a3 = support.ask("how do we refund a duplicate charge?")
    # Token-efficiency proxy: context chars sent with retrieval vs full dump.
    full = sum(len(m.text) for m in dp.memories)
    retrieved = sum(len(h["text"]) for h in a1["hits"][:1])
    return {"fix_memory": fix.id, "support_reuse": a1, "reviewer_reuse": a2,
            "gap_detected": a3, "traces": dp.traces,
            "context_chars_full_dump": full, "context_chars_retrieved": retrieved,
            "context_saved_pct": round(100 * (1 - retrieved / full), 1) if full else 0}

if __name__ == "__main__":
    fn = demo_live if "--live" in sys.argv else demo
    print(json.dumps(fn(), indent=2, default=str))
