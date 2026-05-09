#!/usr/bin/env python3
"""Analyze which platforms have content issues."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, Platform

with get_session() as session:
    # Get all platforms
    platforms = session.query(Platform).all()
    
    print("Platform Content Analysis")
    print("-" * 80)
    print(f"{'Platform':<30} {'Total Posts':<15} {'With Content':<15} {'% With Content':<15}")
    print("-" * 80)
    
    problem_platforms = []
    working_platforms = []
    
    for platform in platforms:
        # Get posts for this platform
        total_posts = session.query(Post).filter(Post.platform_id == platform.id).count()
        
        # Get posts with content
        posts_with_content = session.query(Post).filter(
            Post.platform_id == platform.id,
            Post.content != None,
            Post.content != ''
        ).count()
        
        if total_posts > 0:
            pct = (posts_with_content / total_posts * 100)
            print(f"{platform.name:<30} {total_posts:<15} {posts_with_content:<15} {pct:<15.1f}")
            
            if pct < 50:
                problem_platforms.append((platform.name, pct, posts_with_content, total_posts))
            else:
                working_platforms.append((platform.name, pct, posts_with_content, total_posts))
    
    print("\n" + "=" * 80)
    print("\nPlatforms that need content scraping fixes:")
    print("-" * 80)
    
    for name, pct, with_content, total in problem_platforms:
        print(f"❌ {name}: Only {pct:.1f}% of posts have content ({with_content}/{total})")
    
    print("\nPlatforms with working content scraping:")
    print("-" * 80)
    
    for name, pct, with_content, total in working_platforms:
        print(f"✅ {name}: {pct:.1f}% of posts have content ({with_content}/{total})")
    
    # Show which scraper files need fixing
    print("\n" + "=" * 80)
    print("\nScraper files to fix:")
    print("-" * 80)
    
    scraper_map = {
        'Microchip Forum': 'microchip_scraper.py',
        'AVR Freaks': 'avrfreaks_selenium_scraper.py',
        'EEVblog Forum': 'eevblog_scraper.py or test_eevblog.py',
        'All About Circuits': 'allaboutcircuits_scraper.py',
        'Reddit': 'reddit_scraper.py',
        'Hacker News': 'hackernews_scraper.py',
        'YouTube': 'youtube_scraper.py'
    }
    
    for name, pct, _, _ in problem_platforms:
        scraper_file = scraper_map.get(name, 'Unknown scraper')
        print(f"📝 {name}: Fix {scraper_file}")