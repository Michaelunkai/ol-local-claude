using System.Text.Json;

namespace __APP_CLASS__.Core;

/// <summary>One to-do entry. Immutable; changes produce a new record.</summary>
public sealed record Item(int Id, string Text, bool Done);

/// <summary>
/// Pure to-do list logic. No console and no file access here, so it is easy to test.
/// File I/O is only in Load/Save, which Program calls.
/// </summary>
public sealed class Store
{
    private readonly List<Item> _items;

    public Store() : this(Array.Empty<Item>()) { }

    private Store(IEnumerable<Item> items)
    {
        _items = items.ToList();
    }

    public IReadOnlyList<Item> Items => _items;

    /// <summary>Adds an item. Text is trimmed; empty text throws ArgumentException.</summary>
    public Item Add(string text)
    {
        var clean = (text ?? string.Empty).Trim();
        if (clean.Length == 0)
        {
            throw new ArgumentException("Item text is required.", nameof(text));
        }

        var id = _items.Count == 0 ? 1 : _items.Max(i => i.Id) + 1;
        var item = new Item(id, clean, false);
        _items.Add(item);
        return item;
    }

    /// <summary>Marks an item done. Returns false when no item has that id.</summary>
    public bool MarkDone(int id)
    {
        var index = _items.FindIndex(i => i.Id == id);
        if (index < 0)
        {
            return false;
        }

        _items[index] = _items[index] with { Done = true };
        return true;
    }

    public string ToJson() => JsonSerializer.Serialize(_items, new JsonSerializerOptions { WriteIndented = true });

    public static Store FromJson(string json)
    {
        if (string.IsNullOrWhiteSpace(json))
        {
            return new Store();
        }

        var items = JsonSerializer.Deserialize<List<Item>>(json) ?? new List<Item>();
        return new Store(items);
    }

    /// <summary>Reads the store from a file. A missing file means an empty store.</summary>
    public static Store Load(string path) =>
        File.Exists(path) ? FromJson(File.ReadAllText(path)) : new Store();

    /// <summary>Writes the store to a file, creating the folder if needed.</summary>
    public void Save(string path)
    {
        var full = Path.GetFullPath(path);
        var dir = Path.GetDirectoryName(full);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }

        File.WriteAllText(full, ToJson());
    }
}
