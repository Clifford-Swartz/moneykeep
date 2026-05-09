# Check status of Social Media Monitor scheduled tasks

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "Social Media Monitor Task Status" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# Check morning task
Write-Host "Morning Task (8:00 AM):" -ForegroundColor Yellow
try {
    $morning = Get-ScheduledTask -TaskName "SocialMediaMonitor_Morning" -ErrorAction Stop
    Write-Host "  Name: $($morning.TaskName)"
    Write-Host "  State: $($morning.State)" -ForegroundColor $(if($morning.State -eq "Ready"){"Green"}elseif($morning.State -eq "Disabled"){"Red"}else{"Yellow"})

    $morningInfo = Get-ScheduledTaskInfo -TaskName "SocialMediaMonitor_Morning" -ErrorAction Stop
    Write-Host "  Last Run: $($morningInfo.LastRunTime)"
    Write-Host "  Last Result: $($morningInfo.LastTaskResult)"
    Write-Host "  Next Run: $($morningInfo.NextRunTime)"
} catch {
    Write-Host "  Task not found or error accessing" -ForegroundColor Red
}

Write-Host ""

# Check evening task
Write-Host "Evening Task (8:00 PM):" -ForegroundColor Yellow
try {
    $evening = Get-ScheduledTask -TaskName "SocialMediaMonitor_Evening" -ErrorAction Stop
    Write-Host "  Name: $($evening.TaskName)"
    Write-Host "  State: $($evening.State)" -ForegroundColor $(if($evening.State -eq "Ready"){"Green"}elseif($evening.State -eq "Disabled"){"Red"}else{"Yellow"})

    $eveningInfo = Get-ScheduledTaskInfo -TaskName "SocialMediaMonitor_Evening" -ErrorAction Stop
    Write-Host "  Last Run: $($eveningInfo.LastRunTime)"
    Write-Host "  Last Result: $($eveningInfo.LastTaskResult)"
    Write-Host "  Next Run: $($eveningInfo.NextRunTime)"
} catch {
    Write-Host "  Task not found or error accessing" -ForegroundColor Red
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "Instructions:" -ForegroundColor Yellow
Write-Host "- To disable tasks: Run DISABLE_SCHEDULED_TASKS.bat as Administrator"
Write-Host "- To enable tasks: Run UPDATE_SCHEDULE_RUN_AS_ADMIN.bat as Administrator"
Write-Host "============================================" -ForegroundColor Cyan