using __APP_CLASS__.Core;
using __APP_CLASS__.ViewModels;

namespace __APP_CLASS__;

/// <summary>Code-behind only wires the ViewModel. All logic lives in ViewModels/ and Core/.</summary>
public partial class MainWindow : System.Windows.Window
{
    public MainWindow()
    {
        InitializeComponent();
        DataContext = new MainViewModel(new ItemStore(ItemStore.DefaultPath));
    }
}
