import json, sys
with open('tmp/feishu-create-r2-result.json', 'r', encoding='utf-8') as f:
    raw = f.read()

# find record_id and parse what we can
import re
m = re.search(r'"record_id":\s*"([^"]+)"', raw)
if m:
    print('record_id:', m.group(1))
# fields
print('code:', re.search(r'"code":\s*(\d+)', raw).group(1))
print('msg:', re.search(r'"msg":\s*"([^"]+)"', raw).group(1))

# Extract 不满意原因 length
m = re.search(r'"\\u4e0d\\u6ee1\\u610f\\u539f\\u56e0":"((?:[^"\\]|\\.)*)"', raw)
if m:
    s = m.group(1)
    print('不满意原因 raw length:', len(s))
    # Decode \u escapes
    decoded = json.loads('"' + s + '"')
    print('decoded length:', len(decoded))
    print('---')
    print(decoded)
