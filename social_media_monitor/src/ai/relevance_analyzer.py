#!/usr/bin/env python3
"""
AI-powered relevance analyzer for categorizing posts into dashboards.
Uses Ollama to determine if posts are relevant to Microchip, competitors, both, or neither.
"""

import json
import requests
from typing import Dict, Optional, List
import logging

logger = logging.getLogger(__name__)

class RelevanceAnalyzer:
    """Analyze post relevance and categorize for appropriate dashboards."""
    
    def __init__(self, model_name: str = "gpt-oss:20b"):
        """Initialize the relevance analyzer."""
        self.model_name = model_name
        self.base_url = "http://localhost:11434"
        self.api_url = f"{self.base_url}/api/generate"
        
        # Define competitor companies
        self.competitors = {
            'STMicroelectronics': ['stm32', 'stm8', 'stmicro', 'st micro', 'stm32cube'],
            'Espressif': ['esp32', 'esp8266', 'esp-idf', 'espressif'],
            'Nordic': ['nrf52', 'nrf51', 'nrf24', 'nordic semi', 'nrf connect'],
            'NXP': ['lpc', 'kinetis', 'imx', 's32', 'mcuxpresso'],
            'Texas Instruments': ['msp430', 'cc2650', 'tiva', 'c2000', 'code composer'],
            'Silicon Labs': ['efm32', 'efr32', 'simplicity studio'],
            'Infineon': ['psoc', 'xmc', 'aurix', 'cypress'],
            'Renesas': ['rx', 'rl78', 'ra', 'synergy', 'e2 studio'],
            'Arduino': ['arduino uno', 'arduino mega', 'arduino nano', 'arduino ide'],
            'Raspberry Pi': ['rp2040', 'raspberry pi pico', 'rpi pico']
        }
        
        # Microchip products and tools
        self.microchip_products = {
            'MCU Families': ['pic', 'avr', 'sam', 'dspic', 'pic32', 'atmega', 'attiny'],
            'Tools': ['mplab', 'xc8', 'xc16', 'xc32', 'pickit', 'microchip studio'],
            'Technologies': ['miwi', 'lorawan', 'qtouch', 'cryptoauth']
        }
    
    def analyze_relevance(self, title: str, content: str = "") -> Dict:
        """
        Analyze a post for relevance to Microchip and competitors.
        
        Returns:
            Dict with categorization details
        """
        
        # Combine title and content for analysis
        full_text = f"{title}\n{content[:500] if content else ''}"
        
        prompt = f"""Analyze this electronics forum post and categorize it for our monitoring dashboards.

Post Title: {title}
Post Content: {content[:500] if content else '(No content)'}

Determine:
1. Is this relevant to Microchip Technology (their products, tools, or discussions)?
2. Is this relevant to Microchip's competitors (STM32, ESP32, Nordic, NXP, TI, etc.)?
3. Which specific products/companies are mentioned?
4. How relevant is this to embedded systems/microcontroller professionals? (0-100)

Competitors to check: STMicroelectronics, Espressif, Nordic, NXP, Texas Instruments, Silicon Labs, Infineon, Renesas, Arduino, Raspberry Pi

Respond in JSON format:
{{
    "dashboard_category": "microchip|competitor|both|none",
    "relevance_score": 0-100,
    "microchip_products": ["list", "of", "products"],
    "competitors_mentioned": ["list", "of", "competitors"],
    "reasoning": "brief explanation",
    "is_comparison": true/false
}}

Focus on embedded systems, microcontrollers, development tools, and related discussions."""

        try:
            payload = {
                "model": self.model_name,
                "prompt": prompt,
                "stream": False,
                # Removed "format": "json" as it can cause issues
                "options": {
                    "temperature": 0.3,  # Lower temperature for more consistent categorization
                    "top_p": 0.9,
                    "max_tokens": 300
                }
            }
            
            response = requests.post(
                self.api_url,
                json=payload,
                timeout=60  # Increased timeout for large model
            )
            
            if response.status_code == 200:
                result = response.json()
                response_text = result.get('response', '{}')
                
                # Try to extract JSON from the response
                import re
                json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
                if json_match:
                    analysis = json.loads(json_match.group())
                else:
                    analysis = {}
                
                # Validate and clean the response
                return self._validate_analysis(analysis)
            else:
                logger.error(f"Ollama API error: {response.status_code}")
                return self._default_analysis()
                
        except Exception as e:
            logger.error(f"Error analyzing relevance: {e}")
            return self._default_analysis()
    
    def _validate_analysis(self, analysis: Dict) -> Dict:
        """Validate and clean the AI analysis response."""
        
        # Ensure all required fields exist
        validated = {
            'dashboard_category': analysis.get('dashboard_category', 'none'),
            'relevance_score': float(analysis.get('relevance_score', 0)),
            'microchip_products': analysis.get('microchip_products', []),
            'competitors_mentioned': analysis.get('competitors_mentioned', []),
            'reasoning': analysis.get('reasoning', ''),
            'is_comparison': analysis.get('is_comparison', False)
        }
        
        # Validate dashboard_category
        if validated['dashboard_category'] not in ['microchip', 'competitor', 'both', 'none']:
            validated['dashboard_category'] = 'none'
        
        # Ensure relevance_score is in range
        validated['relevance_score'] = max(0, min(100, validated['relevance_score']))
        
        # Convert lists to comma-separated strings for database storage
        validated['microchip_products_str'] = ','.join(validated['microchip_products'])
        validated['competitors_mentioned_str'] = ','.join(validated['competitors_mentioned'])
        
        return validated
    
    def _default_analysis(self) -> Dict:
        """Return default analysis when AI is unavailable."""
        return {
            'dashboard_category': 'none',
            'relevance_score': 0,
            'microchip_products': [],
            'competitors_mentioned': [],
            'microchip_products_str': '',
            'competitors_mentioned_str': '',
            'reasoning': 'Analysis unavailable',
            'is_comparison': False
        }
    
    def quick_check(self, text: str) -> str:
        """Quick keyword-based check for initial filtering."""
        text_lower = text.lower()
        
        has_microchip = any(
            keyword in text_lower 
            for products in self.microchip_products.values() 
            for keyword in products
        )
        
        has_competitor = any(
            keyword in text_lower
            for keywords in self.competitors.values()
            for keyword in keywords
        )
        
        if has_microchip and has_competitor:
            return 'both'
        elif has_microchip:
            return 'microchip'
        elif has_competitor:
            return 'competitor'
        else:
            return 'none'