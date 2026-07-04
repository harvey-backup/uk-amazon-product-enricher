#!/usr/bin/env python3
"""Deploy the Uk Amazon Product Enricher actor to Apify and trigger a build.

Uses the API key from hermes-pass for security.
"""
import json
import subprocess
import sys
from apify_client import ApifyClient

def get_api_key():
    result = subprocess.run(
        [sys.executable, '/home/harvey/.hermes/bin/hermes-pass.py', 'get', 'apify-api-key'],
        capture_output=True, text=True
    )
    key = result.stdout.strip()
    if not key:
        print("ERROR: Apify API key not found. Run: python3 ~/.hermes/bin/hermes-pass.py add apify-api-key", file=sys.stderr)
        sys.exit(1)
    return key

API_KEY = get_api_key()
ACTOR_ID = 'UtEDIjX9e2ozjtsD5'
BASE = '/home/harvey/apify-actors/uk-amazon-enricher'

client = ApifyClient(API_KEY)

source_files = [
    {'name': 'src/main.py', 'content': open(f'{BASE}/src/main.py').read()},
    {'name': 'src/__main__.py', 'content': open(f'{BASE}/src/__main__.py').read()},
    {'name': 'requirements.txt', 'content': open(f'{BASE}/requirements.txt').read()},
    {'name': 'Dockerfile', 'content': open(f'{BASE}/Dockerfile').read()},
    {'name': '.actor/actor.json', 'content': open(f'{BASE}/.actor/actor.json').read()},
    {'name': 'input_schema.json', 'content': open(f'{BASE}/input_schema.json').read()},
]

print(f'Uploading {len(source_files)} source files...')

version = client.actor(ACTOR_ID).version('0.1').update(
    source_type='SOURCE_FILES',
    source_files=source_files,
    build_tag='latest',
)
print(f'Version {version.version_number} updated')

build = client.actor(ACTOR_ID).build(version_number='0.1', wait_for_finish=180)
print(f'Build {build.id}: {build.status}')

if build.status == 'SUCCEEDED':
    print('Deploy successful!')
else:
    print('Build failed — check Apify Console for details')
    sys.exit(1)
