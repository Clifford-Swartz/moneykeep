# Automated Scraper Scheduling Setup

## Overview
This guide will help you set up automatic scraping at 8 AM daily using Windows Task Scheduler.

## What Gets Run
The `run_all_scrapers.py` script will:
1. Scrape Microchip Forum (2 pages)
2. Scrape AVR Freaks (2 pages)
3. Scrape EEVblog Forum (2 pages)
4. Scrape All About Circuits (2 pages)
5. Run sentiment analysis on new posts
6. Generate trending topics

## Windows Task Scheduler Setup for 8 AM Daily Scraping

### Step 1: Open Task Scheduler
- Press `Windows + R`
- Type `taskschd.msc`
- Press Enter

### Step 2: Create the Scraper Task

1. **Click "Create Basic Task..."** in the right panel

2. **Name and Description**
   - Name: `Microchip Sentiment Monitor - Daily Scraping`
   - Description: `Scrape forums for electronics discussions at 8 AM daily`
   - Click Next

3. **Trigger**
   - Select "Daily"
   - Click Next
   - Set Start date: Tomorrow
   - Set Start time: `8:00:00 AM`
   - Recur every: `1 days`
   - Click Next

4. **Action**
   - Select "Start a program"
   - Click Next
   - Program/script: `C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor\run_scrapers.bat`
   - Start in: `C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor`
   - Click Next

5. **Finish**
   - Check "Open the Properties dialog when I click Finish"
   - Click Finish

### Step 3: Configure Advanced Settings

In the Properties dialog that opens:

1. **General Tab**
   - Check "Run whether user is logged on or not"
   - Check "Run with highest privileges"
   - Configure for: Windows 10

2. **Triggers Tab**
   - Double-click the trigger
   - Ensure it says "Daily at 8:00 AM"
   - Check "Enabled"
   - Click OK

3. **Actions Tab**
   - Verify the path to `run_scrapers.bat` is correct

4. **Conditions Tab**
   - UNCHECK "Start the task only if the computer is on AC power"
   - CHECK "Wake the computer to run this task" (optional)

5. **Settings Tab**
   - CHECK "Allow task to be run on demand"
   - CHECK "Run task as soon as possible after a scheduled start is missed"
   - CHECK "If the task fails, restart every: 10 minutes"
   - Attempt to restart up to: 3 times
   - Stop the task if it runs longer than: 2 hours

6. Click OK and enter your Windows password if prompted

## Recommended Schedule Structure

### Complete Daily Schedule:

**8:00 AM - Scraping Run**
```
Task: Microchip Sentiment Monitor - Daily Scraping
Runs: run_scrapers.bat
Duration: ~30-45 minutes
```

**9:00 AM - Email Digest**
```
Task: Microchip Sentiment Daily Digest
Runs: schedule_digest.bat
Duration: ~1 minute
```

This ensures:
- Fresh data is collected at 8 AM
- Sentiment analysis completes by 8:45 AM
- Email digest at 9 AM includes the latest data

## Setting Up the Email Digest Task (9 AM)

Repeat the above process but:
- Name: `Microchip Sentiment Daily Digest`
- Time: `9:00:00 AM`
- Program: `C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor\schedule_digest.bat`

## Testing Your Setup

### Test Scraper Immediately:
1. In Task Scheduler, find "Microchip Sentiment Monitor - Daily Scraping"
2. Right-click → Run
3. Check `scraper_runs.log` for results

### Test Run Times:
```batch
REM Run scraper manually
cd C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor
python run_all_scrapers.py

REM Check how long it takes
REM Adjust email digest time if needed
```

## Monitoring & Troubleshooting

### Check If Tasks Are Running:
1. Open Task Scheduler
2. Click "Task Scheduler Library"
3. Find your tasks
4. Check "Last Run Time" and "Last Run Result"
   - Result `0x0` = Success
   - Other values = Error occurred

### Common Issues:

**Task doesn't run:**
- Check Windows Event Viewer → Windows Logs → System
- Verify Python is in system PATH
- Run batch file manually to test

**Scraping fails:**
- Check `scraper_runs.log`
- Verify internet connection at 8 AM
- Check if forums changed their structure

**Takes too long:**
- Reduce pages scraped (edit `run_all_scrapers.py`)
- Stagger scrapers (run some at 8 AM, others at 8 PM)

## Log Files to Monitor

```
social_media_monitor/
├── scraper_runs.log       # Main scraper execution log
├── logs/
│   ├── reddit_scraper.log
│   ├── youtube_scraper.log
│   └── forum_scraper.log
└── data/
    └── social_media_monitor.db  # Check if growing daily
```

## Verify It's Working

After the first run at 8 AM, check:

1. **Database Growth**
   ```python
   python check_db.py
   ```
   Should show new posts from today

2. **Scraper Log**
   ```batch
   type scraper_runs.log
   ```
   Should show successful completion

3. **Email Digest** (at 9 AM)
   Should include posts from 8 AM scraping

## Performance Optimization

If scraping takes too long:

1. **Reduce pages per forum:**
   Edit `run_all_scrapers.py`:
   ```python
   SCRAPERS = [
       {'name': 'Microchip Forum', 'script': 'microchip_forum_scraper.py', 
        'args': ['--pages', '1', '--headless']},  # Reduced from 2 to 1
   ]
   ```

2. **Run twice daily instead:**
   - 8 AM: Scrape 1 page per forum
   - 8 PM: Scrape 1 page per forum
   - Captures more timely data

3. **Skip slow forums:**
   Comment out slow scrapers temporarily

## Security Notes

- Task runs with your Windows credentials
- Stores credentials in Windows Credential Manager
- Runs even when logged out
- Consider using a service account for production

## Next Steps

1. Set up the 8 AM scraper task ✓
2. Set up the 9 AM email digest task ✓
3. Test both tasks manually ✓
4. Monitor for one week
5. Adjust timing if needed

The scraper will now run automatically every day at 8 AM!