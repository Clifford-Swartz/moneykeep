import json
import re
import time
import requests
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, asdict
from enum import Enum
import ollama
from tenacity import retry, stop_after_attempt, wait_exponential

from ..database.database import get_session
from ..database.models import Post, Comment, AnalysisResult, TrendingTopic
from ..utils.config import get_config
from ..utils.logger import get_logger
from .content_processor import ContentProcessor

logger = get_logger(__name__)

class AnalysisType(Enum):
    """Types of LLM analysis."""
    SUMMARY = "summary"
    SENTIMENT = "sentiment"
    TECHNICAL = "technical"
    BUSINESS_INSIGHTS = "business_insights"
    PROBLEM_SOLUTION = "problem_solution"
    COMPONENT_RECOMMENDATION = "component_recommendation"
    TREND_ANALYSIS = "trend_analysis"

@dataclass
class LLMResponse:
    """Structured LLM response."""
    analysis_type: AnalysisType
    content: str
    structured_data: Dict[str, Any]
    confidence: float
    processing_time: float
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0

class PromptTemplates:
    """Specialized prompts for electronics content analysis."""
    
    SUMMARY = """You are an expert in electronics and embedded systems. Analyze this discussion from {platform} and provide a concise summary.

Title: {title}
Content: {content}

Provide a summary that includes:
1. Main topic or problem discussed
2. Key technical points mentioned
3. Solutions or recommendations provided
4. Overall discussion quality

Format your response as JSON:
{{
    "topic": "main topic",
    "problem": "problem description if any",
    "key_points": ["point1", "point2"],
    "solutions": ["solution1", "solution2"],
    "quality_score": 0-10,
    "summary": "2-3 sentence summary"
}}"""

    SENTIMENT = """Analyze the sentiment and tone of this electronics discussion.

Title: {title}
Content: {content}
Comments: {comments}

Evaluate:
1. Overall sentiment (positive/negative/neutral)
2. Sentiment score from 0-100 (0=very negative, 50=neutral, 100=very positive)
3. Helpfulness level
4. Technical expertise demonstrated
5. Community engagement quality

Format your response as JSON:
{{
    "overall_sentiment": "positive/negative/neutral",
    "sentiment_score": 0-100,
    "helpfulness": 0-10,
    "expertise_level": "beginner/intermediate/expert",
    "toxicity": 0-10,
    "constructiveness": 0-10,
    "key_emotions": ["frustrated", "helpful", "curious"],
    "analysis": "brief sentiment analysis"
}}"""

    TECHNICAL = """As an electronics expert, provide technical analysis of this discussion.

Title: {title}
Content: {content}
Keywords found: {keywords}

Analyze:
1. Technical accuracy of information
2. Components and technologies mentioned
3. Design patterns or best practices
4. Potential issues or improvements

Format your response as JSON:
{{
    "technologies": ["tech1", "tech2"],
    "components": ["component1", "component2"],
    "technical_accuracy": 0-10,
    "complexity_level": "beginner/intermediate/advanced",
    "best_practices": ["practice1", "practice2"],
    "potential_issues": ["issue1", "issue2"],
    "improvements": ["improvement1"],
    "technical_summary": "technical analysis summary"
}}"""

    BUSINESS_INSIGHTS = """Analyze this electronics discussion for business and market insights.

Title: {title}
Content: {content}
Engagement metrics: {metrics}

Identify:
1. Market trends or demands
2. Common pain points
3. Product opportunities
4. Competitive landscape mentions
5. Price sensitivity indicators

Format your response as JSON:
{{
    "market_trends": ["trend1", "trend2"],
    "pain_points": ["pain1", "pain2"],
    "opportunities": ["opportunity1"],
    "mentioned_products": ["product1", "product2"],
    "price_points": ["price_info"],
    "demand_level": "low/medium/high",
    "innovation_potential": 0-10,
    "business_summary": "business insight summary"
}}"""

    PROBLEM_SOLUTION = """Analyze this technical discussion to extract problems and solutions.

Title: {title}
Content: {content}
Technical terms: {technical_terms}

Extract:
1. Specific problems described
2. Solutions proposed or implemented
3. Success/failure outcomes
4. Alternative approaches mentioned

Format your response as JSON:
{{
    "problem_statement": "clear problem description",
    "problem_category": "hardware/software/design/troubleshooting",
    "root_cause": "identified root cause if any",
    "solutions": [
        {{"solution": "description", "success": true/false, "difficulty": "easy/medium/hard"}}
    ],
    "alternatives": ["alternative1"],
    "lessons_learned": ["lesson1"],
    "resolved": true/false,
    "solution_quality": 0-10
}}"""

    COMPONENT_RECOMMENDATION = """Based on this electronics discussion, provide component recommendations.

Title: {title}
Content: {content}
Mentioned components: {components}

Analyze and recommend:
1. Components discussed
2. Alternatives or upgrades
3. Compatibility considerations
4. Cost-performance trade-offs

Format your response as JSON:
{{
    "discussed_components": [
        {{"name": "component", "purpose": "usage", "issues": ["issue1"]}}
    ],
    "recommendations": [
        {{"component": "name", "reason": "why recommended", "price_range": "$X-Y"}}
    ],
    "alternatives": [
        {{"original": "component1", "alternative": "component2", "reason": "why"}}
    ],
    "compatibility_notes": ["note1"],
    "cost_optimization": ["tip1"],
    "recommendation_confidence": 0-10
}}"""

    TREND_ANALYSIS = """Analyze this discussion for technology trends in electronics.

Title: {title}
Content: {content}
Platform: {platform}
Date: {date}

Identify:
1. Emerging technologies mentioned
2. Declining technologies
3. Popular topics or concerns
4. Future predictions or expectations

Format your response as JSON:
{{
    "emerging_tech": ["tech1", "tech2"],
    "declining_tech": ["tech1"],
    "hot_topics": ["topic1", "topic2"],
    "concerns": ["concern1"],
    "predictions": ["prediction1"],
    "trend_strength": 0-10,
    "innovation_indicators": ["indicator1"],
    "trend_summary": "trend analysis summary"
}}"""

