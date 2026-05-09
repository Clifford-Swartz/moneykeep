#!/usr/bin/env python3
"""Test Ollama gpt-oss:20b model."""

import requests
import json

# Test the model with a simple prompt
prompt = """Analyze this technical forum discussion and provide a structured analysis.

Post Title: How to configure UART on i.MX8

Instructions:
- For SENTIMENT_SCORE, provide a number from 0-100

Provide analysis in this exact format:
SENTIMENT_SCORE: [0-100 number]
CATEGORY: [hardware/software/general]

Answer:"""

payload = {
    'model': 'gpt-oss:20b',
    'prompt': prompt,
    'stream': False,
    'options': {
        'temperature': 0.3,
        'num_predict': 800
    }
}

print('Testing Ollama with gpt-oss:20b...')
print('Prompt length:', len(prompt))
print()

response = requests.post(
    'http://localhost:11434/api/generate',
    json=payload,
    timeout=300
)

result = response.json()
print('Response keys:', result.keys())
print('Response field:', repr(result.get('response', '')))
if result.get('thinking'):
    print('Thinking field (first 100 chars):', result.get('thinking', '')[:100])
print('Done:', result.get('done'))
print('Done reason:', result.get('done_reason'))

# Check if response is empty but thinking is not
if not result.get('response') and result.get('thinking'):
    print('\n⚠️  Model is returning thoughts but no response!')
    print('This is the gpt-oss:20b "thinking mode" issue.')