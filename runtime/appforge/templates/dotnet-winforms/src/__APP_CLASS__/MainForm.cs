using __APP_CLASS__.Core;

namespace __APP_CLASS__;

/// <summary>
/// Code-only main window (no designer file). Every control gets Text and AccessibleName
/// so the visible UI can be read back by automation.
/// </summary>
public sealed class MainForm : Form
{
    private readonly ItemStore _store;
    private readonly TableLayoutPanel _layout = new();
    private readonly Label _header = new();
    private readonly FlowLayoutPanel _inputRow = new();
    private readonly Label _inputLabel = new();
    private readonly TextBox _input = new();
    private readonly Button _add = new();
    private readonly ListBox _list = new();
    private readonly FlowLayoutPanel _footerRow = new();
    private readonly Label _count = new();
    private readonly Button _delete = new();

    public MainForm() : this(new ItemStore(ItemStore.DefaultPath))
    {
    }

    public MainForm(ItemStore store)
    {
        _store = store;
        BuildUi();
        RefreshList();
    }

    private void BuildUi()
    {
        Name = "MainForm";
        Text = "__APP_NAME__";
        AccessibleName = "__APP_NAME__";
        ClientSize = new Size(480, 420);
        MinimumSize = new Size(360, 320);
        StartPosition = FormStartPosition.CenterScreen;
        Font = new Font("Segoe UI", 10f);

        _layout.Dock = DockStyle.Fill;
        _layout.ColumnCount = 1;
        _layout.RowCount = 4;
        _layout.Padding = new Padding(12);
        _layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        _layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        _layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100f));
        _layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        _layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100f));

        _header.Name = "HeaderLabel";
        _header.Text = "__APP_NAME__";
        _header.AccessibleName = "Header";
        _header.Font = new Font(Font.FontFamily, 16f, FontStyle.Bold);
        _header.AutoSize = true;
        _header.Margin = new Padding(0, 0, 0, 10);

        _inputRow.AutoSize = true;
        _inputRow.Dock = DockStyle.Fill;
        _inputRow.WrapContents = false;

        _inputLabel.Name = "InputLabel";
        _inputLabel.Text = "New item:";
        _inputLabel.AccessibleName = "New item label";
        _inputLabel.AutoSize = true;
        _inputLabel.Padding = new Padding(0, 6, 0, 0);

        _input.Name = "ItemInput";
        _input.Width = 260;
        _input.AccessibleName = "New item";
        _input.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Enter)
            {
                e.SuppressKeyPress = true;
                AddItem();
            }
        };

        _add.Name = "AddButton";
        _add.Text = "Add";
        _add.AccessibleName = "Add";
        _add.AutoSize = true;
        _add.Click += (_, _) => AddItem();

        _inputRow.Controls.Add(_inputLabel);
        _inputRow.Controls.Add(_input);
        _inputRow.Controls.Add(_add);

        _list.Name = "ItemList";
        _list.Dock = DockStyle.Fill;
        _list.AccessibleName = "Items";
        _list.IntegralHeight = false;

        _footerRow.AutoSize = true;
        _footerRow.Dock = DockStyle.Fill;
        _footerRow.WrapContents = false;

        _count.Name = "CountLabel";
        _count.AccessibleName = "Item count";
        _count.AutoSize = true;
        _count.Padding = new Padding(0, 6, 12, 0);

        _delete.Name = "DeleteButton";
        _delete.Text = "Delete";
        _delete.AccessibleName = "Delete";
        _delete.AutoSize = true;
        _delete.Click += (_, _) => DeleteSelected();

        _footerRow.Controls.Add(_count);
        _footerRow.Controls.Add(_delete);

        _layout.Controls.Add(_header, 0, 0);
        _layout.Controls.Add(_inputRow, 0, 1);
        _layout.Controls.Add(_list, 0, 2);
        _layout.Controls.Add(_footerRow, 0, 3);

        Controls.Add(_layout);
    }

    private void AddItem()
    {
        if (_store.Add(_input.Text))
        {
            _input.Clear();
            RefreshList();
        }
        _input.Focus();
    }

    private void DeleteSelected()
    {
        if (_store.RemoveAt(_list.SelectedIndex))
        {
            RefreshList();
        }
    }

    private void RefreshList()
    {
        _list.BeginUpdate();
        _list.Items.Clear();
        foreach (var item in _store.Items)
        {
            _list.Items.Add(item);
        }
        _list.EndUpdate();
        _count.Text = $"Items: {_store.Count}";
    }
}
