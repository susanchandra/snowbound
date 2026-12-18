# Remove everything Snowbound created: the stack (Lambda, URL, tables, logs) and the artifacts bucket.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\teardown.ps1
$ErrorActionPreference = "Stop"
$Region = "ap-south-1"; $Stack = "snowbound"
$Aws = (Get-Command aws -ErrorAction SilentlyContinue).Source
if (-not $Aws) { $Aws = "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe" }
$Account = (& $Aws sts get-caller-identity --query Account --output text)
& $Aws cloudformation delete-stack --stack-name $Stack --region $Region
& $Aws cloudformation wait stack-delete-complete --stack-name $Stack --region $Region
$Bucket = "snowbound-artifacts-$Account-$Region"
& $Aws s3 rb "s3://$Bucket" --force --region $Region 2>$null
Write-Output "Deleted stack $Stack and bucket $Bucket (DynamoDB data is gone with the stack)."

Write-Host "Stack and bucket deleted. Never click Upgrade plan. After the hackathon: close the account and revoke the UPI mandate." -ForegroundColor Yellow
