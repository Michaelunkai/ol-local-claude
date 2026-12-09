# Java views: RecyclerView with an adapter (scrolling list)

## When to use
Any scrolling list in the Java/XML template (notes, contacts, history). RecyclerView recycles rows, so it stays fast for long lists.

## Files to change
- `app/build.gradle`, in `dependencies {}` (the Java template does not include RecyclerView):
```groovy
implementation 'androidx.recyclerview:recyclerview:1.4.0'
```
- `app/src/main/res/layout/item_note.xml` (one row):
```xml path=res/layout/item_note.xml
<?xml version="1.0" encoding="utf-8"?>
<TextView xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/noteTitle"
    android:layout_width="match_parent"
    android:layout_height="wrap_content"
    android:minHeight="48dp"
    android:padding="16dp"
    android:textSize="18sp" />
```
- `app/src/main/res/layout/activity_recycler_demo.xml` (the screen):
```xml path=res/layout/activity_recycler_demo.xml
<?xml version="1.0" encoding="utf-8"?>
<androidx.recyclerview.widget.RecyclerView xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/notesList"
    android:layout_width="match_parent"
    android:layout_height="match_parent" />
```
- Add `RecyclerNotesAdapter.java` and `RecyclerDemoActivity.java` (below). Set `package` to your applicationId.
- Register the activity in `AndroidManifest.xml`: `<activity android:name=".RecyclerDemoActivity" />`.

## Code
```java path=RecyclerNotesAdapter.java
package com.example.app;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import java.util.ArrayList;
import java.util.List;

public class RecyclerNotesAdapter extends RecyclerView.Adapter<RecyclerNotesAdapter.Holder> {

    public interface OnItemClick {
        void onItem(int position);
    }

    private final List<String> items = new ArrayList<>();
    private final OnItemClick listener;

    public RecyclerNotesAdapter(OnItemClick listener) {
        this.listener = listener;
    }

    public void setItems(List<String> newItems) {
        items.clear();
        items.addAll(newItems);
        notifyDataSetChanged(); // fine for small lists; use DiffUtil for big ones
    }

    @NonNull
    @Override
    public Holder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        View v = LayoutInflater.from(parent.getContext()).inflate(R.layout.item_note, parent, false);
        return new Holder(v);
    }

    @Override
    public void onBindViewHolder(@NonNull Holder holder, int position) {
        holder.title.setText(items.get(position));
        holder.itemView.setOnClickListener(v -> {
            int pos = holder.getBindingAdapterPosition();
            if (pos != RecyclerView.NO_POSITION) listener.onItem(pos);
        });
    }

    @Override
    public int getItemCount() {
        return items.size();
    }

    static class Holder extends RecyclerView.ViewHolder {
        final TextView title;

        Holder(View itemView) {
            super(itemView);
            title = itemView.findViewById(R.id.noteTitle);
        }
    }
}
```

```java path=RecyclerDemoActivity.java
package com.example.app;

import android.os.Bundle;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

import java.util.Arrays;

public class RecyclerDemoActivity extends AppCompatActivity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_recycler_demo);

        RecyclerView list = findViewById(R.id.notesList);
        list.setLayoutManager(new LinearLayoutManager(this));

        RecyclerNotesAdapter adapter = new RecyclerNotesAdapter(position ->
                Toast.makeText(this, "Tapped row " + (position + 1), Toast.LENGTH_SHORT).show());
        list.setAdapter(adapter);
        adapter.setItems(Arrays.asList("Milk", "Eggs", "Bread", "Coffee"));
    }
}
```

## Test idea
JVM: `RecyclerNotesAdapter` needs Android classes, so test the list logic separately. Device: scroll the list, tap "Eggs", expect the toast "Tapped row 2".

## DEMANDS line example
`- [ ] Notes list shows all items | ui: "Milk" | ui: "Coffee"`

## Pitfalls
- Use `getBindingAdapterPosition()` (not the deprecated `getAdapterPosition()`) and check `NO_POSITION`.
- Give the row `minHeight="48dp"` so it is touch friendly.
- Without the recyclerview line in `build.gradle` the build fails with "package androidx.recyclerview does not exist".
- `notifyDataSetChanged` redraws everything; switch to `DiffUtil` once lists exceed a few hundred rows.
