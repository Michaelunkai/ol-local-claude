# Java views: multiple Activities and passing data with Intents

## When to use
A second screen (detail, editor, settings) opened from the first one, with an id or title passed in.

## Files to change
- Add `DetailIntentActivity.java`. Set `package` to your applicationId.
- `app/src/main/AndroidManifest.xml`, inside `<application>`:
```xml
<activity android:name=".DetailIntentActivity" />
```
- Call `DetailIntentActivity` from your first Activity with `IntentNavigation.openDetail(this, 1, "Groceries")` (shown below).

## Code
```java path=DetailIntentActivity.java
package com.example.app;

import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.TextView;

import androidx.appcompat.app.AppCompatActivity;

public class DetailIntentActivity extends AppCompatActivity {
    public static final String EXTRA_ID = "item_id";
    public static final String EXTRA_TITLE = "item_title";

    /** Builds the Intent in one place so callers cannot misspell the extra keys. */
    public static Intent newIntent(Context context, int id, String title) {
        Intent intent = new Intent(context, DetailIntentActivity.class);
        intent.putExtra(EXTRA_ID, id);
        intent.putExtra(EXTRA_TITLE, title);
        return intent;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        int id = getIntent().getIntExtra(EXTRA_ID, -1);
        String title = getIntent().getStringExtra(EXTRA_TITLE);

        TextView text = new TextView(this);
        text.setText("Item " + id + ": " + (title == null ? "(no title)" : title));
        text.setTextSize(24);
        text.setGravity(Gravity.CENTER);
        setContentView(text);
    }
}
```

```java path=IntentNavigation.java
package com.example.app;

import android.app.Activity;

/** Single place for navigation calls, so screens stay decoupled. */
public final class IntentNavigation {
    private IntentNavigation() {}

    public static void openDetail(Activity from, int id, String title) {
        from.startActivity(DetailIntentActivity.newIntent(from, id, title));
    }
}
```

## Test idea
From the main screen tap a button, expect a screen with "Item 1: Groceries". Back button returns to the main screen.

## DEMANDS line example
`- [ ] Tapping an item opens its detail | flow: tap "Groceries"; expect "Item 1: Groceries"`

## Pitfalls
- No `<activity>` entry in the manifest means `ActivityNotFoundException` at runtime, not a compile error.
- Use `Intent` extras of simple types (int, String); pass big data through a shared store, not the Intent (size limit about 1 MB).
- For a result back from the second screen, use `registerForActivityResult(new ActivityResultContracts.StartActivityForResult(), ...)`; `startActivityForResult` is deprecated.
