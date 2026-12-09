using __APP_CLASS__.Core;

namespace __APP_CLASS__.Tests;

public class ItemStoreTests : IDisposable
{
    private readonly string _dir = System.IO.Path.Combine(System.IO.Path.GetTempPath(), Guid.NewGuid().ToString("N"));

    private string FilePath => System.IO.Path.Combine(_dir, "items.json");

    public void Dispose()
    {
        if (Directory.Exists(_dir))
        {
            Directory.Delete(_dir, recursive: true);
        }
    }

    [Fact]
    public void Add_TrimsAndStoresItem()
    {
        var store = new ItemStore(FilePath);

        Assert.True(store.Add("  milk  "));

        Assert.Equal(new[] { "milk" }, store.Items);
    }

    [Fact]
    public void Add_BlankInput_ReturnsFalseAndAddsNothing()
    {
        var store = new ItemStore(FilePath);

        Assert.False(store.Add("   "));
        Assert.False(store.Add(null));

        Assert.Equal(0, store.Count);
    }

    [Fact]
    public void RemoveAt_RemovesOnlyThatItem()
    {
        var store = new ItemStore(FilePath);
        store.Add("first");
        store.Add("second");

        Assert.True(store.RemoveAt(0));

        Assert.Equal(new[] { "second" }, store.Items);
    }

    [Fact]
    public void RemoveAt_OutOfRange_ReturnsFalse()
    {
        var store = new ItemStore(FilePath);
        store.Add("only");

        Assert.False(store.RemoveAt(5));
        Assert.False(store.RemoveAt(-1));

        Assert.Equal(1, store.Count);
    }

    [Fact]
    public void Items_PersistToFileAndReload()
    {
        new ItemStore(FilePath).Add("kept");

        var reloaded = new ItemStore(FilePath);

        Assert.Equal(new[] { "kept" }, reloaded.Items);
    }

    [Fact]
    public void Load_CorruptFile_StartsEmpty()
    {
        Directory.CreateDirectory(_dir);
        File.WriteAllText(FilePath, "{ not json");

        var store = new ItemStore(FilePath);

        Assert.Equal(0, store.Count);
    }
}
