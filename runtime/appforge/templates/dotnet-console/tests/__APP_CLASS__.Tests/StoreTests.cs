using __APP_CLASS__.Core;
using Xunit;

namespace __APP_CLASS__.Tests;

public class StoreTests
{
    [Fact]
    public void Add_assigns_increasing_ids_and_trims_text()
    {
        var store = new Store();

        var first = store.Add("  buy milk  ");
        var second = store.Add("walk dog");

        Assert.Equal(1, first.Id);
        Assert.Equal("buy milk", first.Text);
        Assert.Equal(2, second.Id);
        Assert.False(second.Done);
    }

    [Fact]
    public void Add_rejects_empty_text()
    {
        var store = new Store();

        Assert.Throws<ArgumentException>(() => store.Add("   "));
        Assert.Empty(store.Items);
    }

    [Fact]
    public void MarkDone_sets_done_and_reports_unknown_ids()
    {
        var store = new Store();
        store.Add("pay bills");

        Assert.True(store.MarkDone(1));
        Assert.True(store.Items[0].Done);
        Assert.False(store.MarkDone(99));
    }

    [Fact]
    public void Json_round_trip_keeps_items_and_done_flags()
    {
        var store = new Store();
        store.Add("one");
        store.Add("two");
        store.MarkDone(2);

        var copy = Store.FromJson(store.ToJson());

        Assert.Equal(2, copy.Items.Count);
        Assert.Equal("two", copy.Items[1].Text);
        Assert.True(copy.Items[1].Done);
        Assert.False(copy.Items[0].Done);
    }

    [Fact]
    public void Empty_json_gives_empty_store()
    {
        Assert.Empty(Store.FromJson("   ").Items);
    }
}
