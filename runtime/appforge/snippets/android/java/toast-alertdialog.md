# Java views: Toast messages and AlertDialog confirmations

## When to use
Short feedback ("Saved") and a yes/no confirmation before a destructive action (delete).

## Files to change
- Add `ToastDialogDemo.java`. Set `package` to your applicationId. No manifest change needed.

## Code
```java path=ToastDialogDemo.java
package com.example.app;

import android.content.Context;
import android.widget.Toast;

import androidx.appcompat.app.AlertDialog;

public final class ToastDialogDemo {
    private ToastDialogDemo() {}

    /** Short message at the bottom of the screen. */
    public static void toast(Context context, String message) {
        Toast.makeText(context, message, Toast.LENGTH_SHORT).show();
    }

    /** Yes/Cancel dialog. onConfirm runs only when the user taps the positive button. */
    public static void confirm(Context context, String title, String message, Runnable onConfirm) {
        new AlertDialog.Builder(context)
                .setTitle(title)
                .setMessage(message)
                .setPositiveButton("Delete", (dialog, which) -> onConfirm.run())
                .setNegativeButton("Cancel", null)
                .show();
    }
}
```

## Test idea
Call `ToastDialogDemo.confirm(this, "Delete?", "Cannot undo", () -> toast(this, "Deleted"))` from a button. Tap Cancel: nothing happens. Tap Delete: "Deleted" appears.

## DEMANDS line example
`- [ ] Delete asks first | flow: tap "Delete"; expect "Cannot undo"`

## Pitfalls
- `AlertDialog` here must be the AppCompat one (`androidx.appcompat.app.AlertDialog`); the framework one can crash with the AppCompat theme.
- Pass an Activity context to the dialog; an application context throws "Unable to add window".
- Toast is not a confirmation of success for long operations; show a dialog or inline text for errors.
