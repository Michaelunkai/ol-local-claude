using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Runtime.CompilerServices;
using System.Windows.Input;
using __APP_CLASS__.Core;

namespace __APP_CLASS__.ViewModels;

/// <summary>
/// Presentation logic for MainWindow. Bound to the UI with {Binding}; no UI types here,
/// so it is unit-tested directly.
/// </summary>
public sealed class MainViewModel : INotifyPropertyChanged
{
    private readonly ItemStore _store;
    private readonly RelayCommand _addCommand;
    private readonly RelayCommand _deleteCommand;
    private string _newItemText = string.Empty;
    private int _selectedIndex = -1;

    public MainViewModel(ItemStore store)
    {
        _store = store ?? throw new ArgumentNullException(nameof(store));
        _addCommand = new RelayCommand(_ => AddItem(), _ => CanAdd());
        _deleteCommand = new RelayCommand(_ => DeleteSelected(), _ => HasSelection());
        Reload();
    }

    public event PropertyChangedEventHandler? PropertyChanged;

    /// <summary>Items shown in the list. Kept in sync with the store.</summary>
    public ObservableCollection<string> Items { get; } = new();

    public ICommand AddCommand => _addCommand;

    public ICommand DeleteCommand => _deleteCommand;

    public string NewItemText
    {
        get => _newItemText;
        set
        {
            if (SetField(ref _newItemText, value))
            {
                _addCommand.RaiseCanExecuteChanged();
            }
        }
    }

    public int SelectedIndex
    {
        get => _selectedIndex;
        set
        {
            if (SetField(ref _selectedIndex, value))
            {
                _deleteCommand.RaiseCanExecuteChanged();
            }
        }
    }

    public string StatusText => $"{Items.Count} item(s)";

    public string StoragePath => _store.FilePath;

    /// <summary>Adds NewItemText. Returns false (and changes nothing) for blank input.</summary>
    public bool AddItem()
    {
        if (!_store.Add(NewItemText))
        {
            return false;
        }
        NewItemText = string.Empty;
        Reload();
        return true;
    }

    /// <summary>Deletes the selected item. Returns false if nothing is selected.</summary>
    public bool DeleteSelected()
    {
        if (!HasSelection() || !_store.RemoveAt(SelectedIndex))
        {
            return false;
        }
        SelectedIndex = -1;
        Reload();
        return true;
    }

    private bool CanAdd() => !string.IsNullOrWhiteSpace(NewItemText);

    private bool HasSelection() => _selectedIndex >= 0 && _selectedIndex < _store.Count;

    private void Reload()
    {
        Items.Clear();
        foreach (string item in _store.Items)
        {
            Items.Add(item);
        }
        _addCommand.RaiseCanExecuteChanged();
        _deleteCommand.RaiseCanExecuteChanged();
        OnPropertyChanged(nameof(StatusText));
    }

    private bool SetField<T>(ref T field, T value, [CallerMemberName] string? name = null)
    {
        if (EqualityComparer<T>.Default.Equals(field, value))
        {
            return false;
        }
        field = value;
        OnPropertyChanged(name);
        return true;
    }

    private void OnPropertyChanged([CallerMemberName] string? name = null) =>
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(name));
}
