# Automated Scraper Setup Guide

This guide explains how to set up your scrapers to run automatically twice daily.

## Quick Setup (Recommended)

### Option 1: PowerShell Script (Easiest)

1. **Open PowerShell as Administrator**
   - Right-click on PowerShell and select "Run as Administrator"

2. **Navigate to the project directory**
   ```powershell
   cd C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor
   ```

3. **Run the setup script**
   ```powershell
   .\setup_scheduled_tasks.ps1
   ```

This will create two scheduled tasks that run at:
- **8:00 AM** - Morning data collection
- **8:00 PM** - Evening data collection

### Option 2: Manual Setup via Task Scheduler

1. **Open Task Scheduler**
   - Press `Win + R`, type `taskschd.msc`, press Enter

2. **Create a new task**
   - Click "Create Basic Task" in the right panel
   - Name: "Social Media Monitor - Morning"
   - Description: "Run forum scrapers at 8 AM"
   
3. **Set the trigger**
   - Trigger: Daily
   - Start time: 8:00 AM
   - Recur every: 1 day

4. **Set the action**
   - Action: Start a program
   - Program: `C:\Python\python.exe` (or your Python path)
   - Arguments: `C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor\run_all_scrapers.py`
   - Start in: `C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor`

5. **Repeat for evening task**
   - Create another task for 8:00 PM

## What Gets Run

The scheduled tasks will automatically:

1. **Collect posts from all forums**
   - Microchip Forum (2 pages)
   - AVR Freaks (2 pages)
   - EEVblog Forum (2 pages)
   - All About Circuits (2 pages)

2. **Process the data**
   - Analyze sentiment of new posts
   - Generate trending topics
   - Update statistics

3. **Log everything**
   - All runs are logged to `scraper_runs.log`
   - Check this file to monitor scraper health

## Managing Scheduled Tasks

### View scheduled tasks
```powershell
Get-ScheduledTask -TaskName "SocialMediaMonitor_*"
```

### Run tasks manually
```powershell
Start-ScheduledTask -TaskName "SocialMediaMonitor_Morning"
```

### Disable tasks temporarily
```powershell
Disable-ScheduledTask -TaskName "SocialMediaMonitor_*"
```

### Re-enable tasks
```powershell
Enable-ScheduledTask -TaskName "SocialMediaMonitor_*"
```

### Remove tasks
```powershell
Unregister-ScheduledTask -TaskName "SocialMediaMonitor_*" -Confirm:$false
```

## Customizing Schedule

To change the schedule times, edit `setup_scheduled_tasks.ps1`:

```powershell
# Change these lines to your preferred times
$trigger1 = New-ScheduledTaskTrigger -Daily -At 8:00AM
$trigger2 = New-ScheduledTaskTrigger -Daily -At 8:00PM
```

## Monitoring

### Check last run status
```powershell
Get-ScheduledTaskInfo -TaskName "SocialMediaMonitor_Morning"
```

### View logs
```powershell
cat scraper_runs.log
```

### Dashboard
The web dashboard at http://localhost:8000 will show:
- Latest collected posts
- Trending topics (updated after each run)
- Sentiment analysis
- Collection statistics

## Troubleshooting

### Scrapers not running?

1. **Check Task Scheduler**
   - Open Task Scheduler and look for tasks starting with "SocialMediaMonitor_"
   - Check "Last Run Result" column for errors

2. **Check Python path**
   - Ensure Python is in your PATH
   - Run `where python` to verify

3. **Check permissions**
   - Tasks need network access
   - May need to run with elevated privileges

4. **Check logs**
   - Review `scraper_runs.log` for detailed error messages

### Running manually for testing
```bash
cd C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor
python run_all_scrapers.py
```

## Notes

- Each run collects 2 pages from each forum (configurable in `run_all_scrapers.py`)
- Scrapers have a 5-minute timeout per forum
- Failed scrapers won't stop others from running
- All data is stored in `social_media_monitor.db`
- The system automatically retries if network is unavailable