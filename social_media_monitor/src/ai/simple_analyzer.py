#!/usr/bin/env python3
"""
Simplified AI analyzer using Ollama for quick categorization.
Optimized for speed with the gpt-oss:20b model.
"""

import requests
import logging
from typing import Dict, Optional
import re

logger = logging.getLogger(__name__)

class SimpleOllamaAnalyzer:
    """Simple and fast Ollama analyzer for posts."""
    
    def __init__(self, model_name: str = "gpt-oss:20b"):
        """Initialize analyzer with gpt-oss:20b for detailed analysis."""
        self.model_name = model_name
        self.api_url = "http://localhost:11434/api/generate"
        self.available = self._check_availability()
    
    def _check_availability(self) -> bool:
        """Check if Ollama is available."""
        try:
            response = requests.get("http://localhost:11434/api/tags", timeout=5)
            return response.status_code == 200
        except:
            logger.warning("Ollama not available")
            return False
    
    def categorize_post(self, title: str) -> Dict:
        """
        Quick categorization of a post.
        
        Args:
            title: Post title
            
        Returns:
            Categorization dict
        """
        if not self.available or not title:
            return self._default_category()
        
        try:
            # Simple prompt for quick response
            prompt = f"""Categorize this Microchip forum post. Reply with exactly 3 words separated by commas:
1st word: hardware/software/general
2nd word: question/problem/discussion
3rd word: urgent/normal/low

Post: {title[:200]}

Answer:"""
            
            response = self._quick_query(prompt)
            
            if response:
                # Parse response
                parts = response.lower().strip().split(',')
                if len(parts) >= 3:
                    return {
                        "category": parts[0].strip(),
                        "type": parts[1].strip(),
                        "priority": parts[2].strip()
                    }
            
            return self._default_category()
            
        except Exception as e:
            logger.error(f"Categorization error: {e}")
            return self._default_category()
    
    def extract_products(self, text: str) -> list:
        """
        Extract Microchip product mentions from text.
        
        Args:
            text: Text to analyze
            
        Returns:
            List of products mentioned
        """
        products = []
        
        # Common Microchip product patterns
        patterns = [
            r'PIC\d+[A-Z]*\d*',  # PIC16F877A, PIC32MX, etc.
            r'dsPIC\d+[A-Z]*\d*',  # dsPIC33
            r'ATmega\d+[A-Z]*',  # ATmega328P
            r'ATtiny\d+',  # ATtiny85
            r'SAM[A-Z]\d+',  # SAMD21
            r'AT\d+[A-Z]+\d*',  # ATECC608
            r'MCP\d+',  # MCP3008
            r'MPLAB\s+X?',  # MPLAB X
            r'XC\d+',  # XC8, XC16, XC32
            r'PICkit\s*\d',  # PICkit 3
        ]
        
        text_upper = text.upper()
        for pattern in patterns:
            matches = re.findall(pattern, text_upper)
            products.extend(matches)
        
        # Remove duplicates and clean
        products = list(set(products))
        return products[:5]  # Limit to 5 products
    
    def _quick_query(self, prompt: str, max_tokens: int = 100) -> Optional[str]:
        """
        Quick query to Ollama with short timeout.
        
        Args:
            prompt: The prompt
            max_tokens: Max response tokens
            
        Returns:
            Response or None
        """
        try:
            payload = {
                "model": self.model_name,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "num_predict": max_tokens,
                    # Removed stop tokens to allow proper responses
                }
            }
            
            response = requests.post(
                self.api_url,
                json=payload,
                timeout=30  # Increased timeout for 20b model
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get("response", "").strip()
                
        except requests.Timeout:
            logger.warning("Ollama query timeout")
        except Exception as e:
            logger.error(f"Query error: {e}")
        
        return None
    
    def _default_category(self) -> Dict:
        """Default categorization."""
        return {
            "category": "general",
            "type": "discussion",
            "priority": "normal"
        }
    
    def analyze_sentiment(self, title: str) -> str:
        """
        Quick sentiment analysis using Ollama.

        Args:
            title: Post title

        Returns:
            Sentiment: positive/negative/neutral
        """
        if not self.available or not title:
            return "neutral"

        try:
            # Use Ollama for sentiment analysis
            prompt = f"""Analyze the sentiment of this forum post title. Reply with exactly one word: positive, negative, or neutral.

Post: {title[:200]}

Answer:"""

            response = self._quick_query(prompt, max_tokens=100)

            if response:
                sentiment = response.lower().strip()
                if sentiment in ['positive', 'negative', 'neutral']:
                    return sentiment

            # Fallback to keyword-based sentiment if Ollama fails
            negative_words = ['not working', 'error', 'fail', 'crash', 'problem',
                              'issue', 'broken', 'help', "can't", "won't", "doesn't"]
            positive_words = ['working', 'success', 'solved', 'fixed', 'great',
                             'perfect', 'excellent', 'thanks']

            title_lower = title.lower()

            neg_count = sum(1 for word in negative_words if word in title_lower)
            pos_count = sum(1 for word in positive_words if word in title_lower)

            if neg_count > pos_count:
                return "negative"
            elif pos_count > neg_count:
                return "positive"
            else:
                return "neutral"

        except Exception as e:
            logger.error(f"Sentiment analysis error: {e}")
            return "neutral"