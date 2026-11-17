"""Small, sanitized endpoint checks; credentials are supplied only via environment."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

PROFILE = Path('C:/Users/User/.openclaw-shadow-clean-20261111/openclaw.json')
provider = json.loads(PROFILE.read_text(encoding='utf-8-sig'))['models']['providers']['shadow-foundry']
key = os.environ['SHADOW_FOUNDRY_KEY']
headers = {'Content-Type': 'application/json', 'api-key': key,
           'Ocp-Apim-Subscription-Key': key, 'Authorization': 'Bearer ' + key}


def probe(model):
    body = {'model': model, 'messages': [{'role': 'user', 'content': 'Reply only OK.'}],
            'max_completion_tokens': 64}
    if model == 'gpt-6.1-sol':
        body['reasoning_effort'] = 'low'
        body['max_completion_tokens'] = 256
    for attempt in range(2):
        request = Request(provider['baseUrl'].rstrip('/') + '/chat/completions',
                          data=json.dumps(body).encode(), headers=headers)
        try:
            with urlopen(request, timeout=50) as response:
                result = json.load(response)
            message = result.get('choices', [{}])[0].get('message', {})
            return {'deployment': model, 'status': 200, 'returned_model': result.get('model'),
                    'usage': result.get('usage'), 'nonempty_content': bool(message.get('content'))}
        except HTTPError as error:
            try:
                result = json.loads(error.read())
                detail = result.get('error', result)
                text = detail.get('message', '') if isinstance(detail, dict) else ''
                code = detail.get('code') if isinstance(detail, dict) else None
            except Exception:
                text, code = 'unparsed response', None
            if attempt == 0 and error.code == 400 and 'max_completion_tokens' in text:
                body['max_tokens'] = body.pop('max_completion_tokens')
                continue
            return {'deployment': model, 'status': error.code, 'error_code': code,
                    'message': text.replace(key, '[REDACTED]')[:350]}
        except Exception as error:
            return {'deployment': model, 'status': 'transport_error', 'error': type(error).__name__}


with ThreadPoolExecutor(max_workers=3) as pool:
    results = list(pool.map(probe, ['gpt-6.1-sol', 'DeepSeek-V4.1-Flash', 'Kimi-K3.1-Pro']))
output = Path(__file__).with_name('foundry-authenticated-model-smoke-sanitized.json')
output.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
print(json.dumps(results))
