import 'package:flutter/material.dart';

import 'item_store.dart';

/// Visible app title: shown in the app bar and checked by appforge demands.
const String kAppTitle = "__APP_NAME__";

class __APP_CLASS__App extends StatelessWidget {
  const __APP_CLASS__App({super.key, this.store});

  /// Optional store, so tests can inject one. Defaults to a fresh empty list.
  final ItemStore? store;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: kAppTitle,
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.indigo),
      ),
      home: HomeScreen(store: store),
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, this.store});

  final ItemStore? store;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  late final ItemStore _store = widget.store ?? ItemStore();
  final TextEditingController _input = TextEditingController();

  @override
  void dispose() {
    _input.dispose();
    super.dispose();
  }

  void _add() {
    final added = _store.add(_input.text);
    if (!added) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Type a name first')),
      );
      return;
    }
    _input.clear();
    setState(() {});
  }

  Future<void> _openDetails() async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(builder: (_) => DetailsScreen(store: _store)),
    );
    setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final items = _store.items;
    return Scaffold(
      appBar: AppBar(title: const Text(kAppTitle)),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _input,
                    decoration: const InputDecoration(
                      labelText: 'New item',
                      border: OutlineInputBorder(),
                    ),
                    onSubmitted: (_) => _add(),
                  ),
                ),
                const SizedBox(width: 12),
                FilledButton(onPressed: _add, child: const Text('Add')),
              ],
            ),
            const SizedBox(height: 16),
            Text(
              'Items: ${items.length}',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 8),
            Expanded(
              child: items.isEmpty
                  ? const Center(child: Text('No items yet. Add one above.'))
                  : ListView.builder(
                      itemCount: items.length,
                      itemBuilder: (context, i) => ListTile(
                        leading: CircleAvatar(child: Text('${i + 1}')),
                        title: Text(items[i]),
                      ),
                    ),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: _openDetails,
              child: const Text('Open details'),
            ),
          ],
        ),
      ),
    );
  }
}

class DetailsScreen extends StatelessWidget {
  const DetailsScreen({super.key, required this.store});

  final ItemStore store;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Details')),
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Total items: ${store.count}'),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: () {
                store.clear();
                Navigator.of(context).pop();
              },
              child: const Text('Clear all'),
            ),
            TextButton(
              onPressed: () => Navigator.of(context).pop(),
              child: const Text('Back'),
            ),
          ],
        ),
      ),
    );
  }
}
