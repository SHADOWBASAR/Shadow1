import json

def check(cid):
    path = f'C:/Users/User/.gemini/antigravity/brain/{cid}/.system_generated/logs/transcript.jsonl'
    try:
        with open(path, 'r', encoding='utf-8') as f:
            lines = [json.loads(l) for l in f]
        print(f"=== Agent {cid}: {len(lines)} lines ===")
        for l in lines[-3:]:
            idx = l.get('step_index')
            t = l.get('type')
            print(f"Step {idx} ({t})")
            if 'tool_calls' in l:
                for tc in l['tool_calls']:
                    print(f"  Tool: {tc.get('name')}, Args: {tc.get('args')}")
            if 'thinking' in l and l['thinking']:
                print(f"  Thinking: {l['thinking'][:200]}...")
            if 'content' in l and l['content']:
                print(f"  Content: {str(l['content'])[:200]}...")
    except Exception as e:
        print(f"Error reading {cid}: {e}")

check('1f54cccf-5d25-4f3b-acfc-1032c78594c5')
check('7d629863-2716-4ef6-b2e7-576ac5b67f19')
