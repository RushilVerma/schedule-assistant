# Shows one Windows notification. The text arrives in environment variables and is
# added as plain text, so an activity name can never run as code or markup.
$ErrorActionPreference = 'Stop'
$appId = 'DayFlow.AI'

# Registers the name Windows shows on the notification, for this user only.
$key = "HKCU:\Software\Classes\AppUserModelId\$appId"
if (-not (Test-Path $key)) {
    New-Item -Path $key -Force | Out-Null
    New-ItemProperty -Path $key -Name DisplayName -Value 'DayFlow' -PropertyType String | Out-Null
}

[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null

# Clicking the notification opens DayFlow.
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml('<toast activationType="protocol"><visual><binding template="ToastGeneric"><text/><text/></binding></visual></toast>')
$xml.DocumentElement.SetAttribute('launch', $env:DAYFLOW_TOAST_LINK)
$text = $xml.GetElementsByTagName('text')
$text.Item(0).AppendChild($xml.CreateTextNode($env:DAYFLOW_TOAST_TITLE)) | Out-Null
$text.Item(1).AppendChild($xml.CreateTextNode($env:DAYFLOW_TOAST_BODY)) | Out-Null

$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId)
if ("$($notifier.Setting)" -notin '', 'Enabled') { exit 3 }
$notifier.Show((New-Object Windows.UI.Notifications.ToastNotification $xml))
