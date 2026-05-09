# PowerShell script to create the evening scheduled task
$pythonPath = (Get-Command python).Source

# Evening task parameters
$taskName = "SocialMediaMonitor_Evening"
$taskPath = "C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor"
$scriptPath = "$taskPath\run_all_scrapers.py"

# Create the action
$action = New-ScheduledTaskAction -Execute $pythonPath -Argument $scriptPath -WorkingDirectory $taskPath

# Create the trigger for 8:00 PM
$trigger = New-ScheduledTaskTrigger -Daily -At "20:00"

# Create settings
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew

# Create principal for highest privileges
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest

# Remove existing task if it exists
Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue

# Register the task
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description "Run social media scrapers at 8:00 PM daily"

Write-Host "Evening task created successfully!" -ForegroundColor Green
Write-Host "The scrapers will run at 8:00 PM daily." -ForegroundColor Yellow