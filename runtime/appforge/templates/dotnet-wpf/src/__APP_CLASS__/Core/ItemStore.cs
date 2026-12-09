using System.IO;
using System.Text.Json;

namespace __APP_CLASS__.Core;

/// <summary>
/// Pure logic for the item list. No UI references, so it is unit-tested directly.
/// Items are saved as a JSON array file after every change.
/// </summary>
public sealed class ItemStore
{
    private readonly List<string> _items = new();

    public ItemStore(string filePath)
    {
        FilePath = filePath;
        Load();
    }

    /// <summary>Default save file: %APPDATA%\__APP_SLUG__\items.json</summary>
    public static string DefaultPath =>
        System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                               "__APP_SLUG__", "items.json");

    public string FilePath { get; }

    public IReadOnlyList<string> Items => _items;

    public int Count => _items.Count;

    /// <summary>Adds a trimmed, non-empty item. Returns false for blank input.</summary>
    public bool Add(string? text)
    {
        var value = (text ?? string.Empty).Trim();
        if (value.Length == 0)
        {
            return false;
        }
        _items.Add(value);
        Save();
        return true;
    }

    /// <summary>Removes the item at index. Returns false if the index is out of range.</summary>
    public bool RemoveAt(int index)
    {
        if (index < 0 || index >= _items.Count)
        {
            return false;
        }
        _items.RemoveAt(index);
        Save();
        return true;
    }

    private void Load()
    {
        try
        {
            if (!File.Exists(FilePath))
            {
                return;
            }
            var saved = JsonSerializer.Deserialize<List<string>>(File.ReadAllText(FilePath));
            if (saved != null)
            {
                _items.AddRange(saved);
            }
        }
        catch (JsonException)
        {
            // Corrupt file: start with an empty list instead of crashing the app.
        }
        catch (IOException)
        {
            // Unreadable file: start empty.
        }
    }

    private void Save()
    {
        var dir = System.IO.Path.GetDirectoryName(FilePath);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }
        File.WriteAllText(FilePath, JsonSerializer.Serialize(_items));
    }
}
