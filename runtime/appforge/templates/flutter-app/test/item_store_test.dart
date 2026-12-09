import 'package:flutter_test/flutter_test.dart';
import 'package:__APP_IDENT__/src/item_store.dart';

void main() {
  group('ItemStore', () {
    test('add trims the text and stores it', () {
      final store = ItemStore();
      expect(store.add('  Milk  '), isTrue);
      expect(store.items, ['Milk']);
      expect(store.count, 1);
    });

    test('blank text is rejected and nothing is stored', () {
      final store = ItemStore();
      expect(store.add('   '), isFalse);
      expect(store.count, 0);
    });

    test('clear removes every item', () {
      final store = ItemStore()
        ..add('Eggs')
        ..add('Bread');
      store.clear();
      expect(store.count, 0);
      expect(store.items, isEmpty);
    });
  });
}
