#!/usr/bin/env python3
"""
Comprehensive AI analyzer using Ollama for deep post analysis.
Analyzes post title, content, and comments for better insights.
"""

import requests
import logging
from typing import Dict, List, Optional
import re

logger = logging.getLogger(__name__)

class ComprehensiveOllamaAnalyzer:
    """Comprehensive Ollama analyzer for full post analysis."""
    
    def __init__(self, model_name: str = "gpt-oss:20b"):
        """Initialize analyzer."""
        self.model_name = model_name
        self.api_url = "http://localhost:11434/api/generate"
        self.available = self._check_availability()
    
    def _check_availability(self) -> bool:
        """Check if Ollama is available."""
        try:
            response = requests.get("http://localhost:11434/api/tags", timeout=2)
            return response.status_code == 200
        except:
            logger.warning("Ollama not available")
            return False
    
    def analyze_full_post(self, title: str, content: Optional[str] = None, 
                         comments: Optional[List[Dict]] = None) -> Dict:
        """
        Comprehensive analysis of a forum post including all content.
        
        Args:
            title: Post title
            content: Post body/content
            comments: List of comment dictionaries with 'author' and 'content'
            
        Returns:
            Comprehensive analysis results
        """
        if not self.available:
            return self._default_analysis()
        
        # Combine all text for analysis
        full_text = self._prepare_text(title, content, comments)
        
        # Truncate if too long (keep first 2000 chars for title/content, 1000 for comments)
        if len(full_text) > 3000:
            full_text = full_text[:3000] + "..."
        
        try:
            # Comprehensive analysis prompt with better content handling
            content_for_prompt = content[:2000] if content else ""
            
            prompt = f"""Analyze this technical forum discussion and provide a structured analysis.

Post Title: {title}
{f'Post Content: {content_for_prompt}' if content_for_prompt else ''}
{f'Comments ({len(comments)}): {self._format_comments(comments[:5])}' if comments else ''}

Instructions:
- Read the ACTUAL CONTENT to understand the real issue, not just the title
- The MAIN_ISSUE should summarize what the user is actually asking for based on the content
- Determine STATUS based on whether comments contain a working solution
- Set PRIORITY based on urgency expressed in the content
- For SENTIMENT_SCORE, provide a number from 0-100 where:
  * 0-20 = very negative (serious problems, frustration, failures)
  * 21-40 = negative (issues, difficulties, complaints)
  * 41-60 = neutral (technical questions, information seeking)
  * 61-80 = positive (progress, partial success, helpful)
  * 81-100 = very positive (solutions found, success, gratitude)

Provide analysis in this exact format (be concise and specific):
SENTIMENT_SCORE: [0-100 number based on overall tone and content]
CATEGORY: [hardware/software/general]
TYPE: [question/problem/discussion/solution/announcement]
PRIORITY: [urgent/high/normal/low]
STATUS: [resolved/ongoing/unanswered]
MAIN_ISSUE: [one sentence summarizing the ACTUAL problem/question from the content, not just repeating the title]
PRODUCTS: [comma-separated list of any electronic/semiconductor products mentioned (chips, boards, modules)]
TECHNICAL_AREAS: [comma-separated: uart,spi,i2c,usb,adc,pwm,interrupt,bootloader,power,pcb,wifi,ble,etc]

Answer:"""
            
            response = self._query_ollama(prompt, max_tokens=800)  # Increased for comprehensive output
            
            if response:
                return self._parse_comprehensive_response(response, title, content, comments)
            
        except Exception as e:
            logger.error(f"Comprehensive analysis error: {e}")
        
        # Fallback to simple analysis
        return self._fallback_analysis(title, content, comments)
    
    def _prepare_text(self, title: str, content: Optional[str], 
                     comments: Optional[List[Dict]]) -> str:
        """Prepare combined text for analysis."""
        parts = [title]
        
        if content:
            # Clean HTML/markdown if present
            clean_content = re.sub(r'<[^>]+>', '', content)
            clean_content = re.sub(r'\[.*?\]\(.*?\)', '', clean_content)
            parts.append(clean_content[:1500])
        
        if comments:
            for comment in comments[:5]:  # Analyze first 5 comments
                if isinstance(comment, dict) and 'content' in comment:
                    parts.append(comment['content'][:200])
        
        return " ".join(parts)
    
    def _format_comments(self, comments: List[Dict]) -> str:
        """Format comments for prompt."""
        formatted = []
        for i, comment in enumerate(comments[:5], 1):
            if isinstance(comment, dict):
                author = comment.get('author', 'Unknown')
                content = comment.get('content', '')[:200]
                formatted.append(f"Comment {i} by {author}: {content}")
        return "\n".join(formatted)
    
    def _query_ollama(self, prompt: str, max_tokens: int = 500) -> Optional[str]:
        """Query Ollama with prompt."""
        try:
            payload = {
                "model": self.model_name,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.3,
                    "num_predict": max_tokens,
                    # Removed stop tokens to allow gpt-oss:20b to complete
                }
            }
            
            response = requests.post(
                self.api_url,
                json=payload,
                timeout=300  # 5 minutes for comprehensive analysis with gpt-oss:20b
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get("response", "").strip()
                
        except requests.Timeout:
            logger.warning("Ollama query timeout")
        except Exception as e:
            logger.error(f"Query error: {e}")
        
        return None
    
    def _parse_comprehensive_response(self, response: str, title: str, 
                                     content: Optional[str], 
                                     comments: Optional[List[Dict]]) -> Dict:
        """Parse the structured response from Ollama."""
        result = {
            "sentiment": "neutral",
            "sentiment_score": 50,
            "category": "general",
            "problem_type": "discussion",
            "priority": "normal",
            "status": "ongoing",
            "main_issue": title[:100],
            "products": [],
            "technical_areas": [],
            "has_solution": False,
            "comment_count": len(comments) if comments else 0,
            "analyzer_model": self.model_name
        }

        # Parse each line of the response
        for line in response.split('\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                key = key.strip().upper()
                value = value.strip()

                if key == 'SENTIMENT_SCORE':
                    try:
                        score = float(value)
                        result['sentiment_score'] = min(100, max(0, score))  # Clamp to 0-100
                        # Derive sentiment label from score
                        if score <= 20:
                            result['sentiment'] = 'very_negative'
                        elif score <= 40:
                            result['sentiment'] = 'negative'
                        elif score <= 60:
                            result['sentiment'] = 'neutral'
                        elif score <= 80:
                            result['sentiment'] = 'positive'
                        else:
                            result['sentiment'] = 'very_positive'
                    except:
                        result['sentiment_score'] = 50
                        result['sentiment'] = 'neutral'
                elif key == 'CATEGORY':
                    result['category'] = value.lower()
                elif key == 'TYPE':
                    result['problem_type'] = value.lower()
                elif key == 'PRIORITY':
                    result['priority'] = value.lower()
                elif key == 'STATUS':
                    result['status'] = value.lower()
                    result['has_solution'] = value.lower() == 'resolved'
                elif key == 'MAIN_ISSUE':
                    result['main_issue'] = value
                elif key == 'PRODUCTS':
                    # Extract products and add any found in text
                    products = [p.strip() for p in value.split(',') if p.strip()]
                    products.extend(self._extract_products(title + " " + (content or "")))
                    result['products'] = list(set(products))[:10]  # Unique, max 10
                elif key == 'TECHNICAL_AREAS':
                    areas = [a.strip().lower() for a in value.split(',') if a.strip()]
                    result['technical_areas'] = areas[:10]  # Max 10
        
        return result
    
    def _extract_products(self, text: str) -> List[str]:
        """Extract Microchip product mentions from text."""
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
        return products[:10]  # Limit to 10 products
    
    def _fallback_analysis(self, title: str, content: Optional[str], 
                          comments: Optional[List[Dict]]) -> Dict:
        """Fallback analysis using keywords when Ollama fails."""
        combined_text = (title + " " + (content or "")).lower()
        
        # Determine sentiment from keywords
        negative_words = ['not working', 'error', 'fail', 'crash', 'problem', 
                         'issue', 'broken', 'help', "can't", "won't", "doesn't",
                         'stuck', 'confused', 'frustrated']
        positive_words = ['working', 'success', 'solved', 'fixed', 'great',
                         'perfect', 'excellent', 'thanks', 'works', 'resolved']
        
        neg_count = sum(1 for word in negative_words if word in combined_text)
        pos_count = sum(1 for word in positive_words if word in combined_text)
        
        # Check if solution found in comments
        has_solution = False
        if comments:
            for comment in comments:
                comment_text = comment.get('content', '').lower()
                if any(word in comment_text for word in ['solved', 'fixed', 'works now', 'thank you']):
                    has_solution = True
                    break
        
        sentiment = "negative"
        if has_solution or pos_count > neg_count:
            sentiment = "positive"
        elif pos_count == neg_count:
            sentiment = "neutral"
        
        # Detect category
        category = "general"
        if any(word in combined_text for word in ['uart', 'spi', 'i2c', 'usb', 'adc', 'pwm', 'pin', 'voltage', 'circuit', 'pcb']):
            category = "hardware"
        elif any(word in combined_text for word in ['code', 'program', 'software', 'ide', 'compiler', 'debug', 'library']):
            category = "software"
        
        # Detect type
        problem_type = "discussion"
        if '?' in title or any(word in combined_text for word in ['how', 'what', 'why', 'help']):
            problem_type = "question"
        elif any(word in combined_text for word in ['error', 'problem', 'issue', 'not working']):
            problem_type = "problem"
        elif has_solution:
            problem_type = "solution"
        
        return {
            "sentiment": sentiment,
            "category": category,
            "problem_type": problem_type,
            "priority": "high" if "urgent" in combined_text or "asap" in combined_text else "normal",
            "status": "resolved" if has_solution else "ongoing",
            "main_issue": title[:100],
            "products": self._extract_products(title + " " + (content or "")),
            "technical_areas": self._detect_technical_areas(combined_text),
            "has_solution": has_solution,
            "comment_count": len(comments) if comments else 0,
            "analyzer_model": "keyword-based"
        }
    
    def _detect_technical_areas(self, text: str) -> List[str]:
        """Detect technical areas mentioned in text."""
        areas = []
        tech_keywords = {
            'uart': ['uart', 'serial', 'rs232', 'rs485'],
            'spi': ['spi', 'mosi', 'miso', 'sclk'],
            'i2c': ['i2c', 'twi', 'scl', 'sda'],
            'usb': ['usb', 'hid', 'cdc', 'mass storage'],
            'adc': ['adc', 'analog', 'conversion', 'sampling'],
            'pwm': ['pwm', 'pulse width'],
            'interrupt': ['interrupt', 'isr', 'irq'],
            'timer': ['timer', 'counter', 'rtc'],
            'bootloader': ['bootloader', 'bootload', 'firmware update'],
            'power': ['power', 'sleep', 'low power', 'battery'],
            'pcb': ['pcb', 'layout', 'routing', 'gerber'],
            'debugging': ['debug', 'jtag', 'swd', 'pickit']
        }
        
        for area, keywords in tech_keywords.items():
            if any(kw in text for kw in keywords):
                areas.append(area)
        
        return areas[:10]  # Limit to 10 areas
    
    def _default_analysis(self) -> Dict:
        """Default analysis when Ollama is not available."""
        return {
            "sentiment": "neutral",
            "category": "general",
            "problem_type": "discussion",
            "priority": "normal",
            "status": "ongoing",
            "main_issue": "Unable to analyze",
            "products": [],
            "technical_areas": [],
            "has_solution": False,
            "comment_count": 0,
            "analyzer_model": "unavailable"
        }