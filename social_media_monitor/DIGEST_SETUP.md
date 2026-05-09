# Sentiment Email Digest Setup Guide

## Overview
The Sentiment Email Digest automatically sends daily or weekly reports summarizing:
- Overall sentiment trends
- Platform-specific sentiment
- Competitor sentiment analysis  
- Top positive and negative discussions
- Opportunities and alerts

## Configuration

### 1. Email Settings
Edit `.env` file (copy from `.env.example` if needed):

```env
# Email Configuration
EMAIL_SMTP_SERVER=smtp.gmail.com
EMAIL_SMTP_PORT=587
EMAIL_SENDER_ADDRESS=your-email@gmail.com
EMAIL_SENDER_PASSWORD=your-app-specific-password
EMAIL_DIGEST_RECIPIENTS=manager1@company.com,manager2@company.com
```

**For Gmail Users:**
1. Enable 2-factor authentication
2. Generate an App Password: https://support.google.com/accounts/answer/185833
3. Use the App Password (not your regular password) in EMAIL_SENDER_PASSWORD

### 2. Test the Digest

Preview without sending:
```bash
python send_digest.py --preview
```

Send test email to yourself:
```bash
python send_digest.py --test your-email@example.com
```

Send daily digest to configured recipients:
```bash
python send_digest.py --period daily
```

Send weekly digest:
```bash
python send_digest.py --period weekly
```

## Automated Scheduling

### Windows Task Scheduler Setup

1. **Open Task Scheduler**
   - Press `Win + R`, type `taskschd.msc`, press Enter

2. **Create Basic Task**
   - Click "Create Basic Task" in right panel
   - Name: "Microchip Sentiment Daily Digest"
   - Description: "Send daily sentiment analysis email digest"

3. **Set Trigger**
   - Daily at 9:00 AM (or your preferred time)
   - Recur every 1 day

4. **Set Action**
   - Action: Start a program
   - Program: `C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor\schedule_digest.bat`
   - Start in: `C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor`

5. **Additional Settings** (Optional but recommended)
   - Right-click the task → Properties
   - General tab: "Run whether user is logged on or not"
   - Conditions tab: Uncheck "Start only if on AC power"
   - Settings tab: Check "Run task as soon as possible after scheduled start is missed"

### Linux/Mac Cron Setup

Add to crontab (`crontab -e`):

```bash
# Daily digest at 9 AM
0 9 * * * cd /path/to/social_media_monitor && /usr/bin/python3 send_digest.py --period daily

# Weekly digest on Mondays at 9 AM
0 9 * * 1 cd /path/to/social_media_monitor && /usr/bin/python3 send_digest.py --period weekly
```

## Email Content

### Daily Digest Includes:
- Last 24 hours of activity
- Overall sentiment score
- Platform breakdown
- Top 3 positive posts
- Top 3 negative posts (issues)
- Competitor sentiment
- Alerts for opportunities

### Weekly Digest Includes:
- Last 7 days summary
- Trend analysis
- Comprehensive competitor analysis
- More posts (top 5 each)
- Week-over-week changes

## Customization

### Modify Recipients Dynamically
```bash
python send_digest.py --recipients "email1@company.com,email2@company.com"
```

### Modify Email Template
Edit `src/email/sentiment_digest.py`:
- Change HTML styling in `generate_html_email()`
- Add new metrics in `get_sentiment_summary()`
- Adjust alert thresholds

### Add New Metrics
In `get_sentiment_summary()`, add:
```python
# Example: Add Microchip-specific metrics
microchip_sentiment = session.query(
    func.avg(Post.sentiment_score)
).filter(
    Post.content.ilike('%microchip%') | 
    Post.content.ilike('%pic32%')
).first()
```

## Troubleshooting

### Email Not Sending
1. Check `.env` credentials
2. For Gmail: Ensure using App Password
3. Check firewall/antivirus blocking SMTP
4. Try different SMTP server (Outlook, Yahoo, etc.)

### No Data in Digest
1. Ensure scrapers have run: `python run_all_scrapers.py`
2. Check database has posts: `python check_db.py`
3. Verify sentiment analysis completed

### Task Scheduler Not Running
1. Check task history in Task Scheduler
2. Ensure Python path is correct
3. Run batch file manually to test
4. Check Windows Event Viewer for errors

## Alert Thresholds

Current thresholds (customizable):
- **Low Sentiment Alert**: < 40% average
- **Competitor Opportunity**: Competitor with > 5 mentions and < 40% sentiment
- **Critical Issue**: Any post with < 20% sentiment

## Best Practices

1. **Daily Digest**: Best sent early morning (8-9 AM) for management review
2. **Weekly Digest**: Monday mornings for week planning
3. **Recipients**: Keep list focused (5-10 key stakeholders)
4. **Testing**: Always test with `--preview` after changes
5. **Monitoring**: Check logs weekly to ensure delivery

## Sample Output

The email includes:
- Color-coded sentiment scores (Green/Yellow/Red)
- Clickable links to original posts
- Competitor comparison cards
- Alert boxes for critical issues
- Professional HTML formatting
- Mobile-responsive design

## Support

For issues or customization:
1. Check logs: `logs/monitor.log`
2. Run preview mode to debug
3. Test SMTP connection separately
4. Verify database queries return data