package __APP_PKG__

/**
 * Pure Kotlin app logic. No Android or Compose imports here, so it is unit-tested on the JVM.
 * Every screen action is a function that returns a NEW AppState (immutable).
 */
data class Item(val id: Int, val text: String, val done: Boolean = false)

data class AppState(
    val counter: Int = 0,
    val items: List<Item> = emptyList(),
) {
    /** Text shown under the list. */
    val summary: String
        get() = "${items.count { it.done }} of ${items.size} done"

    fun increment(): AppState = copy(counter = counter + 1)

    fun decrement(): AppState = copy(counter = counter - 1)

    fun addItem(): AppState {
        val nextId = (items.maxOfOrNull { it.id } ?: 0) + 1
        return copy(items = items + Item(id = nextId, text = "Item $nextId"))
    }

    fun toggleItem(id: Int): AppState =
        copy(items = items.map { if (it.id == id) it.copy(done = !it.done) else it })

    fun clearDone(): AppState = copy(items = items.filterNot { it.done })
}
