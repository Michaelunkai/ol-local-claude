# Windows toast notification from Python via PowerShell (no tray icon)

## When to use
Tell the user a background job finished (download done, build passed) with a native Windows toast, without adding a system-tray icon or a third-party package.

## Files to change
- `__APP_IDENT__/notify.py` (new) - paste the code below.

## Code
```python
import os
import subprocess

# Uses the WinRT toast API through Windows PowerShell 5.1 (present on every Windows 10/11 box).
# Title and body go through environment variables, never string-concatenated into the script,
# so quotes or $ in the text cannot break or inject into the PowerShell command.
_PS_SCRIPT = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] | Out-Null
$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$nodes = $xml.GetElementsByTagName('text')
$nodes.Item(0).AppendChild($xml.CreateTextNode($env:APPF_TOAST_TITLE)) | Out-Null
$nodes.Item(1).AppendChild($xml.CreateTextNode($env:APPF_TOAST_BODY)) | Out-Null
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
"""


def notify(title, body, timeout=20):
    env = {
        **os.environ,
        "APPF_TOAST_TITLE": str(title)[:120],
        "APPF_TOAST_BODY": str(body)[:300],
    }
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-Command", _PS_SCRIPT],
            env=env, capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return result.returncode == 0, result.stderr.strip()


if __name__ == "__main__":
    ok, err = notify("Build finished", "All 42 tests passed.")
    print("shown" if ok else f"failed: {err}")
```

## Test idea
Run `python notify.py` on the Windows desktop. Expect `shown` and a toast in the Action Center. In tests, monkeypatch `subprocess.run` to return `returncode=0` and assert the env var `APPF_TOAST_TITLE` was set.

## DEMANDS line example
`run: "python notify.py"` => `"shown"`.

## Pitfalls
- Focus Assist / Do Not Disturb can hide the toast; the return code still says success.
- The AppId above reuses Windows PowerShell's registered id. A custom app needs a Start-menu shortcut with an AppUserModelID to show its own name.
- Do not format user text into `_PS_SCRIPT`; that is the injection hole the env vars close.
