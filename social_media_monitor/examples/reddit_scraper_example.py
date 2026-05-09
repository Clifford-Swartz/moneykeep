#!/usr/bin/env python3
"""
Example usage of the Reddit scraper.

This script demonstrates how to use the RedditScraper class to:
1. Scrape posts from electronics/embedded subreddits
2. Filter by electronics keywords
3. Store data in SQLite database
4. Handle rate limiting and errors
"""

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from src.scrapers.reddit_scraper import RedditScraper
from src.utils.config import get_config
from src.utils.logger import get_logger
from src.database.database import get_database

logger = get_logger(__name__)

def main():
    """Main example function."""
    
    # Initialize scraper
    logger.info("Initializing Reddit scraper...")
    
    # You can provide custom keywords or use the defaults
    custom_keywords = {
        # Add any additional keywords specific to your needs
        'fpga', 'vhdl', 'verilog', 'xilinx', 'altera',
        '3d printer', 'cnc', 'robotics', 'servo', 'stepper',
        'battery management', 'bms', 'solar', 'mppt'
    }
    
    # Combine default keywords with custom ones
    scraper = RedditScraper(keywords=RedditScraper.DEFAULT_KEYWORDS | custom_keywords)
    
    # Example 1: Scrape a single subreddit with filtering
    logger.info("\n=== Example 1: Scraping r/embedded ===")
    try:
        stats = scraper.scrape_and_save_subreddit(
            subreddit_name='embedded',
            sort='hot',           # Get hot posts
            time_filter='week',   # From the past week
            limit=25,            # Get 25 posts
            include_comments=True,
            max_comments_per_post=20
        )
        logger.info(f"Scraping stats for r/embedded: {stats}")
    except Exception as e:
        logger.error(f"Failed to scrape r/embedded: {str(e)}")
    
    # Example 2: Scrape multiple electronics subreddits
    logger.info("\n=== Example 2: Scraping multiple subreddits ===")
    electronics_subreddits = [
        'electronics',
        'AskElectronics', 
        'arduino',
        'esp8266',
        'esp32',
        'embedded',
        'ECE',
        'ElectricalEngineering',
        'PrintedCircuitBoard',
        'microcontrollers'
    ]
    
    results = scraper.scrape_multiple_subreddits(
        subreddits=electronics_subreddits[:3],  # Limit to first 3 for demo
        sort='top',
        time_filter='day',
        limit=10,
        include_comments=False  # Skip comments for faster demo
    )
    
    for subreddit, stats in results.items():
        if 'error' not in stats:
            logger.info(f"r/{subreddit}: {stats}")
        else:
            logger.error(f"r/{subreddit} failed: {stats['error']}")
    
    # Example 3: Search for specific electronics topics
    logger.info("\n=== Example 3: Searching for specific topics ===")
    search_queries = [
        'ESP32 project',
        'Arduino sensor',
        'PCB design help',
        'MOSFET driver circuit'
    ]
    
    for query in search_queries[:2]:  # Limit to first 2 for demo
        logger.info(f"Searching for: '{query}'")
        post_count = 0
        
        try:
            for post_data in scraper.search_posts(
                query=query,
                subreddit='electronics',  # Search in r/electronics
                sort='relevance',
                time_filter='month',
                limit=5
            ):
                post_count += 1
                logger.info(f"  Found: {post_data['title'][:80]}...")
                
                # Save to database
                post_id = scraper.save_post_to_database(post_data)
                if post_id:
                    logger.debug(f"  Saved as post ID: {post_id}")
            
            logger.info(f"  Total posts found: {post_count}")
            
        except Exception as e:
            logger.error(f"Search failed for '{query}': {str(e)}")
    
    # Example 4: Scrape posts from specific users known for electronics content
    logger.info("\n=== Example 4: Scraping posts from specific users ===")
    # Note: Replace with actual usernames of electronics enthusiasts
    electronics_users = [
        # Add usernames of known electronics content creators
        # 'username1',
        # 'username2'
    ]
    
    if electronics_users:
        for username in electronics_users:
            try:
                logger.info(f"Scraping posts from u/{username}")
                post_count = 0
                
                for post_data in scraper.scrape_user_posts(
                    username=username,
                    limit=10,
                    filter_keywords=True
                ):
                    post_count += 1
                    logger.info(f"  Found: {post_data['title'][:80]}...")
                    scraper.save_post_to_database(post_data)
                
                logger.info(f"  Total relevant posts from user: {post_count}")
                
            except Exception as e:
                logger.error(f"Failed to scrape user {username}: {str(e)}")
    
    # Example 5: Get detailed comments for a specific post
    logger.info("\n=== Example 5: Scraping comments from posts ===")
    
    # Get a recent post about Arduino
    for post_data in scraper.scrape_subreddit_posts(
        subreddit_name='arduino',
        sort='hot',
        limit=1,
        filter_keywords=False  # Get any post for demo
    ):
        logger.info(f"Scraping comments from: {post_data['title'][:80]}...")
        logger.info(f"Post has {post_data['num_comments']} comments")
        
        # Save post first
        post_id = scraper.save_post_to_database(post_data)
        
        if post_id and post_data['num_comments'] > 0:
            comment_count = 0
            
            for comment_data in scraper.scrape_post_comments(
                post_id=post_data['platform_post_id'],
                limit=10,
                filter_keywords=False  # Get all comments
            ):
                comment_count += 1
                logger.debug(f"  Comment by {comment_data['author_name']}: {comment_data['content'][:100]}...")
                
                # Save comment
                scraper.save_comment_to_database(comment_data, post_id)
            
            logger.info(f"  Scraped {comment_count} comments")
    
    # Display database statistics
    logger.info("\n=== Database Statistics ===")
    db = get_database()
    stats = db.get_database_stats()
    
    for table, count in stats.items():
        logger.info(f"{table}: {count} records")
    
    logger.info("\nScraping examples completed!")

if __name__ == "__main__":
    try:
        # Note: Make sure you have configured your Reddit API credentials
        # in config/config.yaml or .env file before running this script
        
        config = get_config()
        reddit_config = config.get_reddit_config()
        
        if reddit_config.get('client_id') == 'your_reddit_client_id':
            logger.error("Please configure your Reddit API credentials first!")
            logger.info("1. Copy config/config.yaml.example to config/config.yaml")
            logger.info("2. Add your Reddit API credentials")
            logger.info("3. Or set them in .env file")
            sys.exit(1)
        
        main()
        
    except KeyboardInterrupt:
        logger.info("\nScript interrupted by user")
    except Exception as e:
        logger.error(f"Script failed: {str(e)}")
        sys.exit(1)