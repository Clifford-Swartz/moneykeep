#!/usr/bin/env python3
"""
AI analysis module using Ollama for post analysis.
Analyzes Microchip-related posts for sentiment, issues, and insights.
"""

import json
import requests
from typing import Dict, List, Optional
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class OllamaAnalyzer:
    """Analyze posts using local Ollama model."""
    
    def __init__(self, model_name: str = "gpt-oss:20b"):
        """
        Initialize Ollama analyzer.
        
        Args:
            model_name: Name of the Ollama model to use (default: gpt-oss:20b for better quality)
        """
        self.model_name = model_name
        self.base_url = "http://localhost:11434"
        self.api_url = f"{self.base_url}/api/generate"
        
        # Test connection
        if not self._test_connection():
            logger.warning("Ollama not available - AI analysis disabled")
    
    def _test_connection(self) -> bool:
        """Test if Ollama is running."""
        try:
            response = requests.get(f"{self.base_url}/api/tags")
            return response.status_code == 200
        except:
            return False
    
    def analyze_post(self, title: str, content: str = "") -> Dict:
        """
        Analyze a single post.
        
        Args:
            title: Post title
            content: Post content (optional)
            
        Returns:
            Analysis dictionary
        """
        try:
            # Combine title and content
            text = title
            if content:
                text += f"\n\n{content[:500]}"  # Limit content length
            
            # Create analysis prompt
            prompt = f"""Analyze this Microchip microcontroller forum post and provide a JSON response:

Post: {text}

Respond with ONLY valid JSON in this format:
{{
    "sentiment": "positive/negative/neutral",
    "problem_type": "hardware/software/configuration/question/discussion",
    "microchip_products": ["list", "of", "mentioned", "products"],
    "technical_issues": ["list", "of", "technical", "issues"],
    "summary": "one sentence summary",
    "urgency": "high/medium/low",
    "solved": "yes/no/unknown"
}}"""
            
            # Send to Ollama
            response = self._query_ollama(prompt)
            
            if response:
                try:
                    # Parse JSON response
                    analysis = json.loads(response)
                    return analysis
                except json.JSONDecodeError:
                    # Try to extract JSON from response
                    import re
                    json_match = re.search(r'\{.*\}', response, re.DOTALL)
                    if json_match:
                        try:
                            analysis = json.loads(json_match.group())
                            return analysis
                        except:
                            pass
            
            # Return default if parsing fails
            return self._default_analysis()
            
        except Exception as e:
            logger.error(f"Error analyzing post: {e}")
            return self._default_analysis()
    
    def _query_ollama(self, prompt: str) -> Optional[str]:
        """
        Query Ollama API.
        
        Args:
            prompt: The prompt to send
            
        Returns:
            Response text or None
        """
        try:
            payload = {
                "model": self.model_name,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.3,  # Lower temperature for more consistent output
                    "top_p": 0.9
                }
            }
            
            response = requests.post(
                self.api_url,
                json=payload,
                timeout=120  # Increased timeout to 120 seconds for 20B model
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get("response", "")
            
        except Exception as e:
            logger.error(f"Ollama query failed: {e}")
        
        return None
    
    def _default_analysis(self) -> Dict:
        """Return default analysis when AI is unavailable."""
        return {
            "sentiment": "neutral",
            "problem_type": "unknown",
            "microchip_products": [],
            "technical_issues": [],
            "summary": "Analysis unavailable",
            "urgency": "medium",
            "solved": "unknown"
        }
    
    def batch_analyze(self, posts: List[Dict]) -> List[Dict]:
        """
        Analyze multiple posts.
        
        Args:
            posts: List of post dictionaries with 'title' and optionally 'content'
            
        Returns:
            List of analysis results
        """
        results = []
        
        for i, post in enumerate(posts):
            logger.info(f"Analyzing post {i+1}/{len(posts)}")
            
            analysis = self.analyze_post(
                title=post.get('title', ''),
                content=post.get('content', '')
            )
            
            # Add post ID if available
            if 'id' in post:
                analysis['post_id'] = post['id']
            
            results.append(analysis)
        
        return results
    
    def generate_insights(self, analyses: List[Dict]) -> Dict:
        """
        Generate insights from multiple analyses.
        
        Args:
            analyses: List of analysis dictionaries
            
        Returns:
            Insights dictionary
        """
        if not analyses:
            return {}
        
        # Aggregate data
        sentiments = [a.get('sentiment', 'neutral') for a in analyses]
        problem_types = [a.get('problem_type', 'unknown') for a in analyses]
        all_products = []
        all_issues = []
        urgency_counts = {'high': 0, 'medium': 0, 'low': 0}
        
        for analysis in analyses:
            all_products.extend(analysis.get('microchip_products', []))
            all_issues.extend(analysis.get('technical_issues', []))
            urgency = analysis.get('urgency', 'medium')
            if urgency in urgency_counts:
                urgency_counts[urgency] += 1
        
        # Count occurrences
        from collections import Counter
        sentiment_counts = Counter(sentiments)
        problem_counts = Counter(problem_types)
        product_counts = Counter(all_products)
        issue_counts = Counter(all_issues)
        
        insights = {
            "total_posts": len(analyses),
            "sentiment_distribution": dict(sentiment_counts),
            "problem_type_distribution": dict(problem_counts),
            "top_products": dict(product_counts.most_common(10)),
            "top_issues": dict(issue_counts.most_common(10)),
            "urgency_distribution": urgency_counts,
            "sentiment_score": self._calculate_sentiment_score(sentiment_counts),
            "timestamp": datetime.utcnow().isoformat()
        }
        
        return insights
    
    def _calculate_sentiment_score(self, sentiment_counts: Dict) -> float:
        """
        Calculate overall sentiment score (-1 to 1).
        
        Args:
            sentiment_counts: Counter of sentiments
            
        Returns:
            Sentiment score
        """
        total = sum(sentiment_counts.values())
        if total == 0:
            return 0.0
        
        positive = sentiment_counts.get('positive', 0)
        negative = sentiment_counts.get('negative', 0)
        neutral = sentiment_counts.get('neutral', 0)
        
        # Calculate weighted score
        score = (positive - negative) / total
        return round(score, 2)
    
    def identify_trending_issues(self, posts: List[Dict], time_window_hours: int = 24) -> List[str]:
        """
        Identify trending issues in recent posts.
        
        Args:
            posts: List of posts with timestamps
            time_window_hours: Time window to consider
            
        Returns:
            List of trending issues
        """
        try:
            # Filter recent posts
            from datetime import timedelta
            cutoff = datetime.utcnow() - timedelta(hours=time_window_hours)
            
            recent_posts = []
            for post in posts:
                if 'posted_at' in post:
                    post_time = post['posted_at']
                    if isinstance(post_time, str):
                        post_time = datetime.fromisoformat(post_time.replace('Z', '+00:00'))
                    if post_time >= cutoff:
                        recent_posts.append(post)
            
            if not recent_posts:
                return []
            
            # Analyze recent posts
            analyses = self.batch_analyze(recent_posts)
            
            # Extract issues
            all_issues = []
            for analysis in analyses:
                all_issues.extend(analysis.get('technical_issues', []))
            
            # Count and return top issues
            from collections import Counter
            issue_counts = Counter(all_issues)
            
            trending = []
            for issue, count in issue_counts.most_common(5):
                if count >= 2:  # At least 2 mentions
                    trending.append(f"{issue} ({count} mentions)")
            
            return trending
            
        except Exception as e:
            logger.error(f"Error identifying trends: {e}")
            return []


def test_analyzer():
    """Test the Ollama analyzer."""
    analyzer = OllamaAnalyzer()
    
    # Test single post analysis
    test_post = {
        "title": "PIC18F4550 USB not enumerating on Windows 11",
        "content": "I'm having issues with my PIC18F4550 USB device. It works fine on Windows 10 but fails to enumerate on Windows 11. Using MPLAB X IDE v6.0 with XC8 compiler."
    }
    
    print("Analyzing test post...")
    result = analyzer.analyze_post(test_post["title"], test_post["content"])
    
    print("\nAnalysis Result:")
    print(json.dumps(result, indent=2))
    
    # Test batch analysis
    test_posts = [
        {"id": 1, "title": "ATmega328P ADC reading incorrect values"},
        {"id": 2, "title": "Successfully implemented I2C on PIC32MX"},
        {"id": 3, "title": "MPLAB X IDE crashes when debugging"},
    ]
    
    print("\n\nBatch Analysis:")
    results = analyzer.batch_analyze(test_posts)
    
    for result in results:
        print(f"\nPost {result.get('post_id')}:")
        print(f"  Sentiment: {result.get('sentiment')}")
        print(f"  Type: {result.get('problem_type')}")
        print(f"  Summary: {result.get('summary')}")
    
    # Generate insights
    print("\n\nInsights:")
    insights = analyzer.generate_insights(results)
    print(json.dumps(insights, indent=2))


if __name__ == "__main__":
    test_analyzer()