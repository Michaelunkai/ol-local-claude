package __APP_PKG__;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Pure Java logic for the item list. No Android imports, so it is unit-testable on the PC. */
public class ItemStore {
    private final List<String> items = new ArrayList<>();

    /** Adds the trimmed text. Returns false (and adds nothing) when the text is null or blank. */
    public boolean add(String text) {
        if (text == null) {
            return false;
        }
        String clean = text.trim();
        if (clean.isEmpty()) {
            return false;
        }
        items.add(clean);
        return true;
    }

    public List<String> getItems() {
        return Collections.unmodifiableList(items);
    }

    public int count() {
        return items.size();
    }
}
