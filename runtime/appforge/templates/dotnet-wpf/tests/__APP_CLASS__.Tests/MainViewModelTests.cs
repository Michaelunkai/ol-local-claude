using __APP_CLASS__.Core;
using __APP_CLASS__.ViewModels;

namespace __APP_CLASS__.Tests;

public class MainViewModelTests : IDisposable
{
    private readonly string _dir = System.IO.Path.Combine(System.IO.Path.GetTempPath(), Guid.NewGuid().ToString("N"));

    private MainViewModel NewViewModel() =>
        new(new ItemStore(System.IO.Path.Combine(_dir, "items.json")));

    public void Dispose()
    {
        if (Directory.Exists(_dir))
        {
            Directory.Delete(_dir, recursive: true);
        }
    }

    [Fact]
    public void AddItem_AddsTextToListAndClearsInput()
    {
        var vm = NewViewModel();
        vm.NewItemText = "bread";

        Assert.True(vm.AddItem());

        Assert.Equal(new[] { "bread" }, vm.Items);
        Assert.Equal(string.Empty, vm.NewItemText);
    }

    [Fact]
    public void AddCommand_CannotExecute_WhenInputBlank()
    {
        var vm = NewViewModel();
        vm.NewItemText = "   ";

        Assert.False(vm.AddCommand.CanExecute(null));
    }

    [Fact]
    public void DeleteSelected_RemovesSelectedItem()
    {
        var vm = NewViewModel();
        vm.NewItemText = "a";
        vm.AddItem();
        vm.NewItemText = "b";
        vm.AddItem();
        vm.SelectedIndex = 1;

        Assert.True(vm.DeleteSelected());

        Assert.Equal(new[] { "a" }, vm.Items);
    }

    [Fact]
    public void DeleteSelected_WithoutSelection_ReturnsFalse()
    {
        var vm = NewViewModel();

        Assert.False(vm.DeleteSelected());
    }

    [Fact]
    public void StatusText_ShowsItemCount()
    {
        var vm = NewViewModel();
        Assert.Equal("0 item(s)", vm.StatusText);

        vm.NewItemText = "x";
        vm.AddItem();

        Assert.Equal("1 item(s)", vm.StatusText);
    }

    [Fact]
    public void NewItemText_RaisesPropertyChanged()
    {
        var vm = NewViewModel();
        var raised = new List<string?>();
        vm.PropertyChanged += (_, e) => raised.Add(e.PropertyName);

        vm.NewItemText = "changed";

        Assert.Contains(nameof(MainViewModel.NewItemText), raised);
    }
}
