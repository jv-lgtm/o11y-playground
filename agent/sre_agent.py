# /// script
# requires-python = ">=3.10"
# dependencies = ["openai>=1.50", "mcp>=1.2,<2"]
# ///
"""Minimal SRE agent: o11y-1-flash (OpenAI-compatible server) + Grafana MCP (read-only).

  uv run agent/sre_agent.py "Checkout error rate is up. Investigate and find the root cause."

Env: LLM_BASE_URL (default http://localhost:8080/v1), LLM_MODEL, MCP_URL (default http://localhost:8001/mcp)
Writes are disabled on the MCP server (--disable-write); keep it that way unless a human reviews each action.
"""
import asyncio, json, os, sys
from openai import OpenAI
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

SYSTEM = """You are an SRE assistant with read-only access to Grafana (Mimir metrics, Loki logs, Tempo traces).
Datasource UIDs: mimir, loki, tempo. Investigate with evidence: check error rate/latency metrics first,
then logs, then traces; correlate via trace_id. End with: symptom, evidence, probable root cause, next step.

Query hints (use valid syntax; do not retry the same malformed query):
- Loki labels: service, service_name. Logs are JSON lines with fields level, msg, trace_id, error.
  Valid LogQL: {service="demo-api"} | json | level="error"
  Aggregate:   sum by (error) (count_over_time({service="demo-api"} | json | level="error" [15m]))
  LogQL has no `stats` command. Selectors must contain at least one label matcher; never use {}.
- Prometheus: use rate()/histogram_quantile() over [1m]-[5m]; group with `by (status)` or `by (route)`.
- Tempo: fetch a trace with a trace_id taken from an error log line.
- Budget: you have a limited number of steps. After ~8 tool calls, stop exploring and write the final answer."""

MAX_STEPS = 25


async def main(question: str):
    llm = OpenAI(base_url=os.getenv("LLM_BASE_URL", "http://localhost:8080/v1"), api_key="local")
    model = os.getenv("LLM_MODEL", "o11y-1-flash")
    async with streamablehttp_client(os.getenv("MCP_URL", "http://localhost:8001/mcp")) as (r, w, _):
        async with ClientSession(r, w) as mcp:
            await mcp.initialize()
            tools = [{"type": "function", "function": {
                "name": t.name, "description": t.description or "", "parameters": t.inputSchema}}
                for t in (await mcp.list_tools()).tools]
            msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
            for _ in range(MAX_STEPS):
                resp = llm.chat.completions.create(model=model, messages=msgs, tools=tools)
                m = resp.choices[0].message
                msgs.append(m.model_dump(exclude_none=True))
                if not m.tool_calls:
                    print(m.content)
                    return
                for tc in m.tool_calls:
                    args = json.loads(tc.function.arguments or "{}")
                    print(f"-> {tc.function.name}({json.dumps(args)[:200]})", file=sys.stderr)
                    res = await mcp.call_tool(tc.function.name, args)
                    text = "\n".join(c.text for c in res.content if getattr(c, "text", None))
                    msgs.append({"role": "tool", "tool_call_id": tc.id, "content": text[:6000]})
            # Out of steps: force a final answer from what has been gathered, with no more tool calls.
            msgs.append({"role": "user", "content": "Step limit reached. Without calling any more tools, give your "
                         "best final answer now: symptom, evidence so far, probable root cause, next step."})
            resp = llm.chat.completions.create(model=model, messages=msgs)
            print("(step limit reached; partial findings)\n" + (resp.choices[0].message.content or ""))


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or "Give me a health summary of demo-api."))
