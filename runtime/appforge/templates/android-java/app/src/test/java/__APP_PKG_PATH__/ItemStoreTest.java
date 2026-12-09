package __APP_PKG__;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class ItemStoreTest {

    @Test
    public void addStoresTrimmedText() {
        ItemStore store = new ItemStore();
        assertTrue(store.add("  Milk  "));
        assertEquals("Milk", store.getItems().get(0));
    }

    @Test
    public void blankTextIsRejected() {
        ItemStore store = new ItemStore();
        assertFalse(store.add("   "));
        assertFalse(store.add(null));
        assertEquals(0, store.count());
    }

    @Test
    public void countGrowsWithEachAdd() {
        ItemStore store = new ItemStore();
        store.add("one");
        store.add("two");
        assertEquals(2, store.count());
    }
}
