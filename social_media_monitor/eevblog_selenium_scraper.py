#!/usr/bin/env python3
"""
EEVblog forum scraper using Selenium.
Scrapes recent posts from the EEVblog Electronics Community Forum.
"""

import sys
import time
import random
import re
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from urllib.parse import urljoin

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
from microchip_keywords import MICROCHIP_KEYWORDS

logger = get_logger(__name__)

class EEVblogSeleniumScraper:
    """Selenium scraper for EEVblog forum."""
    
    BASE_URL = "https://www.eevblog.com/forum"
    RECENT_URL = "https://www.eevblog.com/forum/recent/"
    
    # Use Microchip Technology specific keywords
    KEYWORDS = MICROCHIP_KEYWORDS
    
    def __init__(self, headless: bool = True, fetch_comments: bool = True):
        """Initialize the scraper."""
        self.driver = None
        self.headless = headless
        self.fetch_comments = fetch_comments
        self.platform_id = None
        self._setup_driver()
        self._initialize_database()
    
    def _setup_driver(self):
        """Set up Chrome WebDriver."""
        options = Options()

        if self.headless:
            options.add_argument('--headless')

        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-blink-features=AutomationControlled')

        # Ignore SSL certificate errors
        options.add_argument('--ignore-certificate-errors')
        options.add_argument('--ignore-ssl-errors')
        options.add_argument('--allow-insecure-localhost')
        options.add_argument('--allow-running-insecure-content')

        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)

        # Accept all certificates
        options.set_capability('acceptInsecureCerts', True)
        
        # Get ChromeDriver
        driver_path = ChromeDriverManager().install()
        
        # Fix path for Windows
        if '/' in driver_path and sys.platform == 'win32':
            driver_path = driver_path.replace('/', '\\')
            if 'chromedriver-win32' in driver_path:
                driver_path = driver_path.replace('\\THIRD_PARTY_NOTICES.chromedriver', '\\chromedriver.exe')
        
        service = Service(driver_path)
        self.driver = webdriver.Chrome(service=service, options=options)
        
        # Additional stealth
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        logger.info("Chrome WebDriver initialized for EEVblog")
    
    def _initialize_database(self):
        """Initialize database platform."""
        with get_session() as session:
            platform = session.query(Platform).filter_by(name='EEVblog').first()
            if not platform:
                platform = Platform(
                    name='EEVblog',
                    type='forum',
                    base_url=self.BASE_URL
                )
                session.add(platform)
                session.commit()
                logger.info("Created EEVblog platform in database")
            self.platform_id = platform.id
    
    def scrape_recent_posts(self, pages: int = 1) -> List[Dict]:
        """Scrape recent posts from the forum."""
        all_posts = []
        
        for page in range(pages):
            page_url = f"{self.RECENT_URL}?start={page * 25}" if page > 0 else self.RECENT_URL
            logger.info(f"Scraping page {page + 1}: {page_url}")
            
            self.driver.get(page_url)
            time.sleep(random.uniform(2, 4))
            
            # Wait for posts to load - recent page has different structure
            try:
                WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "h5 a, div.windowbg"))
                )
            except TimeoutException:
                logger.warning(f"Timeout waiting for posts on page {page + 1}")
                continue
            
            # Find post elements - recent page has h5 elements with forum/topic structure
            # Each post is a div containing an h5 and a p tag
            post_elements = self.driver.find_elements(By.XPATH, "//h5/parent::div")
            
            # If that doesn't work, try h5 elements directly
            if not post_elements:
                post_elements = self.driver.find_elements(By.TAG_NAME, "h5")
            
            # Fallback to windowbg divs (some pages might use this)
            if not post_elements:
                post_elements = self.driver.find_elements(By.CSS_SELECTOR, "div.windowbg")
                
            logger.info(f"Found {len(post_elements)} post elements")
            
            for element in post_elements:
                try:
                    post_data = self._extract_post_data(element)
                    if post_data:
                        # For now, keep all posts without filtering
                        # if self._contains_keywords(post_data.get('title', '')):
                        all_posts.append(post_data)
                        logger.info(f"Found post: {post_data['title'][:60]}...")
                        # else:
                        #     logger.debug(f"Filtered out (no keywords): {post_data['title'][:60]}...")
                except Exception as e:
                    logger.error(f"Error extracting post data: {e}")
                    continue
            
            # Small delay between pages
            if page < pages - 1:
                time.sleep(random.uniform(3, 5))
        
        return all_posts
    
    def _extract_post_data(self, element) -> Optional[Dict]:
        """Extract post data from element."""
        try:
            post_data = {}
            
            # Different extraction based on element type
            if element.tag_name == 'h5':
                # Direct h5 element - extract from it and its parent div
                # Find the message link
                links = element.find_elements(By.TAG_NAME, "a")
                for link in links:
                    href = link.get_attribute('href')
                    if '/msg' in href:
                        post_data['title'] = link.text.strip()
                        if post_data['title'].startswith("Re: "):
                            post_data['title'] = post_data['title'][4:]  # Remove "Re: "
                        post_data['url'] = href
                        break
                
                # Try to find author and time from parent div's p tag
                try:
                    parent = element.find_element(By.XPATH, "..")
                    p_elem = parent.find_element(By.TAG_NAME, "p")
                    text = p_elem.text
                    if "Last post by" in text:
                        author_match = re.search(r'Last post by (.+?) on', text)
                        if author_match:
                            post_data['author'] = author_match.group(1)
                        else:
                            post_data['author'] = 'Unknown'
                        
                        # Get time from em tag
                        try:
                            em_elem = p_elem.find_element(By.TAG_NAME, "em")
                            post_data['posted_at'] = self._parse_date(em_elem.text.strip())
                        except:
                            post_data['posted_at'] = datetime.utcnow()
                    else:
                        post_data['author'] = 'Unknown'
                        post_data['posted_at'] = datetime.utcnow()
                except:
                    post_data['author'] = 'Unknown'
                    post_data['posted_at'] = datetime.utcnow()
                    
            elif element.tag_name == 'tr':
                # Table row format (Info Center recent posts)
                subject_elem = element.find_element(By.CSS_SELECTOR, "td.subject a")
                post_data['title'] = subject_elem.text.strip()
                post_data['url'] = subject_elem.get_attribute('href')
                
                # Get author
                try:
                    author_elem = element.find_element(By.CSS_SELECTOR, "td.poster a")
                    post_data['author'] = author_elem.text.strip()
                except:
                    post_data['author'] = 'Unknown'
                
                # Get time
                try:
                    time_elem = element.find_element(By.CSS_SELECTOR, "td.time")
                    post_data['posted_at'] = self._parse_date(time_elem.text.strip())
                except:
                    post_data['posted_at'] = datetime.utcnow()
                    
            elif element.tag_name == 'div':
                # Div format (recent posts page)
                # Find topic link
                topic_link = element.find_element(By.CSS_SELECTOR, "h5 a[href*='/msg']")
                post_data['title'] = topic_link.text.strip()
                if post_data['title'].startswith("Re: "):
                    post_data['title'] = post_data['title'][4:]  # Remove "Re: "
                post_data['url'] = topic_link.get_attribute('href')
                
                # Get author from paragraph
                try:
                    p_elem = element.find_element(By.TAG_NAME, "p")
                    text = p_elem.text
                    if "Last post by" in text:
                        author_match = re.search(r'Last post by (.+?) on', text)
                        if author_match:
                            post_data['author'] = author_match.group(1)
                        else:
                            post_data['author'] = 'Unknown'
                except:
                    post_data['author'] = 'Unknown'
                
                # Get time
                try:
                    em_elem = element.find_element(By.TAG_NAME, "em")
                    post_data['posted_at'] = self._parse_date(em_elem.text.strip())
                except:
                    post_data['posted_at'] = datetime.utcnow()
                    
            else:
                # Direct link format
                post_data['title'] = element.text.strip()
                post_data['url'] = element.get_attribute('href')
                post_data['author'] = 'Unknown'
                post_data['posted_at'] = datetime.utcnow()
            
            # Extract topic ID from URL
            topic_match = re.search(r'topic=(\d+)', post_data.get('url', ''))
            if topic_match:
                post_data['topic_id'] = topic_match.group(1)
            
            # Clean up URL to point to topic, not specific message
            if 'msg' in post_data.get('url', ''):
                # Convert message URL to topic URL
                url = post_data['url']
                if 'topic=' in url:
                    # Extract topic ID and build clean URL
                    topic_match = re.search(r'topic=(\d+)', url)
                    if topic_match:
                        board_match = re.search(r'/forum/([^/]+)/', url)
                        if board_match:
                            board = board_match.group(1)
                            post_data['url'] = f"{self.BASE_URL}/{board}/{post_data['title'].lower().replace(' ', '-').replace(':', '')}-{topic_match.group(1)}/"
                        else:
                            post_data['url'] = f"{self.BASE_URL}/?topic={topic_match.group(1)}"
            
            return post_data if post_data.get('title') and post_data.get('url') else None
            
        except Exception as e:
            logger.error(f"Error extracting post data: {e}")
            return None
    
    def _parse_date(self, date_str: str) -> datetime:
        """Parse date string from forum."""
        if not date_str:
            return datetime.utcnow()
        
        date_str = date_str.strip()
        
        # Handle "Today at" format
        if "Today at" in date_str:
            time_part = date_str.replace("Today at", "").strip()
            try:
                time_obj = datetime.strptime(time_part, "%I:%M:%S %p")
                return datetime.utcnow().replace(
                    hour=time_obj.hour,
                    minute=time_obj.minute,
                    second=time_obj.second
                )
            except:
                return datetime.utcnow()
        
        # Handle "Yesterday at" format
        if "Yesterday at" in date_str:
            time_part = date_str.replace("Yesterday at", "").strip()
            try:
                time_obj = datetime.strptime(time_part, "%I:%M:%S %p")
                yesterday = datetime.utcnow() - timedelta(days=1)
                return yesterday.replace(
                    hour=time_obj.hour,
                    minute=time_obj.minute,
                    second=time_obj.second
                )
            except:
                return datetime.utcnow() - timedelta(days=1)
        
        # Handle other date formats
        for fmt in [
            "%B %d, %Y, %I:%M:%S %p",
            "%b %d, %Y, %I:%M:%S %p",
            "%B %d, %Y",
            "%b %d, %Y"
        ]:
            try:
                return datetime.strptime(date_str, fmt)
            except:
                continue
        
        return datetime.utcnow()
    
    def _contains_keywords(self, text: str) -> bool:
        """Check if text contains electronics keywords."""
        text_lower = text.lower()
        return any(keyword in text_lower for keyword in self.KEYWORDS)
    
    def fetch_post_comments(self, post_url: str, post_id: int) -> int:
        """Fetch comments for a specific post."""
        if not self.fetch_comments:
            return 0
            
        logger.info(f"Fetching comments for: {post_url}")
        self.driver.get(post_url)
        time.sleep(random.uniform(2, 4))
        
        comments_saved = 0
        
        # Find all message/post elements on the page
        message_elements = self.driver.find_elements(By.CSS_SELECTOR, "div.post_wrapper")
        
        if not message_elements:
            # Try alternative selectors for SMF forums
            message_elements = self.driver.find_elements(By.CSS_SELECTOR, "div.windowbg, div.windowbg2")
        
        logger.info(f"Found {len(message_elements)} messages")
        
        with get_session() as session:
            for idx, msg_elem in enumerate(message_elements):
                try:
                    comment_data = {}
                    
                    # Get message content
                    try:
                        content_elem = msg_elem.find_element(By.CSS_SELECTOR, "div.post")
                        comment_data['content'] = content_elem.text.strip()[:2000]  # Limit content
                    except:
                        continue
                    
                    if not comment_data['content']:
                        continue
                    
                    # Get author
                    try:
                        author_elem = msg_elem.find_element(By.CSS_SELECTOR, "div.poster h4 a")
                        comment_data['author'] = author_elem.text.strip()
                    except:
                        comment_data['author'] = 'Guest'
                    
                    # Get post time
                    try:
                        time_elem = msg_elem.find_element(By.CSS_SELECTOR, "div.smalltext")
                        comment_data['posted_at'] = self._parse_date(time_elem.text.strip())
                    except:
                        comment_data['posted_at'] = datetime.utcnow()
                    
                    # Generate unique comment ID
                    comment_data['platform_comment_id'] = f"{post_url}#msg-{idx}"
                    
                    # Check if comment exists
                    existing = session.query(CommentModel).filter_by(
                        post_id=post_id,
                        platform_comment_id=comment_data['platform_comment_id']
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
                    
                    # Create comment
                    comment = CommentModel(
                        post_id=post_id,
                        author_id=author.id,
                        platform_comment_id=comment_data['platform_comment_id'],
                        content=comment_data['content'],
                        posted_at=comment_data['posted_at'],
                        scraped_at=datetime.utcnow()
                    )
                    
                    session.add(comment)
                    comments_saved += 1
                    
                    if idx == 0:
                        logger.info(f"First post preview: {comment_data['content'][:100]}...")
                    
                except Exception as e:
                    logger.error(f"Error extracting comment: {e}")
                    continue
            
            session.commit()
            logger.info(f"Saved {comments_saved} comments")
        
        return comments_saved
    
    def save_post_to_database(self, post_data: Dict) -> Optional[int]:
        """Save post to database."""
        with get_session() as session:
            try:
                # Check if exists
                existing = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    url=post_data['url']
                ).first()
                
                if existing:
                    # Extract content if missing
                    if not existing.content:
                        content = self._extract_and_save_post_content(existing.id)
                        if content:
                            existing.content = content
                            existing.updated_at = datetime.utcnow()
                            session.commit()
                    
                    logger.debug(f"Post already exists: {post_data['title']}")
                    return existing.id
                
                # Get or create author
                author = session.query(Author).filter_by(
                    platform_id=self.platform_id,
                    username=post_data['author']
                ).first()
                
                if not author:
                    author = Author(
                        username=post_data['author'],
                        platform_id=self.platform_id
                    )
                    session.add(author)
                    session.flush()
                
                # Create post
                post = Post(
                    platform_id=self.platform_id,
                    author_id=author.id,
                    platform_post_id=post_data.get('topic_id', post_data['url'].split('/')[-1]),
                    title=post_data['title'],
                    url=post_data['url'],
                    posted_at=post_data['posted_at'],
                    scraped_at=datetime.utcnow()
                )
                
                session.add(post)
                session.flush()  # Get the post ID
                
                # Extract and save post content
                content = self._extract_and_save_post_content(post.id)
                if content:
                    post.content = content
                
                session.commit()
                
                # Skip auto-analysis during scraping for speed
                # Sentiment analysis will be run separately after scraping
                # try:
                #     from src.ai.analysis_helper import analyze_post_if_available
                #     analyze_post_if_available(post.id, session)
                # except Exception as e:
                #     logger.debug(f"Auto-analysis not performed: {e}")
                
                logger.info(f"Saved post: {post_data['title']}")
                return post.id
                
            except Exception as e:
                logger.error(f"Error saving post: {e}")
                session.rollback()
                return None
    
    def run_scraper(self, pages: int = 1):
        """Main scraping method."""
        logger.info(f"Starting EEVblog scraper for {pages} page(s)...")
        
        total_posts = 0
        saved_posts = 0
        total_comments = 0
        
        try:
            # Scrape recent posts
            posts = self.scrape_recent_posts(pages)
            total_posts = len(posts)
            
            for post in posts:
                post_id = self.save_post_to_database(post)
                if post_id:
                    saved_posts += 1
                    
                    # Fetch comments if enabled
                    if self.fetch_comments:
                        comments_count = self.fetch_post_comments(post['url'], post_id)
                        total_comments += comments_count
                        
                        # Small delay between posts
                        time.sleep(random.uniform(2, 4))
            
            # Log session
            with get_session() as session:
                log_entry = ScrapingLog(
                    platform_id=self.platform_id,
                    items_scraped=total_posts,
                    items_new=saved_posts,
                    status='completed'
                )
                session.add(log_entry)
                session.commit()
            
            logger.info(f"Scraping completed. Posts: {saved_posts}/{total_posts}, Comments: {total_comments}")
            
        except Exception as e:
            logger.error(f"Scraping failed: {e}")
        finally:
            self.cleanup()
    
    def _extract_and_save_post_content(self, post_id: int) -> Optional[str]:
        """
        Extract and save the main post content from the current page.
        
        Args:
            post_id: Database ID of the post
            
        Returns:
            Extracted content string or None
        """
        try:
            # Get the post URL from database
            with get_session() as session:
                post = session.query(Post).filter_by(id=post_id).first()
                if not post:
                    return None
                
                post_url = post.url
            
            # Navigate to the post if we're not already there
            current_url = self.driver.current_url
            if current_url != post_url:
                logger.info(f"Navigating to post: {post_url}")
                self.driver.get(post_url)
                time.sleep(random.uniform(2, 4))
            
            # Try different selectors for post content on EEVblog (SMF forum)
            # Updated based on testing - these selectors actually work
            content_selectors = [
                # These work best on EEVblog
                "div.postarea div.inner",  # Best selector - post area inner content
                "div.inner",  # Inner content area (fallback)
                "div.post",  # General post selector (fallback)
                # Legacy selectors kept just in case
                "div.post_body",  # Primary post body
                "div.messageContent",  # Message content
                "td.td_headerandpost",  # Table-based layout
            ]
            
            content_text = None
            for selector in content_selectors:
                try:
                    elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    for element in elements:
                        text = element.text.strip()
                        if len(text) > 50:  # Only consider substantial content
                            content_text = text[:10000]  # Limit to 10000 chars
                            logger.debug(f"Found content with selector '{selector}': {len(text)} chars")
                            break
                    if content_text:
                        break
                except Exception as e:
                    logger.debug(f"Selector '{selector}' failed: {e}")
                    continue
            
            # Fallback: try to get content from main element or body
            if not content_text:
                try:
                    main_elem = self.driver.find_element(By.TAG_NAME, "main")
                    main_text = main_elem.text.strip()
                    if len(main_text) > 100:
                        content_text = main_text[:5000]  # Smaller limit for main fallback
                        logger.debug(f"Using main fallback content: {len(main_text)} chars")
                except:
                    # Try body as last resort
                    try:
                        body_elem = self.driver.find_element(By.TAG_NAME, "body")
                        body_text = body_elem.text.strip()
                        if len(body_text) > 100:
                            content_text = body_text[:3000]  # Even smaller limit for body
                            logger.debug(f"Using body fallback content: {len(body_text)} chars")
                    except:
                        pass
            
            if content_text:
                logger.info(f"Extracted {len(content_text)} chars of content for post {post_id}")
                return content_text
            else:
                logger.warning(f"No content found for post {post_id}")
                return None
                
        except Exception as e:
            logger.error(f"Error extracting post content: {e}")
            return None
    
    def cleanup(self):
        """Clean up resources."""
        if self.driver:
            self.driver.quit()
            logger.info("Driver closed")

def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='EEVblog Forum Scraper')
    parser.add_argument('--pages', type=int, default=1, help='Number of pages to scrape')
    parser.add_argument('--headless', action='store_true', help='Run in headless mode')
    parser.add_argument('--no-comments', action='store_true', help='Skip fetching comments')
    args = parser.parse_args()
    
    try:
        scraper = EEVblogSeleniumScraper(
            headless=args.headless,
            fetch_comments=not args.no_comments
        )
        scraper.run_scraper(pages=args.pages)
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()