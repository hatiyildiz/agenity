# Runs inside the container of an agent, with what the agent has: its address of the tool port and its own credential.
CALL = '''import json, os, sys, urllib.request
u = os.environ.get("CHEPHERD_AGENT_MCP_URL") or os.environ["CHEPHERD_MCP_URL"].replace("ws://", "http://").removesuffix("/ws")
b = {"jsonrpc": "2.0", "id": 1, "method": sys.argv[1]}
q = urllib.request.Request(u, data=json.dumps(b).encode(), headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": "Bearer " + os.environ["CHEPHERD_TOKEN"], "X-Chepherd-Agent": os.environ["CHEPHERD_AGENT_NAME"]})
print(len(json.load(urllib.request.urlopen(q, timeout=20))["result"]["tools"]))
'''
