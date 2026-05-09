from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.database.models import Post
from datetime import datetime

engine = create_engine('sqlite:///data/social_media_monitor.db')
Session = sessionmaker(bind=engine)
session = Session()

count = session.query(Post).count()
print(f'Total posts: {count}')

recent = session.query(Post).filter(Post.posted_at != None).order_by(Post.posted_at.desc()).limit(5).all()
print(f'\nMost recent posts:')
for post in recent:
    print(f'  - {post.posted_at}: {post.title[:50]}')