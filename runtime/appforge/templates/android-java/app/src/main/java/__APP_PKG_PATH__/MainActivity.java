package __APP_PKG__;

import android.os.Bundle;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ListView;
import android.widget.TextView;

import androidx.appcompat.app.AppCompatActivity;

import java.util.ArrayList;

public class MainActivity extends AppCompatActivity {
    private final ItemStore store = new ItemStore();
    private ArrayAdapter<String> adapter;
    private TextView countText;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        EditText input = findViewById(R.id.input);
        Button addButton = findViewById(R.id.add_button);
        ListView list = findViewById(R.id.item_list);
        countText = findViewById(R.id.count_text);

        adapter = new ArrayAdapter<>(this, android.R.layout.simple_list_item_1, new ArrayList<String>());
        list.setAdapter(adapter);
        list.setEmptyView(findViewById(R.id.empty_text));
        updateCount();

        addButton.setOnClickListener(v -> {
            String text = input.getText().toString();
            if (store.add(text)) {
                adapter.add(text.trim());
                input.setText("");
                updateCount();
            }
        });
    }

    private void updateCount() {
        countText.setText("Items: " + store.count());
    }
}
