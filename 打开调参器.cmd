@echo off
chcp 65001 >nul
setlocal
echo 正在查找 MaixCAM Pro 调参器...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$targets=@('http://192.168.1.9:8000','http://maixcam-f573.local:8000','http://10.123.136.1:8000','http://10.123.137.1:8000'); $found=$null; foreach($url in $targets){ try { $request=[System.Net.WebRequest]::Create($url + '/api/state'); $request.Proxy=$null; $request.Timeout=1800; $response=$request.GetResponse(); $response.Close(); $found=$url; break } catch {} }; if($found){ Write-Host ('已找到设备：' + $found); Start-Process ($found + '/?v=0.3.0'); exit 0 }; Write-Host '没有找到设备。请确认 MaixCAM 已开机并与电脑连接到同一网络。' -ForegroundColor Yellow; exit 1"
if errorlevel 1 pause
