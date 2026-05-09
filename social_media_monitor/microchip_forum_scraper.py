#!/usr/bin/env python3
"""
Microchip official forum scraper using Selenium.
Scrapes posts from forum.microchip.com which hosts all Microchip communities.
"""

import sys
import time
import re
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from urllib.parse import urljoin, urlparse, parse_qs

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service

# Add src to path for database access
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Platform, Author, Post, Comment as CommentModel, ScrapingLog
from src.utils.logger import get_logger

logger = get_logger(__name__)

class MicrochipForumScraper:
    """Selenium-based scraper for Microchip official forum."""
    
    BASE_URL = "https://forum.microchip.com"
    
    # Main forum URL with all topics
    MAIN_URL = "https://forum.microchip.com/s/"
    
    # Just use the main latest posts feed - no need for separate sections
    FORUM_SECTIONS = [
        "?selectedlist=section1",  # Latest posts from all sections
    ]
    
    def __init__(self, headless: bool = True):
        """
        Initialize Selenium scraper.
        
        Args:
            headless: Run browser in headless mode
        """
        self.driver = None
        self.headless = headless
        self.platform_id = None
        self._setup_driver()
        self._initialize_database()
    
    def _setup_driver(self):
        """Set up Chrome WebDriver with stealth settings."""
        options = Options()
        
        if self.headless:
            options.add_argument('--headless')
        
        # Stealth mode settings
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        options.add_argument('--disable-gpu')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--window-size=1920,1080')
        options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        
        try:
            # Get ChromeDriver
            driver_path = ChromeDriverManager().install()
            
            # Fix path for Windows
            if '/' in driver_path and sys.platform == 'win32':
                driver_path = driver_path.replace('/', '\\')
                # Handle the chromedriver-win32 subdirectory structure
                if 'chromedriver-win32' in driver_path:
                    # The actual chromedriver.exe is in the chromedriver-win32 subdirectory
                    driver_path = driver_path.replace('\\THIRD_PARTY_NOTICES.chromedriver', '\\chromedriver.exe')
            
            logger.info(f"Using ChromeDriver at: {driver_path}")
            
            # Create service
            service = Service(driver_path)
            
            # Create driver
            self.driver = webdriver.Chrome(service=service, options=options)
            
            # Execute stealth scripts
            self.driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
                'source': '''
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    })
                '''
            })
            
            logger.info("Chrome WebDriver initialized successfully for Microchip Forum")
            
        except Exception as e:
            logger.error(f"Failed to initialize WebDriver: {e}")
            raise
    
    def _initialize_database(self):
        """Initialize database platform."""
        with get_session() as session:
            platform = session.query(Platform).filter_by(name='Microchip Forum').first()
            if not platform:
                platform = Platform(
                    name='Microchip Forum',
                    base_url=self.BASE_URL
                )
                session.add(platform)
                session.commit()
            self.platform_id = platform.id
            logger.info(f"Platform initialized: Microchip Forum (ID: {self.platform_id})")
    
    def navigate_to_page(self, url: str) -> bool:
        """
        Navigate to URL with retry logic.
        
        Args:
            url: URL to navigate to
            
        Returns:
            True if successful
        """
        max_retries = 3
        
        for attempt in range(max_retries):
            try:
                logger.info(f"Navigating to: {url}")
                self.driver.get(url)
                
                # Wait for page to load
                WebDriverWait(self.driver, 15).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
                
                # Additional wait for dynamic content
                time.sleep(3)
                
                return True
                
            except TimeoutException:
                logger.warning(f"Timeout on attempt {attempt + 1}")
                if attempt < max_retries - 1:
                    time.sleep(5)
                    
            except Exception as e:
                logger.error(f"Navigation error: {e}")
                return False
        
        return False
    
    def scrape_forum_section(self, section_filter: str = "", max_pages: int = 2) -> List[Dict]:
        """
        Scrape a forum section.
        
        Args:
            section_filter: Query string filter (e.g., "?filters=pic")
            max_pages: Maximum pages to scrape
            
        Returns:
            List of topic dictionaries
        """
        topics = []
        
        for page in range(1, max_pages + 1):
            offset = (page - 1) * 25  # 25 items per page
            url = f"{self.MAIN_URL}{section_filter}&page={page}&offset={offset}"
            
            if not self.navigate_to_page(url):
                logger.warning(f"Failed to load page {page}")
                continue
            
            # Wait for posts to load (increased for reliability)
            time.sleep(5)
            
            # Find post elements using XPATH (works better with Lightning Web Components)
            post_elements = []
            
            try:
                # Try to find post title divs
                title_elements = self.driver.find_elements(By.XPATH, "//div[contains(@class, 'post-title')]")
                
                if title_elements:
                    logger.info(f"Found {len(title_elements)} posts on page {page}")
                    post_elements = title_elements
                else:
                    logger.warning(f"No posts found on page {page}")
                    continue
                    
            except Exception as e:
                logger.error(f"Error finding posts: {e}")
                continue
            
            # Extract data from each post
            for element in post_elements:
                topic = self._extract_topic_data(element)
                if topic:
                    topics.append(topic)
                    logger.info(f"Found topic: {topic.get('title', '')[:60]}...")
            
            # Rate limiting
            time.sleep(2)
        
        return topics
    
    def _extract_topic_data(self, element) -> Optional[Dict]:
        """
        Extract topic data from a post element.
        
        Args:
            element: Selenium WebElement
            
        Returns:
            Topic dictionary or None
        """
        try:
            topic_data = {}
            
            # Find the link within the post title
            try:
                link = element.find_element(By.TAG_NAME, "a")
                topic_data['title'] = link.text.strip()
                topic_data['url'] = link.get_attribute('href')
                
                if not topic_data['url']:
                    return None
                    
            except NoSuchElementException:
                logger.debug("No link found in post title")
                return None
            
            # Try to find the parent container for additional info
            try:
                # Go up to find the post container
                parent = element.find_element(By.XPATH, "./parent::*")
                
                # Look for author
                try:
                    author_elem = parent.find_element(By.XPATH, ".//span[contains(@class, 'author')]")
                    topic_data['author'] = author_elem.text.strip()
                except:
                    topic_data['author'] = 'Unknown'
                
                # Look for statistics (views, replies)
                try:
                    stats = parent.find_elements(By.XPATH, ".//div[contains(@class, 'post-statistics')]//span")
                    for stat in stats:
                        text = stat.text.strip()
                        if 'Views' in text:
                            match = re.search(r'(\d+)', text)
                            if match:
                                topic_data['views'] = int(match.group(1))
                        elif 'Replies' in text or 'Reply' in text:
                            match = re.search(r'(\d+)', text)
                            if match:
                                topic_data['replies'] = int(match.group(1))
                except:
                    pass
                
                # Look for date
                try:
                    date_elem = parent.find_element(By.TAG_NAME, "lightning-formatted-date-time")
                    date_str = date_elem.get_attribute('value')
                    topic_data['posted_at'] = self._parse_date(date_str)
                except:
                    topic_data['posted_at'] = datetime.utcnow()
                    
            except Exception as e:
                logger.debug(f"Error getting additional info: {e}")
            
            # Set defaults
            if 'views' not in topic_data:
                topic_data['views'] = 0
            if 'replies' not in topic_data:
                topic_data['replies'] = 0
            if 'posted_at' not in topic_data:
                topic_data['posted_at'] = datetime.utcnow()
            
            return topic_data
            
        except Exception as e:
            logger.error(f"Error extracting topic data: {e}")
            return None
    
    def _parse_date(self, date_str: str) -> datetime:
        """Parse date string to datetime."""
        if not date_str:
            return datetime.utcnow()
        
        try:
            # Handle ISO format
            if 'T' in date_str:
                date_str = date_str.split('.')[0].replace('T', ' ').replace('Z', '')
                return datetime.strptime(date_str, '%Y-%m-%d %H:%M:%S')
        except:
            pass
        
        # Handle relative dates
        if 'ago' in date_str.lower():
            match = re.search(r'(\d+)\s*(minute|hour|day|week|month|year)', date_str.lower())
            if match:
                num = int(match.group(1))
                unit = match.group(2)
                
                if unit == 'minute':
                    return datetime.utcnow() - timedelta(minutes=num)
                elif unit == 'hour':
                    return datetime.utcnow() - timedelta(hours=num)
                elif unit == 'day':
                    return datetime.utcnow() - timedelta(days=num)
                elif unit == 'week':
                    return datetime.utcnow() - timedelta(weeks=num)
                elif unit == 'month':
                    return datetime.utcnow() - timedelta(days=num*30)
                elif unit == 'year':
                    return datetime.utcnow() - timedelta(days=num*365)
        
        return datetime.utcnow()
    
    def _extract_and_save_post_content(self, post_id: int):
        """
        Extract and save the main post content from the current page.
        
        Args:
            post_id: Database ID of the post
        """
        try:
            # Try different selectors for post content
            content_selectors = [
                "//div[contains(@class, 'post-content')]",
                "//div[contains(@class, 'post-body')]",
                "//div[contains(@class, 'message-content')]",
                "//div[contains(@class, 'article-content')]",
                "//div[contains(@class, 'question-content')]",
                "//div[contains(@class, 'topic-content')]",
                "//article[contains(@class, 'post')]//div[contains(@class, 'content')]",
                "//div[@class='cuf-feedBodyText']",  # Salesforce Community specific
                "//div[contains(@class, 'slds-rich-text-editor__output')]",
                "//div[contains(@class, 'cuf-body')]"
            ]
            
            content_text = ""
            
            for selector in content_selectors:
                try:
                    elements = self.driver.find_elements(By.XPATH, selector)
                    if elements:
                        # Get the first element's text (main post)
                        content_text = elements[0].text.strip()
                        if content_text:
                            logger.info(f"Found post content with selector: {selector} ({len(content_text)} chars)")
                            break
                except Exception as e:
                    continue
            
            if not content_text:
                # Try to get any text from the main content area
                try:
                    main_content = self.driver.find_element(By.XPATH, "//main")
                    content_text = main_content.text[:5000]  # Limit to 5000 chars
                    logger.info(f"Extracted content from main element ({len(content_text)} chars)")
                except:
                    logger.warning("Could not extract post content")
                    return
            
            # Update the post with content
            with get_session() as session:
                post = session.query(Post).filter_by(id=post_id).first()
                if post and content_text:
                    post.content = content_text[:10000]  # Limit to 10000 chars
                    post.updated_at = datetime.utcnow()
                    session.commit()
                    logger.info(f"Updated post {post_id} with content ({len(content_text)} chars)")
                    
        except Exception as e:
            logger.error(f"Error extracting post content: {e}")
    
    def fetch_post_comments(self, post_url: str, post_id: int) -> int:
        """
        Fetch comments and content for a specific post.
        
        Args:
            post_url: URL of the post
            post_id: Database ID of the post
            
        Returns:
            Number of comments saved
        """
        try:
            logger.info(f"Fetching content and comments for: {post_url}")
            
            if not self.navigate_to_page(post_url):
                logger.warning(f"Failed to navigate to post: {post_url}")
                return 0
            
            # Wait for page to load
            time.sleep(3)
            
            # First, extract the post content
            self._extract_and_save_post_content(post_id)
            
            # Look for comment/reply elements
            comment_elements = []
            
            # Try different selectors
            selectors = [
                "//div[contains(@class, 'reply')]",
                "//div[contains(@class, 'comment')]",
                "//div[contains(@class, 'response')]",
                "//article[contains(@class, 'comment')]"
            ]
            
            for selector in selectors:
                try:
                    elements = self.driver.find_elements(By.XPATH, selector)
                    if elements:
                        logger.info(f"Found {len(elements)} comments with selector: {selector}")
                        comment_elements = elements
                        break
                except:
                    continue
            
            if not comment_elements:
                logger.info("No comments found")
                return 0
            
            comments_saved = 0
            
            with get_session() as session:
                for element in comment_elements[:20]:  # Limit to 20 comments
                    try:
                        comment_data = self._extract_comment_data(element)
                        if not comment_data:
                            continue
                        
                        # Check if comment already exists
                        existing = session.query(CommentModel).filter_by(
                            post_id=post_id,
                            content=comment_data['content'][:500]  # Check first 500 chars
                        ).first()
                        
                        if existing:
                            continue
                        
                        # Get or create author
                        author = session.query(Author).filter_by(
                            platform_id=self.platform_id,
                            username=comment_data['author']
                        ).first()
                        
                        if not author:
                            author = Author(
                                username=comment_data['author'],
                                platform_id=self.platform_id
                            )
                            session.add(author)
                            session.flush()
                        
                        # Create comment with unique platform_comment_id
                        comment = CommentModel(
                            post_id=post_id,
                            author_id=author.id,
                            platform_comment_id=f"microchip_{post_id}_{comments_saved}",  # Generate unique ID
                            content=comment_data['content'],
                            posted_at=comment_data.get('posted_at', datetime.utcnow()),
                            scraped_at=datetime.utcnow()
                        )
                        
                        session.add(comment)
                        comments_saved += 1
                        
                    except Exception as e:
                        logger.error(f"Error saving comment: {e}")
                        continue
                
                session.commit()
                logger.info(f"Saved {comments_saved} comments")
                
            return comments_saved
            
        except Exception as e:
            logger.error(f"Error fetching comments: {e}")
            return 0
    
    def _extract_comment_data(self, element) -> Optional[Dict]:
        """Extract comment data from element."""
        try:
            comment_data = {}
            
            # Get comment text
            comment_data['content'] = element.text.strip()
            if not comment_data['content']:
                return None
            
            # Try to extract author
            try:
                author_elem = element.find_element(By.XPATH, ".//a[contains(@data-type, 'userprofile')]")
                comment_data['author'] = author_elem.text.strip()
            except:
                comment_data['author'] = 'Unknown'
            
            # Try to extract date
            try:
                date_elem = element.find_element(By.TAG_NAME, "lightning-formatted-date-time")
                date_str = date_elem.get_attribute('value')
                comment_data['posted_at'] = self._parse_date(date_str)
            except:
                comment_data['posted_at'] = datetime.utcnow()
            
            return comment_data
            
        except Exception as e:
            logger.error(f"Error extracting comment: {e}")
            return None
    
    def save_topic_to_database(self, topic_data: Dict) -> Optional[int]:
        """
        Save topic to database.
        
        Args:
            topic_data: Topic dictionary
            
        Returns:
            Post ID if saved successfully
        """
        with get_session() as session:
            try:
                # Check if already exists
                existing = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    url=topic_data['url']
                ).first()
                
                if existing:
                    # Update stats
                    existing.view_count = topic_data.get('views', 0)
                    existing.comment_count = topic_data.get('replies', 0)
                    existing.updated_at = datetime.utcnow()
                    session.commit()
                    return existing.id
                
                # Create author
                author = session.query(Author).filter_by(
                    platform_id=self.platform_id,
                    username=topic_data.get('author', 'Unknown')
                ).first()
                
                if not author:
                    author = Author(
                        username=topic_data.get('author', 'Unknown'),
                        platform_id=self.platform_id
                    )
                    session.add(author)
                    session.flush()
                
                # Create post
                post = Post(
                    platform_id=self.platform_id,
                    author_id=author.id,
                    platform_post_id=topic_data['url'].split('/')[-1],
                    title=topic_data['title'],
                    url=topic_data['url'],
                    view_count=topic_data.get('views', 0),
                    comment_count=topic_data.get('replies', 0),
                    posted_at=topic_data.get('posted_at', datetime.utcnow()),
                    scraped_at=datetime.utcnow(),
                    has_solution=topic_data.get('has_solution', False)
                )
                
                session.add(post)
                session.commit()
                
                # Skip auto-analysis during scraping for speed
                # Sentiment analysis will be run separately after scraping
                # try:
                #     from src.ai.analysis_helper import analyze_post_if_available
                #     analyze_post_if_available(post.id, session)
                # except Exception as e:
                #     logger.debug(f"Auto-analysis not performed: {e}")
                
                logger.info(f"Saved topic: {topic_data['title'][:60]}...")
                return post.id
                
            except Exception as e:
                logger.error(f"Error saving topic: {e}")
                session.rollback()
                return None
    
    def run_scraper(self, max_pages: int = 2, fetch_comments: bool = True):
        """
        Main scraping method.
        
        Args:
            max_pages: Max pages per section
            fetch_comments: Whether to fetch comments
        """
        logger.info("Starting Microchip Forum scraper...")
        
        total_topics = 0
        saved_topics = 0
        total_comments = 0
        
        try:
            # Scrape each forum section
            for section_filter in self.FORUM_SECTIONS:
                logger.info(f"Scraping section: {section_filter}")
                
                topics = self.scrape_forum_section(section_filter, max_pages)
                total_topics += len(topics)
                
                for i, topic in enumerate(topics):
                    post_id = self.save_topic_to_database(topic)
                    if post_id:
                        saved_topics += 1
                        
                        # Fetch content/comments for all posts
                        if fetch_comments:
                            logger.info(f"Fetching content/comments for post {i+1}/{len(topics)}: {topic['title'][:50]}...")
                            comments = self.fetch_post_comments(topic['url'], post_id)
                            total_comments += comments
                            time.sleep(2)  # Rate limiting
                
                # Rate limiting between sections
                time.sleep(3)
            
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
            
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Clean up resources."""
        if self.driver:
            self.driver.quit()
            logger.info("WebDriver closed")

def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Microchip Forum Scraper')
    parser.add_argument('--headless', action='store_true', help='Run in headless mode')
    parser.add_argument('--pages', type=int, default=1, help='Max pages per section')
    parser.add_argument('--no-comments', action='store_true', help='Skip fetching comments')
    args = parser.parse_args()
    
    try:
        scraper = MicrochipForumScraper(headless=args.headless)
        scraper.run_scraper(
            max_pages=args.pages,
            fetch_comments=not args.no_comments
        )
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()