class LLMAnalyzer:
    """LLM-based content analyzer using Ollama."""
    
    def __init__(self, model: str = "gpt-oss:20b", base_url: str = "http://localhost:11434"):
        """
        Initialize LLM analyzer.
        
        Args:
            model: Ollama model to use (llama2, mistral, codellama, etc.)
            base_url: Ollama API base URL
        """
        self.model = model
        self.base_url = base_url
        self.content_processor = ContentProcessor()
        self.prompt_templates = PromptTemplates()
        
        # Try to connect to Ollama
        self._check_ollama_connection()
    
    def _check_ollama_connection(self):
        """Check if Ollama is running and accessible."""
        try:
            response = requests.get(f"{self.base_url}/api/tags")
            if response.status_code == 200:
                models = response.json().get('models', [])
                model_names = [m['name'] for m in models]
                if self.model not in model_names:
                    logger.warning(f"Model {self.model} not found. Available models: {model_names}")
                else:
                    logger.info(f"Connected to Ollama with model: {self.model}")
            else:
                logger.warning(f"Ollama API returned status {response.status_code}")
        except Exception as e:
            logger.error(f"Failed to connect to Ollama at {self.base_url}: {str(e)}")
            logger.info("Make sure Ollama is running: 'ollama serve'")
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def _call_ollama(self, prompt: str, temperature: float = 0.7) -> Tuple[str, Dict[str, Any]]:
        """
        Call Ollama API with retry logic.
        
        Args:
            prompt: Prompt to send
            temperature: Model temperature
            
        Returns:
            Tuple of (response text, metadata)
        """
        try:
            response = ollama.generate(
                model=self.model,
                prompt=prompt,
                options={
                    'temperature': temperature,
                    'top_p': 0.9,
                    'max_tokens': 1000
                }
            )
            
            return response['response'], {
                'total_duration': response.get('total_duration', 0) / 1e9,  # Convert to seconds
                'prompt_eval_count': response.get('prompt_eval_count', 0),
                'eval_count': response.get('eval_count', 0)
            }
            
        except Exception as e:
            logger.error(f"Ollama API call failed: {str(e)}")
            # Fallback to HTTP API if ollama package fails
            return self._call_ollama_http(prompt, temperature)
    
    def _call_ollama_http(self, prompt: str, temperature: float = 0.7) -> Tuple[str, Dict[str, Any]]:
        """
        Call Ollama HTTP API directly.
        
        Args:
            prompt: Prompt to send
            temperature: Model temperature
            
        Returns:
            Tuple of (response text, metadata)
        """
        url = f"{self.base_url}/api/generate"
        data = {
            "model": self.model,
            "prompt": prompt,
            "temperature": temperature,
            "stream": False
        }
        
        response = requests.post(url, json=data)
        response.raise_for_status()
        
        result = response.json()
        return result['response'], {
            'total_duration': result.get('total_duration', 0) / 1e9,
            'prompt_eval_count': result.get('prompt_eval_count', 0),
            'eval_count': result.get('eval_count', 0)
        }
    
    def _parse_json_response(self, response: str) -> Dict[str, Any]:
        """
        Parse JSON from LLM response.
        
        Args:
            response: LLM response text
            
        Returns:
            Parsed JSON data or empty dict
        """
        # Try to extract JSON from response
        json_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
        matches = re.findall(json_pattern, response, re.DOTALL)
        
        for match in matches:
            try:
                # Clean up common issues
                match = match.replace('\n', ' ')
                match = re.sub(r',\s*}', '}', match)  # Remove trailing commas
                match = re.sub(r',\s*]', ']', match)
                
                data = json.loads(match)
                return data
            except json.JSONDecodeError:
                continue
        
        # If no valid JSON found, try to extract key information
        logger.warning("No valid JSON found in response, extracting text")
        return {"raw_response": response}
    
    def analyze_post(
        self,
        post: Post,
        analysis_types: List[AnalysisType] = None,
        include_comments: bool = True
    ) -> Dict[AnalysisType, LLMResponse]:
        """
        Analyze a post with multiple analysis types.
        
        Args:
            post: Post to analyze
            analysis_types: Types of analysis to perform
            include_comments: Whether to include comments
            
        Returns:
            Dictionary of analysis results
        """
        if not analysis_types:
            analysis_types = [
                AnalysisType.SUMMARY,
                AnalysisType.SENTIMENT,
                AnalysisType.TECHNICAL
            ]
        
        # Prepare post data
        post_data = self.content_processor.prepare_for_llm(
            post,
            include_comments=include_comments,
            max_tokens=2000
        )
        
        results = {}
        
        for analysis_type in analysis_types:
            try:
                logger.info(f"Performing {analysis_type.value} analysis for post {post.id}")
                
                # Get appropriate prompt template
                prompt = self._get_prompt(analysis_type, post_data)
                
                # Call LLM
                start_time = time.time()
                response_text, metadata = self._call_ollama(prompt)
                processing_time = time.time() - start_time
                
                # Parse response
                structured_data = self._parse_json_response(response_text)
                
                # Calculate confidence based on response quality
                confidence = self._calculate_confidence(structured_data, analysis_type)
                
                # Create LLMResponse
                llm_response = LLMResponse(
                    analysis_type=analysis_type,
                    content=response_text,
                    structured_data=structured_data,
                    confidence=confidence,
                    processing_time=processing_time,
                    model=self.model,
                    prompt_tokens=metadata.get('prompt_eval_count', 0),
                    completion_tokens=metadata.get('eval_count', 0)
                )
                
                results[analysis_type] = llm_response
                
                # Save to database
                self._save_analysis_result(post.id, llm_response)
                
            except Exception as e:
                logger.error(f"Failed {analysis_type.value} analysis for post {post.id}: {str(e)}")
                
        return results
    
    def _get_prompt(self, analysis_type: AnalysisType, post_data: Dict[str, Any]) -> str:
        """
        Get formatted prompt for analysis type.
        
        Args:
            analysis_type: Type of analysis
            post_data: Prepared post data
            
        Returns:
            Formatted prompt string
        """
        # Prepare common data
        title = post_data['content']['title']
        content = post_data['content']['body'][:1500]  # Limit content length
        platform = post_data['platform']
        
        # Format comments if available
        comments_text = ""
        if 'comments' in post_data and post_data['comments']:
            comments_text = "\n".join([
                f"- {c['content'][:200]}" 
                for c in post_data['comments'][:5]
            ])
        
        # Get template and format
        if analysis_type == AnalysisType.SUMMARY:
            prompt = self.prompt_templates.SUMMARY.format(
                platform=platform,
                title=title,
                content=content
            )
        elif analysis_type == AnalysisType.SENTIMENT:
            prompt = self.prompt_templates.SENTIMENT.format(
                title=title,
                content=content,
                comments=comments_text
            )
        elif analysis_type == AnalysisType.TECHNICAL:
            keywords = ", ".join(post_data['extracted']['keywords'][:10])
            prompt = self.prompt_templates.TECHNICAL.format(
                title=title,
                content=content,
                keywords=keywords
            )
        elif analysis_type == AnalysisType.BUSINESS_INSIGHTS:
            metrics = json.dumps(post_data['metrics'])
            prompt = self.prompt_templates.BUSINESS_INSIGHTS.format(
                title=title,
                content=content,
                metrics=metrics
            )
        elif analysis_type == AnalysisType.PROBLEM_SOLUTION:
            technical_terms = ", ".join(post_data['extracted']['technical_terms'][:10])
            prompt = self.prompt_templates.PROBLEM_SOLUTION.format(
                title=title,
                content=content,
                technical_terms=technical_terms
            )
        elif analysis_type == AnalysisType.COMPONENT_RECOMMENDATION:
            components = ", ".join(post_data['extracted'].get('entities', {}).get('COMPONENT_VALUE', [])[:10])
            prompt = self.prompt_templates.COMPONENT_RECOMMENDATION.format(
                title=title,
                content=content,
                components=components
            )
        elif analysis_type == AnalysisType.TREND_ANALYSIS:
            date = post_data['metadata'].get('created', datetime.utcnow().isoformat())
            prompt = self.prompt_templates.TREND_ANALYSIS.format(
                title=title,
                content=content,
                platform=platform,
                date=date
            )
        else:
            prompt = f"Analyze this post:\nTitle: {title}\nContent: {content}"
        
        return prompt
    
    def _calculate_confidence(self, structured_data: Dict[str, Any], analysis_type: AnalysisType) -> float:
        """
        Calculate confidence score for analysis.
        
        Args:
            structured_data: Parsed response data
            analysis_type: Type of analysis
            
        Returns:
            Confidence score (0-1)
        """
        if 'raw_response' in structured_data:
            return 0.3  # Low confidence if couldn't parse JSON
        
        # Check for expected fields based on analysis type
        expected_fields = {
            AnalysisType.SUMMARY: ['topic', 'summary', 'key_points'],
            AnalysisType.SENTIMENT: ['overall_sentiment', 'sentiment_score'],
            AnalysisType.TECHNICAL: ['technologies', 'technical_accuracy'],
            AnalysisType.BUSINESS_INSIGHTS: ['market_trends', 'opportunities'],
            AnalysisType.PROBLEM_SOLUTION: ['problem_statement', 'solutions'],
            AnalysisType.COMPONENT_RECOMMENDATION: ['recommendations'],
            AnalysisType.TREND_ANALYSIS: ['emerging_tech', 'hot_topics']
        }
        
        required_fields = expected_fields.get(analysis_type, [])
        present_fields = sum(1 for field in required_fields if field in structured_data)
        
        if required_fields:
            field_score = present_fields / len(required_fields)
        else:
            field_score = 0.5
        
        # Check for confidence/score fields in response
        confidence_indicators = ['confidence', 'quality_score', 'technical_accuracy', 
                                'recommendation_confidence', 'trend_strength']
        
        for indicator in confidence_indicators:
            if indicator in structured_data:
                # Normalize to 0-1 range
                value = structured_data[indicator]
                if isinstance(value, (int, float)):
                    normalized = min(max(value / 10, 0), 1)  # Assume 0-10 scale
                    return (field_score + normalized) / 2
        
        return field_score
    
    def _save_analysis_result(self, post_id: int, llm_response: LLMResponse):
        """
        Save LLM analysis result to database.
        
        Args:
            post_id: ID of analyzed post
            llm_response: LLM response object
        """
        with get_session() as session:
            try:
                # Check if analysis already exists
                existing = session.query(AnalysisResult).filter_by(
                    post_id=post_id,
                    analysis_type=f"llm_{llm_response.analysis_type.value}"
                ).first()
                
                result_data = {
                    'model': llm_response.model,
                    'structured_data': llm_response.structured_data,
                    'processing_time': llm_response.processing_time,
                    'prompt_tokens': llm_response.prompt_tokens,
                    'completion_tokens': llm_response.completion_tokens
                }
                
                if existing:
                    existing.result_data = json.dumps(result_data)
                    existing.confidence_score = llm_response.confidence
                    existing.analyzed_at = datetime.utcnow()
                else:
                    analysis_result = AnalysisResult(
                        post_id=post_id,
                        analysis_type=f"llm_{llm_response.analysis_type.value}",
                        result_data=json.dumps(result_data),
                        confidence_score=llm_response.confidence
                    )
                    session.add(analysis_result)
                
                session.commit()
                logger.debug(f"Saved {llm_response.analysis_type.value} analysis for post {post_id}")
                
            except Exception as e:
                session.rollback()
                logger.error(f"Failed to save analysis result: {str(e)}")
    
    def batch_analyze(
        self,
        post_ids: Optional[List[int]] = None,
        platform_name: Optional[str] = None,
        limit: int = 10,
        analysis_types: Optional[List[AnalysisType]] = None
    ) -> Dict[str, Any]:
        """
        Analyze multiple posts in batch.
        
        Args:
            post_ids: Specific post IDs to analyze
            platform_name: Filter by platform
            limit: Maximum posts to analyze
            analysis_types: Types of analysis to perform
            
        Returns:
            Batch analysis results
        """
        results = {
            'analyzed': 0,
            'failed': 0,
            'posts': {},
            'aggregate_insights': {}
        }
        
        with get_session() as session:
            query = session.query(Post)
            
            if post_ids:
                query = query.filter(Post.id.in_(post_ids))
            elif platform_name:
                from ..database.models import Platform
                platform = session.query(Platform).filter_by(name=platform_name).first()
                if platform:
                    query = query.filter(Post.platform_id == platform.id)
            
            posts = query.limit(limit).all()
            
            for post in posts:
                try:
                    post_results = self.analyze_post(post, analysis_types)
                    results['posts'][post.id] = {
                        'title': post.title,
                        'analyses': {
                            atype.value: {
                                'confidence': resp.confidence,
                                'data': resp.structured_data
                            }
                            for atype, resp in post_results.items()
                        }
                    }
                    results['analyzed'] += 1
                    
                except Exception as e:
                    logger.error(f"Failed to analyze post {post.id}: {str(e)}")
                    results['failed'] += 1
            
            # Generate aggregate insights
            if results['analyzed'] > 0:
                results['aggregate_insights'] = self._generate_aggregate_insights(results['posts'])
        
        logger.info(f"Batch analysis complete: {results['analyzed']} analyzed, {results['failed']} failed")
        return results
    
    def _generate_aggregate_insights(self, analyzed_posts: Dict) -> Dict[str, Any]:
        """
        Generate aggregate insights from analyzed posts.
        
        Args:
            analyzed_posts: Dictionary of analyzed posts
            
        Returns:
            Aggregate insights
        """
        insights = {
            'common_topics': [],
            'overall_sentiment': {},
            'technical_trends': [],
            'business_opportunities': [],
            'problem_categories': {}
        }
        
        # Aggregate data
        all_topics = []
        sentiment_scores = []
        technologies = []
        opportunities = []
        problem_categories = []
        
        for post_id, post_data in analyzed_posts.items():
            analyses = post_data['analyses']
            
            # Collect topics
            if 'summary' in analyses:
                summary_data = analyses['summary']['data']
                if 'topic' in summary_data:
                    all_topics.append(summary_data['topic'])
            
            # Collect sentiment
            if 'sentiment' in analyses:
                sentiment_data = analyses['sentiment']['data']
                if 'sentiment_score' in sentiment_data:
                    sentiment_scores.append(sentiment_data['sentiment_score'])
            
            # Collect technologies
            if 'technical' in analyses:
                tech_data = analyses['technical']['data']
                if 'technologies' in tech_data:
                    technologies.extend(tech_data['technologies'])
            
            # Collect business opportunities
            if 'business_insights' in analyses:
                business_data = analyses['business_insights']['data']
                if 'opportunities' in business_data:
                    opportunities.extend(business_data['opportunities'])
            
            # Collect problem categories
            if 'problem_solution' in analyses:
                problem_data = analyses['problem_solution']['data']
                if 'problem_category' in problem_data:
                    problem_categories.append(problem_data['problem_category'])
        
        # Process aggregated data
        from collections import Counter
        
        if all_topics:
            topic_counts = Counter(all_topics)
            insights['common_topics'] = [
                {'topic': topic, 'count': count}
                for topic, count in topic_counts.most_common(5)
            ]
        
        if sentiment_scores:
            insights['overall_sentiment'] = {
                'average': sum(sentiment_scores) / len(sentiment_scores),
                'positive_ratio': len([s for s in sentiment_scores if s > 0]) / len(sentiment_scores),
                'negative_ratio': len([s for s in sentiment_scores if s < 0]) / len(sentiment_scores)
            }
        
        if technologies:
            tech_counts = Counter(technologies)
            insights['technical_trends'] = [
                {'technology': tech, 'mentions': count}
                for tech, count in tech_counts.most_common(10)
            ]
        
        if opportunities:
            # Deduplicate similar opportunities
            unique_opportunities = list(set(opportunities))
            insights['business_opportunities'] = unique_opportunities[:5]
        
        if problem_categories:
            category_counts = Counter(problem_categories)
            insights['problem_categories'] = dict(category_counts)
        
        return insights
    
    def generate_report(
        self,
        post_ids: Optional[List[int]] = None,
        output_format: str = 'markdown'
    ) -> str:
        """
        Generate a comprehensive analysis report.
        
        Args:
            post_ids: Posts to include in report
            output_format: Format of report (markdown, html, json)
            
        Returns:
            Formatted report string
        """
        # Analyze posts if not already done
        batch_results = self.batch_analyze(post_ids=post_ids)
        
        if output_format == 'json':
            return json.dumps(batch_results, indent=2, default=str)
        
        elif output_format == 'markdown':
            report = "# Social Media Analysis Report\n\n"
            report += f"**Generated**: {datetime.utcnow().isoformat()}\n"
            report += f"**Model**: {self.model}\n"
            report += f"**Posts Analyzed**: {batch_results['analyzed']}\n\n"
            
            # Aggregate insights
            insights = batch_results['aggregate_insights']
            
            if insights.get('common_topics'):
                report += "## Common Topics\n\n"
                for topic in insights['common_topics']:
                    report += f"- **{topic['topic']}** ({topic['count']} posts)\n"
                report += "\n"
            
            if insights.get('overall_sentiment'):
                report += "## Sentiment Analysis\n\n"
                sentiment = insights['overall_sentiment']
                report += f"- Average Sentiment: {sentiment.get('average', 0):.2f}\n"
                report += f"- Positive Posts: {sentiment.get('positive_ratio', 0)*100:.1f}%\n"
                report += f"- Negative Posts: {sentiment.get('negative_ratio', 0)*100:.1f}%\n\n"
            
            if insights.get('technical_trends'):
                report += "## Technical Trends\n\n"
                for tech in insights['technical_trends'][:5]:
                    report += f"- {tech['technology']}: {tech['mentions']} mentions\n"
                report += "\n"
            
            if insights.get('business_opportunities'):
                report += "## Business Opportunities\n\n"
                for opp in insights['business_opportunities']:
                    report += f"- {opp}\n"
                report += "\n"
            
            if insights.get('problem_categories'):
                report += "## Problem Categories\n\n"
                for category, count in insights['problem_categories'].items():
                    report += f"- {category}: {count} issues\n"
                report += "\n"
            
            # Individual post summaries
            report += "## Post Summaries\n\n"
            for post_id, post_data in batch_results['posts'].items():
                report += f"### {post_data['title']}\n\n"
                
                if 'summary' in post_data['analyses']:
                    summary = post_data['analyses']['summary']['data'].get('summary', 'No summary available')
                    report += f"{summary}\n\n"
            
            return report
        
        else:
            return str(batch_results)