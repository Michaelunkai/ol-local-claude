package __APP_PKG__;

import java.awt.BorderLayout;
import java.awt.Dimension;
import java.awt.FlowLayout;
import java.io.IOException;
import java.nio.file.Path;
import java.nio.file.Paths;
import javax.swing.BorderFactory;
import javax.swing.DefaultListModel;
import javax.swing.JButton;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JList;
import javax.swing.JMenu;
import javax.swing.JMenuBar;
import javax.swing.JMenuItem;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JScrollPane;
import javax.swing.JTabbedPane;
import javax.swing.JTextField;
import javax.swing.ListSelectionModel;
import javax.swing.SwingConstants;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;
import javax.swing.WindowConstants;

/** Swing entry point: builds the window and wires buttons to Store. Keep the rules in Store. */
public final class Main {
    static final String APP_NAME = "__APP_NAME__";
    static final String DATA_ENV = "APP_DATA_DIR";
    static final String FILE_NAME = "tasks.json";

    private Main() {
    }

    public static void main(String[] args) {
        SwingUtilities.invokeLater(Main::start);
    }

    private static void start() {
        useSystemLookAndFeel();
        Store store;
        try {
            store = Store.open(dataDir().resolve(FILE_NAME));
        } catch (IOException e) {
            JOptionPane.showMessageDialog(null, "Cannot read the task file: " + e.getMessage(),
                    APP_NAME, JOptionPane.ERROR_MESSAGE);
            return;
        }
        buildWindow(store).setVisible(true);
    }

    static void useSystemLookAndFeel() {
        try {
            UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName());
        } catch (Exception e) {
            // Keep the default look and feel when the system one is unavailable.
        }
    }

    /** Builds the whole window. Public so a future test can inspect it. */
    static JFrame buildWindow(Store store) {
        JFrame frame = new JFrame(APP_NAME);
        DefaultListModel<String> model = new DefaultListModel<>();
        JList<String> list = new JList<>(model);
        list.setSelectionMode(ListSelectionModel.SINGLE_SELECTION);
        JTextField input = new JTextField(24);
        JButton addButton = new JButton("Add");
        JButton deleteButton = new JButton("Delete");
        JLabel countLabel = new JLabel();
        JLabel status = new JLabel(" ");

        Runnable reload = () -> {
            model.clear();
            store.all().forEach(model::addElement);
            countLabel.setText(store.count() + (store.count() == 1 ? " task" : " tasks"));
        };
        Runnable addTask = () -> {
            try {
                store.add(input.getText());
                input.setText("");
                status.setText("Task added.");
                reload.run();
            } catch (IllegalArgumentException ex) {
                status.setText(ex.getMessage());
            } catch (IOException ex) {
                status.setText("Could not save: " + ex.getMessage());
            }
        };
        Runnable deleteTask = () -> {
            int index = list.getSelectedIndex();
            if (index < 0) {
                status.setText("Select a task in the list first.");
                return;
            }
            try {
                store.delete(index);
                status.setText("Task deleted.");
                reload.run();
            } catch (IOException ex) {
                status.setText("Could not save: " + ex.getMessage());
            }
        };
        addButton.addActionListener(e -> addTask.run());
        input.addActionListener(e -> addTask.run());
        deleteButton.addActionListener(e -> deleteTask.run());

        JPanel entryRow = new JPanel(new FlowLayout(FlowLayout.LEFT));
        entryRow.add(new JLabel("New task:"));
        entryRow.add(input);
        entryRow.add(addButton);

        JPanel deleteRow = new JPanel(new FlowLayout(FlowLayout.RIGHT));
        deleteRow.add(deleteButton);
        JPanel footer = new JPanel(new BorderLayout());
        footer.add(countLabel, BorderLayout.WEST);
        footer.add(deleteRow, BorderLayout.EAST);
        footer.add(status, BorderLayout.SOUTH);

        JPanel tasksPanel = new JPanel(new BorderLayout(8, 8));
        tasksPanel.setBorder(BorderFactory.createEmptyBorder(10, 10, 10, 10));
        tasksPanel.add(entryRow, BorderLayout.NORTH);
        tasksPanel.add(new JScrollPane(list), BorderLayout.CENTER);
        tasksPanel.add(footer, BorderLayout.SOUTH);

        JLabel about = new JLabel("<html><h2>" + APP_NAME + "</h2><p>Keep a list of tasks. "
                + "Type a task and press Add. Select a task and press Delete to remove it.</p>"
                + "<p>Your tasks are saved automatically.</p></html>", SwingConstants.LEFT);
        JPanel aboutPanel = new JPanel(new BorderLayout());
        aboutPanel.setBorder(BorderFactory.createEmptyBorder(16, 16, 16, 16));
        aboutPanel.add(about, BorderLayout.NORTH);

        JTabbedPane tabs = new JTabbedPane();
        tabs.addTab("Tasks", tasksPanel);
        tabs.addTab("About", aboutPanel);

        JMenuBar bar = new JMenuBar();
        JMenu fileMenu = new JMenu("File");
        JMenuItem exitItem = new JMenuItem("Exit");
        exitItem.addActionListener(e -> frame.dispose());
        fileMenu.add(exitItem);
        JMenu helpMenu = new JMenu("Help");
        JMenuItem aboutItem = new JMenuItem("About");
        aboutItem.addActionListener(e -> tabs.setSelectedIndex(1));
        helpMenu.add(aboutItem);
        bar.add(fileMenu);
        bar.add(helpMenu);

        frame.setDefaultCloseOperation(WindowConstants.EXIT_ON_CLOSE);
        frame.setJMenuBar(bar);
        frame.setContentPane(tabs);
        reload.run();
        frame.setMinimumSize(new Dimension(520, 380));
        frame.pack();
        frame.setLocationRelativeTo(null);
        return frame;
    }

    /** APP_DATA_DIR if set, else %APPDATA%\__APP_SLUG__, else the user home folder. */
    static Path dataDir() {
        String override = System.getenv(DATA_ENV);
        if (override != null && !override.isBlank()) {
            return Paths.get(override);
        }
        String appData = System.getenv("APPDATA");
        Path base = (appData != null && !appData.isBlank())
                ? Paths.get(appData)
                : Paths.get(System.getProperty("user.home"));
        return base.resolve("__APP_SLUG__");
    }
}
