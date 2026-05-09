from src.database.database import get_session
from src.database.models import Platform, Post, Comment

with get_session() as session:
    platforms = session.query(Platform).all()
    print("Platforms in database:")
    for p in platforms:
        post_count = session.query(Post).filter(Post.platform_id == p.id).count()
        print(f"  ID {p.id}: {p.name} - {post_count} posts")
    
    # Check AVR Freaks specifically
    avr_platform = session.query(Platform).filter_by(name='AVR Freaks').first()
    if avr_platform:
        print(f"\nAVR Freaks platform ID: {avr_platform.id}")
        avr_posts = session.query(Post).filter(Post.platform_id == avr_platform.id).all()
        print(f"AVR Freaks posts: {len(avr_posts)}")
        
        # Check comments for AVR posts
        avr_comments = 0
        for post in avr_posts[:3]:  # Check first 3 posts
            comments = session.query(Comment).filter(Comment.post_id == post.id).count()
            print(f"  Post '{post.title[:50]}...' has {comments} comments")
            avr_comments += comments
        
        print(f"\nTotal AVR Freaks comments: {avr_comments}")