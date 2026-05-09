#!/usr/bin/env python3
"""
Analyze sentiment for a single post using Ollama.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post
from src.ai.ollama_analyzer import OllamaAnalyzer
import json
import re

def analyze_post(post_id):
    analyzer = OllamaAnalyzer()

    with get_session() as session:
        post = session.query(Post).filter(Post.id == post_id).first()
        if not post:
            print(f'Post {post_id} not found')
            return

        print(f'Found post: {post.title}')
        print(f'Current sentiment: {post.sentiment_score}')

        # Prepare text for analysis
        text_to_analyze = f'Title: {post.title}\n'
        if post.content:
            text_to_analyze += f'Content: {post.content[:2000]}'

        # Create prompt
        prompt = f"""Analyze the sentiment of this forum post.
        Provide a sentiment score from 0 to 100 (0=very negative, 50=neutral, 100=very positive).
        Consider the context - this is from a technical forum about microcontrollers and electronics.

        {text_to_analyze}

        Respond with ONLY a JSON object in this exact format:
        {{"score": 50, "label": "neutral", "reasoning": "brief explanation"}}

        Where label is one of: positive, negative, neutral"""

        print('\nQuerying Ollama...')
        result = analyzer._query_ollama(prompt)

        if result:
            json_match = re.search(r'\{.*\}', result, re.DOTALL)
            if json_match:
                sentiment_data = json.loads(json_match.group())

                # Update post
                post.sentiment_score = float(sentiment_data['score'])
                post.sentiment_label = sentiment_data.get('label', 'neutral')
                session.commit()

                print(f'\nSentiment updated successfully!')
                print(f'Score: {post.sentiment_score}')
                print(f'Label: {post.sentiment_label}')
                print(f'Reasoning: {sentiment_data.get("reasoning", "")}')
            else:
                print('Could not parse JSON response')
                print(f'Response: {result}')
        else:
            print('No response from Ollama - is it running?')
            print('Start it with: ollama serve')

if __name__ == "__main__":
    # Analyze post ID 267
    analyze_post(267)