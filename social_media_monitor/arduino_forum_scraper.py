#!/usr/bin/env python3
"""
Arduino Forum scraper using Discourse API.
Fetches posts related to Microchip AVR microcontrollers.
"""

import sys
import time
import requests
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import json

# Add src to path for database access
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Platform, Author, Post, Comment as CommentModel, ScrapingLog
from src.utils.logger import get_logger
from microchip_keywords import MICROCHIP_KEYWORDS

logger = get_logger(__name__)

class ArduinoForumScraper:
    """Arduino Forum scraper using Discourse API."""
    
    BASE_URL = "https://forum.arduino.cc"
    
    # Categories most likely to have Microchip-related content
    RELEVANT_CATEGORIES = [
        18,  # Microcontrollers
        12,  # Official Hardware (Arduino boards use AVR)
        196, # Other Hardware
        6,   # Projects
    ]
    
    def __init__(self):
        """Initialize the scraper."""
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        self.platform_id = None
        self._initialize_database()
    
    def _initialize_database(self):
        """Initialize database platform."""
        with get_session() as session:
            platform = session.query(Platform).filter_by(name='Arduino Forum').first()
            if not platform:
                platform = Platform(
                    name='Arduino Forum',
                    base_url=self.BASE_URL
                )
                session.add(platform)
                session.commit()
            self.platform_id = platform.id
            logger.info(f"Platform initialized: Arduino Forum (ID: {self.platform_id})")
    
    def fetch_latest_topics(self, page: int = 0) -> List[Dict]:
        """
        Fetch latest topics from the forum.
        
        Args:
            page: Page number (0-based)
            
        Returns:
            List of topic dictionaries
        """
        try:
            url = f"{self.BASE_URL}/latest.json"
            params = {'page': page} if page > 0 else {}
            
            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            topics = data.get('topic_list', {}).get('topics', [])
            
            logger.info(f"Fetched {len(topics)} topics from latest (page {page})")
            return topics
            
        except Exception as e:
            logger.error(f"Error fetching latest topics: {e}")
            return []
    
    def fetch_category_topics(self, category_id: int, page: int = 0) -> List[Dict]:
        """
        Fetch topics from a specific category.
        
        Args:
            category_id: Discourse category ID
            page: Page number
            
        Returns:
            List of topic dictionaries
        """
        try:
            url = f"{self.BASE_URL}/c/{category_id}.json"
            params = {'page': page} if page > 0 else {}
            
            response = self.session.get(url, params=params, timeout=10)
            if response.status_code == 404:
                logger.warning(f"Category {category_id} not found")
                return []
            
            response.raise_for_status()
            data = response.json()
            topics = data.get('topic_list', {}).get('topics', [])
            
            logger.info(f"Fetched {len(topics)} topics from category {category_id}")
            return topics
            
        except Exception as e:
            logger.error(f"Error fetching category {category_id}: {e}")
            return []
    
    def fetch_topic_details(self, topic_id: int) -> Optional[Dict]:
        """
        Fetch detailed information about a topic including posts.
        
        Args:
            topic_id: Discourse topic ID
            
        Returns:
            Topic details dictionary or None
        """
        try:
            url = f"{self.BASE_URL}/t/{topic_id}.json"
            response = self.session.get(url, timeout=10)
            
            if response.status_code == 404:
                return None
            
            response.raise_for_status()
            return response.json()
            
        except Exception as e:
            logger.error(f"Error fetching topic {topic_id}: {e}")
            return None
    
    def search_topics(self, query: str, page: int = 0) -> List[Dict]:
        """
        Search for topics using Discourse search.
        
        Args:
            query: Search query
            page: Page number
            
        Returns:
            List of topic dictionaries
        """
        try:
            url = f"{self.BASE_URL}/search.json"
            params = {
                'q': query,
                'page': page
            }
            
            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            topics = data.get('topics', [])
            
            logger.info(f"Search '{query}' returned {len(topics)} topics")
            return topics
            
        except Exception as e:
            logger.error(f"Error searching for '{query}': {e}")
            return []
    
    def is_microchip_related(self, text: str) -> bool:
        """
        Check if text contains Microchip-related keywords.
        
        Args:
            text: Text to check
            
        Returns:
            True if contains Microchip keywords
        """
        if not text:
            return False
        
        text_lower = text.lower()
        # Arduino boards inherently use AVR chips, so be more selective
        # Look for specific Microchip terms beyond just "arduino"
        microchip_specific = {'atmega', 'attiny', 'avr', 'atmel', 'pic', 'sam', 'samd', 
                              'xmega', 'mega328', 'mega2560', '32u4', 'mplab', 'pickit'}
        
        return any(keyword in text_lower for keyword in microchip_specific)
    
    def process_topic(self, topic: Dict) -> Optional[Dict]:
        """
        Process a raw topic into our format.

        Args:
            topic: Raw topic from Discourse API

        Returns:
            Processed topic dictionary or None if not relevant
        """
        title = topic.get('title', '')

        # REMOVED FILTER - Capture ALL Arduino posts for comprehensive analysis
        # The AI will determine relevance during analysis phase
        # Many Arduino boards use Microchip AVR/SAM chips by default
        
        # Build topic URL
        topic_id = topic.get('id')
        slug = topic.get('slug', '')
        url = f"{self.BASE_URL}/t/{slug}/{topic_id}"
        
        # Parse dates
        created_at = topic.get('created_at', '')
        last_posted = topic.get('last_posted_at', created_at)
        
        processed = {
            'id': topic_id,
            'title': title,
            'url': url,
            'author': topic.get('last_poster_username', 'Unknown'),
            'views': topic.get('views', 0),
            'replies': topic.get('reply_count', 0),
            'likes': topic.get('like_count', 0),
            'posted_at': self._parse_date(created_at),
            'last_posted_at': self._parse_date(last_posted),
            'category_id': topic.get('category_id'),
            'tags': topic.get('tags', [])
        }
        
        return processed
    
    def _parse_date(self, date_str: str) -> datetime:
        """Parse ISO date string to datetime."""
        if not date_str:
            return datetime.utcnow()
        
        try:
            # Remove timezone info and microseconds for simplicity
            if 'T' in date_str:
                date_str = date_str.split('.')[0].replace('T', ' ').replace('Z', '')
            return datetime.strptime(date_str, '%Y-%m-%d %H:%M:%S')
        except:
            return datetime.utcnow()
    
    def save_topic_to_database(self, topic_data: Dict) -> Optional[int]:
        """
        Save topic to database.
        
        Args:
            topic_data: Processed topic dictionary
            
        Returns:
            Post ID if saved successfully
        """
        with get_session() as session:
            try:
                # Check if already exists
                existing = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    platform_post_id=str(topic_data['id'])
                ).first()
                
                if existing:
                    # Update stats
                    existing.view_count = topic_data.get('views', 0)
                    existing.comment_count = topic_data.get('replies', 0)
                    existing.like_count = topic_data.get('likes', 0)
                    existing.updated_at = datetime.utcnow()
                    
                    # Extract content if missing
                    if not existing.content or existing.content == '':
                        # Fetch full topic details to get post content
                        topic_details = self.fetch_topic_details(topic_data['id'])
                        
                        if topic_details:
                            # Get the first post content (original post)
                            posts = topic_details.get('post_stream', {}).get('posts', [])
                            if posts:
                                first_post = posts[0]
                                full_content = first_post.get('cooked', '')  # 'cooked' is the HTML content
                                # Strip HTML tags for plain text
                                import re
                                full_content = re.sub('<[^<]+?>', '', full_content)
                                if full_content:
                                    existing.content = full_content
                    
                    session.commit()
                    return existing.id
                
                # Create author
                author = session.query(Author).filter_by(
                    platform_id=self.platform_id,
                    username=topic_data['author']
                ).first()
                
                if not author:
                    author = Author(
                        username=topic_data['author'],
                        platform_id=self.platform_id
                    )
                    session.add(author)
                    session.flush()
                
                # Fetch full topic details to get post content
                topic_details = self.fetch_topic_details(topic_data['id'])
                full_content = ''
                
                if topic_details:
                    # Get the first post content (original post)
                    posts = topic_details.get('post_stream', {}).get('posts', [])
                    if posts:
                        first_post = posts[0]
                        full_content = first_post.get('cooked', '')  # 'cooked' is the HTML content
                        # Strip HTML tags for plain text
                        import re
                        full_content = re.sub('<[^<]+?>', '', full_content)
                
                # Create post
                post = Post(
                    platform_id=self.platform_id,
                    author_id=author.id,
                    platform_post_id=str(topic_data['id']),
                    title=topic_data['title'],
                    url=topic_data['url'],
                    content=full_content if full_content else topic_data.get('excerpt', ''),
                    view_count=topic_data.get('views', 0),
                    comment_count=topic_data.get('replies', 0),
                    like_count=topic_data.get('likes', 0),
                    posted_at=topic_data['posted_at'],
                    scraped_at=datetime.utcnow()
                )
                
                # Add tags if present
                if topic_data.get('tags'):
                    post.tags = ','.join(topic_data['tags'])
                
                session.add(post)
                session.commit()
                
                # Auto-analyze the post if Ollama is available
                try:
                    from src.ai.analysis_helper import analyze_post_if_available
                    analyze_post_if_available(post.id, session)
                except Exception as e:
                    logger.debug(f"Auto-analysis not performed: {e}")
                
                logger.info(f"Saved topic: {topic_data['title'][:60]}...")
                return post.id
                
            except Exception as e:
                logger.error(f"Error saving topic: {e}")
                session.rollback()
                return None
    
    def fetch_topic_comments(self, topic_id: int, post_id: int) -> int:
        """
        Fetch and save comments for a topic.
        
        Args:
            topic_id: Discourse topic ID
            post_id: Database post ID
            
        Returns:
            Number of comments saved
        """
        try:
            details = self.fetch_topic_details(topic_id)
            if not details:
                return 0
            
            posts = details.get('post_stream', {}).get('posts', [])
            comments_saved = 0
            
            with get_session() as session:
                # Skip first post (it's the topic itself)
                for post_data in posts[1:]:
                    try:
                        # Check if comment already exists
                        platform_comment_id = str(post_data.get('id'))
                        existing = session.query(CommentModel).filter_by(
                            post_id=post_id,
                            platform_comment_id=platform_comment_id
                        ).first()
                        
                        if existing:
                            continue
                        
                        # Get or create author
                        username = post_data.get('username', 'Unknown')
                        author = session.query(Author).filter_by(
                            platform_id=self.platform_id,
                            username=username
                        ).first()
                        
                        if not author:
                            author = Author(
                                username=username,
                                platform_id=self.platform_id
                            )
                            session.add(author)
                            session.flush()
                        
                        # Create comment
                        comment = CommentModel(
                            post_id=post_id,
                            author_id=author.id,
                            platform_comment_id=platform_comment_id,
                            content=post_data.get('cooked', ''),  # HTML content
                            raw_content=post_data.get('raw', ''),  # Raw markdown
                            like_count=post_data.get('like_count', 0),
                            posted_at=self._parse_date(post_data.get('created_at')),
                            scraped_at=datetime.utcnow()
                        )
                        
                        session.add(comment)
                        comments_saved += 1
                        
                    except Exception as e:
                        logger.error(f"Error saving comment: {e}")
                        continue
                
                session.commit()
                logger.info(f"Saved {comments_saved} comments for topic {topic_id}")
                return comments_saved
                
        except Exception as e:
            logger.error(f"Error fetching comments for topic {topic_id}: {e}")
            return 0
    
    def _extract_and_save_post_content(self, post_id: int) -> Optional[str]:
        """
        Extract and save post content by visiting the post URL.
        
        Args:
            post_id: Database post ID
            
        Returns:
            Extracted content or None
        """
        with get_session() as session:
            try:
                # Get post info
                post = session.query(Post).filter_by(id=post_id).first()
                if not post:
                    logger.error(f"Post {post_id} not found")
                    return None
                
                # Visit the post URL to get content
                response = self.session.get(post.url, timeout=10)
                if response.status_code != 200:
                    logger.warning(f"Failed to fetch {post.url}: {response.status_code}")
                    return None
                
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Arduino Forum uses Discourse structure
                content_selectors = [
                    'div.cooked',  # Main post content
                    'div.post article div.cooked',  # Nested content
                    'article div.cooked',  # Alternative structure
                    'div.topic-body div.cooked',  # Topic body
                    'div.post-content',  # Generic post content
                    'main article',  # Main article content
                ]
                
                content = ""
                for selector in content_selectors:
                    elements = soup.select(selector)
                    if elements:
                        content = ' '.join([elem.get_text(strip=True) for elem in elements])
                        if content and len(content) > 50:  # Ensure meaningful content
                            break
                
                if not content or len(content) < 50:
                    # Fallback to body text
                    body = soup.find('body')
                    if body:
                        content = body.get_text(strip=True)
                
                # Limit content length
                if content and len(content) > 10000:
                    content = content[:10000] + "..."
                
                if content and len(content) > 50:
                    # Update database
                    post.content = content
                    post.updated_at = datetime.utcnow()
                    session.commit()
                    
                    logger.info(f"Extracted {len(content)} chars of content for post {post_id}")
                    return content
                else:
                    logger.warning(f"No meaningful content found for post {post_id}")
                    return None
                    
            except Exception as e:
                logger.error(f"Error extracting content for post {post_id}: {e}")
                return None
    
    def run_scraper(self, max_pages: int = 3, fetch_comments: bool = True):
        """
        Main scraping method.
        
        Args:
            max_pages: Maximum pages to scrape per category
            fetch_comments: Whether to fetch comments
        """
        logger.info("Starting Arduino Forum scraper...")
        
        total_topics = 0
        saved_topics = 0
        total_comments = 0
        
        try:
            # Search for specific Microchip terms
            search_terms = ['atmega', 'avr', 'pic microcontroller', 'atmel', 'samd21']
            
            for term in search_terms:
                logger.info(f"Searching for: {term}")
                topics = self.search_topics(term)
                
                for topic in topics[:20]:  # Limit to 20 per search
                    processed = self.process_topic(topic)
                    if processed:
                        total_topics += 1
                        post_id = self.save_topic_to_database(processed)
                        if post_id:
                            saved_topics += 1
                            
                            # Fetch comments
                            if fetch_comments:
                                comments = self.fetch_topic_comments(processed['id'], post_id)
                                total_comments += comments
                                time.sleep(1)  # Rate limiting
                
                time.sleep(2)  # Rate limiting between searches
            
            # Also check latest topics in relevant categories
            for category_id in self.RELEVANT_CATEGORIES:
                logger.info(f"Fetching from category {category_id}")
                
                for page in range(max_pages):
                    topics = self.fetch_category_topics(category_id, page)
                    if not topics:
                        break
                    
                    for topic in topics:
                        processed = self.process_topic(topic)
                        if processed:
                            total_topics += 1
                            post_id = self.save_topic_to_database(processed)
                            if post_id:
                                saved_topics += 1
                                
                                if fetch_comments and processed.get('replies', 0) > 0:
                                    comments = self.fetch_topic_comments(processed['id'], post_id)
                                    total_comments += comments
                                    time.sleep(1)
                    
                    time.sleep(2)  # Rate limiting between pages
            
            # Log scraping session
            with get_session() as session:
                log_entry = ScrapingLog(
                    platform_id=self.platform_id,
                    items_scraped=total_topics,
                    items_new=saved_topics,
                    status='completed'
                )
                session.add(log_entry)
                session.commit()
            
            logger.info(f"Scraping completed. Topics: {saved_topics}/{total_topics}, Comments: {total_comments}")
            
        except Exception as e:
            logger.error(f"Scraping failed: {e}")

def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Arduino Forum Scraper')
    parser.add_argument('--pages', type=int, default=2, help='Max pages per category')
    parser.add_argument('--no-comments', action='store_true', help='Skip fetching comments')
    args = parser.parse_args()
    
    try:
        scraper = ArduinoForumScraper()
        scraper.run_scraper(
            max_pages=args.pages,
            fetch_comments=not args.no_comments
        )
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()