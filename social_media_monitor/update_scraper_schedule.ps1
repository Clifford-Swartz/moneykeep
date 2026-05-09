# PowerShell script to update scraper schedule to run every 3 days instead of twice daily
# Run this script as Administrator

$taskPath = "C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor"
$pythonPath = (Get-Command python).Source

Write-Host "Updating Social Media Monitor scraper schedule to run every 3 days..." -ForegroundColor Green

# First, remove the old twice-daily tasks
$oldTasks = @("SocialMediaMonitor_Morning", "SocialMediaMonitor_Evening")

foreach ($taskName in $oldTasks) {
    try {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction Stop
        Write-Host "Removed old task: $taskName" -ForegroundColor Yellow
    } catch {
        Write-Host "Task $taskName not found or already removed" -ForegroundColor Gray
    }
}

# Create new task that runs every 3 days at 10:00 AM
$taskName = "SocialMediaMonitor_Scraper"

# Trigger to run every 3 days at 10:00 AM
$trigger = New-ScheduledTaskTrigger -Daily -At "10:00AM" -DaysInterval 3

# Action to run the Python script
$action = New-ScheduledTaskAction -Execute $pythonPath -Argument "$taskPath\run_all_scrapers.py" -WorkingDirectory $taskPath

# Settings for the task
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2)

# Principal (run with highest privileges)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest

# Create the new task
try {
    # Remove existing task if it exists
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue

    # Register new task
    Register-ScheduledTask `
        -TaskName $taskName `
        -Trigger $trigger `
        -Action $action `
        -Settings $settings `
        -Principal $principal `
        -Description "Run social media scrapers every 3 days at 10:00 AM"

    Write-Host "Task created successfully!" -ForegroundColor Green
    Write-Host "  - Name: $taskName" -ForegroundColor Cyan
    Write-Host "  - Schedule: Every 3 days at 10:00 AM" -ForegroundColor Cyan

} catch {
    Write-Host "Failed to create task: $_" -ForegroundColor Red
    exit 1
}

Write-Host "`nSchedule update complete!" -ForegroundColor Green
Write-Host "The scrapers will now run every 3 days instead of twice daily." -ForegroundColor Green
Write-Host "`nTo verify the task, you can:" -ForegroundColor Yellow
Write-Host "  1. Open Task Scheduler (taskschd.msc)" -ForegroundColor White
Write-Host "  2. Look for 'SocialMediaMonitor_Scraper' in the Task Scheduler Library" -ForegroundColor White