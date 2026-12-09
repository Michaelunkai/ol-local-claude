/// Pure logic for the item list. No Flutter imports, so it is unit-tested in test/item_store_test.dart.
class ItemStore {
  final List<String> _items = [];

  /// Read-only view of the stored items, in insertion order.
  List<String> get items => List.unmodifiable(_items);

  int get count => _items.length;

  /// Adds [raw] (trimmed). Returns false and adds nothing when the text is blank.
  bool add(String raw) {
    final text = raw.trim();
    if (text.isEmpty) {
      return false;
    }
    _items.add(text);
    return true;
  }

  void clear() => _items.clear();
}
