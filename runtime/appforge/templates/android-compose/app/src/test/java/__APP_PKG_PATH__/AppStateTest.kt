package __APP_PKG__

import org.junit.Assert.assertEquals
import org.junit.Test

class AppStateTest {

    @Test
    fun counterIncrementsAndDecrements() {
        val state = AppState().increment().increment().decrement()
        assertEquals(1, state.counter)
    }

    @Test
    fun addItemAppendsNumberedItems() {
        val state = AppState().addItem().addItem()
        assertEquals(listOf("Item 1", "Item 2"), state.items.map { it.text })
    }

    @Test
    fun toggleAndClearDoneRemovesCompletedItems() {
        val state = AppState().addItem().addItem().toggleItem(1)
        assertEquals("1 of 2 done", state.summary)
        val cleared = state.clearDone()
        assertEquals(listOf(2), cleared.items.map { it.id })
    }
}
