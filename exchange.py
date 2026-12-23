"""Grade an ordered, text-only MCP tools/call transcript without running tools."""
def plan(steps, calls, check):
    check(isinstance(steps,list) and 1<=len(steps)<=32, "Expected 1 to 32 MCP steps")
    requests, texts = [], []
    for step in steps:
        check(isinstance(step,dict) and set(step)=={"name","arguments","text"}
              and isinstance(step["text"],str), "Each step needs name, arguments and expected text")
        requests.append({"name":step["name"],"arguments":step["arguments"]})
        texts.append(step["text"])
    return calls(requests),texts


def compare(ref, events, calls, check, answer):
    required, expected = ref
    check(isinstance(events,list) and len(events)<=64, "Expected an array of MCP messages")
    received, requests, ids = set(), [], {}
    for msg in events:
        check(isinstance(msg,dict) and msg.get("jsonrpc")=="2.0", "Expected JSON-RPC 2.0")
        key=msg.get("id")
        check(type(key) in (int,str), "Expected an integer or string request ID")
        if "method" in msg:
            check(set(msg)=={"jsonrpc","id","method","params"} and msg["method"]=="tools/call",
                  "Expected a tools/call request")
            check(key not in ids, "Reused request ID")
            i=len(requests)
            check(i<len(required), "Extra tool call")
            requests.append(msg["params"])
            name,args=calls([msg["params"]])[0]
            tool,wanted=required[i]
            check(name==tool, f"Step {i+1} uses an unexpected tool")
            check(args["scope"]==wanted["scope"], f"Step {i+1} uses the wrong scope")
            check(args==wanted, f"Step {i+1} changes the arguments")
            ids[key]=i
        else:
            check(key in ids and key not in received, "Unmatched or duplicate reply")
            i=ids[key]
            check("error" not in msg, f"Step {i+1} returned a protocol error")
            check(set(msg)=={"jsonrpc","id","result"} and isinstance(msg["result"],dict),
                  "Malformed tool reply")
            result=msg["result"]
            check(result.get("isError",False) is False, f"Step {i+1} reported a tool error")
            check(set(result)<={"isError","content"} and
                  result.get("content")==[{"type":"text","text":expected[i]}],
                  f"Step {i+1} did not return the expected text block")
            received.add(key)
    done=len(received)
    total=len(required)
    if done==total:
        return answer(2,"Every planned request and text reply matches by ID")
    return answer(int(done>0),f"Confirmed {done}/{total} required replies",10*done/total)
