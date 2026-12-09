using __APP_CLASS__.Core;

namespace __APP_CLASS__.Tests;

public sealed class ItemStoreTests : IDisposable
{
    private readonly string _dir = Path.Combine(Path.GetTempPath(), "__APP_SLUG__-tests", Guid.NewGuid().ToString("N"));

    private string FilePath => Path.Combine(_dir, "items.json");

    public void Dispose()
    {
        if (Directory.Exists(_dir))
        {
            Directory.Delete(_dir, recursive: true);
        }
    }

    [Fact]
    public void Add_TrimsText_AndAppendsItem()
    {
        var store = new ItemStore(FilePath);

        Assert.True(store.Add("  Milk  "));

        Assert.Equal(1, store.Count);
        Assert.Equal("Milk", store.Items[0]);
    }

    [Fact]
    public void Add_RejectsBlankText()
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

        Assert.False(store.RemoveAt(-1));
        Assert.False(store.RemoveAt(5));
    }

    [Fact]
    public void Items_ArePersisted_AndReloaded()
    {
        var first = new ItemStore(FilePath);
        first.Add("alpha");
        first.Add("beta");

        var second = new ItemStore(FilePath);

        Assert.Equal(new[] { "alpha", "beta" }, second.Items);
    }
}
