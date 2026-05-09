from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker
from src.database.models import Post
from datetime import datetime, timedelta

engine = create_engine('sqlite:///data/social_media_monitor.db')
Session = sessionmaker(bind=engine)
session = Session()

# Check overall sentiment
avg_all = session.query(func.avg(Post.sentiment_score)).filter(Post.sentiment_score != None).scalar()
count_all = session.query(func.count(Post.id)).filter(Post.sentiment_score != None).scalar()

print(f'Total posts with sentiment: {count_all}')
print(f'Overall average sentiment: {avg_all}')

# Check recent sentiment (last 7 days)
since_date = datetime.utcnow() - timedelta(days=7)
avg_recent = session.query(func.avg(Post.sentiment_score)).filter(
    Post.sentiment_score != None,
    Post.posted_at >= since_date
).scalar()
count_recent = session.query(func.count(Post.id)).filter(
    Post.sentiment_score != None,
    Post.posted_at >= since_date
).scalar()

print(f'\nPosts with sentiment (last 7 days): {count_recent}')
print(f'Average sentiment (last 7 days): {avg_recent}')

session.close()