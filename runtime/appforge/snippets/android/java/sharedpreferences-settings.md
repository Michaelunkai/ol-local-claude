# Java views: settings persisted with SharedPreferences

## When to use
Small saved values (name, toggles, last-used option) in the Java template. Survives restarts. Not for big lists.

## Files to change
- Add `PrefsSettingsDemo.java` (store) and `PrefsSettingsActivity.java` (screen). Set `package` to your applicationId.
- Register the activity in `AndroidManifest.xml`: `<activity android:name=".PrefsSettingsActivity" />`.

## Code
```java path=PrefsSettingsDemo.java
package com.example.app;

import android.content.Context;
import android.content.SharedPreferences;

/** Thin wrapper over SharedPreferences. Keys live in one place. */
public final class PrefsSettingsDemo {
    private static final String FILE = "app_settings";
    private static final String KEY_NAME = "user_name";
    private static final String KEY_NOTIFY = "notifications";

    private final SharedPreferences prefs;

    public PrefsSettingsDemo(Context context) {
        prefs = context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public String getUserName() {
        return prefs.getString(KEY_NAME, "");
    }

    public void setUserName(String value) {
        prefs.edit().putString(KEY_NAME, value).apply();
    }

    public boolean isNotificationsOn() {
        return prefs.getBoolean(KEY_NOTIFY, true);
    }

    public void setNotificationsOn(boolean on) {
        prefs.edit().putBoolean(KEY_NOTIFY, on).apply();
    }
}
```

```java path=PrefsSettingsActivity.java
package com.example.app;

import android.os.Bundle;
import android.view.Gravity;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

public class PrefsSettingsActivity extends AppCompatActivity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        PrefsSettingsDemo store = new PrefsSettingsDemo(this);

        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(pad, pad, pad, pad);

        TextView title = new TextView(this);
        title.setText("Settings");
        title.setTextSize(24);
        root.addView(title);

        EditText name = new EditText(this);
        name.setHint("Your name");
        name.setText(store.getUserName());
        root.addView(name);

        Button save = new Button(this);
        save.setText("Save");
        save.setMinimumHeight((int) (48 * getResources().getDisplayMetrics().density));
        save.setOnClickListener(v -> {
            store.setUserName(name.getText().toString().trim());
            Toast.makeText(this, "Saved", Toast.LENGTH_SHORT).show();
        });
        root.addView(save);

        setContentView(root);
    }
}
```

## Test idea
Type a name, tap Save, close the app (swipe away), reopen: the name field must still show it. Unit test `PrefsSettingsDemo` with Robolectric (add the dependency only if you need it).

## DEMANDS line example
`- [ ] Name is kept after restart | flow: type "Ana"; tap "Save"; expect "Saved"` (plus a manual restart check)

## Pitfalls
- Use `apply()` on the UI thread; `commit()` blocks.
- Keep keys in constants; a typo in a key silently returns the default.
- Do not store lists of records here; use a file or SQLite.
