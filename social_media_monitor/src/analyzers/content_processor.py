import re
import json
import hashlib
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple, Any
from collections import Counter, defaultdict
import numpy as np
from textblob import TextBlob
import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize, sent_tokenize
from nltk.stem import WordNetLemmatizer
from nltk.chunk import ne_chunk
from nltk.tag import pos_tag
import pandas as pd
from ..database.database import get_session
from ..database.models import Post, Comment, Author, Keyword, AnalysisResult, Platform
from ..utils.logger import get_logger

logger = get_logger(__name__)

# Download required NLTK data
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    nltk.download('punkt')
    
try:
    nltk.data.find('corpora/stopwords')
except LookupError:
    nltk.download('stopwords')
    
try:
    nltk.data.find('corpora/wordnet')
except LookupError:
    nltk.download('wordnet')
    
try:
    nltk.data.find('averaged_perceptron_tagger')
except LookupError:
    nltk.download('averaged_perceptron_tagger')
    
try:
    nltk.data.find('maxent_ne_chunker')
except LookupError:
    nltk.download('maxent_ne_chunker')
    
try:
    nltk.data.find('corpora/words')
except LookupError:
    nltk.download('words')

class ContentProcessor:
    """Process and analyze scraped content for insights and LLM preparation."""
    
    # Electronics-specific terms to preserve during cleaning
    TECHNICAL_TERMS = {
        'i2c', 'spi', 'uart', 'pwm', 'adc', 'dac', 'gpio', 'isr', 'dma',
        'mcu', 'cpu', 'gpu', 'fpga', 'asic', 'soc', 'pcb', 'smd', 'tht',
        'vcc', 'vdd', 'gnd', 'vss', 'vref', 'vin', 'vout', '3v3', '5v',
        'mosfet', 'bjt', 'jfet', 'igbt', 'scr', 'triac', 'diac',
        'opamp', 'ldo', 'smps', 'buck', 'boost', 'flyback',
        'rf', 'emi', 'emc', 'esd', 'tvs', 'ntc', 'ptc', 'rtd'
    }
    
    # Common electronics abbreviations
    ABBREVIATIONS = {
        'mcu': 'microcontroller',
        'pcb': 'printed circuit board',
        'smd': 'surface mount device',
        'tht': 'through hole technology',
        'emi': 'electromagnetic interference',
        'emc': 'electromagnetic compatibility',
        'esd': 'electrostatic discharge',
        'adc': 'analog to digital converter',
        'dac': 'digital to analog converter',
        'pwm': 'pulse width modulation',
        'gpio': 'general purpose input output',
        'isr': 'interrupt service routine',
        'dma': 'direct memory access',
        'spi': 'serial peripheral interface',
        'i2c': 'inter integrated circuit',
        'uart': 'universal asynchronous receiver transmitter'
    }
    
    def __init__(self):
        """Initialize content processor."""
        self.lemmatizer = WordNetLemmatizer()
        self.stop_words = set(stopwords.words('english'))
        # Remove technical terms from stopwords
        self.stop_words -= self.TECHNICAL_TERMS
    
    def clean_text(self, text: str, preserve_technical: bool = True) -> str:
        """
        Clean and normalize text content.
        
        Args:
            text: Raw text to clean
            preserve_technical: Whether to preserve technical terms
            
        Returns:
            Cleaned text
        """
        if not text:
            return ""
        
        # Convert to lowercase while preserving certain patterns
        if preserve_technical:
            # Preserve camelCase and PascalCase for technical terms
            text = self._preserve_case_patterns(text)
        else:
            text = text.lower()
        
        # Remove URLs
        text = re.sub(r'https?://\S+|www\.\S+', '', text)
        
        # Remove Reddit-specific formatting
        text = re.sub(r'/u/\S+', '', text)  # Remove user mentions
        text = re.sub(r'/r/\S+', '', text)  # Remove subreddit mentions
        text = re.sub(r'\[deleted\]|\[removed\]', '', text)
        
        # Remove code blocks but preserve inline code
        text = re.sub(r'```[\s\S]*?```', '[CODE_BLOCK]', text)
        text = re.sub(r'`([^`]+)`', r'CODE_\1', text)
        
        # Clean up special characters but preserve technical notation
        text = re.sub(r'[^\w\s\-\.\,\!\?\(\)\[\]\/\+\=\*\&\|\^\~\$\#\@]', ' ', text)
        
        # Normalize whitespace
        text = re.sub(r'\s+', ' ', text)
        text = text.strip()
        
        return text
    
    def _preserve_case_patterns(self, text: str) -> str:
        """Preserve important case patterns in technical text."""
        # Find all camelCase and PascalCase words
        pattern = r'\b[A-Z][a-z]+(?:[A-Z][a-z]+)*\b|\b[a-z]+(?:[A-Z][a-z]+)+\b'
        technical_words = re.findall(pattern, text)
        
        # Convert to lowercase
        text_lower = text.lower()
        
        # Restore technical terms
        for word in technical_words:
            if word.lower() in self.TECHNICAL_TERMS:
                text_lower = text_lower.replace(word.lower(), word)
        
        return text_lower
    
    def extract_keywords(
        self, 
        text: str, 
        max_keywords: int = 20,
        include_ngrams: bool = True
    ) -> List[Tuple[str, float]]:
        """
        Extract keywords from text using TF-IDF-like scoring.
        
        Args:
            text: Text to extract keywords from
            max_keywords: Maximum number of keywords to extract
            include_ngrams: Whether to include bigrams and trigrams
            
        Returns:
            List of (keyword, score) tuples
        """
        if not text:
            return []
        
        # Tokenize and clean
        tokens = word_tokenize(text.lower())
        tokens = [t for t in tokens if t.isalnum() and t not in self.stop_words]
        
        # Get word frequencies
        word_freq = Counter(tokens)
        
        # Extract n-grams if requested
        if include_ngrams:
            bigrams = [' '.join(gram) for gram in nltk.bigrams(tokens)]
            trigrams = [' '.join(gram) for gram in nltk.trigrams(tokens)]
            
            # Filter n-grams that contain at least one technical term
            technical_bigrams = [bg for bg in bigrams 
                                if any(term in bg for term in self.TECHNICAL_TERMS)]
            technical_trigrams = [tg for tg in trigrams 
                                 if any(term in tg for term in self.TECHNICAL_TERMS)]
            
            word_freq.update(Counter(technical_bigrams))
            word_freq.update(Counter(technical_trigrams))
        
        # Calculate scores (simple TF for now)
        total_words = sum(word_freq.values())
        keyword_scores = [(word, freq/total_words) for word, freq in word_freq.items()]
        
        # Boost technical terms
        boosted_scores = []
        for word, score in keyword_scores:
            if word in self.TECHNICAL_TERMS or any(term in word for term in self.TECHNICAL_TERMS):
                score *= 1.5  # Boost technical terms
            boosted_scores.append((word, score))
        
        # Sort by score and return top keywords
        boosted_scores.sort(key=lambda x: x[1], reverse=True)
        return boosted_scores[:max_keywords]
    
    def extract_entities(self, text: str) -> Dict[str, List[str]]:
        """
        Extract named entities from text.
        
        Args:
            text: Text to extract entities from
            
        Returns:
            Dictionary of entity types and their values
        """
        if not text:
            return {}
        
        entities = defaultdict(list)
        
        # NLTK NER
        try:
            tokens = word_tokenize(text)
            pos_tags = pos_tag(tokens)
            chunks = ne_chunk(pos_tags, binary=False)
            
            for chunk in chunks:
                if hasattr(chunk, 'label'):
                    entity_name = ' '.join(c[0] for c in chunk)
                    entities[chunk.label()].append(entity_name)
        except Exception as e:
            logger.error(f"Entity extraction failed: {str(e)}")
        
        # Extract technical entities using patterns
        # Component values (resistors, capacitors, etc.)
        component_pattern = r'\b\d+(?:\.\d+)?[kKmMuUnNpP]?[ΩFHVAWΩohm]\b'
        components = re.findall(component_pattern, text)
        if components:
            entities['COMPONENT_VALUE'] = components
        
        # Part numbers
        part_pattern = r'\b[A-Z]{2,}\d{2,}[A-Z0-9]*\b'
        parts = re.findall(part_pattern, text)
        if parts:
            entities['PART_NUMBER'] = parts
        
        # Voltage/Current specifications
        voltage_pattern = r'\b\d+(?:\.\d+)?[mM]?V\b'
        voltages = re.findall(voltage_pattern, text)
        if voltages:
            entities['VOLTAGE'] = voltages
        
        current_pattern = r'\b\d+(?:\.\d+)?[muμnp]?A\b'
        currents = re.findall(current_pattern, text)
        if currents:
            entities['CURRENT'] = currents
        
        return dict(entities)
    
    def calculate_engagement_metrics(self, post: Post) -> Dict[str, float]:
        """
        Calculate engagement metrics for a post.
        
        Args:
            post: Post object from database
            
        Returns:
            Dictionary of engagement metrics
        """
        metrics = {}
        
        # Basic metrics
        metrics['score'] = post.score or 0
        metrics['comment_count'] = post.comment_count or 0
        metrics['view_count'] = post.view_count or 0
        
        # Engagement rate (comments per view)
        if metrics['view_count'] > 0:
            metrics['engagement_rate'] = metrics['comment_count'] / metrics['view_count']
        else:
            metrics['engagement_rate'] = 0
        
        # Score per comment (indicates quality of discussion)
        if metrics['comment_count'] > 0:
            metrics['score_per_comment'] = metrics['score'] / metrics['comment_count']
        else:
            metrics['score_per_comment'] = metrics['score']
        
        # Time-based metrics
        if post.posted_at:
            hours_old = (datetime.utcnow() - post.posted_at).total_seconds() / 3600
            if hours_old > 0:
                metrics['score_velocity'] = metrics['score'] / hours_old
                metrics['comment_velocity'] = metrics['comment_count'] / hours_old
            else:
                metrics['score_velocity'] = metrics['score']
                metrics['comment_velocity'] = metrics['comment_count']
        
        # Platform-specific metrics
        if post.extra_metadata:
            metadata = post.extra_metadata if isinstance(post.extra_metadata, dict) else json.loads(post.extra_metadata)
            metrics['upvote_ratio'] = metadata.get('upvote_ratio', 0)
            metrics['is_original_content'] = metadata.get('is_original_content', False)
            metrics['is_video'] = metadata.get('is_video', False)
        
        # Normalize metrics (0-1 scale)
        metrics['normalized_score'] = min(metrics['score'] / 1000, 1.0)  # Cap at 1000
        metrics['normalized_comments'] = min(metrics['comment_count'] / 100, 1.0)  # Cap at 100
        
        # Composite engagement score
        metrics['engagement_score'] = (
            metrics['normalized_score'] * 0.4 +
            metrics['normalized_comments'] * 0.3 +
            metrics.get('upvote_ratio', 0) * 0.2 +
            metrics['engagement_rate'] * 0.1
        )
        
        return metrics
    
    def prepare_for_llm(
        self, 
        post: Post,
        include_comments: bool = True,
        max_comment_depth: int = 3,
        max_tokens: int = 4000
    ) -> Dict[str, Any]:
        """
        Prepare post data for LLM analysis.
        
        Args:
            post: Post object from database
            include_comments: Whether to include comments
            max_comment_depth: Maximum comment thread depth
            max_tokens: Maximum approximate tokens for LLM
            
        Returns:
            Dictionary formatted for LLM processing
        """
        # Estimate tokens (rough approximation: 1 token ≈ 4 characters)
        def estimate_tokens(text: str) -> int:
            return len(text) // 4 if text else 0
        
        # Build structured data
        llm_data = {
            'post_id': post.id,
            'platform': post.platform.name if post.platform else 'Unknown',
            'metadata': {
                'url': post.url,
                'created': post.posted_at.isoformat() if post.posted_at else None,
                'subreddit': post.subreddit,
                'author': post.author.username if post.author else '[deleted]'
            },
            'content': {
                'title': post.title,
                'body': self.clean_text(post.content or '', preserve_technical=True)
            },
            'metrics': self.calculate_engagement_metrics(post),
            'extracted': {
                'keywords': [],
                'entities': {},
                'technical_terms': []
            }
        }
        
        # Extract keywords and entities
        full_text = f"{post.title} {post.content or ''}"
        keywords = self.extract_keywords(full_text, max_keywords=10)
        llm_data['extracted']['keywords'] = [kw for kw, _ in keywords]
        llm_data['extracted']['entities'] = self.extract_entities(full_text)
        
        # Find technical terms
        technical_found = [term for term in self.TECHNICAL_TERMS 
                          if term in full_text.lower()]
        llm_data['extracted']['technical_terms'] = technical_found
        
        # Add comments if requested
        token_count = estimate_tokens(json.dumps(llm_data))
        
        if include_comments and post.comments:
            llm_data['comments'] = []
            
            # Sort comments by score
            sorted_comments = sorted(post.comments, 
                                   key=lambda c: c.score or 0, 
                                   reverse=True)
            
            for comment in sorted_comments:
                if token_count >= max_tokens:
                    break
                
                comment_data = {
                    'id': comment.id,
                    'author': comment.author.username if comment.author else '[deleted]',
                    'content': self.clean_text(comment.content, preserve_technical=True),
                    'score': comment.score or 0,
                    'created': comment.posted_at.isoformat() if comment.posted_at else None
                }
                
                comment_tokens = estimate_tokens(json.dumps(comment_data))
                if token_count + comment_tokens <= max_tokens:
                    llm_data['comments'].append(comment_data)
                    token_count += comment_tokens
        
        # Add analysis prompt context
        llm_data['analysis_context'] = {
            'domain': 'electronics and embedded systems',
            'focus_areas': [
                'technical discussion quality',
                'problem-solving approaches',
                'component recommendations',
                'best practices mentioned',
                'common issues identified'
            ],
            'sentiment_indicators': {
                'positive': ['solved', 'working', 'success', 'thanks', 'great'],
                'negative': ['failed', 'broken', 'issue', 'problem', 'stuck'],
                'technical': technical_found[:5]
            }
        }
        
        return llm_data
    
    def analyze_sentiment(self, text: str) -> Dict[str, float]:
        """
        Analyze sentiment of text.
        
        Args:
            text: Text to analyze
            
        Returns:
            Dictionary with sentiment scores
        """
        if not text:
            return {'polarity': 0.0, 'subjectivity': 0.0, 'label': 'neutral', 'score': 50.0}
        
        blob = TextBlob(text)
        polarity = blob.sentiment.polarity  # -1 to 1
        subjectivity = blob.sentiment.subjectivity
        
        # Convert polarity from -1 to 1 range to 0-100
        sentiment_score = (polarity + 1) * 50  # 0=very negative, 50=neutral, 100=very positive
        
        # Determine label based on the 0-100 score
        if sentiment_score >= 60:
            label = 'positive'
        elif sentiment_score <= 40:
            label = 'negative'
        else:
            label = 'neutral'  # 40-60 range
        
        return {
            'polarity': polarity,
            'subjectivity': subjectivity,
            'label': label,
            'score': round(sentiment_score, 1)  # Sentiment score 0-100
        }
    
    def identify_topics(self, posts: List[Post], num_topics: int = 5) -> List[Dict[str, Any]]:
        """
        Identify trending topics from posts.
        
        Args:
            posts: List of Post objects
            num_topics: Number of topics to identify
            
        Returns:
            List of topic dictionaries
        """
        # Aggregate all text
        all_text = []
        for post in posts:
            text = f"{post.title} {post.content or ''}"
            all_text.append(self.clean_text(text))
        
        # Extract keywords from all posts
        all_keywords = Counter()
        for text in all_text:
            keywords = self.extract_keywords(text, max_keywords=20)
            for kw, score in keywords:
                all_keywords[kw] += score
        
        # Group related keywords into topics
        topics = []
        used_keywords = set()
        
        for keyword, score in all_keywords.most_common(num_topics * 5):
            if keyword in used_keywords:
                continue
            
            # Find related keywords
            related = [keyword]
            for other_kw, _ in all_keywords.most_common(50):
                if other_kw != keyword and other_kw not in used_keywords:
                    # Check if keywords often appear together
                    co_occurrence = sum(1 for text in all_text 
                                      if keyword in text and other_kw in text)
                    if co_occurrence >= len(all_text) * 0.1:  # 10% threshold
                        related.append(other_kw)
                        used_keywords.add(other_kw)
            
            used_keywords.add(keyword)
            
            if len(related) >= 2:
                topics.append({
                    'main_keyword': keyword,
                    'related_keywords': related[:5],
                    'score': score,
                    'post_count': sum(1 for text in all_text if keyword in text)
                })
            
            if len(topics) >= num_topics:
                break
        
        return topics
    
    def process_batch(
        self,
        platform_name: Optional[str] = None,
        limit: int = 100,
        days_back: int = 7
    ) -> Dict[str, Any]:
        """
        Process a batch of posts from the database.
        
        Args:
            platform_name: Filter by platform name
            limit: Maximum number of posts to process
            days_back: Process posts from last N days
            
        Returns:
            Processing statistics and results
        """
        results = {
            'processed': 0,
            'failed': 0,
            'posts': [],
            'topics': [],
            'avg_metrics': {}
        }
        
        with get_session() as session:
            # Build query
            query = session.query(Post)
            
            if platform_name:
                platform = session.query(Platform).filter_by(name=platform_name).first()
                if platform:
                    query = query.filter(Post.platform_id == platform.id)
            
            # Time filter
            since_date = datetime.utcnow() - timedelta(days=days_back)
            query = query.filter(Post.posted_at >= since_date)
            
            # Get posts
            posts = query.order_by(Post.posted_at.desc()).limit(limit).all()
            
            all_metrics = []
            
            for post in posts:
                try:
                    # Process post
                    processed_data = {
                        'post_id': post.id,
                        'title': post.title,
                        'cleaned_content': self.clean_text(post.content or ''),
                        'keywords': self.extract_keywords(f"{post.title} {post.content or ''}"),
                        'entities': self.extract_entities(f"{post.title} {post.content or ''}"),
                        'sentiment': self.analyze_sentiment(f"{post.title} {post.content or ''}"),
                        'metrics': self.calculate_engagement_metrics(post),
                        'llm_ready': self.prepare_for_llm(post, include_comments=False)
                    }
                    
                    results['posts'].append(processed_data)
                    all_metrics.append(processed_data['metrics'])
                    
                    # Save analysis results to database
                    analysis_result = AnalysisResult(
                        post_id=post.id,
                        analysis_type='content_processing',
                        result_data=json.dumps({
                            'keywords': processed_data['keywords'][:10],
                            'entities': processed_data['entities'],
                            'sentiment': processed_data['sentiment'],
                            'metrics': processed_data['metrics']
                        }),
                        confidence_score=processed_data['sentiment']['subjectivity']
                    )
                    session.add(analysis_result)
                    
                    # Update post sentiment
                    post.sentiment_score = processed_data['sentiment']['polarity']
                    post.sentiment_label = processed_data['sentiment']['label']
                    
                    results['processed'] += 1
                    
                except Exception as e:
                    logger.error(f"Failed to process post {post.id}: {str(e)}")
                    results['failed'] += 1
            
            # Identify topics
            if posts:
                results['topics'] = self.identify_topics(posts)
            
            # Calculate average metrics
            if all_metrics:
                df_metrics = pd.DataFrame(all_metrics)
                results['avg_metrics'] = df_metrics.mean().to_dict()
            
            session.commit()
            
        logger.info(f"Batch processing complete: {results['processed']} processed, {results['failed']} failed")
        return results
    
    def export_for_training(
        self,
        output_file: str,
        platform_name: Optional[str] = None,
        days_back: int = 30
    ):
        """
        Export processed data for ML model training.
        
        Args:
            output_file: Path to output file (JSON or CSV)
            platform_name: Filter by platform
            days_back: Export posts from last N days
        """
        with get_session() as session:
            # Build query
            query = session.query(Post)
            
            if platform_name:
                platform = session.query(Platform).filter_by(name=platform_name).first()
                if platform:
                    query = query.filter(Post.platform_id == platform.id)
            
            # Time filter
            since_date = datetime.utcnow() - timedelta(days=days_back)
            query = query.filter(Post.posted_at >= since_date)
            
            posts = query.all()
            
            # Process and export
            export_data = []
            
            for post in posts:
                try:
                    processed = {
                        'id': post.id,
                        'platform': post.platform.name if post.platform else None,
                        'title': post.title,
                        'content': self.clean_text(post.content or ''),
                        'url': post.url,
                        'score': post.score,
                        'comments': post.comment_count,
                        'sentiment_score': post.sentiment_score,
                        'sentiment_label': post.sentiment_label,
                        'posted_at': post.posted_at.isoformat() if post.posted_at else None,
                        'keywords': [kw.keyword for kw in post.keywords],
                        'metrics': self.calculate_engagement_metrics(post)
                    }
                    export_data.append(processed)
                    
                except Exception as e:
                    logger.error(f"Failed to export post {post.id}: {str(e)}")
            
            # Save to file
            if output_file.endswith('.json'):
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(export_data, f, indent=2, ensure_ascii=False)
            elif output_file.endswith('.csv'):
                df = pd.DataFrame(export_data)
                # Flatten nested dictionaries
                metrics_df = pd.json_normalize(df['metrics'])
                df = pd.concat([df.drop('metrics', axis=1), metrics_df], axis=1)
                df.to_csv(output_file, index=False, encoding='utf-8')
            
            logger.info(f"Exported {len(export_data)} posts to {output_file}")